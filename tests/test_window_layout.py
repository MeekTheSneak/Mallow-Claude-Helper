"""Spec 6.1 and 13: with 1, 3 and 8 sessions, several needing an OK, and 50 alerts, the Live tab keeps its height,
the room stays under 45% of the window, and rows and notes keep their caps. Runs tools/demo.py --check, which drives
headless Edge or Chrome; skipped without Node.js or a browser, or when MALLOW_SKIP_BROWSER is set."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT


class WindowLayout(unittest.TestCase):
    def test_history_and_settings_tabs_render(self):
        self.test_the_live_tab_keeps_its_shape()

    def test_the_live_tab_keeps_its_shape(self):
        if os.environ.get("MALLOW_SKIP_BROWSER"):
            self.skipTest("MALLOW_SKIP_BROWSER is set")
        if not shutil.which("node"):
            self.skipTest("Node.js is not installed")
        out = Path(tempfile.mkdtemp(prefix="mallow-shots-"))
        try:
            r = subprocess.run([sys.executable, str(ROOT / "tools" / "demo.py"), "--check", "--out", str(out)],
                               cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        finally:
            shutil.rmtree(out, ignore_errors=True)
        if r.returncode == 3:
            self.skipTest("no Edge or Chrome found")
        self.assertEqual(r.returncode, 0, r.stdout[-6000:] + r.stderr[-3000:])
        self.assertIn("height check: passed", r.stdout)
        self.assertIn("tab check: passed", r.stdout)
        for name in ("history-history-1240x900", "history-settings-420x560"):
            self.assertIn(name, r.stdout)
