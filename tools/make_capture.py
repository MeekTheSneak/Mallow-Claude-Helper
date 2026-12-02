#!/usr/bin/env python3
"""Makes the README images from the demo: docs/img/mallow-room.gif (the Live tab, three sessions changing state),
room.png (eight sessions) and history.png (the History tab). Everything runs on tools/demo.py's temporary home.

    python tools/make_capture.py [--out docs/img] [--seconds 10] [--no-gif] [--colors 128]

Needs Node 22+ (global WebSocket) and Edge or Chrome (exit 3 with a message when missing, like demo.py --check) and, for the GIF
only, Pillow (pip install pillow). Pillow is imported only when a GIF is built; nothing else here needs it.
"""
import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATES = ("working", "needs_ok", "your_turn", "idle")
FRAME_MS = 125
GIF_SIZE = "1000x760"
STILL_SIZE = "1240x900"
_demo = None


def demo_module():
    global _demo
    if _demo is None:
        spec = importlib.util.spec_from_file_location("mallow_demo_tool", ROOT / "tools" / "demo.py")
        _demo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_demo)
    return _demo


def timeline(now_ms):
    """(seconds, state, session_index) flips applied while the frames are taken, sorted by time.
    Scenario 'three' starts as working, needs OK, your turn; now_ms is when the capture started (kept so a later
    timeline can depend on it)."""
    return [(2.5, "needs_ok", 0), (4.0, "working", 2), (5.5, "your_turn", 0), (7.0, "working", 1), (8.5, "your_turn", 2)]


def _report_for(reports, index, state):
    rep = dict(reports[index])
    rep["state"] = state
    for key in ("waitReason", "activity", "activityKind", "subagents"):
        rep.pop(key, None)
    if state == "working":
        rep.update(activity="edit web/js/room.js", activityKind="edit", subagents=[])
    if state == "needs_ok":
        rep["waitReason"] = "Bash wants approval: npm run build"
    return rep


def build_gif(frames, out, fps=8, colors=128, max_bytes=3_500_000):
    """Write frames (PNG paths) as one looping GIF and return its size in bytes. Over budget: fewer colours (96,
    64), then every second frame. ValueError when it is still too big."""
    try:
        from PIL import Image
    except ImportError:
        raise SystemExit("make_capture: the GIF needs Pillow. Run: python -m pip install pillow (or pass --no-gif).")
    frames = [Path(f) for f in frames]
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    attempts = [(frames, colors, fps)] + [(frames, c, fps) for c in (96, 64) if c < colors]
    attempts.append((frames[::2], min(colors, 64), max(1, fps // 2)))
    size = 0
    for use, ncol, rate in attempts:
        imgs = [Image.open(f).convert("RGB") for f in use]
        step = max(1, len(imgs) // 6)
        sample = imgs[::step][:8]
        sheet = Image.new("RGB", (sample[0].width, sample[0].height * len(sample)))
        for i, im in enumerate(sample):
            sheet.paste(im, (0, i * im.height))
        palette = sheet.quantize(colors=ncol, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        pal = [im.quantize(palette=palette, dither=Image.Dither.NONE) for im in imgs]
        pal[0].save(out, save_all=True, append_images=pal[1:], duration=1000 // rate, loop=0, optimize=True, disposal=1)
        size = out.stat().st_size
        if size <= max_bytes:
            return size
    out.unlink()
    raise ValueError(f"the GIF is {size} bytes, over the {max_bytes} byte budget")


def _check_tools(browser):
    if not shutil.which("node"):
        print("make_capture needs Node.js 22 or newer (it uses the global WebSocket) on PATH.")
        raise SystemExit(3)
    return browser


def _page_check_cmd(url, out, name, size, extra, browser):
    cmd = [shutil.which("node"), str(ROOT / "tools" / "page_check.mjs"), "--url", url, "--out", str(out), "--name", name,
           "--sizes", size, "--themes", "day"] + extra
    if browser:
        cmd += ["--browser", browser]
    return cmd


def capture_frames(out_dir, seconds, browser):
    """Run page_check --frames on the 'three' demo and apply the timeline as frames arrive. Returns the frame paths."""
    dm = demo_module()
    count = max(2, int(seconds * 1000 / FRAME_MS))
    with dm.Demo("three") as d:
        d.stop.set()                                  # no ten-second repeat of the first reports over our flips
        now_ms = time.time() * 1000
        reports = dm.scenario_reports("three", d.start_ms, now_ms)
        flips = list(timeline(now_ms))
        cmd = _page_check_cmd(d.url, out_dir, "room", GIF_SIZE, ["--frames", str(count), "--interval", str(FRAME_MS)], browser)
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        frames, t0 = [], None
        for line in proc.stdout:
            if not line.startswith("{"):
                continue
            row = json.loads(line)
            frames.append(Path(row["file"]))
            if t0 is None:
                t0 = time.time()
            while flips and flips[0][0] <= time.time() - t0:
                _, state, idx = flips.pop(0)
                reports[idx] = _report_for(reports, idx, state)
                reports[idx]["sent"] = int(time.time() * 1000)
                dm.post(d.port, reports[idx])
        err = proc.stderr.read()
        code = proc.wait()
    if code == 3:
        print(err.strip() or "No Edge or Chrome found.")
        raise SystemExit(3)
    if code != 0 or len(frames) < count:
        raise SystemExit(f"make_capture: page_check failed (exit {code}, {len(frames)} of {count} frames): {err.strip()}")
    return frames


def capture_still(scenario, name, extra, dest, browser):
    dm = demo_module()
    with dm.Demo(scenario) as d, tempfile.TemporaryDirectory(prefix="mallow-still-") as tmp:
        cmd = _page_check_cmd(d.url, tmp, name, STILL_SIZE, extra, browser)
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
        if r.returncode == 3:
            print(r.stderr.strip() or "No Edge or Chrome found.")
            raise SystemExit(3)
        if r.returncode != 0:
            raise SystemExit(f"make_capture: page_check failed on {scenario}: {r.stdout}\n{r.stderr}")
        shot = Path(tmp) / f"{name}-day-{STILL_SIZE}.png"
        shutil.copyfile(shot, dest)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Make the README capture and stills from the demo scenarios.")
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "img", help="folder for mallow-room.gif, room.png, history.png")
    ap.add_argument("--seconds", type=float, default=10, help="length of the GIF")
    ap.add_argument("--no-gif", action="store_true", help="only the two stills")
    ap.add_argument("--colors", type=int, default=128, help="GIF palette size (try 192 if it looks dithered)")
    ap.add_argument("--browser", default=None, help="path to Edge or Chrome")
    a = ap.parse_args(argv)
    _check_tools(a.browser)
    if not a.no_gif:
        try:
            import PIL  # noqa: F401
        except ImportError:
            raise SystemExit("make_capture: the GIF needs Pillow. Run: python -m pip install pillow (or pass --no-gif).")
    a.out.mkdir(parents=True, exist_ok=True)
    capture_still("eight", "room", [], a.out / "room.png", a.browser)
    capture_still("history", "history", ["--tab", "history"], a.out / "history.png", a.browser)
    print(f"wrote {a.out / 'room.png'} and {a.out / 'history.png'}")
    if not a.no_gif:
        with tempfile.TemporaryDirectory(prefix="mallow-frames-") as tmp:
            frames = capture_frames(tmp, a.seconds, a.browser)
            size = build_gif(frames, a.out / "mallow-room.gif", colors=a.colors)
        print(f"wrote {a.out / 'mallow-room.gif'} ({size / 1e6:.2f} MB, {len(frames)} frames)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
