"""Desktop notifications (spec 6.4). The text never becomes part of a script: it travels as arguments or environment.

Notifier decides when: off by default, one switch, and only for sessions other than the selected one, or for any
session while the window is in the background. The app decides (not the page), so a minimised window whose page the
browser engine has throttled still gets them on time."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time

from . import paths

WIN_PS = (
    "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
    "$x = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
    "$n = $x.GetElementsByTagName('text'); $n.Item(0).AppendChild($x.CreateTextNode($env:MALLOW_T)) > $null; $n.Item(1).AppendChild($x.CreateTextNode($env:MALLOW_B)) > $null;"
    "$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
    "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($x))"
)
VIEW_STALE_SECONDS = 30      # a window that hasn't said what it shows for this long counts as in the background
SESSION_GAP_SECONDS = 20     # at most one notification per session this often


def command(title, body, platform=None):
    """(argv, extra environment) that shows a notification on this system, or None when there's no way to."""
    plat = platform or sys.platform
    title, body = str(title)[:200], str(body)[:300]
    if plat.startswith("win"):
        return ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", WIN_PS], {"MALLOW_T": title, "MALLOW_B": body}
    if plat == "darwin":
        return (["osascript", "-e", "on run argv",
                 "-e", "display notification (item 2 of argv) with title (item 1 of argv)",
                 "-e", "end run", title, body], {})
    exe = shutil.which("notify-send")
    return ([exe, "--app-name=Mallow", "--", title, body], {}) if exe else None   # "--": a title starting with "-" stays text


def notify(title, body) -> bool:
    cmd = command(title, body)
    if not cmd:
        return False
    argv, extra = cmd
    kw = {"creationflags": 0x08000000} if sys.platform.startswith("win") else {}   # no console window
    try:
        subprocess.Popen(argv, env={**os.environ, **extra}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
        return True
    except (OSError, ValueError):
        return False


def settings_file():
    return paths.state_dir() / "settings.json"


class Notifier:
    """Which state changes become a desktop notification (spec 6.4)."""

    def __init__(self, path=None, clock=time.time, send=None):
        self.path = path or settings_file()
        self.clock = clock
        self.send = send or notify
        self.lock = threading.Lock()
        self.selected = None           # the session the page shows
        self.foreground = False        # whether the window is in front
        self.view_at = None            # when the page last said so
        self.last_sent = {}            # session id -> when it was last notified
        data = paths.read_json(self.path, {})
        self.enabled = isinstance(data, dict) and data.get("notify") is True

    def set_enabled(self, on) -> bool:
        """Switch notifications on or off and remember it. False when the choice couldn't be saved."""
        with self.lock:
            self.enabled = bool(on)
            data = paths.read_json(self.path, {})
            data = data if isinstance(data, dict) else {}
            data["notify"] = self.enabled
            try:
                paths.write_json_atomic(self.path, data)
                return True
            except OSError:
                return False

    def view(self, selected, foreground) -> None:
        """What the page shows: the selected session, and whether the window is in front."""
        with self.lock:
            self.selected = selected if isinstance(selected, str) and selected else None
            self.foreground = foreground is True
            self.view_at = self.clock()

    def _in_front(self, now):
        return self.foreground and self.view_at is not None and now - self.view_at <= VIEW_STALE_SECONDS

    @staticmethod
    def message(ev):
        """(title, body) for a state event worth telling, else None. Never for a session's first appearance."""
        if ev.get("type") != "state" or ev.get("from") is None:
            return None
        project = ev.get("project") or "A session"
        if ev.get("to") == "needs_ok":
            return f"{project} needs your OK", ev.get("waitReason") or "Claude is waiting for your approval."
        if ev.get("to") == "your_turn" and ev.get("from") in ("working", "needs_ok"):
            title = ev.get("title") or ""
            return f"Your turn in {project}", (f"Claude finished: {title}" if title else "Claude finished.")
        return None

    def handle(self, events) -> None:
        """Called by the watcher after each scan with that scan's events."""
        now = self.clock()
        for ev in events:
            msg = self.message(ev)
            if not msg:
                continue
            sid = ev.get("session")
            with self.lock:
                if not self.enabled:
                    return
                if sid == self.selected and self._in_front(now):
                    continue
                if now - self.last_sent.get(sid, float("-inf")) < SESSION_GAP_SECONDS:
                    continue
                self.last_sent = {k: v for k, v in self.last_sent.items() if now - v < 3600}
                self.last_sent[sid] = now
            self.send(*msg)
