"""One odd transcript line must not stall History or break the live view."""
import contextlib
import io
import time
from datetime import datetime, timedelta, timezone

from helpers import Sandbox, Transcript

from mallow import history
from mallow.alerts import AlertBook
from mallow.live import Watcher
from mallow.plugin_state import PluginReports


def last(t):
    return t.lines[-1]


def content0(t):
    return last(t)["message"]["content"][0]


def case_ts_not_a_string(t):
    t.reply("x")
    last(t)["timestamp"] = 12345


def case_ts_without_zone(t):
    t.reply("x")
    last(t)["timestamp"] = "2026-12-01T10:00:00"


def case_usage_strings(t):
    t.reply("x", usage={"input_tokens": "5", "cache_read_input_tokens": "lots", "output_tokens": "1",
                        "cache_creation_input_tokens": "9"})


def case_usage_list(t):
    t.reply("x")
    last(t)["message"]["usage"] = [1, 2]


def case_usage_infinite_and_negative(t):
    t.reply("x", usage={"input_tokens": float("inf"), "cache_read_input_tokens": -5, "output_tokens": 1e400,
                        "cache_creation": {"ephemeral_5m_input_tokens": [3], "ephemeral_1h_input_tokens": {}}})


def case_message_id_dict(t):
    t.reply("x")
    last(t)["message"]["id"] = {"a": 1}


def case_request_id_list(t):
    t.reply("x")
    last(t)["requestId"] = ["r"]


def case_session_id_list(t):
    t.reply("x")
    last(t)["sessionId"] = ["a", "b"]


def case_model_not_a_string(t):
    t.reply("x")
    last(t)["message"]["model"] = {"name": "opus"}


def case_text_not_a_string(t):
    t.reply("x")
    content0(t)["text"] = ["a", "b"]
    t.prompt("y")
    last(t)["message"]["content"] = [{"type": "text", "text": 5}]


def case_tool_name_numeric(t):
    t.tool("Bash", {"command": "ls"})
    content0(t)["name"] = 7


def case_tool_name_list(t):
    t.tool("Bash", {"command": "ls"})
    content0(t)["name"] = ["Bash"]


def case_command_list(t):
    t.tool("Bash", {"command": ["ls", "-la"]})


def case_tool_id_dict(t):
    t.tool("Read", {"file_path": "/a.py"})
    content0(t)["id"] = {"x": 1}


def case_result_id_dict(t):
    t.result(t.tool("Read", {"file_path": "/a.py"}))
    last(t)["message"]["content"][0]["tool_use_id"] = {"x": 1}


def case_cwd_and_branch(t):
    t.reply("x")
    last(t)["cwd"] = ["/a"]
    last(t)["gitBranch"] = {"b": 1}


def case_file_path_number(t):
    t.tool("Read", {"file_path": 42})
    t.tool("Edit", {"file_path": ["a"]})


def case_summary_list(t):
    t.reply("x")
    t.lines.append({"type": "summary", "summary": ["no"], "sessionId": t.sid})


def case_subagent_fields(t):
    t.tool("Agent", {"description": 5, "subagent_type": ["Explore"]})


CASES = [v for k, v in sorted(globals().items()) if k.startswith("case_")]


def write_files(projects, start):
    """A good session, and one session per bad case (a good prompt, the bad lines, a good reply)."""
    good = Transcript("good", "/w/app", start=start)
    good.prompt("hello")
    good.reply("hi")
    good.write(projects / "-w" / "good.jsonl")
    for i, case in enumerate(CASES):
        t = Transcript(f"c{i}", "/w/app", start=start)
        t.prompt("start")
        t.reply("fine")
        case(t)
        t.reply("still fine")
        t.write(projects / "-w" / f"c{i}.jsonl")


