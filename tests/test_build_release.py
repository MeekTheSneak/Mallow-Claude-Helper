"""tools/build_release.py, offline: a fake Python embeddable zip and a fake site-packages stand in for the downloads."""
import contextlib
import importlib.util
import io
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from helpers import ROOT

_spec = importlib.util.spec_from_file_location("build_release", ROOT / "tools" / "build_release.py")
br = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(br)

STOCK_PTH = "python312.zip\r\n.\r\n\r\n# Uncomment to run site.main() automatically\r\n#import site\r\n"
EXPECTED_PTH = ("python312.zip\r\n.\r\nLib\\site-packages\r\n..\r\n"
                "# site is left off on purpose so nothing outside this folder is picked up.\r\n")


def fake_embed(path):
    with zipfile.ZipFile(path, "w") as z:
        for name in ("python.exe", "pythonw.exe", "python312.zip", "LICENSE.txt"):
            z.writestr(name, "x")
        z.writestr("python312._pth", STOCK_PTH)


def fake_site(folder):
    folder = Path(folder)
    (folder / "webview").mkdir(parents=True)
    (folder / "webview" / "__init__.py").write_text("", encoding="utf-8")
    (folder / "webview" / "__pycache__").mkdir()
    (folder / "webview" / "__pycache__" / "x.pyc").write_bytes(b"\0")
    (folder / "webview-6.2.1.dist-info").mkdir()
    (folder / "webview-6.2.1.dist-info" / "LICENSE").write_text("BSD", encoding="utf-8")


class BuildRelease(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.embed = self.dir / "embed.zip"
        fake_embed(self.embed)
        self.site = self.dir / "site"
        fake_site(self.site)

    def test_pip_allows_the_proxy_tools_sdist(self):
        args = br.pip_install_args(self.dir / "site")
        self.assertIn("--only-binary=:all:", args)
        self.assertIn("--no-binary=proxy_tools", args)
        self.assertIn("pywebview==6.2.1", args)

    def test_assemble_layout(self):
        root = br.assemble(self.dir / "stage", self.embed, self.site, "2.0.0")
        self.assertEqual(root, self.dir / "stage" / "Mallow")
        self.assertTrue((root / "python" / "pythonw.exe").is_file())
        self.assertTrue((root / "python" / "Lib" / "site-packages" / "webview" / "__init__.py").is_file())
        self.assertTrue((root / "mallow" / "__main__.py").is_file())
        for name in ("README.md", "LICENSE", "mallow.png", "Open Mallow (Mac).command"):
            self.assertTrue((root / name).is_file(), name)
        self.assertEqual([p for p in root.rglob("*") if p.name == "__pycache__" or p.suffix == ".pyc"], [])
        for bat in ("Open Mallow (Windows).bat", "Add Mallow to Desktop (Windows).bat"):
            data = (root / bat).read_bytes()
            self.assertIn(b"\r\n", data)
            self.assertNotIn(b"\n", data.replace(b"\r\n", b""))
        self.assertEqual((root / "python" / "python312._pth").read_bytes().decode("utf-8"), EXPECTED_PTH)
        self.assertNotIn("import site", EXPECTED_PTH)
        self.assertIn("pywebview", (root / "THIRD-PARTY.txt").read_text(encoding="utf-8"))

    def test_zip_name_and_entries(self):
        root = br.assemble(self.dir / "stage", self.embed, self.site, "2.0.0")
        out = br.make_zip(root, self.dir / "dist", "2.0.0")
        self.assertEqual(out.name, "Mallow-2.0.0-windows.zip")
        with zipfile.ZipFile(out) as z:
            names = z.namelist()
            self.assertTrue(all(n.startswith("Mallow/") for n in names))
            self.assertFalse([n for n in names if "runtime" in n.lower().split("/")])
            self.assertIn("Mallow/python/pythonw.exe", names)
            self.assertTrue(all(i.compress_type == zipfile.ZIP_DEFLATED for i in z.infolist()))

    def test_build_with_fakes(self):
        out = br.build(self.dir / "dist", embed_zip=self.embed, site_dir=self.site)
        self.assertEqual(out.name, f"Mallow-{br._version()}-windows.zip")
        self.assertEqual(br._version(), "2.0.0")
        self.assertTrue(out.is_file())

    def test_fetch_rejects_wrong_hash(self):
        dest = self.dir / "got.zip"
        with self.assertRaises(SystemExit) as cm:
            br._fetch(self.embed.resolve().as_uri(), "0" * 64, dest)
        self.assertIn("SHA-256", str(cm.exception))
        self.assertFalse(dest.exists())

    def test_fetch_accepts_right_hash(self):
        dest = self.dir / "got.zip"
        br._fetch(self.embed.resolve().as_uri(), br._sha256(self.embed), dest)
        self.assertEqual(br._sha256(dest), br._sha256(self.embed))

    def test_fetch_without_pinned_hash_reports_it_and_exits_1(self):
        dest = self.dir / "got.zip"
        out = io.StringIO()
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stdout(out):
            br._fetch(self.embed.resolve().as_uri(), None, dest)
        self.assertEqual(cm.exception.code, 1)
        self.assertIn(br._sha256(self.embed), out.getvalue())

    def test_constants(self):
        self.assertEqual(br.PY_VERSION, "3.12.10")
        self.assertEqual(br.PYWEBVIEW, "6.2.1")
        self.assertTrue(br.PY_EMBED_URL.endswith("python-3.12.10-embed-amd64.zip"))
        self.assertTrue(br.PY_EMBED_SHA256 is None or len(br.PY_EMBED_SHA256) == 64)

    @unittest.skipUnless(sys.platform == "win32" and os.environ.get("MALLOW_SMOKE_ZIP"), "set MALLOW_SMOKE_ZIP to a built zip")
    def test_smoke_real_zip(self):
        br.smoke(Path(os.environ["MALLOW_SMOKE_ZIP"]))


if __name__ == "__main__":
    unittest.main()
