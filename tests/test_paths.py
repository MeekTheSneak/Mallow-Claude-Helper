import os
import subprocess
import unittest

from helpers import ROOT, Sandbox

from mallow import APP_VERSION, __version__, paths


class Paths(Sandbox):
    def test_state_and_claude_folders_follow_home(self):
        self.assertEqual(paths.state_dir(), self.home / ".mallow")
        self.assertEqual(paths.backups_dir(), self.home / ".mallow" / "backups")
        self.assertEqual(paths.claude_settings_path(), self.home / ".claude" / "settings.json")
        self.assertEqual(paths.projects_root(), self.home / ".claude" / "projects")

    def test_claude_config_dir_wins(self):
        os.environ["CLAUDE_CONFIG_DIR"] = str(self.home / "cfg")
        self.assertEqual(paths.projects_root(), self.home / "cfg" / "projects")

    def test_json_helpers_round_trip_and_tolerate_garbage(self):
        p = paths.state_dir() / "x.json"
        paths.write_json_atomic(p, {"a": [1, "é"]})
        self.assertEqual(paths.read_json(p, None), {"a": [1, "é"]})
        p.write_text("{nope", encoding="utf-8")
        self.assertEqual(paths.read_json(p, {"d": 1}), {"d": 1})
        self.assertEqual(paths.read_json(paths.state_dir() / "missing.json", []), [])

    def test_index_file_is_keyed_by_root(self):
        self.assertEqual(paths.index_path(paths.projects_root()), self.home / ".mallow" / "index.json")
        a, b = self.home / "one", self.home / "two"
        pa = paths.index_path(a)
        self.assertRegex(pa.name, r"^index-[0-9a-f]{10}\.json$")
        self.assertEqual(pa.parent, self.home / ".mallow")
        self.assertEqual(pa, paths.index_path(a))
        self.assertNotEqual(pa, paths.index_path(b))

    def test_versions(self):
        self.assertEqual(APP_VERSION, 6)
        self.assertEqual(__version__, "2.0.0")

    def test_page_moved_into_the_package(self):
        self.assertTrue((ROOT / "mallow" / "web" / "index.html").is_file())
        self.assertTrue((ROOT / "mallow" / "web" / "mallow.ico").is_file())
        self.assertFalse((ROOT / "web").exists())

    @unittest.skipUnless((ROOT / "runtime" / "python" / "python.exe").exists(), "Windows runtime only")
    def test_bundled_python_finds_the_package_from_any_folder(self):
        r = subprocess.run([str(ROOT / "runtime" / "python" / "python.exe"), "-c", "import mallow; print(mallow.APP_VERSION)"],
                           cwd=str(self.home), capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "6", r.stderr)
