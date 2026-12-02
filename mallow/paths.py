"""Where Mallow and Claude Code keep things. Functions, not constants, so tests can move HOME."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path


def state_dir() -> Path:
    return Path.home() / ".mallow"


def backups_dir() -> Path:
    return state_dir() / "backups"


def claude_dir() -> Path:
    cfg = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(cfg).expanduser() if cfg else Path.home() / ".claude"


def claude_settings_path() -> Path:
    return claude_dir() / "settings.json"


def projects_root() -> Path:
    return claude_dir() / "projects"


def index_path(root) -> Path:
    """The history index for a transcripts folder: index.json for the default one, keyed by folder for any other."""
    root = Path(root).resolve()
    if root == projects_root().resolve():
        return state_dir() / "index.json"
    return state_dir() / f"index-{hashlib.sha1(str(root).encode('utf-8')).hexdigest()[:10]}.json"


def read_json(path: Path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json_atomic(path: Path, data) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