class Malformed(Sandbox):
    def start(self):
        return datetime.now(timezone.utc) - timedelta(minutes=2)

    def test_history_refresh_survives_and_keeps_the_good_sessions(self):
        write_files(self.projects, self.start())
        ix = history.HistoryIndex(self.projects, self.home / ".mallow" / "index.json")
        self.assertTrue(ix.refresh())
        self.assertTrue((self.home / ".mallow" / "index.json").exists())
        ids = {s["id"] for s in ix.analyses()}
        self.assertIn("good", ids)
        for i, case in enumerate(CASES):
            if case is case_session_id_list:             # its bad line files under the file name instead
                continue
            self.assertIn(f"c{i}", ids, case.__name__)
        self.assertFalse(ix.refresh())                    # nothing is retried while the files stay as they are

    def test_live_scan_and_snapshot_survive_and_list_the_good_sessions(self):
        write_files(self.projects, self.start())
        now = time.time()
        w = Watcher(self.projects, AlertBook(), PluginReports(), start=now - 3600)
        w.scan(now)
        snap = w.snapshot(now=now)
        ids = {r["id"] for r in snap["records"]}
        self.assertIn("good", ids)
        for i, case in enumerate(CASES):
            self.assertIn(f"c{i}", ids, case.__name__)

    def test_a_file_that_raises_is_skipped_and_not_retried(self):
        from unittest import mock
        write_files(self.projects, self.start())
        real = history.parse_file
        calls = []

        def flaky(path):
            calls.append(path.name)
            if path.name == "c0.jsonl":
                raise RuntimeError("boom")
            return real(path)
        ix = history.HistoryIndex(self.projects, self.home / ".mallow" / "index.json")
        with mock.patch.object(history, "parse_file", flaky), contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(ix.refresh())
            self.assertIn("good", {s["id"] for s in ix.analyses()})
            self.assertNotIn("c0", {s["id"] for s in ix.analyses()})
            self.assertFalse(ix.refresh())
        self.assertEqual(calls.count("c0.jsonl"), 1)

    def test_a_session_whose_analysis_raises_is_dropped(self):
        from unittest import mock
        write_files(self.projects, self.start())
        real = history.analyze

        def flaky(s):
            if s.sid == "c0":
                raise RuntimeError("boom")
            return real(s)
        ix = history.HistoryIndex(self.projects, self.home / ".mallow" / "index.json")
        with mock.patch.object(history, "analyze", flaky), contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(ix.refresh())
        ids = {s["id"] for s in ix.analyses()}
        self.assertIn("good", ids)
        self.assertNotIn("c0", ids)

    def test_a_record_that_raises_is_skipped_by_the_watcher(self):
        from unittest import mock
        write_files(self.projects, self.start())
        now = time.time()
        w = Watcher(self.projects, AlertBook(), PluginReports(), start=now - 3600)
        w.scan(now)
        real = w._from_transcript

        def flaky(f, n):
            if f.sid == "c0":
                raise RuntimeError("boom")
            return real(f, n)
        err = io.StringIO()
        with mock.patch.object(w, "_from_transcript", flaky), contextlib.redirect_stderr(err):
            ids = {r["id"] for r in w.records(now)}
        self.assertIn("c0", err.getvalue())
        self.assertIn("good", ids)
        self.assertNotIn("c0", ids)

    def test_damaged_index_entries_are_dropped_on_load(self):
        import json
        path = self.home / ".mallow" / "index.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"version": history.INDEX_VERSION, "root": str(self.projects), "generated": "x",
                                    "files": {"a": {"size": 1, "mtime": 1, "sids": "no"}, "b": 5,
                                              "c": {"size": 1, "mtime": 1, "sids": ["s"]}},
                                    "sessions": {"s": {"files": ["c"], "a": "no"}, "t": 5,
                                                 "u": {"files": ["c"], "a": {"end": "e"}}}}), encoding="utf-8")
        ix = history.HistoryIndex(self.projects, path)
        self.assertEqual(list(ix.files), ["c"])
        self.assertEqual(list(ix.sessions), ["u"])
