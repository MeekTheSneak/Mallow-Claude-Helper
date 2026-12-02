"""The launcher scripts: no bundled runtime, a clear message when Python is missing."""
import os
import subprocess
import sys
import tempfile
import unittest

from helpers import ROOT

WIN_BAT = ROOT / "Open Mallow (Windows).bat"
DESK_BAT = ROOT / "Add Mallow to Desktop (Windows).bat"
COMMAND = ROOT / "Open Mallow (Mac).command"
NO_PYTHON = "Mallow needs Python 3.9 or newer, and none was found."


class Launchers(unittest.TestCase):
    def test_bat_files_have_no_runtime_references(self):
        for f in (WIN_BAT, DESK_BAT):
            text = f.read_text(encoding="utf-8")
            self.assertNotIn("runtime", text, f.name)
            self.assertIn("python.org", text, f.name)
            self.assertIn(NO_PYTHON, text, f.name)

    def test_bat_files_use_crlf(self):
        self.assertIn("*.bat text eol=crlf", (ROOT / ".gitattributes").read_text(encoding="utf-8"))
        for f in (WIN_BAT, DESK_BAT):
            data = f.read_bytes().replace(b"\r\n", b"\n")
            self.assertNotIn(b"\r", data, f.name)

    def test_command_file_checks_version(self):
        text = COMMAND.read_text(encoding="utf-8")
        self.assertIn("3, 9", text)
        self.assertIn("python.org", text)
        self.assertIn("Mallow needs Python 3.9 or newer", text)

    @unittest.skipUnless(sys.platform == "win32", "Windows launcher")
    def test_windows_bat_says_so_when_python_is_missing(self):
        for bat in (WIN_BAT, DESK_BAT):
            with tempfile.TemporaryDirectory() as tmp:
                sysroot = os.environ["SystemRoot"]
                env = {"SystemRoot": sysroot, "PATH": os.path.join(sysroot, "System32"), "MALLOW_NO_PAUSE": "1",
                       "USERPROFILE": tmp, "TEMP": tmp, "TMP": tmp}
                r = subprocess.run(["cmd", "/c", bat.name], cwd=str(ROOT), env=env, capture_output=True,
                                   text=True, timeout=60, stdin=subprocess.DEVNULL)
                self.assertIn("none was found", r.stdout + r.stderr, bat.name)
                self.assertEqual(r.returncode, 1, bat.name)


if __name__ == "__main__":
    unittest.main()
