import json
import os
import time
from unittest import mock

from helpers import Sandbox, Transcript

from mallow import history, transcripts


def five_turns(sid="s1", cwd="/p"):
    t = Transcript(sid, cwd)
    for i in range(5):
        t.prompt(f"task {i}")
        t.reply("ok", usage=Transcript.usage(cw=1000, cr=20000 * i))
    return t


def load(sandbox, sid="s1"):
    return history.analyze(transcripts.load_sessions(sandbox.projects)[sid])


class Analyze(Sandbox):
    def test_session_cost_in_dollars(self):
        five_turns().write(self.projects / "-p" / "s1.jsonl")
        a = load(self)
        self.assertAlmostEqual(a["usd"], 0.0751, 9)        # each call (20 + 5000 + 4000*i + 2000) / 1e6
        self.assertEqual(a["prompts"], 5)
        self.assertEqual(a["title"], "task 0")
        self.assertFalse(a["unpriced"])
        self.assertEqual(a["unpricedModels"], [])
        self.assertEqual(a["models"], [["claude-opus-5-5", 1.0]])

    def test_old_unit_fields_are_gone(self):
        five_turns().write(self.projects / "-p" / "s1.jsonl")
        a = load(self)
        for k in ("cost", "waste", "mood"):
            self.assertNotIn(k, a)
        for name in ("WEIGHTS", "MODEL_MULT", "DEFAULT_MULT", "model_mult", "call_cost", "mood_for"):
            self.assertFalse(hasattr(history, name), name)

    def test_unknown_model_has_no_figure(self):
        t = Transcript(model="claude-3-5-haiku-20241022")
        t.prompt("go")
        t.reply("ok")
        t.write(self.projects / "-p" / "s1.jsonl")
        a = load(self)
        self.assertIsNone(a["usd"])
        self.assertTrue(a["unpriced"])
        self.assertEqual(a["unpricedModels"], ["claude-3-5-haiku-20241022"])
        self.assertEqual(a["tok"]["cr"], 20000)

    def test_mixed_session_is_a_lower_bound(self):
        t = Transcript()
        t.prompt("go")
        for _ in range(3):
            t.reply("ok")
        t.model = "claude-3-5-haiku-20241022"
        t.reply("ok")
        t.write(self.projects / "-p" / "s1.jsonl")
        a = load(self)
        self.assertAlmostEqual(a["usd"], 3 * (20 + 5000 + 4000 + 2000) / 1e6, 9)
        self.assertTrue(a["unpriced"])

    def test_synthetic_rows_do_not_make_a_session_unpriced(self):
        t = Transcript()
        t.prompt("go")
        t.reply("ok")
        t.model = "<synthetic>"
        t.reply("oops", usage=Transcript.usage(inp=0, cw=0, cr=0, out=0))
        t.write(self.projects / "-p" / "s1.jsonl")
        a = load(self)
        self.assertFalse(a["unpriced"])
        self.assertIsNotNone(a["usd"])

    def test_cold_cache_finding_in_dollars(self):
        t = Transcript()
        t.prompt("go")
        t.reply("ok")
        t.prompt("back", after=600)
        t.reply("ok", usage=Transcript.usage(cw=30000, cr=0))
        t.write(self.projects / "-p" / "s1.jsonl")
        f = [x for x in load(self)["findings"] if x["kind"] == "Cold cache"]
        self.assertEqual(len(f), 1)
        self.assertAlmostEqual(f[0]["usd"], 0.144, 9)
        self.assertEqual(f[0]["tokens"], 30000)
        self.assertTrue(f[0]["fix"].startswith("Reply within 5 minutes"))
        self.assertEqual(f[0]["who"], "you")

    def test_big_tool_result_finding_in_dollars(self):
        t = Transcript()
        t.prompt("go")
        t.result(t.tool("Bash", {"command": "npm test"}), "x" * 100_000)
        for _ in range(3):
            t.reply("ok")
        t.write(self.projects / "-p" / "s1.jsonl")
        f = [x for x in load(self)["findings"] if x["kind"] == "Big tool result"]
        self.assertEqual(len(f), 1)
        self.assertAlmostEqual(f[0]["usd"], 0.14, 9)
        self.assertEqual(f[0]["tokens"], 100000)
        self.assertEqual(f[0]["fix"], "Pipe the output through tail or grep, or use a quiet flag.")

    def test_heavy_start_finding_in_dollars(self):
        t = Transcript()
        t.prompt("go")
        t.reply("ok", usage=Transcript.usage(inp=0, cw=0, cr=40000))
        for _ in range(4):
            t.reply("ok", usage=Transcript.usage(inp=0, cw=0, cr=40000))
        t.write(self.projects / "-p" / "s1.jsonl")
        f = [x for x in load(self)["findings"] if x["kind"] == "Heavy start"]
        self.assertEqual(len(f), 1)
        self.assertAlmostEqual(f[0]["usd"], 0.232, 9)
        self.assertEqual(f[0]["tokens"], 40000 * 5)

    def test_heavy_start_in_a_one_hour_session_uses_the_one_hour_write_rate(self):
        t = Transcript()
        t.prompt("go")
        t.reply("ok", usage=Transcript.usage(inp=0, cw=0, cw1h=40000, cr=0))
        for _ in range(4):
            t.reply("ok", usage=Transcript.usage(inp=0, cw=0, cr=40000))
        t.write(self.projects / "-p" / "s1.jsonl")
        f = [x for x in load(self)["findings"] if x["kind"] == "Heavy start"]
        self.assertAlmostEqual(f[0]["usd"], 40000 * (4 * 0.2 + 8) / 1e6, 9)

    def test_unpriced_findings_have_no_dollars_but_still_exist(self):
        t = Transcript(model="claude-3-5-haiku-20241022")
        t.prompt("go")
        t.reply("ok")
        t.prompt("back", after=600)
        t.reply("ok", usage=Transcript.usage(cw=30000, cr=0))
        t.write(self.projects / "-p" / "s1.jsonl")
        f = [x for x in load(self)["findings"] if x["kind"] == "Cold cache"]
        self.assertEqual(len(f), 1)
        self.assertIsNone(f[0]["usd"])

    def test_every_fix_is_one_short_line(self):
        t = Transcript()
        t.prompt("go")
        t.reply("ok", usage=Transcript.usage(inp=0, cw=0, cr=40000))     # heavy start
        _reads = [t.result(t.tool("Read", {"file_path": "/p/big.py"})) for _ in range(3)]
        t.result(t.tool("Bash", {"command": "npm test"}), "x" * 100_000)  # big main result
        t.compact()
        t.compact()
        t.prompt("back", after=700)
        t.reply("ok", usage=Transcript.usage(cw=30000, cr=0))              # cold cache
        t.write(self.projects / "-p" / "s1.jsonl")
        sub = Transcript()
        sub.prompt("look")
        for _ in range(11):
            sub.reply("ok", usage=Transcript.usage(cr=500000))
        sub.result(sub.tool("Read", {"file_path": "/p/huge.txt"}), "y" * 100_000)   # big result inside a subagent
        sub.write(self.projects / "-p" / "s1" / "subagents" / "agent-1.jsonl")
        findings = load(self)["findings"]
        self.assertEqual({f["kind"] for f in findings},
                         {"Cold cache", "Big tool result", "Re-read file", "Heavy start", "Long session", "Subagent heavy"})
        self.assertEqual({f["who"] for f in findings if f["kind"] == "Big tool result"}, {"claude", "info"})
        for f in findings:
            self.assertNotIn(chr(10), f["fix"])
            self.assertLessEqual(len(f["fix"]), 140)
            self.assertNotIn(chr(0x2014), f["fix"])
        usds = [f["usd"] for f in findings]
        known = [u for u in usds if u is not None]
        self.assertEqual(known, sorted(known, reverse=True))
        self.assertEqual(usds[:len(known)], known)                            # None sorts last

    def test_reread_finding_uses_the_strict_rule(self):
        t = Transcript()
        t.prompt("go")
        for _ in range(3):
            t.result(t.tool("Read", {"file_path": "/p/big.py"}))
        t.write(self.projects / "-p" / "s1.jsonl")
        found = [f for f in load(self)["findings"] if f["kind"] == "Re-read file"]
        self.assertEqual(len(found), 1)
        self.assertIn("in full 3 times", found[0]["detail"])
        self.assertIsNone(found[0]["usd"])
        self.assertEqual(found[0]["tokens"], 0)


