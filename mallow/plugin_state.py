"""Reports from the Mallow plugin running inside each Claude Code session (spec section 5.1)."""
from __future__ import annotations

import math
import sys
import threading
import time

from . import paths

STATES = ("working", "needs_ok", "your_turn", "idle", "ended")
FRESH_SECONDS = 45
FORGET_SECONDS = 6 * 3600
MAX_BODY = 16 * 1024
MAX_SESSIONS = 200          # sessions kept at most; the one heard from longest ago leaves first


def _str(v, n):
    return v[:n] if isinstance(v, str) else None


def _num(v):
    """A finite number, or None (booleans, NaN, Infinity and ints too big for a float are refused)."""
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except OverflowError:
        return None
    return v if math.isfinite(f) else None


def _int(v, hi):
    n = _num(v)
    return 0 if n is None else int(max(0, min(hi, n)))


def _dict(v):
    return v if isinstance(v, dict) else {}


def _list(v, n):
    return v[:n] if isinstance(v, list) else []


REORDER_MS = 5000           # a report sent this much (or less) before the kept one is a late arrival
FUTURE_MS = 60000           # a kept report claiming to be sent further ahead than this has a bad clock


def _older(sent, prev_sent, now_ms):
    """True for a genuinely reordered report: sent a little before the kept one (both say when).

    A far older `sent` is a restart or a clock step, and a kept `sent` far ahead of server time is not trusted."""
    if sent is None or prev_sent is None or prev_sent > now_ms + FUTURE_MS:
        return False
    return 0 < prev_sent - sent <= REORDER_MS


def validate(body):
    """A clean report from a posted body, or (None, reason). Unknown fields are dropped. Never raises."""
    try:
        return _validate(body)
    except Exception:
        return None, "malformed report"


def _validate(body):
    if not isinstance(body, dict) or body.get("v") != 1:
        return None, "not a version 1 report"
    sid, state = _str(body.get("session"), 80), body.get("state")
    if not sid or state not in STATES:
        return None, "missing session or state"
    ctx, cache = _dict(body.get("context")), _dict(body.get("cache"))
    subs = [{"id": _str(a.get("id"), 80), "type": _str(a.get("type"), 60) or "", "label": _str(a.get("label"), 120) or ""}
            for a in _list(body.get("subagents"), 20) if isinstance(a, dict) and _str(a.get("id"), 80)]
    limits = [{"kind": _str(l.get("kind"), 40), "percent": max(0.0, min(100.0, float(l["percent"]))),
               "resetsAt": _str(l.get("resetsAt"), 40)}
              for l in _list(body.get("limits"), 6)
              if isinstance(l, dict) and _str(l.get("kind"), 40) and _num(l.get("percent")) is not None]
    return {
        "session": sid, "state": state,
        "cwd": _str(body.get("cwd"), 500) or "", "title": _str(body.get("title"), 200) or "",
        "activity": _str(body.get("activity"), 120), "activityKind": _str(body.get("activityKind"), 20),
        "waitReason": _str(body.get("waitReason"), 200), "subagents": subs,
        "model": _str(body.get("model"), 80) or "",
        "context": {"tokens": _int(ctx.get("tokens"), 10 ** 9), "window": _int(ctx.get("window"), 10 ** 9),
                    "percent": _num(ctx.get("percent"))},
        "cache": {"lastTurnEnd": _num(cache.get("lastTurnEnd")), "ttlSeconds": _int(cache.get("ttlSeconds"), 86400),
                  "hitRate": _num(cache.get("hitRate"))},
        "limits": limits, "costUsd": _num(body.get("costUsd")), "sent": _num(body.get("sent")),
    }, None


class PluginReports:
    """The newest report from each session."""

    def __init__(self, clock=time.time):
        self.clock = clock
        self.lock = threading.Lock()
        self.latest = {}
        self._complained = []
        self.listeners = []                       # fn(report, now), called after each accepted report

    def accept(self, body):
        report, err = validate(body)
        if report is None:
            return False, err
        now = self.clock()
        with self.lock:
            prev = self.latest.get(report["session"])
            if prev is not None and _older(report["sent"], prev["sent"], now * 1000):
                return True, ""                       # an earlier report that arrived late: keep the newer
            same = prev is not None and (prev["state"], prev["activity"]) == (report["state"], report["activity"])
            report["received"] = now
            report["changed"] = prev["changed"] if same else now
            self.latest[report["session"]] = report
            if len(self.latest) > MAX_SESSIONS:
                oldest = min(self.latest, key=lambda k: self.latest[k]["received"])
                del self.latest[oldest]
        self._notify(report, now)
        return True, ""

    def _notify(self, report, now) -> None:
        for fn in list(self.listeners):
            try:
                fn(report, now)
            except Exception as e:                # one listener failing must not stop the others
                if fn not in self._complained:
                    self._complained.append(fn)
                    print(f"mallow: a report listener failed: {e!r}", file=sys.stderr)

    def fresh(self, max_age: float = FRESH_SECONDS) -> dict:
        now = self.clock()
        with self.lock:
            self.latest = {k: r for k, r in self.latest.items() if now - r["received"] < FORGET_SECONDS}
            return {k: dict(r) for k, r in self.latest.items() if now - r["received"] <= max_age}

    def recent(self) -> dict:
        """Every report still kept (up to 6 hours), stale ones included."""
        return self.fresh(FORGET_SECONDS)

    def latest_limits(self) -> list:
        with self.lock:
            with_limits = [r for r in self.latest.values() if r["limits"]]
            return [dict(l) for l in max(with_limits, key=lambda r: r["received"])["limits"]] if with_limits else []


SEEN_WRITE_GAP = 60


class PluginSeen:
    """When a plugin report was last accepted, kept in ~/.mallow/plugin.json so "installed" survives a restart."""

    def __init__(self, path=None, clock=time.time):
        self.path = path or paths.state_dir() / "plugin.json"
        self.clock = clock
        self.lock = threading.Lock()
        self.wrote = None                         # when this process last wrote the file

    def _read(self) -> dict:
        data = paths.read_json(self.path, {})
        if not isinstance(data, dict) or _num(data.get("lastSeen")) is None:
            return {}
        return data

    def touch(self, report=None, now=None) -> None:
        now = self.clock() if now is None else now
        with self.lock:
            if self.wrote is not None and 0 <= now - self.wrote < SEEN_WRITE_GAP:
                return
            first = _num(self._read().get("firstSeen"))
            try:
                paths.write_json_atomic(self.path, {"firstSeen": now if first is None else first, "lastSeen": now})
                self.wrote = now
            except OSError:
                pass

    def last_seen(self):
        with self.lock:
            v = self._read().get("lastSeen")
        return float(v) if _num(v) is not None else None

    def installed(self, days=7) -> bool:
        t = self.last_seen()
        return t is not None and self.clock() - t <= days * 86400
