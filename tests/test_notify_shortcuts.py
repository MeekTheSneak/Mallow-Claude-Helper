import sys
import unittest
from pathlib import Path
from unittest import mock

from helpers import ROOT, Sandbox

from mallow import notify, shortcuts


class Notify(unittest.TestCase):
    def test_windows_text_travels_in_the_environment(self):
        argv, env = notify.command('Hi "there"', "a $(rm) b", platform="win32")
        self.assertEqual(argv[0], "powershell")
        self.assertNotIn("there", " ".join(argv))
        self.assertEqual(env, {"MALLOW_T": 'Hi "there"', "MALLOW_B": "a $(rm) b"})

    def test_macos_text_is_passed_as_arguments(self):
        argv, env = notify.command("Title", 'Body "x"', platform="darwin")
        self.assertEqual(argv[0], "osascript")
        self.assertEqual(argv[-2:], ["Title", 'Body "x"'])
        self.assertEqual(env, {})

    def test_linux_uses_notify_send_when_present(self):
        with mock.patch("mallow.notify.shutil.which", return_value="/usr/bin/notify-send"):
            argv, _ = notify.command("T", "B", platform="linux")
        self.assertEqual(argv, ["/usr/bin/notify-send", "--app-name=Mallow", "T", "B"])
        with mock.patch("mallow.notify.shutil.which", return_value=None):
            self.assertIsNone(notify.command("T", "B", platform="linux"))

    def test_long_text_is_cut(self):
        _, env = notify.command("t" * 500, "b" * 500, platform="win32")
        self.assertEqual((len(env["MALLOW_T"]), len(env["MALLOW_B"])), (200, 300))


class Shortcuts(Sandbox):
    def test_shortcut_starts_the_package(self):
        spec = shortcuts.shortcut_spec(Path(sys.executable))
        self.assertTrue(spec["args"].startswith("-m mallow --log "))
        self.assertIn(str(self.home / ".mallow" / "launch.log"), spec["args"])
        self.assertEqual(Path(spec["workdir"]), ROOT)
        self.assertTrue(Path(spec["icon"].rsplit(",", 1)[0]).is_file())
