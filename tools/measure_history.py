"""Time and memory of building the history index on a transcripts folder, read only.

  python tools/measure_history.py --root ~/.claude/projects [--keep]

Builds a HistoryIndex whose saved file lives in a temporary folder (never ~/.mallow), then starts a second one from
that file. Prints one JSON line: cold_seconds, peak_mb (peak memory of this process), sessions, files, warm_seconds.
--keep leaves the temporary folder and adds its path as "kept"."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mallow.history import HistoryIndex  # noqa: E402


def peak_mb() -> float:
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
        c = Counters()
        c.cb = ctypes.sizeof(c)
        k32 = ctypes.WinDLL("kernel32")
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        psapi = ctypes.WinDLL("psapi")
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        if not psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb):
            return 0.0
        return c.PeakWorkingSetSize / 1048576
    import resource
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return rss / 1048576 if sys.platform == "darwin" else rss / 1024


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, required=True, help="the transcripts folder")
    ap.add_argument("--keep", action="store_true", help="keep the temporary folder")
    args = ap.parse_args(argv)
    if not args.root.is_dir():
        ap.error(f"--root {args.root} is not a folder")
    tmp = Path(tempfile.mkdtemp(prefix="mallow-measure-"))
    try:
        index_file = tmp / "index.json"
        t0 = time.perf_counter()
        cold = HistoryIndex(args.root, index_path=index_file)
        cold.refresh()
        cold_s = time.perf_counter() - t0
        peak = peak_mb()
        t1 = time.perf_counter()
        warm = HistoryIndex(args.root, index_path=index_file)
        warm.refresh()
        warm_s = time.perf_counter() - t1
        out = {"cold_seconds": round(cold_s, 3), "peak_mb": round(peak, 1), "sessions": len(cold.sessions),
               "files": len(cold.files), "warm_seconds": round(warm_s, 3)}
        if args.keep:
            out["kept"] = str(tmp)
        print(json.dumps(out))
    finally:
        if not args.keep:
            shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
