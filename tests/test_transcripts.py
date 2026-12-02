from datetime import timedelta

from helpers import T0, Sandbox, Transcript

from mallow import transcripts as T


class Parse(Sandbox):
    def test_prompts_title_calls_and_duplicates(self):
        t = Transcript()
        t.prompt("Fix the login bug\nmore detail")
        t.reply("ok")
        t.prompt("<command-name>/clear</command-name>")          # not something the person typed
        p = t.write(self.projects / "-w" / "s1.jsonl")
        lines = p.read_text(encoding="utf-8").splitlines()
        with open(p, "a", encoding="utf-8") as fh:              # Claude Code repeats a message when resuming
            fh.write(lines[1] + "\n{broken json\n")
        s = T.load_sessions(self.projects)["s1"]
        self.assertEqual(s.prompts, 1)
        self.assertEqual(s.title, "Fix the login bug")
        self.assertEqual(len(s.calls), 1)
        self.assertEqual(s.calls[0]["cr"], 20000)

    def test_usage_parts_splits_cache_writes(self):
        u = {"input_tokens": 3, "cache_creation_input_tokens": 500, "cache_read_input_tokens": 7, "output_tokens": 9,
             "cache_creation": {"ephemeral_1h_input_tokens": 200}}
        self.assertEqual(T.usage_parts(u), {"in": 3, "cw5": 300, "cw1h": 200, "cr": 7, "out": 9, "special": False})

    def test_subagent_files_are_marked_and_merged(self):
        main = Transcript("s1")
        main.prompt("go")
        main.tool("Agent", {"description": "look", "subagent_type": "Explore"})
        main.write(self.projects / "-w" / "s1.jsonl")
        sub = Transcript("s1")
        sub.prompt("look around")
        sub.reply("found it")
        sub.write(self.projects / "-w" / "s1" / "subagents" / "agent-a1.jsonl")
        s = T.load_sessions(self.projects)["s1"]
        self.assertEqual(sum(1 for c in s.calls if c["sub"]), 1)
        self.assertEqual(sum(1 for c in s.calls if not c["sub"]), 1)
        self.assertEqual(s.prompts, 1)                           # the subagent's prompt isn't the person's

    def test_reread_counts_full_reads_without_an_edit_between(self):
        t = Transcript()
        t.prompt("work")
        for _ in range(3):
            t.result(t.tool("Read", {"file_path": "/w/a.py"}))
        t.result(t.tool("Read", {"file_path": "/w/b.py"}))
        t.result(t.tool("Edit", {"file_path": "/w/b.py", "old_string": "x", "new_string": "y"}))
        t.result(t.tool("Read", {"file_path": "/w/b.py"}))
        t.result(t.tool("Read", {"file_path": "/w/b.py", "offset": 10, "limit": 5}))   # ranged reads don't count
        scratch = "C:/Users/x/AppData/Local/Temp/claude/abc/scratchpad/n.md"
        for _ in range(4):
            t.result(t.tool("Read", {"file_path": scratch}))
        t.write(self.projects / "-w" / "s1.jsonl")
        s = T.load_sessions(self.projects)["s1"]
        self.assertEqual(s.reads["/w/a.py"], 3)
        self.assertEqual(s.reads["/w/b.py"], 1)
        self.assertNotIn(scratch, s.reads)

    def test_is_scratch(self):
        self.assertTrue(T.is_scratch(r"C:\Users\x\AppData\Local\Temp\claude\abc\scratchpad\a.txt"))
        self.assertTrue(T.is_scratch("/tmp/out.log"))
        self.assertTrue(T.is_scratch("/home/x/.claude/projects/p/s/tool-results/b.txt"))
        self.assertFalse(T.is_scratch("/work/app/src/tmp_utils.py"))

    def test_powershell_counts_as_a_command(self):
        self.assertEqual(T.activity_for("PowerShell", {"command": "npm test"}), ("bash", "run npm test"))


def _reads(t, path, n):
    for _ in range(n):
        t.result(t.tool("Read", {"file_path": path}))


