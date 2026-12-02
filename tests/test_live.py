import contextlib
import io
import json
import os
import time
from datetime import datetime, timedelta, timezone
from unittest import mock

from helpers import Sandbox, Transcript

from mallow.alerts import AlertBook
from mallow.transcripts import parse_ts, role_for
from mallow.live import TURN_END_HOLD_SECONDS, Watcher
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

    def _clocked(self):
        clock = [self.now]
        reports = PluginReports(clock=lambda: clock[0])
        return clock, reports, Watcher(self.projects, self.alerts, reports, start=self.now - 3600)

    def test_records_carry_when_the_session_was_first_seen(self):
        t = self.t()
        first = t.prompt("go")
        t.tool("Bash", {"command": "make"})
        t.write(self.projects / "-w" / "s1.jsonl")
        self.w.scan(self.now)
        self.assertEqual(self.rec()["firstSeen"], parse_ts(first["timestamp"]).timestamp())

    def test_a_plugin_only_session_is_first_seen_when_first_listed(self):
        self.reports.accept(report("p1", "working"))
        self.assertEqual(self.rec("p1")["firstSeen"], self.now)
        self.assertEqual(self.rec("p1", now=self.now + 100)["firstSeen"], self.now)

    def test_state_changes_are_events_for_the_page_and_the_listeners(self):
        clock, reports, w = self._clocked()
        heard = []
        w.listeners.append(heard.extend)
        reports.accept(report("s1", "working", cwd="C:\\work\\clip-hunter"))
        w.scan(clock[0])
        self.assertEqual([e for e in w.events if e["type"] in ("state", "ended")], [])   # the first scan only records
        reports.accept(report("s1", "needs_ok", cwd="C:\\work\\clip-hunter", waitReason="Bash wants approval"))
        w.scan(clock[0])
        ev = [e for e in w.events if e["type"] == "state"]
        self.assertEqual([(e["session"], e["from"], e["to"], e["project"], e["waitReason"]) for e in ev],
                         [("s1", "working", "needs_ok", "clip-hunter", "Bash wants approval")])
        self.assertEqual(heard, ev)
        self.assertEqual(w.snapshot(0, clock[0])["events"][-1]["to"], "needs_ok")

    def _mid_turn(self, clock, w):
        """A transcript session working on a tool call, already seen by one scan."""
        t = Transcript("s1", "/w/app", start=datetime.fromtimestamp(clock[0] - 120, timezone.utc))
        t.prompt("write it")
        tid = t.tool("Write", {"file_path": "a.py", "content": "x"})
        path = t.write(self.projects / "-w" / "s1.jsonl")
        w.scan(clock[0])
        return t, tid, path

    def _your_turn_events(self, w):
        return [e for e in w.events if e["type"] == "state" and e["to"] == "your_turn"]

    def test_a_short_pause_in_a_transcript_session_is_not_a_turn_end(self):
        clock, reports, w = self._clocked()
        t, tid, path = self._mid_turn(clock, w)
        t.result(tid)
        t.reply("Now I'll write the file.", stop=None)
        t.write(path)
        clock[0] += 1
        w.scan(clock[0])                                  # quiet for more than 6 s: the page-level record says your turn
        self.assertEqual(next(r for r in w.records(clock[0]) if r["id"] == "s1")["state"], "your_turn")
        self.assertEqual(self._your_turn_events(w), [])
        t.tool("Write", {"file_path": "b.py", "content": "y"})   # the tool call lands 10 s later
        t.write(path)
        clock[0] += 10
        w.scan(clock[0])
        clock[0] += 30
        w.scan(clock[0])
        self.assertEqual([e for e in w.events if e["type"] == "state"], [])

    def test_a_real_turn_end_in_a_transcript_session_is_reported_after_the_hold(self):
        clock, reports, w = self._clocked()
        heard = []
        w.listeners.append(heard.extend)
        t, tid, path = self._mid_turn(clock, w)
        t.result(tid)
        t.reply("All done.", stop=None)
        t.write(path)
        clock[0] += 1
        w.scan(clock[0])
        clock[0] += TURN_END_HOLD_SECONDS - 2
        w.scan(clock[0])
        self.assertEqual(self._your_turn_events(w), [])
        clock[0] += 3
        w.scan(clock[0])
        ev = self._your_turn_events(w)
        self.assertEqual([(e["from"], e["to"]) for e in ev], [("working", "your_turn")])
        self.assertEqual(heard, ev)
        clock[0] += 60
        w.scan(clock[0])
        self.assertEqual(len(self._your_turn_events(w)), 1)

    def test_a_plugin_session_is_not_held(self):
        clock, reports, w = self._clocked()
        reports.accept(report("p1", "working"))
        w.scan(clock[0])
        reports.accept(report("p1", "your_turn"))
        w.scan(clock[0])
        self.assertEqual([(e["from"], e["to"]) for e in self._your_turn_events(w)], [("working", "your_turn")])

    def test_a_session_that_arrives_later_comes_from_nothing(self):
        clock, reports, w = self._clocked()
        w.scan(clock[0])
        reports.accept(report("s9", "working"))
        w.scan(clock[0])
        self.assertEqual([(e["session"], e["from"], e["to"]) for e in w.events if e["type"] == "state"],
                         [("s9", None, "working")])

    def test_a_session_that_ends_is_an_ended_event(self):
        clock, reports, w = self._clocked()
        reports.accept(report("s1", "your_turn"))
        reports.accept(report("s2", "working"))
        w.scan(clock[0])
        reports.accept(report("s1", "ended"))
        w.scan(clock[0])
        self.assertEqual([(e["session"], e["from"], e["project"]) for e in w.events if e["type"] == "ended"],
                         [("s1", "your_turn", "app")])

    def test_a_listener_that_fails_is_logged_once_and_scans_go_on(self):
        clock, reports, w = self._clocked()
        w.listeners.append(lambda events: 1 / 0)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            for state in ("working", "your_turn", "working"):
                reports.accept(report("s1", state))
                w.scan(clock[0])
        self.assertEqual(err.getvalue().count("state listener"), 1)
        self.assertEqual(len([e for e in w.events if e["type"] == "state"]), 2)

    def test_first_seen_is_forgotten_six_hours_after_the_session_left(self):
        clock, reports, w = self._clocked()
        reports.accept(report("s1", "working"))
        w.scan(clock[0])
        self.assertIn("s1", w.first_seen)
        reports.accept(report("s1", "ended"))
        clock[0] += 7 * 3600
        w.scan(clock[0])
        self.assertNotIn("s1", w.first_seen)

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

    def test_transcript_only_session_gets_no_context_alert_from_a_guessed_window(self):
        t = self.t()
        t.prompt("go")
        t.reply("ok", usage=t.usage(inp=5, cw=1000, cr=169_000))
        t.write(self.projects / "-w" / "s1.jsonl")
        self.w.scan(self.now)
        r = self.rec()
        self.assertEqual((r["source"], r["ctx"]), ("transcript", 170_005))
        self.assertEqual(r["alerts"], [])

    def test_transcript_over_200k_is_known_to_be_a_1m_window(self):
        t = self.t()
        t.prompt("go")
        t.reply("ok", usage=t.usage(inp=5, cw=1000, cr=849_000))
        t.write(self.projects / "-w" / "s1.jsonl")
        self.w.scan(self.now)
        r = self.rec()
        self.assertEqual(r["ctxWindow"], 1_000_000)
        self.assertEqual([a["kind"] for a in r["alerts"]], ["context"])      # 85% of a known 1M window

    def test_record_is_keyed_by_the_file_not_by_copied_lines(self):
        old = Transcript("old-id", "/w/app", start=datetime.now(timezone.utc) - timedelta(minutes=3))
        old.prompt("copied from the session this one resumed")
        old.reply("ok")
        old.write(self.projects / "-w" / "new-id.jsonl")
        t = self.t("new-id")
        t.prompt("go")
        t.tool("Agent", {"description": "find it", "subagent_type": "Explore"})
        t.write(self.projects / "-w" / "new-id.jsonl")
        sub = Transcript("new-id", "/w/app", start=datetime.now(timezone.utc) - timedelta(seconds=90))
        sub.prompt("find it")
        sub.tool("Grep", {"pattern": "parse"})
        sub.write(self.projects / "-w" / "new-id" / "subagents" / "agent-1.jsonl")
        self.w.scan(self.now)
        ids = [r["id"] for r in self.w.records(self.now)]
        self.assertEqual(ids, ["new-id"])
        self.assertEqual(len(self.rec("new-id")["subagents"]), 1)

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

    def test_snapshot_is_records_events_and_limits(self):
        t = self.t()
        t.prompt("fix it")
        for _ in range(3):
            t.result(t.tool("Bash", {"command": "cargo build"}), content="error", is_error=True)
        t.write(self.projects / "-w" / "s1.jsonl")
        self.w.scan(self.now)
        snap = self.w.snapshot(0, self.now)
        self.assertEqual(sorted(snap), ["events", "limits", "now", "records", "seq"])
        self.assertEqual([(r["id"], r["state"], r["alertCount"]) for r in snap["records"]], [("s1", "working", 1)])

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

    def _sub(self, name, prompt, meta=None, finish=False, secs=90):
        sub = Transcript("s1", "/w/app", start=datetime.now(timezone.utc) - timedelta(seconds=secs))
        sub.prompt(prompt)
        if finish:
            sub.result(sub.tool("SubagentHandback", {"message": "done"}), content="ok")
        path = self.projects / "-w" / "s1" / "subagents" / f"{name}.jsonl"
        sub.write(path)
        if meta is not None:
            path.with_suffix(".meta.json").write_text(json.dumps(meta), encoding="utf-8")

    def _main(self, n=1):
        main = self.t()
        main.prompt("go")
        tids = [main.tool("Agent", {"description": f"launch {i}", "subagent_type": "general-purpose"}) for i in range(n)]
        main.write(self.projects / "-w" / "s1.jsonl")
        return tids

    def test_finished_subagent_with_meta_is_not_listed(self):
        (t1,) = self._main()
        self._sub("agent-a", "review", {"agentType": "general-purpose", "description": "Review it",
                                         "toolUseId": t1, "finished": True}, finish=True)
        self.w.scan(self.now)
        self.assertEqual(self.rec()["subagents"], [])

    def test_running_subagents_use_their_own_meta(self):
        t1, t2 = self._main(2)
        self._sub("agent-a", "one", {"agentType": "general-purpose", "description": "first", "toolUseId": t1}, secs=100)
        self._sub("agent-b", "two", {"agentType": "Explore", "description": "second", "toolUseId": t2}, secs=50)
        self.w.scan(self.now)
        got = sorted((s["label"], s["role"], s["type"]) for s in self.rec()["subagents"])
        self.assertEqual(got, [("first", role_for("general-purpose"), "general-purpose"), ("second", "explore", "Explore")])

    def test_meta_flip_to_finished_is_noticed(self):
        (t1,) = self._main()
        self._sub("agent-a", "one", {"agentType": "Explore", "description": "first", "toolUseId": t1})
        self.w.scan(self.now)
        self.assertEqual(len(self.rec()["subagents"]), 1)
        mp = self.projects / "-w" / "s1" / "subagents" / "agent-a.meta.json"
        mp.write_text(json.dumps({"agentType": "Explore", "description": "first", "toolUseId": t1, "finished": True}),
                      encoding="utf-8")
        os.utime(mp, (self.now + 5, self.now + 5))
        self.w.scan(self.now)
        self.assertEqual(self.rec()["subagents"], [])

    def test_unreadable_meta_means_no_meta(self):
        self._main()
        self._sub("agent-a", "one")
        (self.projects / "-w" / "s1" / "subagents" / "agent-a.meta.json").write_text("{nope", encoding="utf-8")
        self.w.scan(self.now)
        self.assertEqual(len(self.rec()["subagents"]), 1)

    def test_plugin_subagent_ids_stay_apart(self):
        subs = [{"id": "toolu_01ABCDEFGH1", "type": "Explore", "label": "one"},
                {"id": "toolu_01ABCDEFGH2", "type": "Explore", "label": "two"}]
        self.reports.accept(report("s1", "working", subagents=subs))
        ids = [a["id"] for a in self.rec()["subagents"]]
        self.assertEqual(len(set(ids)), 2)
        self.assertTrue(all(len(i) == 10 for i in ids))

    def test_a_report_without_a_window_keeps_the_transcripts_known_window(self):
        t = self.t()
        t.prompt("go")
        t.reply("ok", usage=t.usage(inp=5, cw=1000, cr=849_000))
        t.write(self.projects / "-w" / "s1.jsonl")
        self.reports.accept(report("s1", "your_turn"))            # no context in the report
        self.w.scan(self.now)
        r = self.rec()
        self.assertEqual((r["source"], r["ctxWindow"], r["ctxKnown"]), ("plugin", 1_000_000, True))
        self.assertEqual([a["kind"] for a in r["alerts"]], ["context"])

    def test_ended_is_seen_even_after_the_watcher_stalls(self):
        clock = [self.now]
        reports = PluginReports(clock=lambda: clock[0])
        w = Watcher(self.projects, self.alerts, reports, start=self.now - 3600)
        t = self.t()
        t.prompt("fix it")
        for _ in range(3):
            t.result(t.tool("Bash", {"command": "cargo build"}), content="error", is_error=True)
        t.write(self.projects / "-w" / "s1.jsonl")
        w.scan(clock[0])
        self.assertTrue(self.alerts.for_session("s1"))
        reports.accept(report("s1", "ended"))
        clock[0] += 60                                           # no scan for a minute: the report is stale
        w.scan(clock[0])
        self.assertEqual(self.alerts.for_session("s1"), [])
        self.assertIsNone(next((r for r in w.records(clock[0]) if r["id"] == "s1"), None))

    def test_bad_lines_are_logged_once_per_kind(self):
        path = self.projects / "-w" / "s1.jsonl"
        path.parent.mkdir(parents=True)
        path.write_text("not json\nnot json either\n", encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.w.scan(self.now)
        self.assertEqual(err.getvalue().count("skipped a transcript line"), 1)
        self.assertIn("s1.jsonl", err.getvalue())

    def test_a_record_that_fails_is_logged_once(self):
        t = self.t()
        t.prompt("go")
        t.write(self.projects / "-w" / "s1.jsonl")
        self.w.scan(self.now)
        err = io.StringIO()
        with mock.patch.object(Watcher, "_from_transcript", side_effect=RuntimeError("boom")), \
                contextlib.redirect_stderr(err):
            self.w.records(self.now)
            self.w.records(self.now)
        self.assertEqual(err.getvalue().count("skipped a session record"), 1)
        self.assertIn("s1", err.getvalue())
