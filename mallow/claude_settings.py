"""Safe edits of Claude Code's settings.json: the switches in Settings, and removing 1.0's trims hook.

All three switches were checked against Claude Code 2.1.322 on 2026-12-01 (the setting names exist)."""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import threading
from datetime import datetime
from pathlib import Path

from . import paths

LOCK = threading.Lock()

SWITCHES = [
    {"id": "suggestions", "key": "promptSuggestionEnabled", "on": False, "recommended": True,
     "title": "No prompt suggestions",
     "desc": "Claude Code stops guessing your next message after each reply. Each guess is a small extra request on the whole conversation. You lose the grey suggested text in the input box."},
    {"id": "checkins", "env": "CLAUDE_CODE_GOAL_CHECKIN_MINUTES", "on": "0", "recommended": False,
     "title": "No idle goal check-ins",
     "desc": "Only matters if you use /goal. While you're away, Claude won't start turns on its own to check background work. It checks when you next type."},
    {"id": "inbound", "key": "crossSessionInbound", "on": "hold", "recommended": False,
     "title": "Hold messages from other sessions",
     "desc": "Only matters if your sessions message each other. An idle session shows a notice instead of starting a turn. Leave this off if your sessions coordinate on their own."},
]


def _chmod(path, mode):
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def _real_path() -> Path:
    path = paths.claude_settings_path()
    try:
        return path.resolve()                    # a symlinked settings file stays a symlink
    except OSError:
        return path


def read_settings():
    """The settings ({} when there's no file), or None when the file can't be read or isn't a JSON object."""
    try:
        text = _real_path().read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return {}
    except OSError:
        return None
    try:
        data = json.loads(text) if text.strip() else {}
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def edit_settings(change):
    """Change ~/.claude/settings.json safely: back it up to ~/.mallow/backups, leave anything unreadable or oddly
    shaped alone, write atomically, and report problems instead of crashing.
    change(data) edits the dict in place; returning False means there's nothing to change.
    Returns (ok, message, backup path or None)."""
    real = _real_path()
    try:
        text = real.read_text(encoding="utf-8-sig")   # Notepad may add a byte-order mark
        data = json.loads(text) if text.strip() else {}
    except FileNotFoundError:
        text, data = "", {}
    except ValueError:
        return False, "Your Claude Code settings file has something Mallow can't read, so he left it alone.", None
    except OSError as e:
        return False, f"Couldn't open the Claude Code settings: {e}", None
    if not isinstance(data, dict) or not isinstance(data.get("hooks", {}) or {}, dict) \
            or not isinstance(data.get("env", {}) or {}, dict):
        return False, "Your Claude Code settings are shaped in a way Mallow doesn't expect, so he left them alone.", None
    if data.get("hooks") is None:
        data.pop("hooks", None)
    if data.get("env") is None:
        data.pop("env", None)
    try:
        if change(data) is False:
            return True, "", None
    except Exception:
        return False, "Your Claude Code settings are shaped in a way Mallow doesn't expect, so he left them alone.", None
    tmp = real.with_name(real.name + ".mallow-tmp")
    backup = None
    try:
        if text:
            backup = paths.backups_dir() / f"settings-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}.json"
            backup.parent.mkdir(parents=True, exist_ok=True)
            _chmod(backup.parent, 0o700)
            shutil.copy2(real, backup)               # byte-exact, keeps any byte-order mark and line endings
            _chmod(backup, 0o600)                    # the file can hold tokens in "env"
        real.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        if text:
            try:
                shutil.copymode(real, tmp)           # same permissions as the file it replaces
            except OSError:
                pass
        tmp.replace(real)
    except (OSError, TypeError, ValueError) as e:
        try:
            tmp.unlink()
        except OSError:
            pass
        return False, f"Couldn't save the Claude Code settings ({e}). Nothing was changed.", backup
    return True, "", backup


