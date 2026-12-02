"""The page's pure JavaScript (mallow/web/js) is tested with Node's own test runner; this runs it with the rest,
and checks that the page's modules import only files that exist."""
import re
import shutil
import subprocess
import unittest

from helpers import ROOT

WEB = ROOT / "mallow" / "web"


class PageLogic(unittest.TestCase):
    def test_node_unit_tests_pass(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is not installed")
        files = sorted(str(p) for p in (ROOT / "tests" / "js").glob("*.test.mjs"))
        self.assertTrue(files)
        r = subprocess.run([node, "--test", *files], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout[-4000:] + r.stderr[-2000:])

    def test_module_imports_resolve(self):
        for js in sorted((WEB / "js").glob("*.js")):
            text = js.read_text(encoding="utf-8")
            for spec in re.findall(r"""^\s*import\b[^'"]*['"](\.[^'"]+)['"]""", text, re.M):
                self.assertTrue((js.parent / spec).resolve().is_file(), f"{js.name} imports {spec}")
