"""tools/demo.py: its fake sessions are valid plugin reports, its 50 alerts load, and its height-check rules."""
import importlib.util
import unittest

from helpers import ROOT

from mallow.alerts import AlertBook
from mallow.plugin_state import validate

_spec = importlib.util.spec_from_file_location("demo", ROOT / "tools" / "demo.py")
D = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(D)

NOW = 1_796_140_000.0


class Scenarios(unittest.TestCase):
    def test_the_spec_set(self):
        self.assertEqual(sorted(D.SCENARIOS), ["alerts", "eight", "needs-ok", "one", "three"])
        self.assertEqual(D.CHECK_ORDER, ["one", "three", "eight", "needs-ok", "alerts"])

    def test_reports_are_valid_and_distinct(self):
        for name in D.SCENARIOS:
            reps = D.scenario_reports(name, NOW * 1000, NOW * 1000)
            for rep in reps:
                clean, err = validate(rep)
                self.assertIsNone(err, (name, rep["session"]))
            self.assertEqual(len({r["session"] for r in reps}), len(reps))

    def test_eight_has_one_session_known_only_from_its_transcript(self):
        self.assertEqual(len(D.scenario_reports("eight", NOW * 1000, NOW * 1000)), 7)
        self.assertEqual(len(D.SCENARIOS["eight"]), 8)

    def test_three_has_a_cache_about_to_cool(self):
        rep = next(r for r in D.scenario_reports("three", NOW * 1000, NOW * 1000) if r["state"] == "your_turn")
        ttl = rep["cache"]["ttlSeconds"]
        left = rep["cache"]["lastTurnEnd"] / 1000 + ttl - NOW
        self.assertTrue(0 < left <= (300 if ttl > 600 else 60), left)

    def test_the_alerts_scenario_saves_50_alerts_the_app_will_load(self):
        items = D.scenario_alerts("alerts", NOW)
        self.assertEqual(len(items), 50)
        self.assertTrue(all(AlertBook._valid(a, NOW) for a in items))
        self.assertEqual(len({a["id"] for a in items}), 50)
        self.assertEqual({a["session"] for a in items}, {D.sid_for("alerts", i) for i in range(8)})
        self.assertEqual(D.scenario_alerts("three", NOW), [])


class HeightCheck(unittest.TestCase):
    GOOD = dict(name="three", theme="day", vw=1240, vh=900, docW=1240, docH=900, liveTop=84, liveH=804,
                liveBottom=888, roomH=378, rows=3, notes=1, hamsters=3, more="", summary="")

    def test_a_good_page_passes(self):
        self.assertEqual(D.check_measures([self.GOOD]), [])

    def test_each_broken_rule_is_named(self):
        bad = dict(self.GOOD, docH=1400, liveBottom=1300, roomH=500, rows=7, notes=4, hamsters=5)
        text = "\n".join(D.check_measures([bad]))
        for words in ("page scrolls", "runs past the window", "room is", "7 rows", "4 notes", "hamsters", "expected 3 rows"):
            self.assertIn(words, text)

    def test_the_live_tab_must_keep_its_height(self):
        eight = dict(self.GOOD, name="eight", rows=6, hamsters=6, more="Show 2 more", liveH=900)
        self.assertTrue(any("height changes" in m for m in D.check_measures([self.GOOD, eight])))

    def test_more_than_six_sessions_need_show_more(self):
        eight = dict(self.GOOD, name="eight", rows=6, hamsters=6, more="")
        self.assertTrue(any("Show 2 more" in m for m in D.check_measures([eight])))