class Switches:
    """Turning a switch on remembers what was there; turning it off puts exactly that back."""

    def __init__(self):
        self.file = paths.state_dir() / "tuneups.json"     # 1.0's file name, so switches it turned on still restore

    @staticmethod
    def _current(data, t):
        if "env" in t:
            env = data.get("env")
            env = env if isinstance(env, dict) else {}
            return t["env"] in env, env.get(t["env"])
        return t["key"] in data, data.get(t["key"])

    def state(self):
        data = read_settings() or {}
        out = []
        for t in SWITCHES:
            has, val = self._current(data, t)
            out.append({"id": t["id"], "title": t["title"], "desc": t["desc"], "recommended": t["recommended"],
                        "on": has and val == t["on"]})
        return out

    def set(self, tid, on):
        t = next((x for x in SWITCHES if x["id"] == tid), None)
        if not t:
            return False, "unknown setting"
        with LOCK:
            saved = paths.read_json(self.file, {})
            if not isinstance(saved, dict):
                saved = {}

            def change(data):
                has, val = self._current(data, t)
                box = data.setdefault("env", {}) if "env" in t else data
                name = t["env"] if "env" in t else t["key"]
                if on:
                    if not (has and val == t["on"]):
                        saved[tid] = {"had": has, "prev": val}
                    box[name] = t["on"]
                else:
                    prev = saved.pop(tid, {"had": False, "prev": None})
                    if prev.get("had"):
                        box[name] = prev.get("prev")
                    else:
                        box.pop(name, None)
                    if "env" in t and not box:
                        data.pop("env", None)

            ok, msg, _backup = edit_settings(change)
            if ok:
                paths.write_json_atomic(self.file, saved)
            return ok, msg


def is_trims_hook(h) -> bool:
    """1.0's trims hook: a command that runs harness.py from a Mallow folder (string or exec form)."""
    if not isinstance(h, dict):
        return False
    args = h.get("args")
    cmd = str(h.get("command", "")).replace("\\", "/")
    try:
        toks = shlex.split(cmd)                      # a quoted path with spaces stays one token
    except ValueError:
        toks = re.split(r"[\s\"']+", cmd)
    toks += [str(a).replace("\\", "/") for a in args] if isinstance(args, list) else []   # each arg is one token
    for tok in toks:
        parts = tok.split("/")
        if len(parts) >= 2 and parts[-1] == "harness.py" and parts[-2].lower().startswith("mallow"):
            return True
    return False


def _odd_shape(data) -> bool:
    """True when PreToolUse or a group's hooks isn't a list, so the file is left alone."""
    hooks = data.get("hooks") if isinstance(data.get("hooks"), dict) else {}
    groups = hooks.get("PreToolUse")
    if groups is None:
        return False
    if not isinstance(groups, list):
        return True
    return any(isinstance(g, dict) and "hooks" in g and not isinstance(g["hooks"], list) for g in groups)


def _has_trims_hook(data) -> bool:
    hooks = data.get("hooks") if isinstance(data.get("hooks"), dict) else {}
    return any(is_trims_hook(h) for g in (hooks.get("PreToolUse") or []) if isinstance(g, dict)
               for h in (g.get("hooks") or []))


def remove_trims_hook():
    """Removes 1.0's trims hook and nothing else. Returns ("removed" | "absent" | "unreadable", backup or None)."""
    data = read_settings()
    if data is None or _odd_shape(data):
        return "unreadable", None
    if not _has_trims_hook(data):
        return "absent", None

    def change(d):
        hooks = d.get("hooks") or {}
        groups = []
        for g in hooks.get("PreToolUse") or []:
            if not isinstance(g, dict):
                groups.append(g)
                continue
            g = dict(g)
            g["hooks"] = [h for h in g.get("hooks") or [] if not is_trims_hook(h)]
            if g["hooks"]:
                groups.append(g)
        if groups:
            hooks["PreToolUse"] = groups
        else:
            hooks.pop("PreToolUse", None)
        if not hooks:
            d.pop("hooks", None)

    with LOCK:
        ok, _msg, backup = edit_settings(change)
    return ("removed" if ok else "failed"), backup
