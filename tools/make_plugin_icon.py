"""Writes the plugin's icon (plugin/.claude-plugin/icon.png) from mallow.png after checking its size.

Claude Code wants a square PNG, 512 to 2048 px, under 2 MB. Standard library only."""
from __future__ import annotations

import shutil
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_BYTES = 2 * 1024 * 1024
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def make_icon(src: Path, dest: Path) -> None:
    src, dest = Path(src), Path(dest)
    problem = None
    data = src.read_bytes()
    if len(data) < 24 or not data.startswith(PNG_MAGIC) or data[12:16] != b"IHDR":
        problem = "not a PNG"
    else:
        w, h = struct.unpack(">II", data[16:24])
        if w != h or not 512 <= w <= 2048:
            problem = f"{w} x {h} px"
        elif len(data) >= MAX_BYTES:
            problem = f"{len(data)} bytes"
    if problem:
        raise ValueError(f"icon must be square, 512 to 2048 px, under 2 MB: {src.name} is {problem}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)


def main() -> int:
    dest = ROOT / "plugin" / ".claude-plugin" / "icon.png"
    try:
        make_icon(ROOT / "mallow.png", dest)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"wrote {dest.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
