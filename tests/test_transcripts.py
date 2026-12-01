from helpers import Sandbox, Transcript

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
        self.assertEqual(T.usage_parts(u), {"in": 3, "cw5": 300, "cw1h": 200, "cr": 7, "out": 9})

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
