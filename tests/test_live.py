import time
from datetime import datetime, timedelta, timezone

from helpers import Sandbox, Transcript

from mallow.alerts import AlertBook
from mallow.live import Watcher
from mallow.plugin_state import PluginReports


def report(sid, state, **kw):
    b = {"v": 1, "session": sid, "state": state, "cwd": "/w/app", "title": "From the plugin"}
    b.update(kw)
    return b


class Live(Sandbox):
    def setUp(self):
        super().setUp()
        self.now = time.time()
        self.alerts = AlertBook()
        self.reports = PluginReports()
        self.w = Watcher(self.projects, self.alerts, self.reports, start=self.now - 3600)

    def t(self, sid="s1"):
        return Transcript(sid, "/w/app", start=datetime.now(timezone.utc) - timedelta(minutes=2))

    def rec(self, sid="s1", now=None):
        return next((r for r in self.w.records(now or self.now) if r["id"] == sid), None)

    def test_working_while_a_tool_runs(self):
        t = self.t()
        t.prompt("run the tests")
        t.tool("Bash", {"command": "npm test"})
        t.write(self.projects / "-w" / "s1.jsonl")
        self.w.scan(self.now)
        r = self.rec()
        self.assertEqual((r["state"], r["status"], r["source"], r["estimated"]), ("working", "working", "transcript", True))
        self.assertEqual(r["activity"]["label"], "run npm test")

    def test_your_turn_lasts_30_minutes(self):
        t = self.t()
        t.prompt("hi")
        t.reply("done")
        t.write(self.projects / "-w" / "s1.jsonl")
        self.w.scan(self.now)
        self.assertEqual(self.rec()["state"], "your_turn")
        self.assertEqual(self.rec(now=self.now + 25 * 60)["state"], "your_turn")
        self.assertEqual(self.rec(now=self.now + 31 * 60)["state"], "idle")

    def test_same_failure_three_times_raises_one_alert(self):
        t = self.t()
        t.prompt("fix it")
        for _ in range(3):
            t.result(t.tool("Bash", {"command": "cargo build"}), content="error", is_error=True)
        t.write(self.projects / "-w" / "s1.jsonl")
        self.w.scan(self.now)
        r = self.rec()
        self.assertEqual([a["kind"] for a in r["alerts"]], ["stuck"])
        self.assertEqual(r["alertCount"], 1)

    def test_huge_result_alert(self):
        t = self.t()
        t.prompt("read it")
        t.result(t.tool("Read", {"file_path": "/w/app/big.log"}), content="x" * 90_000)
        t.write(self.projects / "-w" / "s1.jsonl")
        self.w.scan(self.now)
        self.assertEqual([a["kind"] for a in self.rec()["alerts"]], ["big_result"])

    def test_rereads_and_compactions_are_not_live_alerts(self):
        t = self.t()
        t.prompt("look")
        for _ in range(4):
            t.result(t.tool("Read", {"file_path": "/w/app/a.py"}))
        t.compact()
        t.write(self.projects / "-w" / "s1.jsonl")
        self.w.scan(self.now)
        self.assertEqual(self.rec()["alerts"], [])

    def test_old_events_raise_no_alerts(self):
        w = Watcher(self.projects, self.alerts, self.reports, start=self.now + 60)   # Mallow opened after these
        t = self.t()
        t.prompt("fix it")
        for _ in range(3):
            t.result(t.tool("Bash", {"command": "cargo build"}), content="error", is_error=True)
        t.write(self.projects / "-w" / "s1.jsonl")
        w.scan(self.now)
        self.assertEqual(self.alerts.for_session("s1"), [])

    def test_plugin_report_wins_and_is_exact(self):
        t = self.t()
        t.prompt("go")
        t.tool("Bash", {"command": "rm -rf build"})
        t.write(self.projects / "-w" / "s1.jsonl")
        self.reports.accept(report("s1", "needs_ok", waitReason="Bash wants approval"))
        self.w.scan(self.now)
        r = self.rec()
        self.assertEqual((r["state"], r["status"], r["source"], r["estimated"]), ("needs_ok", "working", "plugin", False))
        self.assertEqual(r["waitReason"], "Bash wants approval")
        self.assertTrue(r["quiet"])

    def test_plugin_only_session_appears(self):
        self.reports.accept(report("p9", "working", activity="editing app.py", activityKind="edit",
                                   context={"tokens": 5000, "window": 200000}))
        r = self.rec("p9")
        self.assertEqual(r["activity"], {"kind": "edit", "label": "editing app.py", "tool": ""})
        self.assertEqual(r["ctx"], 5000)

    def test_stale_report_falls_back_to_the_transcript(self):
        clock = [self.now]
        reports = PluginReports(clock=lambda: clock[0])
        w = Watcher(self.projects, self.alerts, reports, start=self.now - 3600)
        t = self.t()
        t.prompt("hi")
        t.reply("done")
        t.write(self.projects / "-w" / "s1.jsonl")
        reports.accept(report("s1", "needs_ok"))
        w.scan(self.now)
        clock[0] += 60
        r = next(r for r in w.records(self.now) if r["id"] == "s1")
        self.assertEqual((r["state"], r["source"]), ("your_turn", "transcript"))

    def test_ended_session_leaves_and_its_alerts_clear(self):
        t = self.t()
        t.prompt("fix it")
        for _ in range(3):
            t.result(t.tool("Bash", {"command": "cargo build"}), content="error", is_error=True)
        t.write(self.projects / "-w" / "s1.jsonl")
        self.w.scan(self.now)
        self.reports.accept(report("s1", "ended"))
        self.w.scan(self.now)
        self.assertIsNone(self.rec())
        self.assertEqual(self.alerts.for_session("s1"), [])

    def test_context_alert_from_a_plugin_report(self):
        self.reports.accept(report("s1", "your_turn", context={"tokens": 170000, "window": 200000}))
        self.w.scan(self.now)
        self.assertEqual([a["kind"] for a in self.rec()["alerts"]], ["context"])

    def test_subagents_of_a_session(self):
        main = self.t()
        main.prompt("find it")
        main.tool("Agent", {"description": "find the parser", "subagent_type": "Explore"})
        main.write(self.projects / "-w" / "s1.jsonl")
        sub = Transcript("s1", "/w/app", start=datetime.now(timezone.utc) - timedelta(seconds=90))
        sub.prompt("find the parser")
        sub.tool("Grep", {"pattern": "parse"})
        sub.write(self.projects / "-w" / "s1" / "subagents" / "agent-1.jsonl")
        self.w.scan(self.now)
        subs = self.rec()["subagents"]
        self.assertEqual(len(subs), 1)
        self.assertEqual((subs[0]["role"], subs[0]["label"]), ("explore", "search parse"))

    def test_snapshot_keeps_the_1_0_shape(self):
        t = self.t()
        t.prompt("fix it")
        for _ in range(3):
            t.result(t.tool("Bash", {"command": "cargo build"}), content="error", is_error=True)
        t.write(self.projects / "-w" / "s1.jsonl")
        self.w.scan(self.now)
        snap = self.w.snapshot(0, None, self.now)
        for key in ("now", "seq", "focus", "agents", "incidents", "events", "pinned", "sessions", "records", "limits"):
            self.assertIn(key, snap)
        self.assertEqual(snap["focus"]["id"], "s1")
        self.assertEqual(len(snap["incidents"]), 1)
        self.assertEqual(snap["sessions"][0]["state"], "working")

    def test_a_resumed_session_that_ends_again_stays_gone(self):
        clock = [self.now]
        reports = PluginReports(clock=lambda: clock[0])
        w = Watcher(self.projects, self.alerts, reports, start=self.now - 3600)
        path = self.projects / "-w" / "s1.jsonl"
        t = self.t()
        t.prompt("fix it")
        for _ in range(3):
            t.result(t.tool("Bash", {"command": "cargo build"}), content="error", is_error=True)
        t.write(path)
        w.scan(clock[0])
        reports.accept(report("s1", "ended"))
        w.scan(clock[0])
        self.assertIsNone(next((r for r in w.records(clock[0]) if r["id"] == "s1"), None))
        clock[0] += 120                                           # resumed: the transcript moves again
        t2 = Transcript("s1", "/w/app", start=datetime.fromtimestamp(clock[0] - 60, timezone.utc))
        t2.prompt("carry on")
        for _ in range(3):
            t2.result(t2.tool("Bash", {"command": "make"}), content="error", is_error=True)
        t2.write(path)
        w.scan(clock[0])
        self.assertTrue(self.alerts.for_session("s1"))
        reports.accept(report("s1", "ended"))
        w.scan(clock[0])
        self.assertEqual(self.alerts.for_session("s1"), [])
        self.assertNotIn("s1", w.ctx_watch)
        clock[0] += 120                                           # the second ended report goes stale
        w.scan(clock[0])
        self.assertIsNone(next((r for r in w.records(clock[0]) if r["id"] == "s1"), None))

    def test_your_turn_report_without_cache_info_goes_idle(self):
        clock = [self.now]
        reports = PluginReports(clock=lambda: clock[0])
        w = Watcher(self.projects, self.alerts, reports, start=self.now - 3600)
        reports.accept(report("s1", "your_turn"))
        clock[0] += 31 * 60
        reports.accept(report("s1", "your_turn"))                 # a heartbeat keeps it fresh
        r = next(r for r in w.records(clock[0]) if r["id"] == "s1")
        self.assertEqual(r["state"], "idle")
