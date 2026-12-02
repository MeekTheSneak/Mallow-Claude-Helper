"""tools/demo.py: its fake sessions are valid plugin reports, its 50 alerts load, and its height-check rules."""
import importlib.util
import json
import subprocess
import sys
import unittest
from datetime import datetime, timezone

from helpers import ROOT, Sandbox

from mallow.history import HistoryIndex
from mallow.limits import LimitLog
from mallow.plugin_state import PluginSeen
from mallow.pricing import price_for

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


class TabScenarios(Sandbox):
    def _fixture(self):
        D.history_fixture(self.home, NOW)
        D.history_extras(self.home, NOW)
        idx = HistoryIndex(self.projects, index_path=self.home / "idx.json")
        idx.refresh()
        return idx

    def test_tab_scenarios_are_separate(self):
        self.assertEqual(D.TAB_SCENARIOS, ["history", "empty"])
        self.assertEqual(sorted(D.SCENARIOS), ["alerts", "eight", "needs-ok", "one", "three"])

    def test_history_fixture_prices_as_designed(self):
        idx = self._fixture()
        sessions = {a["id"]: a for a in idx.analyses()}
        self.assertEqual(len(sessions), 15)
        self.assertEqual({a["project"].rsplit("/", 1)[-1] for a in sessions.values()},
                         {"clip-hunter", "portfolio-site", "old-experiments"})
        unpriced = sorted(i for i, a in sessions.items() if a["unpriced"])
        self.assertEqual(unpriced, [f"h0{n}-old-experiments" for n in (1, 2, 3, 4)])
        priced = [f for a in sessions.values() for f in a["findings"] if f["usd"] is not None]
        self.assertGreaterEqual(len(priced), 5)
        # the Haiku 5.5 session: 4 calls, each over the 100,000-token tier
        h = sessions["h06-clip-hunter"]
        p = price_for("claude-haiku-5-5", 120_000)
        self.assertEqual(p.inp, 0.50)
        want = 4 * (5 * p.inp + 500 * p.cw5 + 120000 * p.cr + 400 * p.out) / 1e6
        self.assertAlmostEqual(h["usd"], want, places=5)
        mixed = sessions["h03-old-experiments"]
        self.assertTrue(mixed["unpriced"])
        self.assertIsNotNone(mixed["usd"])
        self.assertGreater(mixed["usd"], 0)
        for a in sessions.values():
            end = datetime.fromisoformat(a["end"])
            days = (datetime.fromtimestamp(NOW, timezone.utc) - end).total_seconds() / 86400
            self.assertTrue(0.9 <= days <= 85.1, (a["id"], days))
        self.assertTrue(all(any(f["kind"] == k for f in a["findings"]) for a, k in [
            (sessions["h01-clip-hunter"], "Heavy start"), (sessions["h02-clip-hunter"], "Cold cache"),
            (sessions["h03-clip-hunter"], "Big tool result"), (sessions["h04-clip-hunter"], "Re-read file"),
            (sessions["h01-portfolio-site"], "Long session"), (sessions["h02-portfolio-site"], "Subagent heavy")]))

    def test_history_fixture_limits_and_plugin(self):
        self._fixture()
        peaks = LimitLog(self.home / ".mallow" / "limits.jsonl", clock=lambda: NOW).daily_peaks("90", now=NOW)
        self.assertGreater(peaks["samples"], 0)
        run = best = 0
        for d in peaks["days"]:
            run = run + 1 if d["fiveHour"] is None and d["sevenDay"] is None else 0
            best = max(best, run)
        self.assertGreaterEqual(best, 5)
        seen = PluginSeen(self.home / ".mallow" / "plugin.json", clock=lambda: NOW)
        self.assertTrue(seen.installed())
        self.assertAlmostEqual(NOW - seen.last_seen(), 3 * 3600, delta=1)

    def test_empty_fixture_is_empty(self):
        D.prepare_home(self.home, "empty", NOW)
        self.assertFalse(list(self.projects.rglob("*.jsonl")))
        self.assertFalse((self.home / ".mallow" / "limits.jsonl").exists())
        self.assertFalse((self.home / ".mallow" / "plugin.json").exists())

    def test_bad_settings_flag_writes_an_unreadable_file(self):
        D.prepare_home(self.home, "history", NOW, bad_settings=True)
        raw = (self.home / ".claude" / "settings.json").read_text(encoding="utf-8")
        with self.assertRaises(ValueError):
            json.loads(raw)
        D.prepare_home(self.home / "other", "empty", NOW)
        self.assertFalse((self.home / "other" / ".claude" / "settings.json").exists())

    def test_real_scenario_requires_root(self):
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "demo.py"), "real"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("--root", r.stderr)

    def test_measure_history_runs_on_a_fixture(self):
        D.history_fixture(self.home, NOW)
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "measure_history.py"), "--root", str(self.projects)],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["sessions"], 15)
        for k in ("cold_seconds", "peak_mb", "files", "warm_seconds"):
            self.assertIn(k, out)


class TabMeasures(unittest.TestCase):
    TEXT = ("API-equivalent cost $12.40 claude-3-5-haiku-20241022 has no price. "
            "Last heard 3 hours ago. " + D.INSTALL_LINE)

    def row(self, name, tab, **kw):
        counts = {"findings": 0, "projects": 0, "sessionRows": 0, "chartPoints": 0, "chartEmpty": False,
                  "pluginState": None, "trimsRetry": False}
        text = ""
        if (name, tab) == ("history", "history"):
            counts.update(findings=5, projects=3, sessionRows=25, chartPoints=40)
            text = self.TEXT
        elif (name, tab) == ("empty", "history"):
            counts.update(chartEmpty=True)
            text = "No Claude Code sessions yet. Mallow reads them from here."
        elif (name, tab) == ("history", "settings"):
            counts.update(pluginState="installed")
            text = self.TEXT
        else:
            counts.update(pluginState="missing")
            text = self.TEXT
        row = dict(name=name, tab=tab, theme="day", vw=1240, vh=900, docW=1240, tabReady=True, tabText=text, counts=counts)
        for k, v in kw.items():
            if k in counts:
                counts[k] = v
            else:
                row[k] = v
        return row

    PAIRS = [("history", "history"), ("empty", "history"), ("history", "settings"), ("empty", "settings")]

    def test_check_tab_measures_good_and_bad(self):
        for name, tab in self.PAIRS:
            self.assertEqual(D.check_tab_measures([self.row(name, tab)]), [], (name, tab))
        cases = [
            (("history", "history"), dict(findings=4), "findings"),
            (("history", "history"), dict(projects=2), "projects"),
            (("history", "history"), dict(chartPoints=0), "chartPoints"),
            (("history", "history"), dict(docW=1300), "docW"),
            (("history", "history"), dict(tabText=TabMeasures.TEXT + " Thrift score"), "Thrift"),
            (("history", "history"), dict(tabText="API-equivalent cost $1"), "claude-3-5-haiku-20241022"),
            (("history", "history"), dict(tabReady=False), "tabReady"),
            (("empty", "history"), dict(chartEmpty=False), "chartEmpty"),
            (("history", "settings"), dict(pluginState="missing"), "pluginState"),
            (("history", "settings"), dict(trimsRetry=True), "trimsRetry"),
            (("empty", "settings"), dict(pluginState="live"), "pluginState"),
        ]
        for (name, tab), change, word in cases:
            out = "\n".join(D.check_tab_measures([self.row(name, tab, **change)]))
            self.assertIn(word, out, (name, tab, change))
