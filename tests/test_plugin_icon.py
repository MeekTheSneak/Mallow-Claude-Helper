"""tools/make_plugin_icon.py and the committed icon."""
import importlib.util
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from helpers import ROOT

_spec = importlib.util.spec_from_file_location("make_plugin_icon", ROOT / "tools" / "make_plugin_icon.py")
icon = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(icon)


def _chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def png(w, h):
    raw = b"".join(b"\x00" + b"\x00" * (w * 3) for _ in range(h))
    return (icon.PNG_MAGIC + _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b""))


class PluginIcon(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def src(self, data):
        p = self.dir / "src.png"
        p.write_bytes(data)
        return p

    def test_copies_a_good_png(self):
        s = self.src(png(512, 512))
        d = self.dir / "out" / "icon.png"
        icon.make_icon(s, d)
        self.assertEqual(d.read_bytes(), s.read_bytes())

    def test_refuses_bad_files(self):
        bad = {"small": png(300, 300), "not square": png(600, 512), "huge": png(512, 512) + b"\0" * (2 * 1024 * 1024),
               "not a png": b"GIF89a" + b"\0" * 40}
        for name, data in bad.items():
            with self.subTest(name):
                with self.assertRaisesRegex(ValueError, "icon must be square, 512 to 2048 px, under 2 MB"):
                    icon.make_icon(self.src(data), self.dir / "no.png")
                self.assertFalse((self.dir / "no.png").exists())

    def test_committed_icon_is_valid(self):
        p = ROOT / "plugin" / ".claude-plugin" / "icon.png"
        data = p.read_bytes()
        w, h = struct.unpack(">II", data[16:24])
        self.assertEqual(w, h)
        self.assertTrue(512 <= w <= 2048)
        self.assertLess(len(data), 2 * 1024 * 1024)
        self.assertEqual(data, (ROOT / "mallow.png").read_bytes())


if __name__ == "__main__":
    unittest.main()