class Rereads(Sandbox):
    def load(self, t, name="s1"):
        t.write(self.projects / "-w" / f"{name}.jsonl")
        return T.load_sessions(self.projects)[name]

    def test_reread_counts_across_slash_styles(self):
        t = Transcript()
        t.prompt("go")
        for p in (r"C:\w\a.py", "c:/w/a.py", "C:/w/a.py"):
            t.result(t.tool("Read", {"file_path": p}))
        s = self.load(t)
        self.assertEqual(list(s.reads.values()), [3])
        self.assertEqual(len(s.reads), 1)

    def test_posix_paths_stay_case_sensitive(self):
        t = Transcript()
        t.prompt("go")
        _reads(t, "/w/A.py", 2)
        _reads(t, "/w/a.py", 1)
        s = self.load(t)
        self.assertEqual((s.reads["/w/A.py"], s.reads["/w/a.py"]), (2, 1))

    def test_subagent_edit_resets_the_streak(self):
        t = Transcript()
        t.prompt("go")
        _reads(t, "/w/a.py", 2)
        t.write(self.projects / "-w" / "s1.jsonl")
        sub = Transcript("s1", start=T0 + timedelta(minutes=5))
        sub.prompt("fix")
        sub.result(sub.tool("Edit", {"file_path": "/w/a.py", "old_string": "x", "new_string": "y"}))
        sub.write(self.projects / "-w" / "s1" / "subagents" / "agent-1.jsonl")
        t2 = Transcript(start=T0 + timedelta(minutes=10))
        _reads(t2, "/w/a.py", 2)
        t2.write(self.projects / "-w" / "s1.jsonl")
        s = T.load_sessions(self.projects)["s1"]
        self.assertEqual(s.reads["/w/a.py"], 2)

    def test_shell_edit_resets_the_streak(self):
        for tool, cmd in [("Bash", "sed -i 's/a/b/' /w/a.py"), ("PowerShell", "Set-Content a.py 'x'"),
                          ("Bash", "gofmt -w .")]:
            t = Transcript()
            t.prompt("go")
            _reads(t, "/w/a.py", 2)
            t.result(t.tool(tool, {"command": cmd}))
            _reads(t, "/w/a.py", 2)
            s = self.load(t)
            self.assertEqual(s.reads["/w/a.py"], 2, cmd)
            (self.projects / "-w" / "s1.jsonl").unlink()

    def test_a_harmless_shell_command_does_not_reset(self):
        t = Transcript()
        t.prompt("go")
        _reads(t, "/w/a.py", 1)
        t.result(t.tool("Bash", {"command": "git status"}))
        _reads(t, "/w/a.py", 1)
        t.result(t.tool("Bash", {"command": "grep foo /w/a.py"}))
        _reads(t, "/w/a.py", 1)
        self.assertEqual(self.load(t).reads["/w/a.py"], 3)

    def test_edit_then_read_restarts_from_one(self):
        t = Transcript()
        t.prompt("go")
        _reads(t, "/w/a.py", 2)
        t.result(t.tool("Edit", {"file_path": "/w/a.py", "old_string": "x", "new_string": "y"}))
        _reads(t, "/w/a.py", 3)
        self.assertEqual(self.load(t).reads["/w/a.py"], 3)

    def test_scratch_and_ranged_reads_do_not_count(self):
        t = Transcript()
        t.prompt("go")
        for _ in range(3):
            t.result(t.tool("Read", {"file_path": "/w/a.py", "limit": 5}))
            t.result(t.tool("Read", {"file_path": "/tmp/n.txt"}))
            t.result(t.tool("Read", {"file_path": "C:/Users/x/AppData/Local/Temp/claude/s/scratchpad/n.md"}))
        self.assertEqual(len(self.load(t).reads), 0)

    def test_session_no_longer_keeps_trims_data(self):
        s = T.Session("x")
        for name in ("tinfo", "rmeta", "read_streak"):
            self.assertFalse(hasattr(s, name), name)
        self.assertFalse(hasattr(T, "text_lines"))

    def test_only_big_results_are_kept(self):
        t = Transcript()
        t.prompt("go")
        big = t.tool("Read", {"file_path": "/w/big.txt"})
        t.result(big, "x" * 100_000)
        small = t.tool("Read", {"file_path": "/w/small.txt"})
        t.result(small, "y" * 100)
        s = self.load(t)
        self.assertEqual(len(s.results), 1)
        self.assertEqual(list(s.tools), [big])

    def test_merge_computes_reads_over_both_files(self):
        t = Transcript()
        t.prompt("go")
        _reads(t, "/w/a.py", 2)
        t.write(self.projects / "-w" / "s1.jsonl")
        t2 = Transcript(start=T0 + timedelta(minutes=5))
        _reads(t2, "/w/a.py", 1)
        t2.write(self.projects / "-w" / "s1-copy.jsonl")     # a resumed copy holding the same session id
        s = T.load_sessions(self.projects)["s1"]
        self.assertEqual(s.reads["/w/a.py"], 3)

    def test_norm_path(self):
        self.assertEqual(T.norm_path(r"C:\W\a\b.py"), "c:/w/a/b.py")
        self.assertEqual(T.norm_path("/W//a/"), "/W/a")


class Compactions(Sandbox):
    def write(self, with_boundary):
        t = Transcript()
        t.prompt("go")
        t.reply("ok")
        for _ in range(2):
            if with_boundary:
                t.compact()
            t.prompt("summary text", isCompactSummary=True, after=1)
        return t.write(self.projects / "-w" / "s1.jsonl")

    def test_one_compaction_with_both_records_counts_once(self):
        self.write(True)
        self.assertEqual(len(T.load_sessions(self.projects)["s1"].compactions), 2)

    def test_summary_records_count_when_a_file_has_no_boundaries(self):
        self.write(False)
        s = T.load_sessions(self.projects)["s1"]
        self.assertEqual(len(s.compactions), 2)
        self.assertEqual(s.prompts, 1)


class ResumedCopy(Sandbox):
    def test_a_copy_of_a_session_counts_prompts_compactions_results_and_tools_once(self):
        t = Transcript()
        t.prompt("go")
        t.result(t.tool("Read", {"file_path": "/a.txt"}, tid="tu1"), "x" * 100_000)
        t.compact()
        t.reply("ok")
        p = t.write(self.projects / "-w" / "s1.jsonl")
        (self.projects / "-w" / "s9.jsonl").write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
        s = T.load_sessions(self.projects)["s1"]
        self.assertEqual(s.prompts, 1)
        self.assertEqual(len(s.compactions), 1)
        self.assertEqual(len(s.results), 1)
        self.assertEqual(s.tool_counts["Read"], 1)
