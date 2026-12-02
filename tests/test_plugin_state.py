import contextlib
import io
import json
import unittest

from helpers import Sandbox
from mallow import plugin_state as P


def body(**kw):
    b = {"v": 1, "session": "s1", "state": "working", "cwd": "/w/app", "title": "Fix login",
         "activity": "running npm test", "activityKind": "bash", "model": "claude-opus-5-5",
         "context": {"tokens": 120000, "window": 1000000, "percent": 12},
         "cache": {"lastTurnEnd": 1796140000000, "ttlSeconds": 3600, "hitRate": 0.94},
         "limits": [{"kind": "five_hour", "percent": 23, "resetsAt": "2026-12-01T20:00:00Z"}],
         "subagents": [{"id": "toolu_1", "type": "Explore", "label": "find the parser"}], "sent": 1}
    b.update(kw)
    return b


class Validate(unittest.TestCase):
    def test_good_report(self):
        r, err = P.validate(body())
        self.assertEqual(err, None)
        self.assertEqual(r["state"], "working")
        self.assertEqual(r["context"], {"tokens": 120000, "window": 1000000, "percent": 12})
        self.assertEqual(r["subagents"], [{"id": "toolu_1", "type": "Explore", "label": "find the parser"}])
        self.assertEqual(r["activityKind"], "bash")

    def test_refuses_missing_or_wrong_basics(self):
        for bad in ({}, body(v=2), body(session=""), body(session=5), body(state="dancing"), [1, 2]):
            r, err = P.validate(bad)
            self.assertIsNone(r)
            self.assertTrue(err)

    def test_cleans_odd_fields(self):
        r, _ = P.validate(body(title="x" * 999, context="lots", limits=[{"kind": "seven_day", "percent": 140},
                                                                     {"kind": "five_hour", "percent": "high"}],
                               subagents="many", evil={"a": 1}, cache={"ttlSeconds": True}))
        self.assertEqual(len(r["title"]), 200)
        self.assertEqual(r["context"], {"tokens": 0, "window": 0, "percent": None})
        self.assertEqual(r["limits"], [{"kind": "seven_day", "percent": 100.0, "resetsAt": None}])
        self.assertEqual(r["subagents"], [])
        self.assertNotIn("evil", r)
        self.assertEqual(r["cache"]["ttlSeconds"], 0)

    def test_hostile_numbers_never_raise_and_stay_valid_json(self):
        huge = 10 ** 400
        for bad in (body(context={"tokens": float("inf"), "window": float("nan")}),
                    body(costUsd=float("nan")),
                    body(limits=[{"kind": "five_hour", "percent": huge}]),
                    body(cache={"lastTurnEnd": float("inf"), "ttlSeconds": huge, "hitRate": float("nan")}),
                    body(context={"tokens": huge, "window": -5}),
                    body(sent=float("inf"))):
            r, err = P.validate(bad)
            if r is not None:
                json.dumps(r, allow_nan=False)
        r, _ = P.validate(body(context={"tokens": float("inf")}, costUsd=float("nan"),
                               cache={"lastTurnEnd": float("inf"), "ttlSeconds": 10 ** 9}))
        self.assertEqual(r["context"]["tokens"], 0)
        self.assertIsNone(r["costUsd"])
        self.assertIsNone(r["cache"]["lastTurnEnd"])
        self.assertEqual(r["cache"]["ttlSeconds"], 86400)
        r, _ = P.validate(body(limits=[{"kind": "five_hour", "percent": 10 ** 400}]))
        self.assertEqual(r["limits"], [])
        r, _ = P.validate(body(context={"tokens": 10 ** 20}))
        self.assertEqual(r["context"]["tokens"], 10 ** 9)

    def test_never_raises_on_anything(self):
        for junk in (None, 5, "x", [], {"v": 1, "session": "s", "state": "working", "subagents": [{"id": 5}],
                                         "limits": [None, {"kind": "k", "percent": [1]}]}):
            r, err = P.validate(junk)
            self.assertTrue(isinstance(r, dict) if err is None or err == "" else (r is None and isinstance(err, str)))