class Index(Sandbox):
    def idx(self):
        return history.HistoryIndex(self.projects, self.home / ".mallow" / "index.json")

    def test_cold_build_matches_a_full_load(self):
        five_turns("s1").write(self.projects / "-p" / "s1.jsonl")
        five_turns("s2", "/q").write(self.projects / "-q" / "s2.jsonl")
        ix = self.idx()
        self.assertTrue(ix.refresh())
        got = {s["id"]: s["usd"] for s in ix.analyses()}
        full = {sid: history.analyze(s)["usd"] for sid, s in transcripts.load_sessions(self.projects).items()}
        self.assertEqual(got, full)

    def test_warm_start_parses_nothing(self):
        five_turns().write(self.projects / "-p" / "s1.jsonl")
        self.idx().refresh()
        calls = []
        real = history.parse_file
        history.parse_file = lambda p: calls.append(p) or real(p)
        try:
            ix = self.idx()
            self.assertFalse(ix.refresh())
            self.assertEqual(len(ix.analyses()), 1)
        finally:
            history.parse_file = real
        self.assertEqual(calls, [])

    def test_changed_file_is_read_again_with_its_sessions_other_files(self):
        p = five_turns().write(self.projects / "-p" / "s1.jsonl")
        sub = Transcript("s1")
        sub.prompt("look")
        sub.reply("found")
        sub.write(self.projects / "-p" / "s1" / "subagents" / "agent-1.jsonl")
        ix = self.idx()
        ix.refresh()
        before = ix.analyses()[0]["calls"]
        more = Transcript("s1")
        more.prompt("again")
        more.reply("ok")
        more.write(p)
        self.assertTrue(ix.refresh())
        s = ix.analyses()[0]
        self.assertEqual(s["calls"], before + 1)
        self.assertEqual(s["subCalls"], 1)          # the unchanged subagent file was read again with it

    def test_deleted_file_drops_its_session(self):
        p = five_turns().write(self.projects / "-p" / "s1.jsonl")
        ix = self.idx()
        ix.refresh()
        p.unlink()
        self.assertTrue(ix.refresh())
        self.assertEqual(ix.analyses(), [])

    def test_damaged_index_is_rebuilt(self):
        five_turns().write(self.projects / "-p" / "s1.jsonl")
        (self.home / ".mallow").mkdir()
        (self.home / ".mallow" / "index.json").write_text("{garbage", encoding="utf-8")
        ix = self.idx()
        self.assertTrue(ix.refresh())
        self.assertEqual(len(ix.analyses()), 1)

    def test_refresh_async_shows_progress_then_finishes(self):
        five_turns().write(self.projects / "-p" / "s1.jsonl")
        ix = self.idx()
        ix.refresh_async(0)
        for _ in range(200):
            if not ix.status()["building"]:
                break
            time.sleep(0.05)
        st = ix.status()
        self.assertFalse(st["building"])
        self.assertEqual(len(ix.analyses()), 1)
        self.assertEqual(st["progress"], {"done": 1, "total": 1})


