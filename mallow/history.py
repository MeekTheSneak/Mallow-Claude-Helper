"""Past sessions: what each one cost and where usage went, kept in a saved index so a start only reads
transcript files that changed."""
from __future__ import annotations

import os
import threading
import time
from collections import Counter, OrderedDict, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from . import paths, pricing
from .transcripts import BIG_RESULT_TOKENS, CHARS_PER_TOKEN, merge_pieces, parse_file

COLD_WRITE_MIN = 20_000
HEAVY_BASELINE = 30_000
INDEX_VERSION = 2
SAVE_EVERY_SECONDS = 20.0
FRESH_SECONDS = 60
PIECE_CACHE_CALLS = 30_000  # total calls across the parsed files kept in memory (about 25 MB); a live session's siblings
PIECE_CACHE_AGE = 6 * 3600  # are the only files worth keeping, so only files written within this many seconds are kept

BIG_FIXES = {
    "Read": "Read it by line range, or add a short outline of the file to CLAUDE.md.",
    "Bash": "Pipe the output through tail or grep, or use a quiet flag.",
    "PowerShell": "Pipe it through Select-Object -Last or Select-String, or use a quiet flag.",
}
BIG_FIX_OTHER = "Narrow the request: a tighter pattern or a result limit."


def ctx(c):
    return c["in"] + c["cw5"] + c["cw1h"] + c["cr"]


def _tokens(c):
    return ctx(c) + c["out"]


def _price(c):
    return pricing.price_for(c["model"], ctx(c))


