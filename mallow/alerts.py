"""Live alerts: few, tied to one session, each about something the person can act on now (spec 6.3).

  stuck       the same tool and label failed 3 times in a row, or 5 of the last 6 tool calls failed
  big_result  one main-thread tool result over 20,000 tokens
  context     context passes 80% of the window, once per crossing (armed again below 60%)
Alerts clear when dismissed, when their session ends, or after 12 hours."""
from __future__ import annotations

import hashlib
import math
import threading
import time

from . import paths

BIG_RESULT_TOKENS = 20_000
CONTEXT_ALERT_AT = 0.80
CONTEXT_REARM_AT = 0.60
KEEP_SECONDS = 12 * 3600
SHOW_PER_SESSION = 3
MAX_PER_SESSION = 10


class StuckWatch:
    """One session's tool results, watched for Claude going in circles. One alert per bad stretch."""

    def __init__(self):
        self.recent = []

    def push(self, tool: str, label: str, failed: bool):
        self.recent = (self.recent + [(tool, label, failed)])[-6:]
        last3 = self.recent[-3:]
        if len(last3) == 3 and all(f for _, _, f in last3) and len({(t, l) for t, l, _ in last3}) == 1:
            self.recent = []
            return ("Claude keeps hitting the same error",
                    f"The same step failed 3 times in a row ({label}). If Claude isn't getting closer, press Esc "
                    "and point it in a new direction. Every retry re-sends the whole conversation.")
        if len(self.recent) == 6 and sum(1 for *_, f in self.recent if f) >= 5:
            self.recent = []
            return ("Lots of failures in a row",
                    "5 of Claude's last 6 tool calls failed. If it's going in circles, press Esc and redirect it "
                    "before it spends more.")
        return None


class ContextWatch:
    """Context passing 80% of the window: once per crossing, armed again once it drops below 60%."""

    def __init__(self):
        self.armed = True

    def check(self, tokens: int, window: int):
        if not window:
            return None
        share = tokens / window
        if share < CONTEXT_REARM_AT:
            self.armed = True
            return None
        if share >= CONTEXT_ALERT_AT and self.armed:
            self.armed = False
            return ("Context is filling up",
                    f"This session is {round(share * 100)}% full ({tokens // 1000}k of {window // 1000}k tokens). "
                    "A /clear between tasks keeps every message cheaper.")
        return None


def big_result(label: str, tokens: int):
    if tokens <= BIG_RESULT_TOKENS:
        return None
    return ("A huge tool result",
            f"{label} returned about {tokens:,} tokens. It now rides along on every later message in this session.")


class AlertBook:
    """Every live alert, by session. Saved to ~/.mallow/state.json, and only for 12 hours."""

    def __init__(self, path=None, clock=time.time):
        self.path = path or paths.state_dir() / "state.json"
        self.clock = clock
        self.lock = threading.Lock()
        self.items = []                      # oldest first: {"id","session","kind","title","detail","at"}
        self._load()

    def _load(self):
        try:
            data = paths.read_json(self.path, {})
            items = data.get("alerts") if isinstance(data, dict) else None
            now = self.clock()
            self.items = [a for a in (items if isinstance(items, list) else []) if self._valid(a, now)]
        except Exception:
            self.items = []

    @staticmethod
    def _valid(a, now):
        if not isinstance(a, dict) or not all(isinstance(a.get(k), str) and a.get(k)
                                              for k in ("id", "session", "kind", "title", "detail")):
            return False
        at = a.get("at")
        if isinstance(at, bool) or not isinstance(at, (int, float)) or not math.isfinite(at):
            return False
        return now - at < KEEP_SECONDS

    def _save(self):
        try:
            paths.write_json_atomic(self.path, {"alerts": self.items})
        except OSError:
            pass

    def add(self, session: str, kind: str, title: str, detail: str, at=None):
        at = self.clock() if at is None else float(at)
        with self.lock:
            if any(a["session"] == session and a["kind"] == kind and a["detail"] == detail for a in self.items):
                return None
            aid = hashlib.sha1(f"{session}|{kind}|{at}|{detail}".encode()).hexdigest()[:12]
            alert = {"id": aid, "session": session, "kind": kind, "title": title, "detail": detail, "at": at}
            self.items.append(alert)
            mine = [a for a in self.items if a["session"] == session]
            if len(mine) > MAX_PER_SESSION:
                oldest = mine[0]["id"]
                self.items = [a for a in self.items if a["id"] != oldest]
            self._save()
            return dict(alert)

    def dismiss(self, aid: str) -> None:
        with self.lock:
            self.items = [] if aid == "*" else [a for a in self.items if a["id"] != aid]
            self._save()

    def end_session(self, session: str) -> None:
        with self.lock:
            keep = [a for a in self.items if a["session"] != session]
            if len(keep) != len(self.items):
                self.items = keep
                self._save()

    def prune(self) -> None:
        now = self.clock()
        with self.lock:
            keep = [a for a in self.items if now - a["at"] < KEEP_SECONDS]
            if len(keep) != len(self.items):
                self.items = keep
                self._save()

    def for_session(self, session: str) -> list:
        """This session's alerts, newest first."""
        now = self.clock()
        with self.lock:
            return [dict(a) for a in reversed(self.items) if a["session"] == session and now - a["at"] < KEEP_SECONDS]
