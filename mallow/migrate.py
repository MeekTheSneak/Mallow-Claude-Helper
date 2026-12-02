"""One-time steps when Mallow 2.0 first starts (spec section 8.1). Each runs once, recorded in
~/.mallow/migrations.json, and may leave one notice for the page to show until it's acknowledged."""
from __future__ import annotations

import shutil
import time

from . import claude_settings, paths

TRIMS = "trims-removal-1"


def _file():
    return paths.state_dir() / "migrations.json"


def _record() -> dict:
    data = paths.read_json(_file(), {})
    return data if isinstance(data, dict) else {}


def _remove_trims() -> dict:
    status, backup = claude_settings.remove_trims_hook()
    state, backups = paths.state_dir(), paths.backups_dir()
    moved = []
    if status not in ("removed", "absent"):              # the hook may still run: leave its rules where it reads them
        return _result(status, backup, moved, backups)
    for src in sorted(state.glob("harness-rules*.json")) + [state / "harness-log.jsonl"]:
        if src.exists():
            try:
                backups.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(backups / src.name))
                moved.append(src.name)
            except OSError:
                pass
    shutil.rmtree(state / "out", ignore_errors=True)
    return _result(status, backup, moved, backups)


def _result(status, backup, moved, backups) -> dict:
    if status == "removed":
        notice = ("Mallow 2.0 no longer trims what Claude reads, so he removed his old trims hook from your "
                  f"Claude Code settings. A backup of the settings file is at {backup}.")
    elif status == "failed":
        notice = ("Mallow 2.0 no longer trims what Claude reads, but he couldn't save your Claude Code settings, so "
                  "his old trims hook is still there. Remove the PreToolUse hook that runs harness.py from "
                  f"{paths.claude_settings_path()}.")
    elif status == "unreadable":
        notice = ("Mallow 2.0 no longer trims what Claude reads, but he couldn't read your Claude Code settings, so "
                  "he changed nothing there. If you used Mallow 1.0's trims, remove the PreToolUse hook that runs "
                  f"harness.py from {paths.claude_settings_path()}.")
    elif moved:
        notice = ("Mallow 2.0 no longer trims what Claude reads. His old trims hook wasn't in your Claude Code "
                  f"settings, so nothing changed there. His old trim records were moved to {backups}.")
    else:
        notice = None
    return {"at": time.time(), "status": status, "backup": str(backup) if backup else None, "moved": moved,
            "notice": notice, "seen": notice is None}


def run() -> None:
    done = _record()
    if TRIMS in done:
        return
    done[TRIMS] = _remove_trims()
    try:
        paths.write_json_atomic(_file(), done)
    except OSError:
        pass


def notices() -> list:
    return [{"id": k, "text": v["notice"]} for k, v in _record().items()
            if isinstance(v, dict) and v.get("notice") and not v.get("seen")]


def ack(nid: str) -> None:
    done = _record()
    if isinstance(done.get(nid), dict):
        done[nid]["seen"] = True
        try:
            paths.write_json_atomic(_file(), done)
        except OSError:
            pass


def trims_status() -> dict:
    """What happened to 1.0's trims hook, for Settings. Never includes the settings file's contents."""
    rec = _record().get(TRIMS)
    rec = rec if isinstance(rec, dict) else {}
    status = rec.get("status") if isinstance(rec.get("status"), str) else None
    return {"status": status, "backup": rec.get("backup"), "needsRetry": status in ("unreadable", "failed"),
            "at": rec.get("at") if isinstance(rec.get("at"), (int, float)) else None}


def retry_trims() -> dict:
    """Runs the cleanup again, only when it ended unreadable or failed. Leaves a fresh notice when there is one."""
    if trims_status()["needsRetry"]:
        done = _record()
        done[TRIMS] = _remove_trims()
        try:
            paths.write_json_atomic(_file(), done)
        except OSError:
            pass
    return trims_status()
