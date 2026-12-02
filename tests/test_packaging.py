"""pyproject.toml: the mallow command, the page inside the wheel, one version everywhere."""
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from helpers import ROOT

import mallow


def _can_build():
    try:
        import setuptools
        import wheel  # noqa: F401
        return int(setuptools.__version__.split(".")[0]) >= 64
    except Exception:
        return False


class Packaging(unittest.TestCase):
    def test_versions_agree(self):
        plugin = json.loads((ROOT / "plugin" / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(mallow.__version__, plugin["version"])

    @unittest.skipUnless(sys.version_info >= (3, 11), "tomllib needs 3.11")
    def test_pyproject_fields(self):
        import tomllib
        data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        p = data["project"]
        self.assertEqual(p["name"], "mallow-claude-helper")
        self.assertEqual(p["scripts"]["mallow"], "mallow.cli:main")
        self.assertEqual(p["requires-python"], ">=3.9")
        self.assertEqual(p["dependencies"], [])
        self.assertIn("window", p["optional-dependencies"])
        self.assertEqual(data["tool"]["setuptools"]["dynamic"]["version"]["attr"], "mallow.__version__")

    @unittest.skipUnless(_can_build(), "setuptools>=64 and wheel are not installed (no downloads in tests)")
    def test_wheel_has_the_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run([sys.executable, "-m", "pip", "wheel", ".", "--no-deps", "--no-build-isolation",
                                "-w", tmp], cwd=str(ROOT), capture_output=True, text=True, timeout=300)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            wheels = list(Path(tmp).glob("mallow_claude_helper-*.whl"))
            self.assertEqual(len(wheels), 1)
            names = set(zipfile.ZipFile(wheels[0]).namelist())
        for need in ("mallow/web/index.html", "mallow/web/js/main.js", "mallow/web/fonts/fredoka-latin-600-normal.woff2",
                     "mallow/web/sprites/b-cocoa-idle.png", "mallow/web/mallow.ico", "mallow/__main__.py"):
            self.assertIn(need, names)
        for n in names:
            self.assertFalse(n.startswith(("tests/", "tools/", "plugin/")), n)


if __name__ == "__main__":
    unittest.main()
