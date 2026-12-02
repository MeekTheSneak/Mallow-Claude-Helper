"""tools/make_capture.py: the parts that need no browser."""
import importlib.util
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

from helpers import ROOT

_spec = importlib.util.spec_from_file_location("make_capture", ROOT / "tools" / "make_capture.py")
mc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mc)

try:
    from PIL import Image
except ImportError:
    Image = None


def write_png(path, w, h, shade):
    raw = b"".join(b"\0" + bytes([shade, 40 + shade % 50, 200 - shade]) * w for _ in range(h))
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                           + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


class Timeline(unittest.TestCase):
    def test_sorted_and_valid(self):
        t = mc.timeline(0)
        self.assertEqual([x[0] for x in t], sorted(x[0] for x in t))
        for seconds, state, index in t:
            self.assertGreater(seconds, 0)
            self.assertIn(state, {"working", "needs_ok", "your_turn", "idle"})
            self.assertIn(index, (0, 1, 2))

    def test_report_for_matches_state(self):
        reports = mc.demo_module().scenario_reports("three", 0, 1000)
        rep = mc._report_for(reports, 0, "needs_ok")
        self.assertEqual(rep["state"], "needs_ok")
        self.assertIn("waitReason", rep)
        self.assertNotIn("activity", rep)
        self.assertIn("activity", mc._report_for(reports, 1, "working"))


@unittest.skipIf(Image is None, "Pillow is not installed")
class Gif(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.frames = []
        for i in range(5):
            p = self.dir / f"f{i}.png"
            write_png(p, 80, 60, i * 40)
            self.frames.append(p)

    def test_five_frames_animated(self):
        out = self.dir / "x.gif"
        size = mc.build_gif(self.frames, out)
        self.assertEqual(size, out.stat().st_size)
        with Image.open(out) as g:
            self.assertEqual(g.n_frames, 5)
            self.assertTrue(g.is_animated)

    def test_over_budget_raises(self):
        with self.assertRaises(ValueError):
            mc.build_gif(self.frames, self.dir / "y.gif", max_bytes=1)
        self.assertFalse((self.dir / "y.gif").exists())


class Cli(unittest.TestCase):
    def test_help(self):
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "make_capture.py"), "--help"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("--out", r.stdout)

    def test_page_check_documents_frames(self):
        head = (ROOT / "tools" / "page_check.mjs").read_text(encoding="utf-8")[:3000]
        self.assertIn("--frames", head)


if __name__ == "__main__":
    unittest.main()
