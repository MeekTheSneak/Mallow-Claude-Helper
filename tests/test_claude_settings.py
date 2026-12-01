import json

from helpers import Sandbox

from mallow import claude_settings as C

OLD_HOOK = {"matcher": "Read|Bash", "hooks": [{"type": "command", "timeout": 10,
            "command": "C:/Users/X/Documents/Mallow/runtime/python/python.exe C:/Users/X/Documents/Mallow/harness.py"}]}


class Settings(Sandbox):
    def setUp(self):
        super().setUp()
        self.path = self.home / ".claude" / "settings.json"

    def write(self, data):
        self.path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")

    def read(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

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
