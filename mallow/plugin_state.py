"""Reports from the Mallow plugin running inside each Claude Code session (spec section 5.1)."""
from __future__ import annotations

import math
import threading
import time

STATES = ("working", "needs_ok", "your_turn", "idle", "ended")
FRESH_SECONDS = 45
FORGET_SECONDS = 6 * 3600
MAX_BODY = 16 * 1024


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

    def accept(self, body):
        report, err = validate(body)
        if report is None:
            return False, err
        now = self.clock()
        with self.lock:
            prev = self.latest.get(report["session"])
            same = prev is not None and (prev["state"], prev["activity"]) == (report["state"], report["activity"])
            report["received"] = now
            report["changed"] = prev["changed"] if same else now
            self.latest[report["session"]] = report
        return True, ""

    def fresh(self, max_age: float = FRESH_SECONDS) -> dict:
        now = self.clock()
        with self.lock:
            self.latest = {k: r for k, r in self.latest.items() if now - r["received"] < FORGET_SECONDS}
            return {k: dict(r) for k, r in self.latest.items() if now - r["received"] <= max_age}

    def latest_limits(self) -> list:
        with self.lock:
            with_limits = [r for r in self.latest.values() if r["limits"]]
            return [dict(l) for l in max(with_limits, key=lambda r: r["received"])["limits"]] if with_limits else []
