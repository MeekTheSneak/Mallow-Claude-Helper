import unittest
from datetime import timezone

import helpers  # noqa: F401

from mallow.brief import brief_name, build_brief, kTok


def sess(sid, start, end, project="/w/app", baseline=45000, findings=()):
    return {"id": sid, "project": project, "start": start, "end": end, "baseline": baseline, "findings": list(findings)}


def big(tool, target, toks):
    return {"kind": "Big tool result", "who": "claude", "tool": tool, "target": target, "toks": toks, "usd": 0.5, "tokens": toks}


class Brief(unittest.TestCase):
    def fixture(self):
        return [
            sess("1", "2026-11-18T09:00:00+00:00", "2026-11-18T10:00:00+00:00",
                 findings=[big("Read", "/w/app/a.py", 9000), big("Read", "/w/app/b.py", 12000), big("Bash", "npm test", 8000),
                           {"kind": "Re-read file", "who": "claude", "tool": "Read", "target": "/w/app/a.py", "count": 4, "usd": None}]),
            sess("2", "2026-11-19T09:00:00+00:00", "2026-11-19T10:00:00+00:00", findings=[big("Read", "/w/app/a.py", 9000)]),
            sess("3", "2026-11-20T09:00:00+00:00", "2026-11-20T10:00:00+00:00",
                 findings=[{"kind": "Subagent heavy", "who": "claude", "usd": None}]),
            sess("4", "2026-11-20T09:00:00+00:00", "2026-11-20T10:00:00+00:00", project="/w/quiet", baseline=1000),
        ]

    def test_brief_matches_the_1_0_rules(self):
        text = build_brief(self.fixture(), "all projects", tz=timezone.utc)
        self.assertTrue(text.startswith("# Claude Code usage review\n\nThese are patterns"))
        self.assertIn("## app\nPath: /w/app\nBased on 3 Claude Code sessions from Nov 18 to Nov 20.", text)
        self.assertNotIn("## quiet", text)
        order = ["1. Sessions here start with about 45k tokens",
                 "2. These files were read in full and were large:\n   - /w/app/b.py (about 12k tokens)\n   - /w/app/a.py (about 9k tokens, 2 times)",
                 "3. These commands printed very long output:\n   - npm test (about 8k tokens)",
                 "4. These files were re-read many times in one session:\n   - /w/app/a.py (4 times)",
                 "5. Subagents used most of the usage in 1 session. Add a CLAUDE.md rule"]
        pos = [text.index(o) for o in order]
        self.assertEqual(pos, sorted(pos))

    def test_nothing_to_say(self):
        text = build_brief([sess("1", "2026-11-18T09:00:00+00:00", "2026-11-18T10:00:00+00:00", baseline=100)], "all projects")
        self.assertEqual(text, "# Claude Code usage review\n\nNothing in all projects needs changes from Claude right now.\n")

    def test_one_day_wording(self):
        s = [sess("1", "2026-11-18T09:00:00+00:00", "2026-11-18T10:00:00+00:00")]
        self.assertIn("Based on 1 Claude Code session on Nov 18.", build_brief(s, "x", tz=timezone.utc))

    def test_brief_name(self):
        self.assertEqual(brief_name("my app!"), "claude-usage-brief-my-app.md")
        self.assertEqual(brief_name("all"), "claude-usage-brief-all.md")

    def test_ktok(self):
        self.assertEqual((kTok(999), kTok(1000), kTok(45000)), ("999", "1k", "45k"))

    def test_brief_has_no_dollar_figures(self):
        self.assertNotIn("$", build_brief(self.fixture(), "all projects", tz=timezone.utc))


if __name__ == "__main__":
    unittest.main()
