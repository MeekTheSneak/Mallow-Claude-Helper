import time

from helpers import Sandbox, Transcript

from mallow import history, transcripts


def five_turns(sid="s1", cwd="/p"):
    t = Transcript(sid, cwd)
    for i in range(5):
        t.prompt(f"task {i}")
        t.reply("ok", usage=Transcript.usage(cw=1000, cr=20000 * i))
    return t


class Analyze(Sandbox):
    def test_cost_and_prompts(self):
        five_turns().write(self.projects / "-p" / "s1.jsonl")
        a = history.analyze(transcripts.load_sessions(self.projects)["s1"])
        # opus multiplier 5; per call: 5 input + 1000 * 1.25 cache write + cr * 0.1 cache read + 100 * 5 output
        expected = sum(5 * (5 + 1250 + 20000 * i * 0.1 + 500) for i in range(5))
        self.assertEqual(a["cost"], round(expected))
        self.assertEqual(a["prompts"], 5)
        self.assertEqual(a["title"], "task 0")

    def test_reread_finding_uses_the_strict_rule(self):
        t = Transcript()
        t.prompt("go")
        for _ in range(3):
            t.result(t.tool("Read", {"file_path": "/p/big.py"}))
        t.write(self.projects / "-p" / "s1.jsonl")
        a = history.analyze(transcripts.load_sessions(self.projects)["s1"])
        found = [f for f in a["findings"] if f["kind"] == "Re-read file"]
        self.assertEqual(len(found), 1)
        self.assertIn("in full 3 times", found[0]["detail"])


class Index(Sandbox):
    def idx(self):
        return history.HistoryIndex(self.projects, self.home / ".mallow" / "index.json")

    def test_cold_build_matches_a_full_load(self):
        five_turns("s1").write(self.projects / "-p" / "s1.jsonl")
        five_turns("s2", "/q").write(self.projects / "-q" / "s2.jsonl")
        ix = self.idx()
        self.assertTrue(ix.refresh())
        got = {s["id"]: s["cost"] for s in ix.report()["sessions"]}
        full = {sid: history.analyze(s)["cost"] for sid, s in transcripts.load_sessions(self.projects).items()}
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
            self.assertEqual(len(ix.report()["sessions"]), 1)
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
        before = ix.report()["sessions"][0]["calls"]
        more = Transcript("s1")
        more.prompt("again")
        more.reply("ok")
        more.write(p)
        self.assertTrue(ix.refresh())
        s = ix.report()["sessions"][0]
        self.assertEqual(s["calls"], before + 1)
        self.assertEqual(s["subCalls"], 1)          # the unchanged subagent file was read again with it

    def test_deleted_file_drops_its_session(self):
        p = five_turns().write(self.projects / "-p" / "s1.jsonl")
        ix = self.idx()
        ix.refresh()
        p.unlink()
        self.assertTrue(ix.refresh())
        self.assertEqual(ix.report()["sessions"], [])

    def test_damaged_index_is_rebuilt(self):
        five_turns().write(self.projects / "-p" / "s1.jsonl")
        (self.home / ".mallow").mkdir()
        (self.home / ".mallow" / "index.json").write_text("{garbage", encoding="utf-8")
        ix = self.idx()
        self.assertTrue(ix.refresh())
        self.assertEqual(len(ix.report()["sessions"]), 1)

    def test_refresh_async_shows_progress_then_finishes(self):
        five_turns().write(self.projects / "-p" / "s1.jsonl")
        ix = self.idx()
        ix.refresh_async(0)
        for _ in range(200):
            if not ix.report()["building"]:
                break
            time.sleep(0.05)
        r = ix.report()
        self.assertFalse(r["building"])
        self.assertEqual(len(r["sessions"]), 1)
        self.assertEqual(r["progress"], {"done": 1, "total": 1})


class Speed(Sandbox):
    def test_warm_start_with_1000_files_is_under_2_seconds(self):
        for i in range(1000):
            five_turns(f"s{i}", f"/p{i % 20}").write(self.projects / f"-p{i % 20}" / f"s{i}.jsonl")
        index_path = self.home / ".mallow" / "index.json"
        history.HistoryIndex(self.projects, index_path).refresh()
        t0 = time.perf_counter()
        ix = history.HistoryIndex(self.projects, index_path)
        self.assertFalse(ix.refresh())
        n = len(ix.report()["sessions"])
        elapsed = time.perf_counter() - t0
        self.assertEqual(n, 1000)
        self.assertLess(elapsed, 2.0)
