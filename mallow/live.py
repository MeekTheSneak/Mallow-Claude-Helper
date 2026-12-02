"""Live sessions: what each Claude Code session is doing right now (spec 5.3).

Two sources, merged per session:
  transcripts     ~/.claude/projects/**/*.jsonl, read incrementally. Works for every session, but can't see
                  permission prompts or plan limits, so these records are marked "estimated".
  plugin reports  posted by the Mallow plugin inside each session (plugin_state.py). Exact. A fresh one wins."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import alerts as A
from .transcripts import (AGENT_TOOLS, CHARS_PER_TOKEN, EDIT_TOOLS, activity_for, is_prompt_text, parse_ts,
                          pretty_model, role_for, text_len, tool_target, usage_parts)

LIVE_WINDOW_SECONDS = 6 * 3600     # files touched this recently are watched live
YOUR_TURN_SECONDS = 30 * 60        # "your turn" becomes idle after this long without a reply
TURN_END_HOLD_SECONDS = 20         # a transcript-only working -> your_turn must last this long before it is reported
COMMAND_TOOLS = ("Bash", "PowerShell")
OLD_STATUS = {"working": "working", "needs_ok": "working", "your_turn": "your_turn", "idle": "idle", "ended": "idle"}
TRANSCRIPT_STATE = {"working": "working", "thinking": "working", "your_turn": "your_turn", "idle": "idle"}


def _short_id(text):
    """A 10-character id for the page: a hash, so ids that share a prefix (toolu_01...) stay apart."""
    return hashlib.sha1(str(text).encode("utf-8", "replace")).hexdigest()[:10]


def _project_name(path):
    """The last folder of a project path, with either separator ("" for none)."""
    parts = [p for p in str(path or "").replace("\\", "/").split("/") if p]
    return parts[-1] if parts else ""


class LiveFile:
    """Incrementally reads one transcript file and keeps its live state."""

    def __init__(self, path, is_sub, parent_sid):
        self.path = path
        self.is_sub = is_sub
        self.parent_sid = parent_sid
        self.offset = 0
        self.partial = b""
        self.skip_partial = False
        self.mtime = 0.0
        self.sid = parent_sid if is_sub else Path(path).stem   # the file's own session, whatever its lines say
        self.cwd = None
        self.branch = None
        self.title = None
        self.summary = None
        self.pending = {}            # tool_use_id -> info
        self.last_kind = None        # prompt | tool_result | assistant_tool | assistant_text | assistant_end | interrupted
        self.last_ts = None
        self.first_ts = None
        self.turn_start = None
        self.last_call = None
        self.seen = set()
        self.ttl_1h = False
        self.journal = Counter()
        self.files = set()
        self.bash_failing = False
        self.stuck = A.StuckWatch()
        self.launches = []           # (ts, type, description, tool_use_id) for Agent tool calls
        self.last_status = None
        self.meta = None             # parsed agent-<id>.meta.json (subagents), or None
        self.meta_mtime = None

    def active_at(self):
        """When the session last really did something. Claude Code sometimes touches old files
        (adding summaries), so the file's modified time alone can make a stale session look live."""
        return self.last_ts.timestamp() if self.last_ts else self.mtime

    def status(self, now):
        idle_for = now - self.active_at()
        if self.last_kind in ("assistant_end", "interrupted"):
            return "your_turn" if idle_for < YOUR_TURN_SECONDS else "idle"
        if self.pending:
            return "working" if idle_for < 900 else "idle"
        if self.last_kind in ("prompt", "tool_result"):
            return "thinking" if idle_for < 600 else "idle"
        if self.last_kind == "assistant_text":
            if idle_for < 6:
                return "thinking"
            return "your_turn" if idle_for < YOUR_TURN_SECONDS else "idle"
        if self.last_kind == "assistant_tool":
            return "working" if idle_for < 900 else "idle"
        return "idle"

    def current_activity(self):
        if not self.pending:
            return None
        tools = [i for i in self.pending.values() if i["name"] not in AGENT_TOOLS]
        if tools:
            info = max(tools, key=lambda i: i["seq"])
            return {"kind": info["kind"], "label": info["label"], "tool": info["name"]}
        n = len(self.pending)
        return {"kind": "agent", "label": f"working with {n} helper{'s' if n != 1 else ''}", "tool": "Agent"}


