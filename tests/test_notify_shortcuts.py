import json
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
        self.assertEqual(argv, ["/usr/bin/notify-send", "--app-name=Mallow", "--", "T", "B"])
        with mock.patch("mallow.notify.shutil.which", return_value=None):
            self.assertIsNone(notify.command("T", "B", platform="linux"))

    def test_long_text_is_cut(self):
        _, env = notify.command("t" * 500, "b" * 500, platform="win32")
        self.assertEqual((len(env["MALLOW_T"]), len(env["MALLOW_B"])), (200, 300))


class Notifications(Sandbox):
    def setUp(self):
        super().setUp()
        self.t = [1000.0]
        self.sent = []
        self.n = notify.Notifier(clock=lambda: self.t[0], send=lambda title, body: self.sent.append((title, body)))

    def ev(self, sid, old, new, **kw):
        return {"type": "state", "session": sid, "from": old, "to": new, "project": "clip-hunter",
                "title": "Fix the retry", "waitReason": None, **kw}

    def test_off_by_default(self):
        self.assertFalse(self.n.enabled)
        self.n.handle([self.ev("s1", "working", "needs_ok")])
        self.assertEqual(self.sent, [])

    def test_needs_ok_for_another_session_while_the_window_is_in_front(self):
        self.n.set_enabled(True)
        self.n.view("s2", True)
        self.n.handle([self.ev("s1", "working", "needs_ok", waitReason="Bash wants approval")])
        self.assertEqual(self.sent, [("clip-hunter needs your OK", "Bash wants approval")])

    def test_the_selected_session_only_while_the_window_is_in_the_background(self):
        self.n.set_enabled(True)
        self.n.view("s1", True)
        self.n.handle([self.ev("s1", "working", "needs_ok")])
        self.assertEqual(self.sent, [])
        self.n.view("s1", False)
        self.n.handle([self.ev("s1", "working", "needs_ok")])
        self.assertEqual(self.sent, [("clip-hunter needs your OK", "Claude is waiting for your approval.")])

    def test_a_window_that_stopped_reporting_counts_as_in_the_background(self):
        self.n.set_enabled(True)
        self.n.view("s1", True)
        self.t[0] += notify.VIEW_STALE_SECONDS + 1
        self.n.handle([self.ev("s1", "working", "needs_ok")])
        self.assertEqual(len(self.sent), 1)

    def test_finishes_means_a_turn_ended(self):
        self.n.set_enabled(True)
        self.n.handle([self.ev("s1", "working", "your_turn")])
        self.assertEqual(self.sent, [("Your turn in clip-hunter", "Claude finished: Fix the retry")])
        self.n.handle([self.ev("s2", "idle", "your_turn"), self.ev("s3", None, "needs_ok"),
                       self.ev("s4", "your_turn", "idle"), {"type": "ended", "session": "s5", "project": "x"}])
        self.assertEqual(len(self.sent), 1)

    def test_one_per_session_every_20_seconds(self):
        self.n.set_enabled(True)
        self.n.handle([self.ev("s1", "working", "needs_ok")])
        self.t[0] += 5
        self.n.handle([self.ev("s1", "needs_ok", "your_turn")])
        self.assertEqual(len(self.sent), 1)
        self.t[0] += notify.SESSION_GAP_SECONDS
        self.n.handle([self.ev("s1", "your_turn", "needs_ok")])
        self.assertEqual(len(self.sent), 2)

    def test_the_switch_is_remembered(self):
        self.assertTrue(self.n.set_enabled(True))
        self.assertTrue(notify.Notifier().enabled)
        data = json.loads((self.home / ".mallow" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(data, {"notify": True})


class Shortcuts(Sandbox):
    def test_shortcut_starts_the_package(self):
        spec = shortcuts.shortcut_spec(Path(sys.executable))
        self.assertTrue(spec["args"].startswith("-m mallow --log "))
        self.assertIn(str(self.home / ".mallow" / "launch.log"), spec["args"])
        self.assertEqual(Path(spec["workdir"]), ROOT)
        self.assertTrue(Path(spec["icon"].rsplit(",", 1)[0]).is_file())
