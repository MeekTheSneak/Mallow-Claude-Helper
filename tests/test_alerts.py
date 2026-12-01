import json
import unittest

from helpers import Sandbox

from mallow import alerts


class Rules(unittest.TestCase):
    def test_same_failure_three_times(self):
        w = alerts.StuckWatch()
        self.assertIsNone(w.push("Bash", "run npm test", True))
        self.assertIsNone(w.push("Bash", "run npm test", True))
        title, detail = w.push("Bash", "run npm test", True)
        self.assertIn("same error", title)
        self.assertIn("run npm test", detail)
        self.assertIsNone(w.push("Bash", "run npm test", True))     # a new stretch starts counting again

    def test_five_of_six_failures(self):
        w = alerts.StuckWatch()
        got = [w.push("Bash", f"run step {i}", i != 2) is not None for i in range(6)]
        self.assertEqual(got, [False, False, False, False, False, True])

    def test_successes_break_the_run(self):
        w = alerts.StuckWatch()
        for failed in (True, True, False, True, True):
            self.assertIsNone(w.push("Bash", "run x", failed))

    def test_big_result_threshold(self):
        self.assertIsNone(alerts.big_result("Read x", 19_999))
        self.assertIsNone(alerts.big_result("Read x", 20_000))
        self.assertIn("20,001", alerts.big_result("Read x", 20_001)[1])

    def test_context_alert_once_per_crossing(self):
        w = alerts.ContextWatch()
        self.assertIsNone(w.check(150_000, 200_000))
        self.assertIsNotNone(w.check(170_000, 200_000))
        self.assertIsNone(w.check(190_000, 200_000))
        self.assertIsNone(w.check(100_000, 200_000))                 # below 60%: armed again
        self.assertIsNotNone(w.check(165_000, 200_000))
        self.assertIsNone(w.check(5, 0))


class Book(Sandbox):
    def setUp(self):
        super().setUp()
        self.now = 1_000_000.0
        self.path = self.home / ".mallow" / "state.json"

    def book(self):
        return alerts.AlertBook(self.path, clock=lambda: self.now)

    def test_add_dedupes_and_lists_newest_first(self):
        b = self.book()
        first = b.add("s1", "stuck", "T", "D1")
        self.assertIsNone(b.add("s1", "stuck", "T", "D1"))
        self.now += 1
        b.add("s1", "big_result", "T", "D2")
        self.assertEqual([a["detail"] for a in b.for_session("s1")], ["D2", "D1"])
        self.assertEqual(first["session"], "s1")
        self.assertEqual(b.for_session("s2"), [])

    def test_dismiss_one_and_all(self):
        b = self.book()
        a = b.add("s1", "stuck", "T", "D1")
        b.add("s2", "stuck", "T", "D2")
        b.dismiss(a["id"])
        self.assertEqual(b.for_session("s1"), [])
        b.dismiss("*")
        self.assertEqual(b.for_session("s2"), [])

    def test_session_end_clears_its_alerts(self):
        b = self.book()
        b.add("s1", "stuck", "T", "D1")
        b.add("s2", "stuck", "T", "D2")
        b.end_session("s1")
        self.assertEqual(b.for_session("s1"), [])
        self.assertEqual(len(b.for_session("s2")), 1)

    def test_alerts_expire_after_12_hours_and_survive_a_restart_until_then(self):
        b = self.book()
        b.add("s1", "stuck", "T", "D1")
        self.now += 11 * 3600
        self.assertEqual(len(self.book().for_session("s1")), 1)      # reloaded from disk
        self.now += 2 * 3600
        self.assertEqual(self.book().for_session("s1"), [])
        b.prune()
        self.assertEqual(b.for_session("s1"), [])

    def test_at_most_ten_kept_per_session(self):
        b = self.book()
        for i in range(12):
            b.add("s1", "stuck", "T", f"D{i}")
        details = [a["detail"] for a in b.for_session("s1")]
        self.assertEqual(len(details), 10)
        self.assertNotIn("D0", details)

    def test_old_1_0_state_file_is_ignored(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps({"incidents": [{"id": "x", "kind": "reread", "title": "t", "detail": "d"}],
                                         "acked": ["y"]}), encoding="utf-8")
        self.assertEqual(self.book().items, [])

    def test_corrupt_state_file_never_stops_start_up(self):
        self.path.parent.mkdir(parents=True)
        good = {"id": "g", "session": "s1", "kind": "stuck", "title": "T", "detail": "D", "at": self.now}
        junk = [{"id": "a", "session": "s", "kind": "k", "title": "t", "detail": "d", "at": "soon"},
                {"id": "b", "session": "s", "at": self.now},
                {"id": "c", "session": "s", "kind": "k", "title": "t", "detail": "d", "at": float("inf")},
                "text", 5, None, good]
        self.path.write_text(json.dumps({"alerts": junk}), encoding="utf-8")
        b = self.book()
        self.assertEqual([a["id"] for a in b.items], ["g"])
        self.assertIsNotNone(b.add("s1", "big_result", "T", "D2"))
        for text in ("[1, 2]", '{"alerts": "no"}', "not json"):
            self.path.write_text(text, encoding="utf-8")
            self.assertEqual(self.book().items, [])