class Store(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        self.store = P.PluginReports(clock=lambda: self.now)

    def test_fresh_reports_and_staleness(self):
        self.assertEqual(self.store.accept(body()), (True, ""))
        self.assertIn("s1", self.store.fresh())
        self.now += 46
        self.assertEqual(self.store.fresh(), {})

    def test_changed_only_moves_when_state_or_activity_changes(self):
        self.store.accept(body())
        self.now += 15
        self.store.accept(body())                                   # heartbeat
        self.assertEqual(self.store.fresh()["s1"]["changed"], 1000.0)
        self.assertEqual(self.store.fresh()["s1"]["received"], 1015.0)
        self.now += 5
        self.store.accept(body(state="needs_ok", waitReason="Bash wants approval"))
        self.assertEqual(self.store.fresh()["s1"]["changed"], 1020.0)

    def test_latest_limits_come_from_the_newest_report(self):
        self.store.accept(body(session="a", limits=[{"kind": "five_hour", "percent": 10}]))
        self.now += 1
        self.store.accept(body(session="b", limits=[{"kind": "five_hour", "percent": 30}]))
        self.assertEqual(self.store.latest_limits()[0]["percent"], 30.0)

    def test_rejects_bad_reports(self):
        ok, err = self.store.accept(body(state="nope"))
        self.assertFalse(ok)
        self.assertEqual(self.store.fresh(), {})

    def test_a_late_older_report_is_ignored(self):
        self.store.accept(body(state="needs_ok", sent=2000))
        self.now += 1
        self.assertEqual(self.store.accept(body(state="working", sent=1000)), (True, ""))
        self.assertEqual(self.store.fresh()["s1"]["state"], "needs_ok")
        self.store.accept(body(state="working", sent=3000))
        self.assertEqual(self.store.fresh()["s1"]["state"], "working")

    def test_reports_without_a_sent_time_go_by_arrival(self):
        self.store.accept(body(state="needs_ok", sent=None))
        self.store.accept(body(state="working", sent=None))
        self.assertEqual(self.store.fresh()["s1"]["state"], "working")

    def test_sessions_kept_are_capped(self):
        for i in range(P.MAX_SESSIONS + 5):
            self.store.accept(body(session=f"s{i}"))
            self.now += 0.01
        kept = self.store.recent()
        self.assertEqual(len(kept), P.MAX_SESSIONS)
        self.assertNotIn("s0", kept)
        self.assertIn(f"s{P.MAX_SESSIONS + 4}", kept)

    def test_recent_keeps_stale_reports(self):
        self.store.accept(body(state="ended"))
        self.now += 60
        self.assertEqual(self.store.fresh(), {})
        self.assertEqual(self.store.recent()["s1"]["state"], "ended")

    def test_only_a_slightly_older_report_is_a_late_arrival(self):
        self.store.accept(body(state="working", sent=10_000))
        self.store.accept(body(state="your_turn", sent=9_000))              # within 5 s: reordered
        self.assertEqual(self.store.fresh()["s1"]["state"], "working")
        self.store.accept(body(state="working", sent=100_000))
        self.store.accept(body(state="needs_ok", sent=1_000))               # 99 s earlier: a restart
        self.assertEqual(self.store.fresh()["s1"]["state"], "needs_ok")

    def test_a_kept_sent_far_in_the_future_blocks_nothing(self):
        self.store.accept(body(state="working", sent=1e15))
        self.store.accept(body(state="your_turn", sent=self.now * 1000))
        self.assertEqual(self.store.fresh()["s1"]["state"], "your_turn")

    def test_a_missing_sent_is_accepted(self):
        self.store.accept(body(state="working", sent=10_000))
        self.store.accept(body(state="your_turn", sent=None))
        self.assertEqual(self.store.fresh()["s1"]["state"], "your_turn")
        self.store.accept(body(state="needs_ok", sent=9_000))
        self.assertEqual(self.store.fresh()["s1"]["state"], "needs_ok")


class Listeners(unittest.TestCase):
    def test_listeners_see_accepted_reports_only(self):
        reports = P.PluginReports(clock=lambda: 1000.0)
        seen, later = [], []

        def boom(rep, now):
            raise RuntimeError("bad listener")
        reports.listeners += [boom, lambda rep, now: seen.append((rep["session"], now)),
                              lambda rep, now: later.append(rep["state"])]
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertTrue(reports.accept(body(sent=1000000))[0])
            self.assertFalse(reports.accept({"v": 1})[0])
            self.assertTrue(reports.accept(body(sent=999000))[0])        # late arrival: the kept report stays, no call
        self.assertEqual(seen, [("s1", 1000.0)])
        self.assertEqual(later, ["working"])


class Seen(Sandbox):
    def test_plugin_seen_throttles_and_persists(self):
        t = [1_000_000.0]
        seen = P.PluginSeen(clock=lambda: t[0])
        f = self.home / ".mallow" / "plugin.json"
        seen.touch()
        self.assertEqual(json.loads(f.read_text()), {"firstSeen": 1_000_000.0, "lastSeen": 1_000_000.0})
        t[0] += 30
        seen.touch()
        self.assertEqual(json.loads(f.read_text())["lastSeen"], 1_000_000.0)
        t[0] += 31
        seen.touch()
        self.assertEqual(json.loads(f.read_text()), {"firstSeen": 1_000_000.0, "lastSeen": 1_000_061.0})
        self.assertEqual(P.PluginSeen(clock=lambda: t[0]).last_seen(), 1_000_061.0)

    def test_installed_window(self):
        t = [1_000_000.0]
        seen = P.PluginSeen(clock=lambda: t[0])
        self.assertFalse(seen.installed())
        seen.touch()
        t[0] += 6 * 86400
        self.assertTrue(seen.installed(7))
        t[0] += 2 * 86400
        self.assertFalse(seen.installed(7))
        (self.home / ".mallow" / "plugin.json").write_text("{damaged", encoding="utf-8")
        t[0] = 1_000_000.0
        self.assertIsNone(seen.last_seen())
        self.assertFalse(seen.installed())
