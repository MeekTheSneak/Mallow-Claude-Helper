"""The plugin's generated art: the terminal Raster cells and the SVG pictures' file."""
import base64
import importlib.util
import re
import struct
import unittest

from helpers import ROOT

_spec = importlib.util.spec_from_file_location("build_plugin_assets", ROOT / "tools" / "build_plugin_assets.py")
B = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(B)

try:
    import PIL  # noqa: F401
    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False


def triplets(cells):
    raw = base64.b64decode(cells)
    return [struct.unpack_from("<3I", raw, i) for i in range(0, len(raw), 12)]


class Cells(unittest.TestCase):
    def test_half_blocks_with_the_terminals_own_colour_for_transparent(self):
        red, blue = (255, 0, 0), (0, 0, 255)
        pixels = [[red, red, None, None],
                  [blue, None, blue, None]]
        self.assertEqual(triplets(B.encode_cells(pixels)), [
            (0x2580, 0xFF0000, 0x0000FF),
            (0x2580, 0xFF0000, 0x01000000),
            (0x2584, 0x0000FF, 0x01000000),
            (0x20, 0x01000000, 0x01000000),
        ])

    @unittest.skipUnless(HAVE_PIL, "Pillow is not installed")
    def test_fit_fills_the_raster_with_the_feet_on_the_bottom_line(self):
        from PIL import Image
        im = Image.new("RGBA", (80, 40), (0, 0, 0, 0))
        im.paste((200, 120, 60, 255), (10, 10, 70, 30))
        px = B.fit(im)
        self.assertEqual((len(px), len(px[0])), (B.RASTER_ROWS * 2, B.RASTER_COLUMNS))
        self.assertTrue(all(p is None for p in px[0]))
        self.assertTrue(any(p is not None for p in px[-1]))


class Generated(unittest.TestCase):
    def test_pixels_ts_has_every_pose_at_the_raster_size(self):
        text = (ROOT / "plugin" / "hooks" / "pixels.ts").read_text(encoding="utf-8")
        self.assertTrue(text.startswith(B.HEADER))
        entries = dict(re.findall(r'^  "([a-z0-9-]+)": "([A-Za-z0-9+/=]+)",$', text, re.M))
        self.assertEqual(set(entries), set(B.RASTER_POSES))
        for key, cells in entries.items():
            t = triplets(cells)
            self.assertEqual(len(t), B.RASTER_COLUMNS * B.RASTER_ROWS, key)
            self.assertTrue({c[0] for c in t} <= {0x20, 0x2580, 0x2584}, key)
            self.assertTrue(any(c[0] != 0x20 for c in t), key)

    def test_assets_ts_names_the_real_sprites_folder(self):
        text = (ROOT / "plugin" / "hooks" / "assets.ts").read_text(encoding="utf-8")
        self.assertTrue(text.startswith(B.HEADER))
        self.assertIn("mallow/web/sprites", B.HEADER)