class Watcher:
    FULL_SCAN_EVERY = 15        # seconds between walks of the whole folder; known live files are checked every scan
    FIRST_READ_MAX = 32 << 20   # a long transcript opened for the first time: only its last 32 MB matter

    def __init__(self, root, alerts, reports, start=None, clock=time.time):
        self.root = Path(root)
        self.alerts = alerts
        self.reports = reports
        self.clock = clock
        self.start = clock() if start is None else start
        self.lock = threading.Lock()
        self.files = {}              # path -> LiveFile
        self.events = []             # recent transient events for the page's animations
        self.seq = 0
        self.tool_seq = 0
        self.walked = 0.0
        self.ctx_watch = {}          # session id -> alerts.ContextWatch
        self.ended = {}              # session id -> when its plugin said it ended
        self._logged = set()         # (where, error type) already reported once
        self.first_seen = {}         # session id -> (first seen, last listed): fur order and ties (spec 6.2)
        self.last_state = {}         # session id -> its state at the last scan
        self.last_project = {}       # session id -> its project name at the last scan
        self.turn_hold = {}          # session id -> when a transcript-only session first read "your turn" (held, not yet reported)
        self.primed = False          # the first scan only records states; changes count from the second
        self.listeners = []          # called after each scan with that scan's state events (the notifier)

    # -- events and alerts --
    def emit(self, lf, rec_ts, etype, **data):
        if rec_ts is None or rec_ts.timestamp() < self.start - 2:
            return          # only react to things that happen while Mallow is open
        self._push(etype, lf.parent_sid or lf.sid, sub=lf.is_sub, **data)

    def _push(self, etype, session, **data):
        """Append one page event and return it (the caller holds the lock)."""
        self.seq += 1
        ev = {"seq": self.seq, "type": etype, "session": session, **data}
        self.events.append(ev)
        if len(self.events) > 200:
            self.events = self.events[-200:]
        return ev

    def _alert(self, lf, rec_ts, kind, hit):
        """Raise an alert from a rule's (title, detail), only for things that happen while Mallow is open."""
        if not hit or rec_ts is None or rec_ts.timestamp() < self.start - 2 or not lf.sid:
            return
        self.alerts.add(lf.sid, kind, hit[0], hit[1], at=rec_ts.timestamp())
        self.emit(lf, rec_ts, "incident", kind=kind)

    def _log_once(self, where, exc, source=""):
        """Say once per kind of problem that something was skipped; the rest are skipped quietly."""
        key = (where, type(exc).__name__)
        if key in self._logged:
            return
        self._logged.add(key)
        at = f" in {source}" if source else ""
        print(f"mallow: skipped a {where}{at} ({type(exc).__name__}: {exc}); later ones like it are skipped quietly",
              file=sys.stderr)

    # -- scanning --
    def scan(self, now=None):
        now = self.clock() if now is None else now
        if self.root.exists():
            self._read_changed(now)
        self._after_scan(now)

    def _read_changed(self, now):
        if now - self.walked >= self.FULL_SCAN_EVERY:
            self.walked = now
            paths = []
            for dirpath, _dirs, filenames in os.walk(self.root):
                paths.extend(os.path.join(dirpath, fn) for fn in filenames if fn.endswith(".jsonl"))
            with self.lock:                             # forget files that went quiet long ago
                for p, lf in list(self.files.items()):
                    if now - lf.mtime > LIVE_WINDOW_SECONDS and lf.status(now) == "idle":
                        del self.files[p]
                        if not lf.is_sub and lf.sid:
                            self.alerts.end_session(lf.sid)
                            self.ctx_watch.pop(lf.sid, None)
        else:
            with self.lock:
                paths = set(self.files)
                live = [lf for lf in self.files.values() if now - lf.mtime < 3600]
            dirs = set()                                # new sessions and subagents appear next to live files
            for lf in live:
                d = os.path.dirname(lf.path)
                dirs.add(d)
                if not lf.is_sub:
                    dirs.add(os.path.join(d, Path(lf.path).stem, "subagents"))
            for d in dirs:
                try:
                    with os.scandir(d) as it:
                        paths.update(e.path for e in it if e.name.endswith(".jsonl"))
                except OSError:
                    continue
        for p in paths:
            try:
                st = os.stat(p)
            except OSError:
                continue
            if now - st.st_mtime > LIVE_WINDOW_SECONDS:
                continue
            lf = self.files.get(p)
            if lf is None:
                is_sub = "subagents" in Path(p).parts
                lf = LiveFile(p, is_sub, Path(p).parent.parent.name if is_sub else None)
                if st.st_size > self.FIRST_READ_MAX:
                    lf.offset = st.st_size - self.FIRST_READ_MAX
                    lf.skip_partial = True
                with self.lock:
                    self.files[p] = lf
            if st.st_size < lf.offset:                 # the file was rewritten
                lf.offset, lf.partial = 0, b""
            if st.st_size > lf.offset:
                self._read(lf)
            lf.mtime = st.st_mtime

    def _read(self, lf):
        try:
            with open(lf.path, "rb") as fh:
                fh.seek(lf.offset)
                chunk = fh.read()
                lf.offset = fh.tell()
        except OSError:
            return
        lines = (lf.partial + chunk).split(b"\n")
        lf.partial = lines.pop()
        if lf.skip_partial:                             # started mid-file: the first line is a fragment
            lf.skip_partial = False
            lines = lines[1:]
        with self.lock:
            for raw in lines:
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    rec = json.loads(raw.decode("utf-8", errors="replace"))
                except ValueError as e:
                    self._log_once("transcript line", e, os.path.basename(lf.path))
                    continue
                if isinstance(rec, dict):
                    try:
                        self._process(lf, rec)
                    except Exception as e:               # one odd line must not stop the rest
                        self._log_once("transcript record", e, os.path.basename(lf.path))
                        continue

    def _process(self, lf, rec):
        ts = parse_ts(rec.get("timestamp"))
        if ts:
            lf.last_ts = ts
            lf.first_ts = lf.first_ts or ts
        cwd, branch = rec.get("cwd"), rec.get("gitBranch")
        lf.cwd = lf.cwd or (cwd if isinstance(cwd, str) else None)
        lf.branch = lf.branch or (branch if isinstance(branch, str) else None)
        rtype = rec.get("type")
        if rtype == "summary" and rec.get("summary") and isinstance(rec["summary"], str):
            lf.summary = rec["summary"]
            return
        if rec.get("isCompactSummary") or (rtype == "system" and rec.get("subtype") == "compact_boundary"):
            return                                       # compactions are a History finding, not a live alert
        msg = rec.get("message")
        if not isinstance(msg, dict):
            return
        side = lf.is_sub or bool(rec.get("isSidechain"))
        if rtype == "user":
            self._user(lf, rec, ts, msg.get("content"), side)
        elif rtype == "assistant":
            self._assistant(lf, rec, ts, msg, side)

    def _prompt_text(self, lf, rec, ts, text, side):
        if not isinstance(text, str):
            return
        t = text.strip()
        if t.startswith("[Request interrupted"):
            lf.pending.clear()
            lf.last_kind = "interrupted"
        elif not rec.get("isMeta") and is_prompt_text(t):
            lf.title = lf.title or t.splitlines()[0][:90]
            if not side:
                lf.turn_start = ts
                self.emit(lf, ts, "prompt")
            lf.last_kind = "prompt"

    def _user(self, lf, rec, ts, content, side):
        if isinstance(content, str):
            self._prompt_text(lf, rec, ts, content, side)
            return
        if not isinstance(content, list):
            return
        for b in content:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "text":
                self._prompt_text(lf, rec, ts, b.get("text"), side)
            elif b.get("type") == "tool_result":
                self._tool_result(lf, ts, b, side)

    def _tool_result(self, lf, ts, b, side):
        tid = b.get("tool_use_id")
        info = lf.pending.pop(tid if isinstance(tid, str) else None, None)
        lf.last_kind = "tool_result"
        if not info:
            return
        err = bool(b.get("is_error"))
        name = info["name"]
        if name in COMMAND_TOOLS:
            lf.journal["commands"] += 1
            if err:
                if not lf.bash_failing:
                    self.emit(lf, ts, "bug", label=info["label"])
                lf.bash_failing = True
            elif lf.bash_failing:
                lf.bash_failing = False
                lf.journal["fixes"] += 1
                self.emit(lf, ts, "squash")
        elif name in EDIT_TOOLS:
            lf.journal["edits"] += 1
            if info.get("target"):
                lf.files.add(info["target"])
            self.emit(lf, ts, "edit_fail" if err else "edit_ok")
        if not side:
            self._alert(lf, ts, "stuck", lf.stuck.push(name, info["label"], err))
            toks = text_len(b.get("content")) // CHARS_PER_TOKEN
            self._alert(lf, ts, "big_result", A.big_result(info["label"], toks))

    def _assistant(self, lf, rec, ts, msg, side):
        usage = msg.get("usage") or {}
        mid, rid = msg.get("id"), rec.get("requestId")
        key = (mid if isinstance(mid, str) else None, rid if isinstance(rid, str) else None)
        if usage and key != (None, None) and key not in lf.seen:
            lf.seen.add(key)
            u = usage_parts(usage)
            if u["cw1h"]:
                lf.ttl_1h = True
            if not side or lf.is_sub:
                model = msg.get("model")
                lf.last_call = {"ts": ts, "model": model if isinstance(model, str) else "", "in": u["in"],
                                "cw": u["cw5"] + u["cw1h"], "cr": u["cr"]}
        had_tool = False
        content = msg.get("content")
        if isinstance(content, list):
            for b in content:
                if not (isinstance(b, dict) and b.get("type") == "tool_use"):
                    continue
                had_tool = True
                name = b.get("name") if isinstance(b.get("name"), str) else str(b.get("name") or "?")
                inp = b.get("input") or {}
                tid = b.get("id") if isinstance(b.get("id"), str) else None
                kind, label = activity_for(name, inp)
                self.tool_seq += 1
                lf.pending[tid] = {"name": name, "kind": kind, "label": label, "seq": self.tool_seq,
                                           "target": tool_target(inp), "ts": ts}
                if name in AGENT_TOOLS and isinstance(inp, dict):
                    st, desc = inp.get("subagent_type"), inp.get("description")
                    lf.launches.append((ts, st if isinstance(st, str) else "", desc if isinstance(desc, str) else "", tid))
                if not side:
                    self.emit(lf, ts, "tool", kind=kind, label=label)
        stop = msg.get("stop_reason")
        lf.last_kind = "assistant_tool" if had_tool else "assistant_end" if stop == "end_turn" else "assistant_text"

    def _after_scan(self, now):
        with self.lock:
            for lf in self.files.values():              # turn ends: a main file that went quiet after a reply
                st = lf.status(now)
                if lf.last_status in ("working", "thinking") and st == "your_turn" and not lf.is_sub:
                    end = lf.last_ts.timestamp() if lf.last_ts else now
                    begin = lf.turn_start.timestamp() if lf.turn_start else end
                    lf.journal["turns"] += 1
                    self.emit(lf, lf.last_ts or datetime.now(timezone.utc), "turn_end", secs=max(0, int(end - begin)))
                lf.last_status = st
        for sid, rep in self.reports.recent().items():
            if rep["state"] == "ended" and rep["received"] > self.ended.get(sid, 0):
                self.ended[sid] = rep["received"]
                self.alerts.end_session(sid)
                self.ctx_watch.pop(sid, None)
        recs = self.records(now)
        for r in recs:
            if r["at"] < self.start - 2:
                continue
            if not r["ctxKnown"]:
                continue                                  # a guessed window would warn 1M sessions at 160k
            hit = self.ctx_watch.setdefault(r["id"], A.ContextWatch()).check(r["ctx"], r["ctxWindow"])
            if hit:
                self.alerts.add(r["id"], "context", hit[0], hit[1], at=now)
        self.alerts.prune()
        self._transitions(recs, now)

    def _transitions(self, recs, now):
        """Each session's state change since the last scan: a page event, and handed to the listeners (spec 6.4)."""
        current = {r["id"]: r for r in recs}
        changes = []
        with self.lock:
            if self.primed:
                for sid, r in current.items():
                    old = self.last_state.get(sid)
                    r = dict(r, state=self._held(sid, r, old, now))
                    current[sid] = r
                    if old != r["state"]:
                        changes.append(self._push("state", sid, **{"from": old, "to": r["state"]},
                                                  project=_project_name(r["project"]), title=r["title"][:120],
                                                  waitReason=r.get("waitReason")))
                for sid, old in self.last_state.items():
                    if sid not in current:
                        changes.append(self._push("ended", sid, **{"from": old},
                                                  project=self.last_project.get(sid, "")))
            if not self.primed:
                self.turn_hold.clear()
            self.last_state = {sid: r["state"] for sid, r in current.items()}
            self.last_project = {sid: _project_name(r["project"]) for sid, r in current.items()}
            self.primed = True
            self.first_seen = {k: v for k, v in self.first_seen.items() if now - v[1] <= LIVE_WINDOW_SECONDS}
        for listener in list(self.listeners):
            try:
                listener(changes)
            except Exception as e:                       # a listener's problem must not stop the scan
                self._log_once("state listener", e)

    def _held(self, sid, r, old, now):
        """Claude writes a text block, then spends seconds producing a tool call, so a transcript-only session briefly
        reads "your turn" mid-turn. Report working -> your_turn only after it has held for TURN_END_HOLD_SECONDS;
        plugin reports are exact and pass straight through."""
        if r["state"] == "your_turn" and old == "working" and r.get("source") == "transcript":
            since = self.turn_hold.setdefault(sid, now)
            return "your_turn" if now - since >= TURN_END_HOLD_SECONDS else old
        self.turn_hold.pop(sid, None)
        return r["state"]

    # -- one record per session --
    def records(self, now=None):
        now = self.clock() if now is None else now
        fresh = self.reports.fresh()
        out = {}
        with self.lock:
            for f in self.files.values():
                if f.is_sub or not f.sid or now - f.active_at() >= LIVE_WINDOW_SECONDS:
                    continue
                if f.sid in self.ended and f.active_at() <= self.ended[f.sid]:
                    continue
                if f.sid in out and out[f.sid]["at"] >= f.active_at():
                    continue                             # a session with two main files: keep the newer
                try:
                    out[f.sid] = self._from_transcript(f, now)
                except Exception as e:
                    self._log_once("session record", e, f.sid)
                    continue
        for sid, rep in fresh.items():
            if rep["state"] == "ended":
                out.pop(sid, None)
            else:
                out[sid] = self._from_report(rep, out.get(sid), now)
        with self.lock:                                  # first seen: never later than any earlier sighting
            for r in out.values():
                seen = self.first_seen.get(r["id"])
                start = r.get("firstSeen") or now
                first = start if seen is None else min(seen[0], start)
                self.first_seen[r["id"]] = (first, now)
                r["firstSeen"] = first
        recs = sorted(out.values(), key=lambda r: -r["at"])
        for r in recs:
            mine = self.alerts.for_session(r["id"])
            r["alerts"] = mine[:A.SHOW_PER_SESSION]
            r["alertCount"] = len(mine)
        return recs

    def _from_transcript(self, f, now):
        """A record from what the transcript shows (the caller holds the lock)."""
        st = f.status(now)
        lc = f.last_call
        ttl = 3600 if f.ttl_1h else 300
        ctx_tokens = (lc["in"] + lc["cw"] + lc["cr"]) if lc else 0
        model = (lc or {}).get("model", "")
        return {
            "id": f.sid, "title": f.summary or f.title or "Untitled session", "project": f.cwd or "",
            "branch": f.branch or "", "state": TRANSCRIPT_STATE[st], "status": st,
            "source": "transcript", "estimated": True,
            "activity": f.current_activity() if st == "working" else None, "waitReason": None,
            # transcripts don't record permission prompts; a tool that's quiet for a while may be one
            "quiet": st == "working" and now - f.active_at() > 20
                     and any(i["name"] not in AGENT_TOOLS for i in f.pending.values()),
            "turnStart": f.turn_start.timestamp() if f.turn_start else None,
            "model": pretty_model(model), "ctx": ctx_tokens, "ctxKnown": ctx_tokens > 200_000,
            "ctxWindow": 1_000_000 if ("1m" in model.lower() or ctx_tokens > 200_000) else 200_000,
            "cacheExpires": (lc["ts"].timestamp() + ttl) if lc and lc["ts"] else None, "cacheTtl": ttl,
            "subagents": self._subagents(f, now),
            "journal": {"turns": f.journal["turns"], "edits": f.journal["edits"], "commands": f.journal["commands"],
                        "fixes": f.journal["fixes"], "files": len(f.files)},
            "bug": f.bash_failing, "at": f.active_at(),
            "firstSeen": f.first_ts.timestamp() if f.first_ts else f.active_at(),
        }

    @staticmethod
    def _meta(sf):
        """The subagent's sibling .meta.json, re-read only when its modified time changes. Never raises."""
        mp = os.path.splitext(sf.path)[0] + ".meta.json"
        try:
            mtime = os.stat(mp).st_mtime
        except OSError:
            sf.meta, sf.meta_mtime = None, None
            return None
        if mtime != sf.meta_mtime:
            sf.meta_mtime = mtime
            try:
                with open(mp, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                sf.meta = data if isinstance(data, dict) else None
            except (OSError, ValueError):
                sf.meta = None
        return sf.meta

    def _subagents(self, focus, now):
        """One session's subagents that are still running (the caller holds the lock)."""
        subs = sorted([f for f in self.files.values() if f.is_sub and f.parent_sid == focus.sid],
                      key=lambda f: f.first_ts or datetime.min.replace(tzinfo=timezone.utc))
        used, out = set(), []
        for sf in subs:
            info = self._meta(sf)
            if info is not None:
                if isinstance(info.get("toolUseId"), str):
                    used.add(info["toolUseId"])          # its launch is accounted for, finished or not
                if info.get("finished") is True:
                    continue
            if sf.status(now) in ("idle", "your_turn"):
                continue
            if info is not None:                       # newer Claude Code: the subagent says what it is
                atype = info.get("agentType") if isinstance(info.get("agentType"), str) else ""
                desc = info.get("description") if isinstance(info.get("description"), str) else ""
                act = sf.current_activity()
                out.append({"id": _short_id(sf.path), "role": role_for(atype),
                            "type": atype, "label": (act or {}).get("label") or desc or "thinking"})
                continue
            meta = None
            for launch in focus.launches:              # earliest unused launch that came before this subagent
                if launch[3] in used:
                    continue
                if not sf.first_ts or not launch[0] or launch[0] <= sf.first_ts + timedelta(seconds=5):
                    meta = launch
                    break
            if meta:
                used.add(meta[3])
            act = sf.current_activity()
            out.append({"id": _short_id(sf.path), "role": role_for(meta[1] if meta else ""),
                        "type": meta[1] if meta else "", "label": (act or {}).get("label") or (meta[2] if meta else "thinking")})
        # agent calls still waiting on a result (older Claude Code keeps subagents in the main file)
        waiting = [tid for tid, info in focus.pending.items() if info["name"] in AGENT_TOOLS and tid not in used]
        missing = sum(1 for i in focus.pending.values() if i["name"] in AGENT_TOOLS) - len(out)
        for tid in waiting[:max(0, missing)]:
            launch = next((l for l in focus.launches if l[3] == tid), None)
            out.append({"id": _short_id(tid or "x"), "role": role_for(launch[1] if launch else ""),
                        "type": launch[1] if launch else "", "label": launch[2] if launch else "working"})
        return out

    def _from_report(self, rep, base, now):
        """A record from a fresh plugin report, on top of the transcript's when there is one."""
        state = rep["state"]
        lte = rep["cache"]["lastTurnEnd"]
        turn_ended = lte / 1000 if lte else rep["changed"]
        if state == "your_turn" and now - turn_ended > YOUR_TURN_SECONDS:
            state = "idle"
        r = dict(base) if base else {
            "title": "", "project": "", "branch": "", "turnStart": None, "model": "", "ctx": 0, "ctxWindow": 200_000,
            "cacheExpires": None, "cacheTtl": 300, "bug": False, "at": 0.0,
            "journal": {"turns": 0, "edits": 0, "commands": 0, "fixes": 0, "files": 0}}
        ttl = rep["cache"]["ttlSeconds"] or r["cacheTtl"] or 300
        r.update({
            "id": rep["session"], "title": rep["title"] or r["title"] or "Untitled session",
            "project": rep["cwd"] or r["project"], "state": state, "status": OLD_STATUS[state],
            "source": "plugin", "estimated": False,
            "activity": ({"kind": rep["activityKind"] or "other", "label": rep["activity"], "tool": ""}
                         if state == "working" and rep["activity"] else None),
            "waitReason": rep["waitReason"] if state == "needs_ok" else None,
            "quiet": state == "needs_ok",
            "model": pretty_model(rep["model"]) if rep["model"] else r["model"],
            "ctx": rep["context"]["tokens"] or r["ctx"], "ctxWindow": rep["context"]["window"] or r["ctxWindow"],
            "ctxKnown": bool(rep["context"]["window"]) or bool(base and base.get("ctxKnown")),
            "cacheExpires": (lte / 1000 + ttl) if lte else r["cacheExpires"], "cacheTtl": ttl,
            "subagents": [{"id": _short_id(a["id"]), "role": role_for(a["type"]), "type": a["type"], "label": a["label"]}
                          for a in rep["subagents"]],
            "at": max(r["at"], rep["changed"]),
        })
        return r

    # -- for the page --
    def snapshot(self, since=0, now=None):
        """What the page polls: every live record, the events after `since`, and the newest plan limits."""
        now = self.clock() if now is None else now
        recs = self.records(now)
        with self.lock:
            events = [e for e in self.events if e["seq"] > since]
            seq = self.seq
        return {"now": now, "seq": seq, "events": events, "records": recs, "limits": self.reports.latest_limits()}
