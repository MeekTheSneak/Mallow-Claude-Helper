"""Past sessions: what each one cost and where usage went, kept in a saved index so a start only reads
transcript files that changed."""
from __future__ import annotations

import os
import threading
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from . import paths
from .transcripts import CHARS_PER_TOKEN, merge_pieces, parse_file

# 1 unit = 1 uncached input token on a Haiku-class model. Compares sessions with each other; not a bill.
WEIGHTS = {"input": 1.0, "cache_write_5m": 1.25, "cache_write_1h": 2.0, "cache_read": 0.1, "output": 5.0}
MODEL_MULT = [("haiku", 1.0), ("sonnet", 3.0), ("opus", 5.0)]
DEFAULT_MULT = 5.0
COLD_WRITE_MIN = 20_000
BIG_RESULT_TOKENS = 5_000
HEAVY_BASELINE = 30_000
INDEX_VERSION = 1
FRESH_SECONDS = 60

def model_mult(model):
    m = (model or "").lower()
    for key, mult in MODEL_MULT:
        if key in m:
            return mult
    return DEFAULT_MULT


def call_cost(c):
    return model_mult(c["model"]) * (
        c["in"] * WEIGHTS["input"] + c["cw5"] * WEIGHTS["cache_write_5m"]
        + c["cw1h"] * WEIGHTS["cache_write_1h"] + c["cr"] * WEIGHTS["cache_read"]
        + c["out"] * WEIGHTS["output"])


def ctx(c):
    return c["in"] + c["cw5"] + c["cw1h"] + c["cr"]


def mood_for(hit, waste_ratio):
    if waste_ratio > 0.25:
        return "stuffed"
    if hit < 0.7 or waste_ratio > 0.10:
        return "worried"
    if hit >= 0.85 and waste_ratio < 0.05:
        return "happy"
    return "okay"


