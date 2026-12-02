import json
import shutil
from pathlib import Path
from unittest import mock

from helpers import Sandbox

from mallow import migrate

HOOK = {"matcher": "Read|Bash", "hooks": [{"type": "command",
        "command": "C:/Users/X/Documents/Mallow/runtime/python/python.exe C:/Users/X/Documents/Mallow/harness.py"}]}


class Migrate(Sandbox):
    def setUp(self):
        super().setUp()
        self.settings = self.home / ".claude" / "settings.json"
        self.state = self.home / ".mallow"
        self.state.mkdir()

    def old_files(self):
        (self.state / "harness-rules.json").write_text("{}", encoding="utf-8")
        (self.state / "harness-rules.before-pause.json").write_text("{}", encoding="utf-8")
        (self.state / "harness-log.jsonl").write_text('{"kind": "read"}\n', encoding="utf-8")
        (self.state / "out").mkdir()
        (self.state / "out" / "1-npm-test.log").write_text("log", encoding="utf-8")

    def test_full_cleanup_once_with_a_notice(self):
        self.settings.write_text(json.dumps({"model": "opus", "hooks": {"PreToolUse": [HOOK]}}), encoding="utf-8")
        self.old_files()
        migrate.run()
        self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")), {"model": "opus"})
        backups = self.state / "backups"
        for name in ("harness-rules.json", "harness-rules.before-pause.json", "harness-log.jsonl"):
            self.assertTrue((backups / name).exists(), name)
            self.assertFalse((self.state / name).exists(), name)
        self.assertFalse((self.state / "out").exists())
        notes = migrate.notices()
        self.assertEqual(len(notes), 1)
        self.assertIn("removed his old trims hook", notes[0]["text"])
        self.settings.write_text(json.dumps({"hooks": {"PreToolUse": [HOOK]}}), encoding="utf-8")
        migrate.run()                                            # never runs twice
        self.assertIn("harness.py", self.settings.read_text(encoding="utf-8"))
        migrate.ack(notes[0]["id"])
        self.assertEqual(migrate.notices(), [])

    def test_hook_already_gone_but_old_files_moved(self):
        self.settings.write_text('{"model": "opus"}', encoding="utf-8")
        self.old_files()
        migrate.run()
        self.assertEqual(self.settings.read_text(encoding="utf-8"), '{"model": "opus"}')
        self.assertIn("wasn't in your Claude Code settings", migrate.notices()[0]["text"])

    def test_fresh_install_has_no_notice(self):
        migrate.run()
        self.assertEqual(migrate.notices(), [])
        self.assertIn(migrate.TRIMS, json.loads((self.state / "migrations.json").read_text(encoding="utf-8")))

    def test_unreadable_settings_change_nothing_and_say_so(self):
        self.settings.write_text("{nope", encoding="utf-8")
        migrate.run()
        self.assertEqual(self.settings.read_text(encoding="utf-8"), "{nope")
        self.assertIn("couldn't read", migrate.notices()[0]["text"])

    def test_hook_that_stays_keeps_the_trims_files_where_they_are(self):
        from unittest import mock
        names = ("harness-rules.json", "harness-rules.before-pause.json", "harness-log.jsonl")
        for how in ("unreadable", "failed"):
            with self.subTest(how):
                shutil.rmtree(self.state, ignore_errors=True)
                self.state.mkdir()
                self.old_files()
                if how == "unreadable":
                    self.settings.write_text("{nope", encoding="utf-8")
                    migrate.run()
                else:
                    self.settings.write_text(json.dumps({"hooks": {"PreToolUse": [HOOK]}}), encoding="utf-8")
                    with mock.patch("mallow.claude_settings.edit_settings", return_value=(False, "x", None)):
                        migrate.run()
                for name in names:
                    self.assertTrue((self.state / name).exists(), name)
                self.assertTrue((self.state / "out" / "1-npm-test.log").exists())
                self.assertFalse((self.state / "backups").exists())
                self.assertEqual(len(migrate.notices()), 1)

    def test_odd_hooks_do_not_crash(self):
        self.settings.write_text('{"hooks": {"PreToolUse": [{"hooks": 5}]}}', encoding="utf-8")
        migrate.run()
        self.assertIn("couldn't read", migrate.notices()[0]["text"])

    def test_save_failure_notice(self):
        from unittest import mock
        self.settings.write_text(json.dumps({"hooks": {"PreToolUse": [HOOK]}}), encoding="utf-8")
        with mock.patch("mallow.claude_settings.edit_settings", return_value=(False, "x", None)):
            migrate.run()
        self.assertIn("couldn't save", migrate.notices()[0]["text"])


class Retry(Sandbox):
    def setUp(self):
        super().setUp()
        self.settings = self.home / ".claude" / "settings.json"
        self.state = self.home / ".mallow"
        self.state.mkdir()

    def good(self):
        self.settings.write_text(json.dumps({"model": "opus", "hooks": {"PreToolUse": [HOOK]}}), encoding="utf-8")

    def test_unreadable_settings_need_retry(self):
        self.settings.write_text("{bad", encoding="utf-8")
        migrate.run()
        st = migrate.trims_status()
        self.assertTrue(st["needsRetry"])
        self.assertEqual(st["status"], "unreadable")
        self.assertNotIn("{bad", json.dumps(st))

    def test_retry_after_fixing_the_file(self):
        self.settings.write_text("{bad", encoding="utf-8")
        migrate.run()
        migrate.ack(migrate.notices()[0]["id"])
        self.assertEqual(migrate.notices(), [])
        self.good()
        st = migrate.retry_trims()
        self.assertEqual(st["status"], "removed")
        self.assertFalse(st["needsRetry"])
        self.assertEqual(len(migrate.notices()), 1)
        self.assertTrue(Path(st["backup"]).exists())

    def test_retry_does_nothing_when_not_needed(self):
        self.good()
        migrate.run()
        before = self.settings.stat().st_mtime_ns
        st = migrate.retry_trims()
        self.assertEqual(st["status"], "removed")
        self.assertEqual(self.settings.stat().st_mtime_ns, before)

    def test_failed_status_also_retries(self):
        with mock.patch("mallow.claude_settings.remove_trims_hook", return_value=("failed", None)):
            migrate.run()
        self.assertTrue(migrate.trims_status()["needsRetry"])
        with mock.patch("mallow.claude_settings.remove_trims_hook", return_value=("absent", None)):
            st = migrate.retry_trims()
        self.assertEqual(st["status"], "absent")
        self.assertFalse(st["needsRetry"])