class IndexV2(Sandbox):
    def idx(self):
        return history.HistoryIndex(self.projects, self.home / ".mallow" / "index.json")

    def test_progress_counts_sibling_reparses(self):
        p = five_turns().write(self.projects / "-p" / "s1.jsonl")
        sub = Transcript("s1")
        sub.prompt("look")
        sub.reply("found")
        sub.write(self.projects / "-p" / "s1" / "subagents" / "agent-1.jsonl")
        ix = self.idx()
        ix.refresh()
        self.assertEqual(ix.status()["progress"], {"done": 2, "total": 2})
        more = Transcript("s1")
        more.prompt("again")
        more.reply("ok")
        more.write(p)
        ix.refresh()
        self.assertEqual(ix.status()["progress"], {"done": 2, "total": 2})     # 1 changed + 1 sibling

    def test_building_is_true_during_a_direct_refresh(self):
        five_turns().write(self.projects / "-p" / "s1.jsonl")
        ix = self.idx()
        seen = []
        real = history.parse_file

        def spy(path):
            seen.append(ix.status()["building"])
            return real(path)
        with mock.patch.object(history, "parse_file", spy):
            ix.refresh()
        self.assertTrue(seen)
        self.assertTrue(all(seen))
        self.assertFalse(ix.status()["building"])

    def forty(self):
        for i in range(40):
            sid = f"s{i:02d}"
            five_turns(sid, f"/p{i}").write(self.projects / f"-p{i:02d}" / f"{sid}.jsonl")
            for k in range(2):
                sub = Transcript(sid)
                sub.prompt("look")
                sub.reply("found")
                sub.write(self.projects / f"-p{i:02d}" / sid / "subagents" / f"agent-{k}.jsonl")

    def test_cold_build_holds_one_unit_at_a_time(self):
        self.forty()
        ix = self.idx()
        ix.refresh()
        self.assertLessEqual(ix.peak_held, 6)
        self.assertGreater(ix.peak_held, 0)
        self.assertEqual(len(ix.analyses()), 40)
        self.assertTrue(all(a["subCalls"] == 2 for a in ix.analyses()))

    def test_partial_index_is_saved_and_resumes(self):
        self.forty()

        class Stop(BaseException):
            pass
        real = history.parse_file

        def dies(path):
            if path.parts[-3 if "subagents" not in path.parts else -4] == "-p09":   # the 10th unit
                raise Stop()
            return real(path)
        ix = self.idx()
        with mock.patch.object(history, "SAVE_EVERY_SECONDS", 0), mock.patch.object(history, "parse_file", dies):
            with self.assertRaises(Stop):
                ix.refresh()
        saved = json.loads((self.home / ".mallow" / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(len(saved["sessions"]), 9)
        self.assertEqual(len(saved["files"]), 27)
        calls = []

        def count(path):
            calls.append(path)
            return real(path)
        ix2 = self.idx()
        with mock.patch.object(history, "parse_file", count):
            self.assertTrue(ix2.refresh())
        self.assertEqual(len(calls), 31 * 3)
        self.assertEqual(len(ix2.analyses()), 40)

    def test_resumed_copy_in_two_units_is_one_session(self):
        p = five_turns().write(self.projects / "-p" / "s1.jsonl")
        copy = self.projects / "-p" / "s9.jsonl"
        copy.write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
        more = Transcript("s1", start=history_t0_plus())
        more.prompt("later")
        more.reply("ok")
        more.write(copy)
        ix = self.idx()
        ix.refresh()
        full = history.analyze(transcripts.load_sessions(self.projects)["s1"])
        got = ix.analyses()
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["calls"], full["calls"])
        self.assertEqual(got[0]["calls"], 6)
        self.assertAlmostEqual(got[0]["usd"], full["usd"], 9)

    def test_version_1_index_is_ignored(self):
        five_turns().write(self.projects / "-p" / "s1.jsonl")
        path = self.home / ".mallow" / "index.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"version": 1, "root": str(self.projects), "generated": "x", "files": {}, "sessions": {}}),
                        encoding="utf-8")
        ix = self.idx()
        self.assertTrue(ix.refresh())
        self.assertEqual(len(ix.analyses()), 1)
        self.assertEqual(ix.status()["sessions"], 1)

    def test_status_shape(self):
        st = self.idx().status()
        self.assertEqual(set(st), {"building", "progress", "generated", "root", "sessions"})
        self.assertEqual(st["root"], str(self.projects))
        self.assertFalse(hasattr(history.HistoryIndex, "report"))


