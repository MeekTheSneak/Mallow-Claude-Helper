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

    def test_the_page_loads_only_files_that_exist_and_has_no_inline_script(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        refs = re.findall(r'(?:src|href)="([^"#:]+)"', html)
        self.assertIn("js/main.js", refs)
        for ref in refs:
            self.assertTrue((WEB / ref).is_file(), ref)
        self.assertEqual(re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", html), [])     # the CSP allows no inline script
        self.assertNotRegex(html, r"\son[a-z]+=")                                     # nor inline handlers

    def test_the_dom_contract_for_the_page_check(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        for needed in ('id="panel-live"', 'id="room"', 'id="rows"', 'role="listbox"', 'id="rowsMore"', 'id="detail"',
                       'id="actors"', 'id="summaryText"', 'id="furDefs"', 'aria-live="polite"'):
            self.assertIn(needed, html)


class RemovedNames(unittest.TestCase):
    """Phase 4 took units, the Thrift score and /api/report out of the page."""

    def test_no_removed_names_in_page_js(self):
        banned = re.compile(r"thrift|getReport|/api/report|\bunits\b", re.I)
        for js in sorted((WEB / "js").glob("*.js")):
            text = js.read_text(encoding="utf-8")
            text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)           # comments may say "scene units"
            text = re.sub(r"(?m)^\s*//.*$|\s//\s.*$", "", text)
            self.assertIsNone(banned.search(text), f"{js.name} still uses a removed name: {banned.search(text)}")


class TabContract(unittest.TestCase):
    """The ids the page check and the tab scripts rely on (phase 4, Tasks 10 and 11)."""

    def test_history_dom_contract(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        for needed in ("hTotals", "findings", "projects", "sessions", "sessionDlg", "exp", "limitEmpty", "limitChart",
                       "range", "fProject", "fSort", "fQ", "exportAll"):
            self.assertIn(f'id="{needed}"', html)
        js = (WEB / "js" / "history.js").read_text(encoding="utf-8")
        self.assertIn("historyReady", js)
        self.assertIn("showModal", js)

    def test_settings_dom_contract(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        for needed in ("pluginStatus", "pluginLine", "pluginCopy", "trimsRetry", "about"):
            self.assertIn(f'id="{needed}"', html)
        js = (WEB / "js" / "settings.js").read_text(encoding="utf-8")
        self.assertIn("settingsReady", js)
        self.assertIn("retryTrims", js)
        self.assertIn("retry-trims", (WEB / "js" / "api.js").read_text(encoding="utf-8"))

    def test_history_page_copy_has_no_removed_words(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        for word in ("Thrift", "Wasted", "units", "you paid", "—"):
            self.assertNotIn(word, html)