def analyze(s):
    calls = sorted([c for c in s.calls if c["ts"]], key=lambda c: c["ts"])
    main = [c for c in calls if not c["sub"]]
    subs = [c for c in calls if c["sub"]]
    f = []
    tot = defaultdict(float)
    for c in calls:
        for k in ("in", "cw5", "cw1h", "cr", "out"):
            tot[k] += c[k]
    cost = sum(call_cost(c) for c in calls)
    sub_cost = sum(call_cost(c) for c in subs)
    denom = tot["in"] + tot["cw5"] + tot["cw1h"] + tot["cr"]
    hit = (tot["cr"] / denom) if denom else 0.0
    baseline = ctx(main[0]) if main else 0
    mix = Counter()
    for c in calls:
        mix[c["model"]] += call_cost(c)

    for prev, cur in zip(main, main[1:]):
        gap = (cur["ts"] - prev["ts"]).total_seconds() / 60
        written = cur["cw5"] + cur["cw1h"]
        ttl = 60 if cur["cw1h"] > cur["cw5"] else 5
        if written >= COLD_WRITE_MIN and gap > ttl:
            m = model_mult(cur["model"])
            wasted = m * (cur["cw5"] * (WEIGHTS["cache_write_5m"] - WEIGHTS["cache_read"])
                          + cur["cw1h"] * (WEIGHTS["cache_write_1h"] - WEIGHTS["cache_read"]))
            f.append({
                "kind": "Cold cache", "who": "you", "units": wasted,
                "detail": f"A {int(gap)} minute break, then {written:,} tokens had to be cached again",
                "fix": f"The cache expires after about {ttl} minutes, so the next message re-sent the whole conversation at full price. "
                       "Come back sooner, or start a new session with a short handoff note.",
            })

    compact_times = sorted(s.compactions)
    main_times = [c["ts"] for c in main]
    main_mult = model_mult(main[0]["model"]) if main else DEFAULT_MULT
    for tid, chars, ts, sub in s.results:
        toks = chars // CHARS_PER_TOKEN
        if toks < BIG_RESULT_TOKENS or ts is None:
            continue
        name, target, _ = s.tools.get(tid, ("?", "", sub))
        label = f"{name} {target}".strip()
        if sub:
            f.append({
                "kind": "Big tool result", "who": "info", "units": 0, "tool": name, "target": target, "toks": toks,
                "detail": f"{label} returned about {toks:,} tokens inside a subagent",
                "fix": "This stayed inside the subagent, so it didn't weigh down the main conversation.",
            })
            continue
        stop = next((t for t in compact_times if t > ts), None)
        later = sum(1 for t in main_times if t > ts and (stop is None or t < stop))
        carried = toks * later * WEIGHTS["cache_read"] * main_mult + toks * WEIGHTS["cache_write_5m"] * main_mult
        f.append({
            "kind": "Big tool result", "who": "claude", "units": carried, "tool": name, "target": target, "toks": toks,
            "detail": f"{label} returned about {toks:,} tokens, re-sent on {later} later turn{'s' if later != 1 else ''}",
            "fix": {"Read": "Reading it by line range would have pulled in a fraction of this.",
                    "Bash": "Piping the output through tail or grep, or using a quieter flag, keeps this small.",
                    "PowerShell": "Piping the output through Select-Object -Last or Select-String, or a quieter flag, keeps this small."}.get(
                name, "A narrower request, like a tighter pattern or a result limit, would bring back less."),
        })

    for path, n in s.reads.most_common():
        if n < 3:
            break
        f.append({
            "kind": "Re-read file", "who": "claude", "units": 0, "tool": "Read", "target": path, "count": n,
            "detail": f"{path} was read in full {n} times with no edit in between",
            "fix": "A short outline of this file in CLAUDE.md usually stops the re-reading.",
        })
    if baseline >= HEAVY_BASELINE:
        f.append({
            "kind": "Heavy start", "who": "claude", "units": 0,
            "detail": f"The first message already carried {baseline:,} tokens",
            "fix": "Trim CLAUDE.md and turn off MCP servers or plugins this project doesn't use. This load rides along on every turn.",
        })
    if len(s.compactions) >= 2:
        f.append({
            "kind": "Long session", "who": "you", "units": 0,
            "detail": f"Context was compacted {len(s.compactions)} times",
            "fix": "Each compaction drops detail. Shorter sessions with a handoff note usually cost less.",
        })
    if cost and sub_cost / cost > 0.5 and len(subs) > 10:
        f.append({
            "kind": "Subagent heavy", "who": "claude", "units": 0,
            "detail": f"Subagents used {sub_cost / cost:.0%} of this session's usage",
            "fix": "Each subagent starts from scratch, so they're best saved for searches across many files.",
        })

    f.sort(key=lambda x: -x["units"])
    waste = sum(x["units"] for x in f)
    dur = int((s.last_ts - s.first_ts).total_seconds() // 60) if s.first_ts and s.last_ts else 0
    return {
        "id": s.sid, "project": s.cwd or "(unknown folder)", "branch": s.branch or "",
        "title": s.summary or s.title or f"Session {s.sid[:8]}",
        "start": s.first_ts.isoformat() if s.first_ts else None,
        "end": s.last_ts.isoformat() if s.last_ts else None,
        "minutes": dur, "cost": round(cost), "waste": round(waste), "hit": round(hit, 4),
        "mood": mood_for(hit, waste / cost if cost else 0),
        "tok": {k: int(v) for k, v in tot.items()}, "den": int(denom),
        "peak": max((ctx(c) for c in main), default=0), "baseline": baseline,
        "prompts": s.prompts, "calls": len(calls), "subCalls": len(subs),
        "subShare": round(sub_cost / cost, 3) if cost else 0, "compactions": len(s.compactions),
        "models": [[m.replace("claude-", ""), round(u / cost, 3) if cost else 0] for m, u in mix.most_common()],
        "tools": s.tool_counts.most_common(6),
        "findings": [{**x, "units": round(x["units"])} for x in f],
    }


class HistoryIndex:
    """The history report, saved in ~/.mallow/index.json.

    files:    path -> {"size", "mtime", "sids"}   what each transcript file held when it was last read
    sessions: sid  -> {"files": [...], "a": analysis}
    A start with nothing changed only stats the files. A changed file is parsed again together with the other
    files of the sessions it holds, since a session's analysis needs all of its pieces."""

    def __init__(self, root, index_path=None):
        self.root = Path(root)
        self.index_path = Path(index_path) if index_path else paths.state_dir() / "index.json"
        self.lock = threading.Lock()          # guards the fields below
        self.refresh_lock = threading.Lock()  # one refresh at a time
        self.files = {}
        self.sessions = {}
        self.generated = None
        self.progress = {"done": 0, "total": 0}
        self.building = False
        self.last_refresh = 0.0
        self._report = None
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
            data = {"version": INDEX_VERSION, "root": str(self.root), "generated": self.generated,
                    "files": self.files, "sessions": self.sessions}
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

    def refresh(self) -> bool:
        """Bring the index up to date. True when anything changed."""
        with self.refresh_lock:
            found = self._scan()
            with self.lock:
                changed = [p for p, (size, mtime) in found.items()
                           if (self.files.get(p) or {}).get("size") != size or (self.files.get(p) or {}).get("mtime") != mtime]
                gone = [p for p in self.files if p not in found]
                if not changed and not gone:
                    return False
                affected = set()
                for p in changed + gone:
                    affected.update((self.files.get(p) or {}).get("sids", []))
                self.progress = {"done": 0, "total": len(changed)}
            parsed = {}
            for i, p in enumerate(changed):            # outside the lock: the page keeps the last good report
                parsed[p] = self._parse(p)
                affected.update(parsed[p])
                with self.lock:
                    self.progress = {"done": i + 1, "total": len(changed)}
            with self.lock:
                for p in gone:
                    self.files.pop(p, None)
                for p in changed:
                    size, mtime = found[p]
                    self.files[p] = {"size": size, "mtime": mtime, "sids": sorted(parsed[p])}
                holders = defaultdict(list)
                for p, meta in self.files.items():
                    for sid in meta["sids"]:
                        if sid in affected:
                            holders[sid].append(p)
            cache = dict(parsed)
            results = {}
            for sid in affected:
                pieces = []
                for p in sorted(holders.get(sid, [])):
                    if p not in cache:
                        cache[p] = self._parse(p)
                    if sid in cache[p]:
                        pieces.append(cache[p][sid])
                try:
                    merged = merge_pieces(sid, pieces) if pieces else None
                    a = analyze(merged) if merged and merged.calls else None
                except Exception as e:                # one bad session is left out, the rest still save
                    print(f"History: skipped session {sid}: {e!r}")
                    a = None
                results[sid] = (sorted(holders.get(sid, [])), a)
            with self.lock:
                for sid, (files, a) in results.items():
                    if a and a["end"]:
                        self.sessions[sid] = {"files": files, "a": a}
                    else:
                        self.sessions.pop(sid, None)
                self.generated = datetime.now(timezone.utc).isoformat()
                self._report = None
            self._save()
            return True

    def refresh_async(self, min_interval: float = FRESH_SECONDS) -> None:
        """Start a refresh in the background unless one is running or the last one was recent."""
        with self.lock:
            if self.building or time.time() - self.last_refresh < min_interval:
                return
            self.building = True
            self.last_refresh = time.time()

        def run():
            try:
                self.refresh()
            except Exception as e:                    # one bad file must not stop the app
                print(f"History refresh failed: {e!r}")
            finally:
                with self.lock:
                    self.building = False

        threading.Thread(target=run, daemon=True).start()

    def report(self) -> dict:
        with self.lock:
            if self._report is None:
                self._report = [s["a"] for s in self.sessions.values()]
            return {"generated": self.generated or datetime.now(timezone.utc).isoformat(), "root": str(self.root),
                    "sessions": self._report, "building": self.building, "progress": dict(self.progress)}
