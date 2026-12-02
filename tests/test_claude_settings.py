import json
import os
import stat
import unittest

from helpers import Sandbox

from mallow import claude_settings as C

OLD_HOOK = {"matcher": "Read|Bash", "hooks": [{"type": "command", "timeout": 10,
            "command": "C:/Users/X/Documents/Mallow/runtime/python/python.exe C:/Users/X/Documents/Mallow/harness.py"}]}


class SettingsBase(Sandbox):
    def setUp(self):
        super().setUp()
        self.path = self.home / ".claude" / "settings.json"

    def write(self, data):
        self.path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")

    def read(self):
        return json.loads(self.path.read_text(encoding="utf-8"))


class Settings(SettingsBase):
    def test_switch_on_then_off_restores_exactly(self):
        self.write({"model": "opus", "promptSuggestionEnabled": True, "env": {"A": "1"}})
        before = self.read()
        s = C.Switches()
        for tid in ("suggestions", "checkins"):
            self.assertTrue(s.set(tid, True)[0])
        on = self.read()
        self.assertIs(on["promptSuggestionEnabled"], False)
        self.assertEqual(on["env"]["CLAUDE_CODE_GOAL_CHECKIN_MINUTES"], "0")
        self.assertEqual({x["id"]: x["on"] for x in s.state()}, {"suggestions": True, "checkins": True, "inbound": False})
        for tid in ("suggestions", "checkins"):
            self.assertTrue(s.set(tid, False)[0])
        self.assertEqual(self.read(), before)
        self.assertTrue(list((self.home / ".mallow" / "backups").glob("settings-*.json")))

    def test_unknown_switch(self):
        self.assertEqual(C.Switches().set("nope", True), (False, "unknown setting"))

    def test_unreadable_settings_are_left_alone(self):
        self.write("{not json")
        ok, msg = C.Switches().set("suggestions", True)
        self.assertFalse(ok)
        self.assertIn("can't read", msg)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{not json")

    def test_removes_the_old_string_form_hook(self):
        self.write({"model": "opus", "hooks": {"PreToolUse": [OLD_HOOK]}})
        status, backup = C.remove_trims_hook()
        self.assertEqual(status, "removed")
        self.assertEqual(self.read(), {"model": "opus"})
        self.assertIn("harness.py", backup.read_text(encoding="utf-8"))

    def test_removes_the_exec_form_hook_and_keeps_others(self):
        self.write({"hooks": {
            "PreToolUse": [{"matcher": "Read|Bash", "hooks": [
                {"type": "command", "command": "/usr/bin/python3", "args": ["/home/x/Mallow/harness.py"]},
                {"type": "command", "command": "lint.sh"}]}],
            "Stop": [{"hooks": [{"type": "command", "command": "say done"}]}]}})
        self.assertEqual(C.remove_trims_hook()[0], "removed")
        self.assertEqual(self.read(), {"hooks": {
            "PreToolUse": [{"matcher": "Read|Bash", "hooks": [{"type": "command", "command": "lint.sh"}]}],
            "Stop": [{"hooks": [{"type": "command", "command": "say done"}]}]}})

    def test_absent_hook_changes_nothing(self):
        self.write('{"model":"opus"}')
        self.assertEqual(C.remove_trims_hook(), ("absent", None))
        self.assertEqual(self.path.read_text(encoding="utf-8"), '{"model":"opus"}')

    def test_non_dict_env_reads_as_empty_and_is_left_alone(self):
        self.write({"env": ["x"]})
        s = C.Switches()
        self.assertFalse(any(x["on"] for x in s.state()))
        ok, _msg = s.set("checkins", True)
        self.assertFalse(ok)
        self.assertEqual(self.read(), {"env": ["x"]})

    def test_unreadable_file_is_reported(self):
        self.write("{nope")
        self.assertEqual(C.remove_trims_hook(), ("unreadable", None))
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{nope")

    def test_byte_order_mark_and_non_ascii_text_survive(self):
        text = json.dumps({"note": "a \u2014 b", "hooks": {"PreToolUse": [OLD_HOOK]}}, ensure_ascii=False)
        self.path.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
        self.assertEqual(C.remove_trims_hook()[0], "removed")
        out = self.path.read_text(encoding="utf-8")
        self.assertIn("a \u2014 b", out)
        self.assertEqual(json.loads(out), {"note": "a \u2014 b"})


class HookMatching(SettingsBase):
    def test_lookalikes_are_not_trims_hooks(self):
        for cmd in ("python C:/proj/marshmallow-app/test_harness.py", "python /x/my_harness.py",
                    "python /x/mallow/my_harness.py", "python /home/x/marshmallow/harness.py"):
            self.assertFalse(C.is_trims_hook({"type": "command", "command": cmd}), cmd)
        for cmd in (r"python C:\Users\X\Mallow-Claude-Helper\harness.py", 'python "/x/mallow-main/harness.py"'):
            self.assertTrue(C.is_trims_hook({"type": "command", "command": cmd}), cmd)

    def test_odd_shapes_are_left_alone(self):
        for data in ({"hooks": {"PreToolUse": [{"hooks": 5}]}},
                     {"hooks": {"PreToolUse": [OLD_HOOK, {"hooks": {"a": 1}}]}}):
            text = json.dumps(data)
            self.write(text)
            self.assertEqual(C.remove_trims_hook(), ("unreadable", None))
            self.assertEqual(self.path.read_text(encoding="utf-8"), text)

    def test_a_change_that_raises_writes_nothing(self):
        self.write('{"a": 1}')

        def bad(d):
            raise TypeError("x")
        ok, _msg, backup = C.edit_settings(bad)
        self.assertFalse(ok)
        self.assertEqual(self.path.read_text(encoding="utf-8"), '{"a": 1}')

    def test_backup_is_byte_exact(self):
        raw = b"\xef\xbb\xbf" + json.dumps({"model": "x", "hooks": {"PreToolUse": [OLD_HOOK]}}, indent=2).replace("\n", "\r\n").encode()
        self.path.write_bytes(raw)
        status, backup = C.remove_trims_hook()
        self.assertEqual(status, "removed")
        self.assertEqual(backup.read_bytes(), raw)

    def test_save_failure_is_failed_not_unreadable(self):
        from unittest import mock
        self.write({"hooks": {"PreToolUse": [OLD_HOOK]}})
        with mock.patch.object(C, "edit_settings", return_value=(False, "x", None)):
            self.assertEqual(C.remove_trims_hook(), ("failed", None))

    def test_exec_form_args_are_one_token_each(self):
        self.assertTrue(C.is_trims_hook({"command": "python",
                                         "args": ["C:/Users/X/My Docs/Mallow Helper/harness.py"]}))
        self.assertFalse(C.is_trims_hook({"command": "python C:/Users/X/My Docs/Mallow Helper/harness.py"}))
        self.assertTrue(C.is_trims_hook({"command": 'python "C:/Users/X/My Docs/Mallow Helper/harness.py"'}))
        self.assertFalse(C.is_trims_hook({"args": ["/x/notmallow/harness.py"]}))


class Symlinks(SettingsBase):
    def test_symlinked_settings_stay_a_link_and_the_target_is_cleaned(self):
        target = self.home / "dotfiles" / "claude-settings.json"
        target.parent.mkdir()
        raw = json.dumps({"model": "opus", "hooks": {"PreToolUse": [OLD_HOOK]}}).encode()
        target.write_bytes(raw)
        try:
            os.symlink(target, self.path)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are not permitted here")
        status, backup = C.remove_trims_hook()
        self.assertEqual(status, "removed")
        self.assertTrue(self.path.is_symlink())
        self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"model": "opus"})
        self.assertEqual(backup.read_bytes(), raw)


@unittest.skipUnless(os.name == "posix", "file modes are a POSIX thing")
class Permissions(SettingsBase):
    def mode(self, p):
        return stat.S_IMODE(p.stat().st_mode)

    def test_private_file_stays_private_and_so_does_its_backup(self):
        self.write({"env": {"TOKEN": "secret"}})
        os.chmod(self.path, 0o600)
        self.assertTrue(C.Switches().set("suggestions", True)[0])
        self.assertEqual(self.mode(self.path), 0o600)
        backups = list((self.home / ".mallow" / "backups").iterdir())
        self.assertEqual(len(backups), 1)
        self.assertEqual(self.mode(backups[0]), 0o600)
        self.assertEqual(self.mode(backups[0].parent), 0o700)

    def test_world_readable_file_keeps_its_mode(self):
        self.write({"model": "opus"})
        os.chmod(self.path, 0o644)
        self.assertTrue(C.Switches().set("suggestions", True)[0])
        self.assertEqual(self.mode(self.path), 0o644)

    def test_a_new_file_is_private(self):
        self.assertTrue(C.Switches().set("suggestions", True)[0])
        self.assertEqual(self.mode(self.path), 0o600)
