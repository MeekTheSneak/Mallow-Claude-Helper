"""The two workflow files, checked as text (no YAML library; they only run on GitHub)."""
import re
import unittest

from helpers import ROOT

CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
RELEASE = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
ALLOWED_ACTIONS = {"actions/checkout", "actions/setup-python", "actions/setup-node", "actions/upload-artifact"}


class CiFile(unittest.TestCase):
    def test_required_pieces(self):
        for text in ["windows-latest", "macos-latest", "ubuntu-latest", '"3.9"', '"3.12"',
                     "python -m unittest discover -s tests", "node --test", "tools/demo.py --check --tabs",
                     "claude plugin validate plugin", "claude plugin validate .", "claude plugin test plugin",
                     "@anthropic-ai/claude-code@2.1.322", '-eq 3', "permissions:", "concurrency:",
                     "cancel-in-progress: true", "MALLOW_CHECK_NO_SANDBOX"]:
            self.assertIn(text, CI)

    def test_read_only(self):
        self.assertIn("contents: read", CI)
        self.assertNotIn("contents: write", CI)


class ReleaseFile(unittest.TestCase):
    def test_required_pieces(self):
        for text in ["tags:", "v*", "workflow_dispatch", "contents: write", "gh release create", "--draft",
                     "tools/build_release.py", "--smoke", "__version__", "GITHUB_REF_NAME#v"]:
            self.assertIn(text, RELEASE)

    def test_never_publishes_or_tags(self):
        for text in ["--latest", "--prerelease=false", "git tag", "git push"]:
            self.assertNotIn(text, RELEASE)

    def test_release_step_only_on_tags(self):
        step = RELEASE[RELEASE.index("- name: Draft release"):]
        self.assertIn("if: startsWith(github.ref, 'refs/tags/v')", step.split("run:")[0])


class BothFiles(unittest.TestCase):
    def test_no_tabs(self):
        for text in (CI, RELEASE):
            self.assertNotIn("\t", text)

    def test_actions_pinned_to_a_major_version(self):
        for text in (CI, RELEASE):
            uses = re.findall(r"^\s*-?\s*uses:\s*(\S+)", text, re.M)
            self.assertTrue(uses)
            for u in uses:
                name, _, ref = u.partition("@")
                self.assertIn(name, ALLOWED_ACTIONS)
                self.assertRegex(ref, r"^v\d+$")

    def test_plugin_version_is_checked(self):
        self.assertIn("plugin.json", RELEASE)


if __name__ == "__main__":
    unittest.main()