def analyze(s):
    calls = sorted([c for c in s.calls if c["ts"]], key=lambda c: c["ts"])
    main = [c for c in calls if not c["sub"]]
    subs = [c for c in calls if c["sub"]]
    f = []
    tot = defaultdict(float)
    for c in calls:
        for k in ("in", "cw5", "cw1h", "cr", "out"):
            tot[k] += c[k]
    usds = [(c, pricing.call_usd(c)) for c in calls]
    with_tokens = [(c, u) for c, u in usds if _tokens(c)]
    priced = [u for _c, u in with_tokens if u is not None]
    unpriced_models = sorted({c["model"] for c, u in with_tokens if u is None})
    unpriced = bool(unpriced_models)
    usd = round(sum(priced), 6) if priced or not with_tokens else None
    by_usd = not unpriced and bool(usd)
    weight = {id(c): (u or 0.0) if by_usd else _tokens(c) for c, u in usds}
    total_w = sum(weight.values())
    sub_w = sum(weight[id(c)] for c in subs)
    denom = tot["in"] + tot["cw5"] + tot["cw1h"] + tot["cr"]
    hit = (tot["cr"] / denom) if denom else 0.0
    baseline = ctx(main[0]) if main else 0
    mix = Counter()
    for c in calls:
        mix[c["model"]] += weight[id(c)]
    main_price = _price(main[0]) if main else None
    long_main = sum(c["cw1h"] for c in main) > sum(c["cw5"] for c in main)      # a 1-hour session writes at the 1-hour rate
    main_write = (main_price.cw1h if long_main else main_price.cw5) if main_price else None

    for prev, cur in zip(main, main[1:]):
        gap = (cur["ts"] - prev["ts"]).total_seconds() / 60
        written = cur["cw5"] + cur["cw1h"]
        long_ttl = cur["cw1h"] > cur["cw5"]
        ttl = 60 if long_ttl else 5
        if written >= COLD_WRITE_MIN and gap > ttl:
            p = _price(cur)
            wasted = (cur["cw5"] * (p.cw5 - p.cr) + cur["cw1h"] * (p.cw1h - p.cr)) / 1e6 if p else None
            f.append({
                "kind": "Cold cache", "who": "you", "usd": wasted, "tokens": written,
                "detail": f"A {int(gap)} minute break, then {written:,} tokens had to be cached again",
                "fix": f"Reply within {'1 hour' if long_ttl else '5 minutes'}, or start fresh with a short handoff note.",
            })

    compact_times = sorted(s.compactions)
    main_times = [c["ts"] for c in main]
    for tid, chars, ts, sub in s.results:
        toks = chars // CHARS_PER_TOKEN
        if toks < BIG_RESULT_TOKENS or ts is None:
            continue
        name, target, _ = s.tools.get(tid, ("?", "", sub))
        label = f"{name} {target}".strip()
        if sub:
            f.append({
                "kind": "Big tool result", "who": "info", "usd": None, "tokens": toks, "tool": name, "target": target, "toks": toks,
                "detail": f"{label} returned about {toks:,} tokens inside a subagent",
                "fix": "This stayed inside the subagent, so the main conversation did not carry it.",
            })
            continue
        stop = next((t for t in compact_times if t > ts), None)
        later = sum(1 for t in main_times if t > ts and (stop is None or t < stop))
        carried = toks * (later * main_price.cr + main_write) / 1e6 if main_price else None
        f.append({
            "kind": "Big tool result", "who": "claude", "usd": carried, "tokens": toks * (later + 1),
            "tool": name, "target": target, "toks": toks,
            "detail": f"{label} returned about {toks:,} tokens, re-sent on {later} later turn{'s' if later != 1 else ''}",
            "fix": BIG_FIXES.get(name, BIG_FIX_OTHER),
        })

    for path, n in s.reads.most_common():
        if n < 3:
            break
        f.append({
            "kind": "Re-read file", "who": "claude", "usd": None, "tokens": 0, "tool": "Read", "target": path, "count": n,
            "detail": f"{path} was read in full {n} times with no edit in between",
            "fix": "Add a short outline of this file to CLAUDE.md so Claude stops re-reading it.",
        })
    if baseline >= HEAVY_BASELINE:
        f.append({
            "kind": "Heavy start", "who": "claude",
            "usd": baseline * ((len(main) - 1) * main_price.cr + main_write) / 1e6 if main_price else None,
            "tokens": baseline * len(main),
            "detail": f"The first message already carried {baseline:,} tokens",
            "fix": "Trim CLAUDE.md and turn off MCP servers or plugins this project does not use.",
        })
    if len(s.compactions) >= 2:
        f.append({
            "kind": "Long session", "who": "you", "usd": None, "tokens": 0,
            "detail": f"Context was compacted {len(s.compactions)} times",
            "fix": "Start a fresh session with a handoff note before the next compaction.",
        })
    if total_w and sub_w / total_w > 0.5 and len(subs) > 10:
        f.append({
            "kind": "Subagent heavy", "who": "claude", "usd": None, "tokens": 0,
            "detail": f"Subagents used {sub_w / total_w:.0%} of this session's {'cost' if by_usd else 'tokens'}",
            "fix": "Save subagents for wide searches across many files, and do quick lookups directly.",
        })

    for x in f:
        if x["usd"] is not None:
            x["usd"] = round(x["usd"], 6)
    f.sort(key=lambda x: (x["usd"] is None, -(x["usd"] or 0), x["kind"]))
    dur = int((s.last_ts - s.first_ts).total_seconds() // 60) if s.first_ts and s.last_ts else 0
    return {
        "id": s.sid, "project": s.cwd or "(unknown folder)", "branch": s.branch or "",
        "title": s.summary or s.title or f"Session {s.sid[:8]}",
        "start": s.first_ts.isoformat() if s.first_ts else None,
        "end": s.last_ts.isoformat() if s.last_ts else None,
        "minutes": dur, "usd": usd, "unpriced": unpriced, "unpricedModels": unpriced_models[:5], "hit": round(hit, 4),
        "tok": {k: int(v) for k, v in tot.items()}, "den": int(denom),
        "peak": max((ctx(c) for c in main), default=0), "baseline": baseline,
        "prompts": s.prompts, "calls": len(calls), "subCalls": len(subs),
        "subShare": round(sub_w / total_w, 3) if total_w else 0, "compactions": len(s.compactions),
        "models": [[m, round(w / total_w, 3) if total_w else 0] for m, w in mix.most_common()],
        "tools": s.tool_counts.most_common(6),
        "findings": f,
    }


class HistoryIndex:
    """The history, saved in ~/.mallow/index.json (index-<hash>.json for a custom --root).

    files:    path -> {"size", "mtime", "sids"}   what each transcript file held when it was last read
    sessions: sid  -> {"files": [...], "a": analysis}
    A start with nothing changed only stats the files. Changed files are read one session unit at a time (a
    session's main file and its subagent files), analysed, and freed, so a cold build never holds more than
    one session in memory; the index is saved every SAVE_EVERY_SECONDS so an interrupted build resumes."""

    def __init__(self, root, index_path=None, clock=time.monotonic):
        self.root = Path(root).expanduser().resolve()
        self.index_path = Path(index_path) if index_path else paths.index_path(self.root)
        self.clock = clock
        self.lock = threading.Lock()          # guards the fields below
        self.refresh_lock = threading.Lock()  # one refresh at a time
        self.files = {}
        self.sessions = {}
        self.generated = None
        self.progress = {"done": 0, "total": 0}
        self.peak_held = 0
        self._pieces = OrderedDict()          # path -> (size, mtime, parsed pieces), newest last
        self._changing = set()                # files this refresh will re-read: never served from the cache
        self._running = False
        self._scheduled = False
        self.last_refresh = 0.0
        self._load()

    def _load(self):
        data = paths.read_json(self.index_path, {})
        if not isinstance(data, dict) or data.get("version") != INDEX_VERSION or data.get("root") != str(self.root):
            return
        if isinstance(data.get("files"), dict) and isinstance(data.get("sessions"), dict):
            files = {p: m for p, m in data["files"].items()
                     if isinstance(m, dict) and isinstance(m.get("sids"), list) and all(isinstance(x, str) for x in m["sids"])}
            sessions = {sid: e for sid, e in data["sessions"].items()
                        if isinstance(e, dict) and isinstance(e.get("a"), dict) and e["a"].get("end")}
            self.files, self.sessions, self.generated = files, sessions, data.get("generated")

    def _save(self):
        with self.lock:
            self.generated = datetime.now(timezone.utc).isoformat()
            data = {"version": INDEX_VERSION, "root": str(self.root), "generated": self.generated,
                    "files": dict(self.files), "sessions": dict(self.sessions)}
        try:
            paths.write_json_atomic(self.index_path, data)
        except OSError:
            pass

    @staticmethod
    def _parse(path):
        """parse_file, but a file that raises counts as holding no sessions (it is tried again once it changes)."""
        try:
            return parse_file(Path(path))
        except Exception as e:
            print(f"History: skipped {path}: {e!r}")
            return {}

    def _scan(self):
        found = {}
        if self.root.exists():
            for dirpath, _dirs, names in os.walk(self.root):
                for fn in names:
                    if not fn.endswith(".jsonl"):
                        continue
                    p = os.path.join(dirpath, fn)
                    try:
                        st = os.stat(p)
                    except OSError:
                        continue
                    found[p] = (st.st_size, st.st_mtime)
        return found

    def _unit_key(self, path):
        """(project folder, session stem): a session's main file and its subagent files share one unit."""
        try:
            parts = Path(path).relative_to(self.root).parts
        except ValueError:
            parts = Path(path).parts[-2:]
        if len(parts) == 1:
            return ("", parts[0][:-6] if parts[0].endswith(".jsonl") else parts[0])
        stem = parts[1][:-6] if len(parts) == 2 and parts[1].endswith(".jsonl") else parts[1]
        return (parts[0], stem)

    def _tick(self):
        with self.lock:
            done = self.progress["done"] + 1
            self.progress = {"done": done, "total": max(self.progress["total"], done)}

    def _cached(self, path):
        """Pieces of an unchanged file from an earlier read, or None. Only used for files not in this refresh's change set."""
        with self.lock:
            hit = self._pieces.get(path)
            meta = self.files.get(path)
            if hit and meta and path not in self._changing and hit[0] == meta["size"] and hit[1] == meta["mtime"]:
                self._pieces.move_to_end(path)
                return hit[2]
        return None

    def _parse_keep(self, path):
        """Parse a sibling and remember it under the size and mtime recorded for it."""
        out = self._parse(path)
        self._remember(path, out)
        return out

    def _remember(self, path, pieces, meta=None):
        with self.lock:
            m = meta or self.files.get(path)
            if not m:
                return
            size, mtime = (m if isinstance(m, tuple) else (m["size"], m["mtime"]))
            self._pieces.pop(path, None)
            n = sum(len(x.calls) for x in pieces.values())
            if n > PIECE_CACHE_CALLS or time.time() - mtime > PIECE_CACHE_AGE:
                return                            # too big to keep, or not a live session: it is not read again soon
            self._pieces[path] = (size, mtime, pieces)
            while len(self._pieces) > 1 and self.cached_calls() > PIECE_CACHE_CALLS:
                self._pieces.popitem(last=False)

    def cached_calls(self) -> int:
        """Calls held by the piece cache (callers hold self.lock or accept a racy read)."""
        return sum(len(x.calls) for hit in list(self._pieces.values()) for x in hit[2].values())

    def _analyse(self, sid, holders, cache):
        """One session from every file that holds it. cache: path -> parsed pieces, shared across the unit."""
        pieces = []
        for p in holders:
            if p not in cache:
                cache[p] = self._cached(p) or self._parse_keep(p)
                self._tick()
            if sid in cache[p]:
                pieces.append(cache[p][sid])
        try:
            merged = merge_pieces(sid, pieces) if pieces else None
            a = analyze(merged) if merged and merged.calls else None
        except Exception as e:                    # one bad session is left out, the rest still save
            print(f"History: skipped session {sid}: {e!r}")
            a = None
        return a

    def _store(self, sid, holders, a):
        with self.lock:
            if a and a["end"]:
                self.sessions[sid] = {"files": sorted(holders), "a": a}
            else:
                self.sessions.pop(sid, None)

    def _holders(self, sid, skip=()):
        with self.lock:
            return [p for p, m in self.files.items() if sid in m["sids"] and p not in skip]

    def refresh(self) -> bool:
        """Bring the index up to date. True when anything changed."""
        with self.refresh_lock:
            with self.lock:
                self._running = True
            try:
                return self._refresh()
            finally:
                with self.lock:
                    self._running = False

    def _refresh(self) -> bool:
        found = self._scan()
        with self.lock:
            changed = sorted(p for p, (size, mtime) in found.items()
                             if (self.files.get(p) or {}).get("size") != size or (self.files.get(p) or {}).get("mtime") != mtime)
            gone = [p for p in self.files if p not in found]
            if not changed and not gone:
                return False
            prev = {p: set((self.files.get(p) or {}).get("sids", [])) for p in changed}
            stale = set().union(*prev.values(), *[set(self.files[p]["sids"]) for p in gone])
            for p in gone:
                self.files.pop(p, None)
                self._pieces.pop(p, None)
            changed_set = set(changed)
            self._changing = set(changed)
            siblings = [p for p, m in self.files.items() if p not in changed_set and stale.intersection(m["sids"])]
            self.progress = {"done": 0, "total": len(changed) + len(siblings)}
        self.peak_held = 0
        last_save = self.clock()
        units = defaultdict(list)
        for p in changed:
            units[self._unit_key(p)].append(p)
        touched_all = set()
        for key in sorted(units):
            unit = units[key]
            cache = {}
            for p in unit:
                cache[p] = self._parse(p)
                self._tick()
            touched = set()
            for p in unit:
                touched.update(cache[p])
                touched.update(prev[p])
            for sid in sorted(touched):
                holders = sorted(set(self._holders(sid, skip=unit)) | {p for p in unit if sid in cache[p]})
                self._store(sid, holders, self._analyse(sid, holders, cache))
                self.peak_held = max(self.peak_held, sum(len(v) for v in cache.values()))
            with self.lock:
                for p in unit:
                    size, mtime = found[p]
                    self.files[p] = {"size": size, "mtime": mtime, "sids": sorted(cache[p])}
            for p in unit:
                self._remember(p, cache[p], found[p])
            with self.lock:
                self._changing -= set(unit)
            touched_all |= touched
            del cache
            if self.clock() - last_save >= SAVE_EVERY_SECONDS:
                self._save()
                last_save = self.clock()
        for sid in sorted(stale - touched_all):       # held only by files that are gone
            holders = sorted(self._holders(sid))
            self._store(sid, holders, self._analyse(sid, holders, {}) if holders else None)
        with self.lock:
            self.progress = {"done": self.progress["done"], "total": self.progress["done"]}
        self._save()
        return True

    def refresh_async(self, min_interval: float = FRESH_SECONDS) -> None:
        """Start a refresh in the background unless one is running or the last one was recent."""
        with self.lock:
            if self._running or self._scheduled or time.time() - self.last_refresh < min_interval:
                return
            self._scheduled = True
            self.last_refresh = time.time()

        def run():
            try:
                self.refresh()
            except Exception as e:                    # one bad file must not stop the app
                print(f"History refresh failed: {e!r}")
            finally:
                with self.lock:
                    self._scheduled = False

        threading.Thread(target=run, daemon=True).start()

    def analyses(self) -> list:
        with self.lock:
            return [s["a"] for s in self.sessions.values()]

    def status(self) -> dict:
        with self.lock:
            return {"building": self._running or self._scheduled, "progress": dict(self.progress),
                    "generated": self.generated, "root": str(self.root), "sessions": len(self.sessions)}