def history_t0_plus():
    from datetime import timedelta
    return Transcript().t + timedelta(hours=1)


class Speed(Sandbox):
    def test_warm_start_with_1000_files_is_under_2_seconds(self):
        for i in range(1000):
            five_turns(f"s{i}", f"/p{i % 20}").write(self.projects / f"-p{i % 20}" / f"s{i}.jsonl")
        index_path = self.home / ".mallow" / "index.json"
        history.HistoryIndex(self.projects, index_path).refresh()
        t0 = time.perf_counter()
        ix = history.HistoryIndex(self.projects, index_path)
        self.assertFalse(ix.refresh())
        n = len(ix.analyses())
        elapsed = time.perf_counter() - t0
        self.assertEqual(n, 1000)
        self.assertLess(elapsed, 2.0)


class LiveRefresh(Sandbox):
    """A live session rewrites its main file constantly: a refresh must not read its unchanged siblings again."""

    def build(self, subs=5):
        p = five_turns().write(self.projects / "-p" / "s1.jsonl")
        for i in range(subs):
            sub = Transcript("s1")
            sub.prompt("look")
            sub.reply("found")
            sub.write(self.projects / "-p" / "s1" / "subagents" / f"agent-{i}.jsonl")
        ix = history.HistoryIndex(self.projects, self.home / ".mallow" / "index.json")
        ix.refresh()
        return p, ix

    def test_unchanged_refresh_parses_nothing(self):
        _p, ix = self.build()
        with mock.patch.object(history, "parse_file", side_effect=AssertionError("parsed")):
            self.assertFalse(ix.refresh())

    def test_piece_cache_is_bounded_by_calls(self):
        with mock.patch.object(history, "PIECE_CACHE_CALLS", 6):
            _p, ix = self.build()
        self.assertLessEqual(ix.cached_calls(), 6)
        self.assertGreater(ix.cached_calls(), 0)

    def test_piece_cache_skips_old_files(self):
        old = time.time() - 10 * 86400
        five_turns().write(self.projects / "-p" / "s1.jsonl")
        os.utime(self.projects / "-p" / "s1.jsonl", (old, old))
        ix = history.HistoryIndex(self.projects, self.home / ".mallow" / "index.json")
        ix.refresh()
        self.assertEqual(ix.cached_calls(), 0)
        self.assertEqual(ix.analyses()[0]["calls"], 5)

    def test_piece_cache_skips_a_file_over_the_bound(self):
        with mock.patch.object(history, "PIECE_CACHE_CALLS", 3):
            five_turns().write(self.projects / "-p" / "s1.jsonl")
            ix = history.HistoryIndex(self.projects, self.home / ".mallow" / "index.json")
            ix.refresh()
        self.assertEqual(ix.cached_calls(), 0)

    def test_appended_live_session_parses_only_its_changed_file(self):
        p, ix = self.build()
        before = ix.analyses()[0]["calls"]
        more = Transcript("s1", start=history_t0_plus())
        more.prompt("again")
        more.reply("ok")
        more.write(p)
        parsed = []
        real = history.parse_file
        with mock.patch.object(history, "parse_file", lambda path: parsed.append(path.name) or real(path)):
            self.assertTrue(ix.refresh())
        self.assertEqual(parsed, ["s1.jsonl"])
        got = ix.analyses()[0]
        self.assertEqual(got["calls"], before + 1)
        self.assertEqual(got["subCalls"], 5)
