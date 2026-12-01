# Phase 1: Engine and Cleanup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the 1,840-line `mallow.py` and the trims hook with a tested `mallow/` package: transcript parsing, a saved history index, live sessions merged with plugin reports, the new alert rules, safe Claude Code settings edits, the one-time trims cleanup, and the HTTP API, while the 1.0 page keeps working on it.

**Architecture:** Standard-library Python package started with `python -m mallow`. `live.Watcher` reads transcripts incrementally and merges reports posted by the plugin (`plugin_state.PluginReports`) into one record per session; `alerts.AlertBook` holds the only alert rules; `history.HistoryIndex` keeps per-session analysis in `~/.mallow/index.json` so only changed transcript files are parsed. `server.py` serves the page and the JSON API on 127.0.0.1.

**Tech Stack:** Python 3.9+ standard library (`unittest`, `http.server`, `threading`, `json`); pywebview (optional, Windows window only); the existing plain-JS page in `mallow/web/`.

**Spec:** `docs/superpowers/specs/2026-12-01-mallow-overhaul-design.md` (sections 5, 6.3, 7 index, 8, 8.1, 10, 13, 14 phase 1).

## Global Constraints

- Python 3.9 compatible: every module starts with `from __future__ import annotations`; no `match`, no `X | Y` outside annotations.
- `mallow/` uses the standard library only; `pywebview` is imported only inside `mallow/window.py`, inside a `try`.
- The server listens on `127.0.0.1` only. Mallow never contacts anything else (localhost pings to an older Mallow excepted).
- `~/.claude/settings.json` is changed only through `claude_settings.edit_settings`: backup to `~/.mallow/backups/` first, atomic write, symlink followed, unreadable or oddly shaped files left alone.
- Paths come from `mallow/paths.py` functions (never module-level constants), so tests can point `HOME`/`USERPROFILE` at a temp folder.
- Alert numbers from the spec, verbatim: stuck = same tool and label failed 3 times in a row, or 5 of the last 6 tool calls failed; big result = one main-thread tool result over 20,000 tokens; context = passes 80% of the window, once per crossing; alerts clear on dismiss, session end, or after 12 hours; at most 3 shown per session.
- Plugin reports are fresh for 45 s; bodies over 16 KB are refused; "your turn" becomes idle after 30 minutes.
- `APP_VERSION = 6` (single-instance protocol), release `2.0.0`.
- Tests: `unittest`, run from the repo root with `python -m unittest discover -s tests -v`.
- Every commit message ends with the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Do not push or open a pull request before Task 13.
- Verified 2026-12-01: `promptSuggestionEnabled`, `crossSessionInbound` and `CLAUDE_CODE_GOAL_CHECKIN_MINUTES` all exist in Claude Code 2.1.322, so all three settings switches stay.

## File map

| File | Responsibility |
| --- | --- |
| `mallow/__init__.py` | version numbers |
| `mallow/__main__.py` | `python -m mallow` |
| `mallow/paths.py` | where Mallow and Claude Code keep things; small JSON helpers |
| `mallow/transcripts.py` | parse transcript files (pure) |
| `mallow/history.py` | per-session analysis, findings, `HistoryIndex` |
| `mallow/alerts.py` | alert rules and `AlertBook` |
| `mallow/plugin_state.py` | validate and store plugin reports |
| `mallow/live.py` | live transcript watcher, merge with plugin reports, snapshot for the page |
| `mallow/claude_settings.py` | safe settings edits, `Switches`, trims hook removal |
| `mallow/migrate.py` | one-time 2.0 cleanup and its notice |
| `mallow/notify.py` | desktop notifications on Windows, macOS, Linux |
| `mallow/shortcuts.py` | Windows desktop and Startup shortcuts |
| `mallow/window.py` | native window, app window, or browser |
| `mallow/server.py` | HTTP API and static files |
| `mallow/cli.py` | arguments, single instance, start-up |
| `mallow/web/` | the page (moved from `web/`), plus `mallow.ico` |
| `tests/helpers.py` | temp home sandbox and a transcript builder |
| `tests/test_*.py` | one test file per module |
| `docs/measurements.md` | before/after numbers for the case study |

Removed in this phase: `mallow.py`, `harness.py`, `tests/test_mallow.py`. Note: from Task 1 until Task 11 the old `mallow.py` can't serve its page (the `web/` folder moves); that's expected on this branch.

---

### Task 1: Package skeleton, paths, test helpers, and moving the page

**Files:**
- Create: `mallow/__init__.py`, `mallow/paths.py`, `tests/helpers.py`, `tests/test_paths.py`
- Move: `web/` → `mallow/web/`, `mallow.ico` → `mallow/web/mallow.ico`
- Modify: `runtime/python/python312._pth`, `tools/build_sprites.py:19`, `tools/build_plugin_assets.py` (the `SPRITES =` line)
- Delete: `tests/test_mallow.py`

**Interfaces:**
- Produces: `mallow.__version__ == "2.0.0"`, `mallow.APP_VERSION == 6`; `paths.state_dir() -> Path`, `paths.backups_dir() -> Path`, `paths.claude_dir() -> Path`, `paths.claude_settings_path() -> Path`, `paths.projects_root() -> Path`, `paths.read_json(path, default)`, `paths.write_json_atomic(path, data) -> None`; `tests/helpers.py`: `ROOT`, `Sandbox` (unittest base with `self.home`, `self.projects`), `Transcript` builder, `T0`, `free_tcp_port()`.

- [ ] **Step 1: Write the failing test**

Create `tests/helpers.py`:

```python
"""Shared test helpers: a temporary home folder per test, and a builder for transcript files."""
import itertools
import json
import os
import shutil
import socket
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

T0 = datetime(2026, 10, 1, 10, 0, 0, tzinfo=timezone.utc)
_ids = itertools.count(1)


def iso(t):
    return t.isoformat().replace("+00:00", "Z")


def free_tcp_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Sandbox(unittest.TestCase):
    """Each test gets its own home folder, so ~/.mallow and ~/.claude are temporary."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="mallow-test-"))
        self._env = {k: os.environ.get(k) for k in ("HOME", "USERPROFILE", "CLAUDE_CONFIG_DIR")}
        os.environ["HOME"] = os.environ["USERPROFILE"] = str(self.home)
        os.environ.pop("CLAUDE_CONFIG_DIR", None)
        self.projects = self.home / ".claude" / "projects"
        self.projects.mkdir(parents=True)

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.home, ignore_errors=True)


class Transcript:
    """Builds transcript lines the way Claude Code writes them. Each record is 5 s after the last
    (pass after=<seconds> to change that). write() appends to a file and clears the buffer."""

    def __init__(self, sid="s1", cwd="/work/app", start=T0, model="claude-opus-5-5"):
        self.sid, self.cwd, self.t, self.model = sid, cwd, start, model
        self.lines = []

    def _base(self, typ, **kw):
        self.t += timedelta(seconds=kw.pop("after", 5))
        rec = {"type": typ, "sessionId": self.sid, "cwd": self.cwd, "timestamp": iso(self.t)}
        rec.update(kw)
        self.lines.append(rec)
        return rec

    @staticmethod
    def usage(inp=5, cw=1000, cr=20000, out=100, cw1h=0):
        return {"input_tokens": inp, "cache_creation_input_tokens": cw + cw1h, "cache_read_input_tokens": cr,
                "output_tokens": out, "cache_creation": {"ephemeral_5m_input_tokens": cw, "ephemeral_1h_input_tokens": cw1h}}

    def prompt(self, text, **kw):
        return self._base("user", message={"role": "user", "content": text}, **kw)

    def reply(self, text="ok", usage=None, stop="end_turn", **kw):
        n = next(_ids)
        return self._base("assistant", requestId=f"r{n}", message={
            "id": f"m{n}", "model": self.model, "stop_reason": stop, "usage": usage or self.usage(),
            "content": [{"type": "text", "text": text}]}, **kw)

    def tool(self, name, inp, tid=None, usage=None, **kw):
        n = next(_ids)
        tid = tid or f"toolu_{n}"
        self._base("assistant", requestId=f"r{n}", message={
            "id": f"m{n}", "model": self.model, "stop_reason": "tool_use", "usage": usage or self.usage(),
            "content": [{"type": "tool_use", "id": tid, "name": name, "input": inp}]}, **kw)
        return tid

    def result(self, tid, content="done", is_error=False, **kw):
        return self._base("user", message={"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": tid, "content": content, "is_error": is_error}]}, **kw)

    def compact(self, **kw):
        return self._base("system", subtype="compact_boundary", **kw)

    def write(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            for rec in self.lines:
                fh.write(json.dumps(rec) + "\n")
        self.lines = []
        return path
```

Create `tests/test_paths.py`:

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest discover -s tests -v`
Expected: FAIL / ERROR with `ModuleNotFoundError` or `cannot import name 'APP_VERSION' from 'mallow'` (the old `mallow.py` is found instead of a package), and `tests/test_mallow.py` errors.

- [ ] **Step 3: Write minimal implementation**

```bash
git rm -q tests/test_mallow.py
mkdir -p mallow
git mv web mallow/web
git mv mallow.ico mallow/web/mallow.ico
```

Create `mallow/__init__.py`:

```python
"""Mallow: mission control for Claude Code sessions."""
from __future__ import annotations

__version__ = "2.0.0"
APP_VERSION = 6   # single-instance protocol: a newer Mallow asks an older running one to step aside
```

Create `mallow/paths.py`:

```python
"""Where Mallow and Claude Code keep things. Functions, not constants, so tests can move HOME."""
from __future__ import annotations

import json
import os
from pathlib import Path


def state_dir() -> Path:
    return Path.home() / ".mallow"


def backups_dir() -> Path:
    return state_dir() / "backups"


def claude_dir() -> Path:
    cfg = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(cfg).expanduser() if cfg else Path.home() / ".claude"


def claude_settings_path() -> Path:
    return claude_dir() / "settings.json"


def projects_root() -> Path:
    return claude_dir() / "projects"


def read_json(path: Path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json_atomic(path: Path, data) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
```

Edit `runtime/python/python312._pth`: add a line `..\..` directly after the `Lib\site-packages` line, so the file reads:

```
python312.zip
.
Lib\site-packages
..\..

# Mallow: Lib\site-packages holds pywebview, which gives Mallow its own window.
# ..\.. is the Mallow folder, so "python -m mallow" finds the package from anywhere.
# site is left off on purpose so nothing outside this folder is picked up.
```

Edit `tools/build_sprites.py` line 19:
`OUT = Path(__file__).resolve().parent.parent / "web" / "sprites"` → `OUT = Path(__file__).resolve().parent.parent / "mallow" / "web" / "sprites"`

Edit `tools/build_plugin_assets.py`:
`SPRITES = ROOT / "web" / "sprites"` → `SPRITES = ROOT / "mallow" / "web" / "sprites"`, and in its docstring `after changing web/sprites` → `after changing mallow/web/sprites`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest discover -s tests -v`
Expected: all tests in `test_paths.py` PASS (the runtime test is skipped off Windows).

- [ ] **Step 5: Commit**

```bash
git add -A mallow tests tools runtime/python/python312._pth web mallow.ico
git commit -m "Start the mallow package: paths, test helpers, page moved into it

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: transcripts.py (parsing) with the stricter re-read count

**Files:**
- Create: `mallow/transcripts.py`
- Test: `tests/test_transcripts.py`

**Interfaces:**
- Consumes: nothing from earlier tasks (pure module).
- Produces: `CHARS_PER_TOKEN`, `AGENT_TOOLS`, `EDIT_TOOLS`, `is_scratch(path) -> bool`, `usage_parts(usage) -> {"in","cw5","cw1h","cr","out"}`, `parse_ts`, `text_lines`, `text_len`, `tool_target`, `short_path`, `activity_for(name, inp) -> (kind, label)`, `pretty_model`, `role_for`, `is_prompt_text`, `Session` (adds `read_streak`), `parse_file(path) -> {sid: Session}`, `merge_pieces(sid, pieces) -> Session`, `load_sessions(root) -> {sid: Session}`. `Session.reads[path]` is now the longest run of full reads with no edit in between, scratch and temp files excluded.

- [ ] **Step 1: Write the failing test**

Create `tests/test_transcripts.py`:

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_transcripts -v` (from the repo root; if that can't import `helpers`, use `python -m unittest discover -s tests -p "test_transcripts.py" -v`)
Expected: ERROR `cannot import name 'transcripts' from 'mallow'`.

- [ ] **Step 3: Write minimal implementation**

Create `mallow/transcripts.py` with this header:

```python
"""Reading Claude Code transcripts (~/.claude/projects/**/*.jsonl). Pure parsing: no threads, nothing written."""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

CHARS_PER_TOKEN = 4
AGENT_TOOLS = ("Task", "Agent")
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
SCRATCH_PARTS = ("/scratchpad/", "/appdata/local/temp/", "/tmp/", "/tool-results/")


def is_scratch(path: str) -> bool:
    """Claude's own scratch and temp files: reading those again and again is normal."""
    p = "/" + str(path or "").replace("\\", "/").lower().lstrip("/")
    return any(part in p for part in SCRATCH_PARTS)


def usage_parts(usage: dict) -> dict:
    """One API call's token counts, with cache writes split by lifetime (5 minutes or 1 hour)."""
    cc = usage.get("cache_creation") or {}
    cw_total = usage.get("cache_creation_input_tokens", 0) or 0
    cw1h = cc.get("ephemeral_1h_input_tokens", 0) or 0
    cw5 = cc.get("ephemeral_5m_input_tokens", cw_total - cw1h) or 0
    return {"in": usage.get("input_tokens", 0) or 0, "cw5": cw5, "cw1h": cw1h,
            "cr": usage.get("cache_read_input_tokens", 0) or 0, "out": usage.get("output_tokens", 0) or 0}


def note_read_or_edit(s, name: str, inp: dict) -> None:
    """Counts full reads of a file with no edit to it in between; s.reads keeps the longest such run."""
    fp = inp.get("file_path") or inp.get("notebook_path")
    if not fp:
        return
    if name in EDIT_TOOLS:
        s.read_streak[fp] = 0
    elif name == "Read" and not (inp.get("offset") or inp.get("limit")) and not is_scratch(fp):
        s.read_streak[fp] = s.read_streak.get(fp, 0) + 1
        s.reads[fp] = max(s.reads[fp], s.read_streak[fp])

```

Then append the parsing code from the 1.0 file verbatim (it is unchanged on this branch until Task 11):

```bash
sed -n '69,336p' mallow.py >> mallow/transcripts.py
```

Then make these exact edits in `mallow/transcripts.py`:

1. Delete the three section-comment lines copied from 1.0 that read `# ===...`, `# History report (all sessions)`, `# ===...` (just above `class Session:`).
2. In `activity_for`: `    if name == "Bash":` → `    if name in ("Bash", "PowerShell"):`
3. In `Session.__init__`, after `        self.reads = Counter()` add the line `        self.read_streak = {}         # path -> full reads since its last edit`
4. In `parse_file`, replace

```python
                    seen_msgs.add(key)
                    cc = usage.get("cache_creation") or {}
                    cw_total = usage.get("cache_creation_input_tokens", 0) or 0
                    cw1h = cc.get("ephemeral_1h_input_tokens", 0) or 0
                    cw5 = cc.get("ephemeral_5m_input_tokens", cw_total - cw1h) or 0
                    s.calls.append({
                        "key": key, "ts": ts, "model": msg.get("model") or "unknown",
                        "in": usage.get("input_tokens", 0) or 0, "cw5": cw5, "cw1h": cw1h,
                        "cr": usage.get("cache_read_input_tokens", 0) or 0,
                        "out": usage.get("output_tokens", 0) or 0, "sub": sub,
                    })
```

with

```python
                    seen_msgs.add(key)
                    s.calls.append({"key": key, "ts": ts, "model": msg.get("model") or "unknown", "sub": sub,
                                    **usage_parts(usage)})
```

5. In `parse_file`, replace

```python
                            if name == "Read" and not sub and isinstance(inp, dict) and inp.get("file_path"):
                                s.reads[inp["file_path"]] += 1
```

with

```python
                            if not sub and isinstance(inp, dict):
                                note_read_or_edit(s, name, inp)
```

6. In `merge_pieces`, replace `        out.reads.update(pc.reads)` with

```python
        for path, n in pc.reads.items():
            out.reads[path] = max(out.reads[path], n)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest discover -s tests -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add mallow/transcripts.py tests/test_transcripts.py
git commit -m "Move transcript parsing into mallow/transcripts.py; count re-reads strictly

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: history.py with the saved index

**Files:**
- Create: `mallow/history.py`
- Test: `tests/test_history.py`

**Interfaces:**
- Consumes: `transcripts.parse_file`, `transcripts.merge_pieces`, `transcripts.CHARS_PER_TOKEN`, `paths.state_dir`, `paths.read_json`, `paths.write_json_atomic`.
- Produces: `analyze(session) -> dict` (same keys as 1.0: `id, project, branch, title, start, end, minutes, cost, waste, hit, mood, tok, den, peak, baseline, prompts, calls, subCalls, subShare, compactions, models, tools, findings`); `HistoryIndex(root, index_path=None)` with `refresh() -> bool`, `refresh_async(min_interval=60) -> None`, `report() -> {"generated", "root", "sessions", "building", "progress": {"done","total"}}`. History imports `parse_file` by name, so tests patch `history.parse_file`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_history.py`:

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest discover -s tests -p "test_history.py" -v`
Expected: ERROR `cannot import name 'history' from 'mallow'`.

- [ ] **Step 3: Write minimal implementation**

Create `mallow/history.py` with this header:

```python
"""Past sessions: what each one cost and where usage went, kept in a saved index so a start only reads
transcript files that changed."""
from __future__ import annotations

import os
import threading
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from . import paths
from .transcripts import CHARS_PER_TOKEN, merge_pieces, parse_file

# 1 unit = 1 uncached input token on a Haiku-class model. Compares sessions with each other; not a bill.
WEIGHTS = {"input": 1.0, "cache_write_5m": 1.25, "cache_write_1h": 2.0, "cache_read": 0.1, "output": 5.0}
MODEL_MULT = [("haiku", 1.0), ("sonnet", 3.0), ("opus", 5.0)]
DEFAULT_MULT = 5.0
COLD_WRITE_MIN = 20_000
BIG_RESULT_TOKENS = 5_000
HEAVY_BASELINE = 30_000
INDEX_VERSION = 1
FRESH_SECONDS = 60

```

Append the analysis code from 1.0 verbatim:

```bash
sed -n '61,66p' mallow.py >> mallow/history.py
printf '\n\n' >> mallow/history.py
sed -n '339,464p' mallow.py >> mallow/history.py
```

Then make these exact edits in `mallow/history.py`:

1. In `analyze`, the re-read finding: `"detail": f"{path} was read {n} times",` → `"detail": f"{path} was read in full {n} times with no edit in between",`
2. In `analyze`, the big-result fix dictionary: after the `"Bash": "Piping the output through tail or grep, or using a quieter flag, keeps this small."` entry add
   `"PowerShell": "Piping the output through Select-Object -Last or Select-String, or a quieter flag, keeps this small.",`

Then append `HistoryIndex`:

```python


class HistoryIndex:
    """The history report, saved in ~/.mallow/index.json.

    files:    path -> {"size", "mtime", "sids"}   what each transcript file held when it was last read
    sessions: sid  -> {"files": [...], "a": analysis}
    A start with nothing changed only stats the files. A changed file is parsed again together with the other
    files of the sessions it holds, since a session's analysis needs all of its pieces."""

    def __init__(self, root, index_path=None):
        self.root = Path(root)
        self.index_path = Path(index_path) if index_path else paths.state_dir() / "index.json"
        self.lock = threading.Lock()          # guards the fields below
        self.refresh_lock = threading.Lock()  # one refresh at a time
        self.files = {}
        self.sessions = {}
        self.generated = None
        self.progress = {"done": 0, "total": 0}
        self.building = False
        self.last_refresh = 0.0
        self._report = None
        self._load()

    def _load(self):
        data = paths.read_json(self.index_path, {})
        if not isinstance(data, dict) or data.get("version") != INDEX_VERSION or data.get("root") != str(self.root):
            return
        if isinstance(data.get("files"), dict) and isinstance(data.get("sessions"), dict):
            self.files, self.sessions, self.generated = data["files"], data["sessions"], data.get("generated")

    def _save(self):
        with self.lock:
            data = {"version": INDEX_VERSION, "root": str(self.root), "generated": self.generated,
                    "files": self.files, "sessions": self.sessions}
            try:
                paths.write_json_atomic(self.index_path, data)
            except OSError:
                pass

    def _scan(self):
        found = {}
        if self.root.exists():
            for dirpath, _dirs, names in os.walk(self.root):
                for fn in names:
                    if not fn.endswith(".jsonl"):
                        continue
                    p = os.path.join(dirpath, fn)
                    try:
                        st = os.stat(p)
                    except OSError:
                        continue
                    found[p] = (st.st_size, st.st_mtime)
        return found

    def refresh(self) -> bool:
        """Bring the index up to date. True when anything changed."""
        with self.refresh_lock:
            found = self._scan()
            with self.lock:
                changed = [p for p, (size, mtime) in found.items()
                           if (self.files.get(p) or {}).get("size") != size or (self.files.get(p) or {}).get("mtime") != mtime]
                gone = [p for p in self.files if p not in found]
                if not changed and not gone:
                    return False
                affected = set()
                for p in changed + gone:
                    affected.update((self.files.get(p) or {}).get("sids", []))
                self.progress = {"done": 0, "total": len(changed)}
            parsed = {}
            for i, p in enumerate(changed):            # outside the lock: the page keeps the last good report
                parsed[p] = parse_file(Path(p))
                affected.update(parsed[p])
                with self.lock:
                    self.progress = {"done": i + 1, "total": len(changed)}
            with self.lock:
                for p in gone:
                    self.files.pop(p, None)
                for p in changed:
                    size, mtime = found[p]
                    self.files[p] = {"size": size, "mtime": mtime, "sids": sorted(parsed[p])}
                holders = defaultdict(list)
                for p, meta in self.files.items():
                    for sid in meta["sids"]:
                        if sid in affected:
                            holders[sid].append(p)
            cache = dict(parsed)
            results = {}
            for sid in affected:
                pieces = []
                for p in sorted(holders.get(sid, [])):
                    if p not in cache:
                        cache[p] = parse_file(Path(p))
                    if sid in cache[p]:
                        pieces.append(cache[p][sid])
                merged = merge_pieces(sid, pieces) if pieces else None
                a = analyze(merged) if merged and merged.calls else None
                results[sid] = (sorted(holders.get(sid, [])), a)
            with self.lock:
                for sid, (files, a) in results.items():
                    if a and a["end"]:
                        self.sessions[sid] = {"files": files, "a": a}
                    else:
                        self.sessions.pop(sid, None)
                self.generated = datetime.now(timezone.utc).isoformat()
                self._report = None
            self._save()
            return True

    def refresh_async(self, min_interval: float = FRESH_SECONDS) -> None:
        """Start a refresh in the background unless one is running or the last one was recent."""
        with self.lock:
            if self.building or time.time() - self.last_refresh < min_interval:
                return
            self.building = True
            self.last_refresh = time.time()

        def run():
            try:
                self.refresh()
            except Exception as e:                    # one bad file must not stop the app
                print(f"History refresh failed: {e!r}")
            finally:
                with self.lock:
                    self.building = False

        threading.Thread(target=run, daemon=True).start()

    def report(self) -> dict:
        with self.lock:
            if self._report is None:
                self._report = [s["a"] for s in self.sessions.values()]
            return {"generated": self.generated or datetime.now(timezone.utc).isoformat(), "root": str(self.root),
                    "sessions": self._report, "building": self.building, "progress": dict(self.progress)}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest discover -s tests -v`
Expected: all PASS (the speed test takes a few seconds to write its 1,000 files).

- [ ] **Step 5: Commit**

```bash
git add mallow/history.py tests/test_history.py
git commit -m "History index: per-session analysis saved in ~/.mallow/index.json, only changed files re-read

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: alerts.py

**Files:**
- Create: `mallow/alerts.py`
- Test: `tests/test_alerts.py`

**Interfaces:**
- Consumes: `paths.state_dir`, `paths.read_json`, `paths.write_json_atomic`.
- Produces: constants `BIG_RESULT_TOKENS=20000`, `SHOW_PER_SESSION=3`, `KEEP_SECONDS=43200`; `StuckWatch().push(tool, label, failed) -> (title, detail) | None`; `ContextWatch().check(tokens, window) -> (title, detail) | None`; `big_result(label, tokens) -> (title, detail) | None`; `AlertBook(path=None, clock=time.time)` with `add(session, kind, title, detail, at=None) -> dict | None`, `dismiss(id_or_star)`, `end_session(session)`, `prune()`, `for_session(session) -> list` (newest first). An alert is `{"id","session","kind","title","detail","at"}`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_alerts.py`:

```python
import json
import unittest

from helpers import Sandbox

from mallow import alerts


class Rules(unittest.TestCase):
    def test_same_failure_three_times(self):
        w = alerts.StuckWatch()
        self.assertIsNone(w.push("Bash", "run npm test", True))
        self.assertIsNone(w.push("Bash", "run npm test", True))
        title, detail = w.push("Bash", "run npm test", True)
        self.assertIn("same error", title)
        self.assertIn("run npm test", detail)
        self.assertIsNone(w.push("Bash", "run npm test", True))     # a new stretch starts counting again

    def test_five_of_six_failures(self):
        w = alerts.StuckWatch()
        got = [w.push("Bash", f"run step {i}", i != 2) is not None for i in range(6)]
        self.assertEqual(got, [False, False, False, False, False, True])

    def test_successes_break_the_run(self):
        w = alerts.StuckWatch()
        for failed in (True, True, False, True, True):
            self.assertIsNone(w.push("Bash", "run x", failed))

    def test_big_result_threshold(self):
        self.assertIsNone(alerts.big_result("Read x", 19_999))
        self.assertIn("20,000", alerts.big_result("Read x", 20_000)[1])

    def test_context_alert_once_per_crossing(self):
        w = alerts.ContextWatch()
        self.assertIsNone(w.check(150_000, 200_000))
        self.assertIsNotNone(w.check(170_000, 200_000))
        self.assertIsNone(w.check(190_000, 200_000))
        self.assertIsNone(w.check(100_000, 200_000))                 # below 60%: armed again
        self.assertIsNotNone(w.check(165_000, 200_000))
        self.assertIsNone(w.check(5, 0))


class Book(Sandbox):
    def setUp(self):
        super().setUp()
        self.now = 1_000_000.0
        self.path = self.home / ".mallow" / "state.json"

    def book(self):
        return alerts.AlertBook(self.path, clock=lambda: self.now)

    def test_add_dedupes_and_lists_newest_first(self):
        b = self.book()
        first = b.add("s1", "stuck", "T", "D1")
        self.assertIsNone(b.add("s1", "stuck", "T", "D1"))
        self.now += 1
        b.add("s1", "big_result", "T", "D2")
        self.assertEqual([a["detail"] for a in b.for_session("s1")], ["D2", "D1"])
        self.assertEqual(first["session"], "s1")
        self.assertEqual(b.for_session("s2"), [])

    def test_dismiss_one_and_all(self):
        b = self.book()
        a = b.add("s1", "stuck", "T", "D1")
        b.add("s2", "stuck", "T", "D2")
        b.dismiss(a["id"])
        self.assertEqual(b.for_session("s1"), [])
        b.dismiss("*")
        self.assertEqual(b.for_session("s2"), [])

    def test_session_end_clears_its_alerts(self):
        b = self.book()
        b.add("s1", "stuck", "T", "D1")
        b.add("s2", "stuck", "T", "D2")
        b.end_session("s1")
        self.assertEqual(b.for_session("s1"), [])
        self.assertEqual(len(b.for_session("s2")), 1)

    def test_alerts_expire_after_12_hours_and_survive_a_restart_until_then(self):
        b = self.book()
        b.add("s1", "stuck", "T", "D1")
        self.now += 11 * 3600
        self.assertEqual(len(self.book().for_session("s1")), 1)      # reloaded from disk
        self.now += 2 * 3600
        self.assertEqual(self.book().for_session("s1"), [])
        b.prune()
        self.assertEqual(b.for_session("s1"), [])

    def test_at_most_ten_kept_per_session(self):
        b = self.book()
        for i in range(12):
            b.add("s1", "stuck", "T", f"D{i}")
        details = [a["detail"] for a in b.for_session("s1")]
        self.assertEqual(len(details), 10)
        self.assertNotIn("D0", details)

    def test_old_1_0_state_file_is_ignored(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps({"incidents": [{"id": "x", "kind": "reread", "title": "t", "detail": "d"}],
                                         "acked": ["y"]}), encoding="utf-8")
        self.assertEqual(self.book().items, [])
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest discover -s tests -p "test_alerts.py" -v`
Expected: ERROR `cannot import name 'alerts' from 'mallow'`.

- [ ] **Step 3: Write minimal implementation**

Create `mallow/alerts.py`:

```python
"""Live alerts: few, tied to one session, each about something the person can act on now (spec 6.3).

  stuck       the same tool and label failed 3 times in a row, or 5 of the last 6 tool calls failed
  big_result  one main-thread tool result over 20,000 tokens
  context     context passes 80% of the window, once per crossing (armed again below 60%)
Alerts clear when dismissed, when their session ends, or after 12 hours."""
from __future__ import annotations

import hashlib
import threading
import time

from . import paths

BIG_RESULT_TOKENS = 20_000
CONTEXT_ALERT_AT = 0.80
CONTEXT_REARM_AT = 0.60
KEEP_SECONDS = 12 * 3600
SHOW_PER_SESSION = 3
MAX_PER_SESSION = 10


class StuckWatch:
    """One session's tool results, watched for Claude going in circles. One alert per bad stretch."""

    def __init__(self):
        self.recent = []

    def push(self, tool: str, label: str, failed: bool):
        self.recent = (self.recent + [(tool, label, failed)])[-6:]
        last3 = self.recent[-3:]
        if len(last3) == 3 and all(f for _, _, f in last3) and len({(t, l) for t, l, _ in last3}) == 1:
            self.recent = []
            return ("Claude keeps hitting the same error",
                    f"The same step failed 3 times in a row ({label}). If Claude isn't getting closer, press Esc "
                    "and point it in a new direction. Every retry re-sends the whole conversation.")
        if len(self.recent) == 6 and sum(1 for *_, f in self.recent if f) >= 5:
            self.recent = []
            return ("Lots of failures in a row",
                    "5 of Claude's last 6 tool calls failed. If it's going in circles, press Esc and redirect it "
                    "before it spends more.")
        return None


class ContextWatch:
    """Context passing 80% of the window: once per crossing, armed again once it drops below 60%."""

    def __init__(self):
        self.armed = True

    def check(self, tokens: int, window: int):
        if not window:
            return None
        share = tokens / window
        if share < CONTEXT_REARM_AT:
            self.armed = True
            return None
        if share >= CONTEXT_ALERT_AT and self.armed:
            self.armed = False
            return ("Context is filling up",
                    f"This session is {round(share * 100)}% full ({tokens // 1000}k of {window // 1000}k tokens). "
                    "A /clear between tasks keeps every message cheaper.")
        return None


def big_result(label: str, tokens: int):
    if tokens < BIG_RESULT_TOKENS:
        return None
    return ("A huge tool result",
            f"{label} returned about {tokens:,} tokens. It now rides along on every later message in this session.")


class AlertBook:
    """Every live alert, by session. Saved to ~/.mallow/state.json, and only for 12 hours."""

    def __init__(self, path=None, clock=time.time):
        self.path = path or paths.state_dir() / "state.json"
        self.clock = clock
        self.lock = threading.Lock()
        self.items = []                      # oldest first: {"id","session","kind","title","detail","at"}
        self._load()

    def _load(self):
        data = paths.read_json(self.path, {})
        items = data.get("alerts") if isinstance(data, dict) else None
        now = self.clock()
        self.items = [a for a in (items if isinstance(items, list) else [])
                      if isinstance(a, dict) and a.get("id") and a.get("session")
                      and now - float(a.get("at") or 0) < KEEP_SECONDS]

    def _save(self):
        try:
            paths.write_json_atomic(self.path, {"alerts": self.items})
        except OSError:
            pass

    def add(self, session: str, kind: str, title: str, detail: str, at=None):
        at = self.clock() if at is None else float(at)
        with self.lock:
            if any(a["session"] == session and a["kind"] == kind and a["detail"] == detail for a in self.items):
                return None
            aid = hashlib.sha1(f"{session}|{kind}|{at}|{detail}".encode()).hexdigest()[:12]
            alert = {"id": aid, "session": session, "kind": kind, "title": title, "detail": detail, "at": at}
            self.items.append(alert)
            mine = [a for a in self.items if a["session"] == session]
            if len(mine) > MAX_PER_SESSION:
                oldest = mine[0]["id"]
                self.items = [a for a in self.items if a["id"] != oldest]
            self._save()
            return dict(alert)

    def dismiss(self, aid: str) -> None:
        with self.lock:
            self.items = [] if aid == "*" else [a for a in self.items if a["id"] != aid]
            self._save()

    def end_session(self, session: str) -> None:
        with self.lock:
            keep = [a for a in self.items if a["session"] != session]
            if len(keep) != len(self.items):
                self.items = keep
                self._save()

    def prune(self) -> None:
        now = self.clock()
        with self.lock:
            keep = [a for a in self.items if now - a["at"] < KEEP_SECONDS]
            if len(keep) != len(self.items):
                self.items = keep
                self._save()

    def for_session(self, session: str) -> list:
        """This session's alerts, newest first."""
        now = self.clock()
        with self.lock:
            return [dict(a) for a in reversed(self.items) if a["session"] == session and now - a["at"] < KEEP_SECONDS]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest discover -s tests -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add mallow/alerts.py tests/test_alerts.py
git commit -m "Alert rules and AlertBook: per session, 12-hour lifetime, no global pile-up

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: plugin_state.py (the plugin's reports)

**Files:**
- Create: `mallow/plugin_state.py`
- Test: `tests/test_plugin_state.py`
- Modify: `docs/superpowers/specs/2026-12-01-mallow-overhaul-design.md` (section 5.1 payload)

**Interfaces:**
- Produces: `STATES`, `FRESH_SECONDS=45`, `MAX_BODY=16384`; `validate(body) -> (report | None, reason)`; `PluginReports(clock=time.time)` with `accept(body) -> (ok, reason)`, `fresh(max_age=45) -> {sid: report}`, `latest_limits() -> list`. A stored report has the validated fields plus `received` (when it arrived) and `changed` (when its state or activity last changed). Validated fields: `session, state, cwd, title, activity, activityKind, waitReason, subagents[{id,type,label}], model, context{tokens,window,percent}, cache{lastTurnEnd,ttlSeconds,hitRate}, limits[{kind,percent,resetsAt}], costUsd, sent`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_plugin_state.py`:

```python
import unittest

from mallow import plugin_state as P


def body(**kw):
    b = {"v": 1, "session": "s1", "state": "working", "cwd": "/w/app", "title": "Fix login",
         "activity": "running npm test", "activityKind": "bash", "model": "claude-opus-5-5",
         "context": {"tokens": 120000, "window": 1000000, "percent": 12},
         "cache": {"lastTurnEnd": 1796140000000, "ttlSeconds": 3600, "hitRate": 0.94},
         "limits": [{"kind": "five_hour", "percent": 23, "resetsAt": "2026-12-01T20:00:00Z"}],
         "subagents": [{"id": "toolu_1", "type": "Explore", "label": "find the parser"}], "sent": 1}
    b.update(kw)
    return b


class Validate(unittest.TestCase):
    def test_good_report(self):
        r, err = P.validate(body())
        self.assertEqual(err, None)
        self.assertEqual(r["state"], "working")
        self.assertEqual(r["context"], {"tokens": 120000, "window": 1000000, "percent": 12})
        self.assertEqual(r["subagents"], [{"id": "toolu_1", "type": "Explore", "label": "find the parser"}])
        self.assertEqual(r["activityKind"], "bash")

    def test_refuses_missing_or_wrong_basics(self):
        for bad in ({}, body(v=2), body(session=""), body(session=5), body(state="dancing"), [1, 2]):
            r, err = P.validate(bad)
            self.assertIsNone(r)
            self.assertTrue(err)

    def test_cleans_odd_fields(self):
        r, _ = P.validate(body(title="x" * 999, context="lots", limits=[{"kind": "seven_day", "percent": 140},
                                                                     {"kind": "five_hour", "percent": "high"}],
                               subagents="many", evil={"a": 1}, cache={"ttlSeconds": True}))
        self.assertEqual(len(r["title"]), 200)
        self.assertEqual(r["context"], {"tokens": 0, "window": 0, "percent": None})
        self.assertEqual(r["limits"], [{"kind": "seven_day", "percent": 100.0, "resetsAt": None}])
        self.assertEqual(r["subagents"], [])
        self.assertNotIn("evil", r)
        self.assertEqual(r["cache"]["ttlSeconds"], 0)


class Store(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        self.store = P.PluginReports(clock=lambda: self.now)

    def test_fresh_reports_and_staleness(self):
        self.assertEqual(self.store.accept(body()), (True, ""))
        self.assertIn("s1", self.store.fresh())
        self.now += 46
        self.assertEqual(self.store.fresh(), {})

    def test_changed_only_moves_when_state_or_activity_changes(self):
        self.store.accept(body())
        self.now += 15
        self.store.accept(body())                                   # heartbeat
        self.assertEqual(self.store.fresh()["s1"]["changed"], 1000.0)
        self.assertEqual(self.store.fresh()["s1"]["received"], 1015.0)
        self.now += 5
        self.store.accept(body(state="needs_ok", waitReason="Bash wants approval"))
        self.assertEqual(self.store.fresh()["s1"]["changed"], 1020.0)

    def test_latest_limits_come_from_the_newest_report(self):
        self.store.accept(body(session="a", limits=[{"kind": "five_hour", "percent": 10}]))
        self.now += 1
        self.store.accept(body(session="b", limits=[{"kind": "five_hour", "percent": 30}]))
        self.assertEqual(self.store.latest_limits()[0]["percent"], 30.0)

    def test_rejects_bad_reports(self):
        ok, err = self.store.accept(body(state="nope"))
        self.assertFalse(ok)
        self.assertEqual(self.store.fresh(), {})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest discover -s tests -p "test_plugin_state.py" -v`
Expected: ERROR `cannot import name 'plugin_state' from 'mallow'`.

- [ ] **Step 3: Write minimal implementation**

Create `mallow/plugin_state.py`:

```python
"""Reports from the Mallow plugin running inside each Claude Code session (spec section 5.1)."""
from __future__ import annotations

import threading
import time

STATES = ("working", "needs_ok", "your_turn", "idle", "ended")
FRESH_SECONDS = 45
FORGET_SECONDS = 6 * 3600
MAX_BODY = 16 * 1024


def _str(v, n):
    return v[:n] if isinstance(v, str) else None


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _dict(v):
    return v if isinstance(v, dict) else {}


def _list(v, n):
    return v[:n] if isinstance(v, list) else []


def validate(body):
    """A clean report from a posted body, or (None, reason). Unknown fields are dropped."""
    if not isinstance(body, dict) or body.get("v") != 1:
        return None, "not a version 1 report"
    sid, state = _str(body.get("session"), 80), body.get("state")
    if not sid or state not in STATES:
        return None, "missing session or state"
    ctx, cache = _dict(body.get("context")), _dict(body.get("cache"))
    subs = [{"id": _str(a.get("id"), 80), "type": _str(a.get("type"), 60) or "", "label": _str(a.get("label"), 120) or ""}
            for a in _list(body.get("subagents"), 20) if isinstance(a, dict) and _str(a.get("id"), 80)]
    limits = [{"kind": _str(l.get("kind"), 40), "percent": max(0.0, min(100.0, float(l["percent"]))),
               "resetsAt": _str(l.get("resetsAt"), 40)}
              for l in _list(body.get("limits"), 6)
              if isinstance(l, dict) and _str(l.get("kind"), 40) and _num(l.get("percent")) is not None]
    return {
        "session": sid, "state": state,
        "cwd": _str(body.get("cwd"), 500) or "", "title": _str(body.get("title"), 200) or "",
        "activity": _str(body.get("activity"), 120), "activityKind": _str(body.get("activityKind"), 20),
        "waitReason": _str(body.get("waitReason"), 200), "subagents": subs,
        "model": _str(body.get("model"), 80) or "",
        "context": {"tokens": int(_num(ctx.get("tokens")) or 0), "window": int(_num(ctx.get("window")) or 0),
                    "percent": _num(ctx.get("percent"))},
        "cache": {"lastTurnEnd": _num(cache.get("lastTurnEnd")), "ttlSeconds": int(_num(cache.get("ttlSeconds")) or 0),
                  "hitRate": _num(cache.get("hitRate"))},
        "limits": limits, "costUsd": _num(body.get("costUsd")), "sent": _num(body.get("sent")),
    }, None


class PluginReports:
    """The newest report from each session."""

    def __init__(self, clock=time.time):
        self.clock = clock
        self.lock = threading.Lock()
        self.latest = {}

    def accept(self, body):
        report, err = validate(body)
        if report is None:
            return False, err
        now = self.clock()
        with self.lock:
            prev = self.latest.get(report["session"])
            same = prev is not None and (prev["state"], prev["activity"]) == (report["state"], report["activity"])
            report["received"] = now
            report["changed"] = prev["changed"] if same else now
            self.latest[report["session"]] = report
        return True, ""

    def fresh(self, max_age: float = FRESH_SECONDS) -> dict:
        now = self.clock()
        with self.lock:
            self.latest = {k: r for k, r in self.latest.items() if now - r["received"] < FORGET_SECONDS}
            return {k: dict(r) for k, r in self.latest.items() if now - r["received"] <= max_age}

    def latest_limits(self) -> list:
        with self.lock:
            with_limits = [r for r in self.latest.values() if r["limits"]]
            return [dict(l) for l in max(with_limits, key=lambda r: r["received"])["limits"]] if with_limits else []
```

In the spec, section 5.1 payload, add the line `"activityKind": "bash",` right after `"activity": "running npm test",` and add this bullet after the payload block: `- activityKind is the activity's kind (edit, read, bash, web, agent, plan, think, other), used to pick an icon.`

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest discover -s tests -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add mallow/plugin_state.py tests/test_plugin_state.py docs/superpowers/specs/2026-12-01-mallow-overhaul-design.md
git commit -m "Validate and keep the plugin's session reports

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: live.py (watcher plus plugin reports)

**Files:**
- Create: `mallow/live.py`
- Test: `tests/test_live.py`

**Interfaces:**
- Consumes: `alerts.StuckWatch`, `alerts.ContextWatch`, `alerts.big_result`, `alerts.AlertBook`, `alerts.SHOW_PER_SESSION`; `plugin_state.PluginReports`; transcript helpers from Task 2.
- Produces: `Watcher(root, alerts, reports, start=None, clock=time.time)` with `scan(now=None)`, `records(now=None) -> list[record]`, `snapshot(since=0, want=None, now=None) -> dict`. A record: `id, title, project, branch, state (working|needs_ok|your_turn|idle), status (1.0 vocabulary: working|thinking|your_turn|idle), source (plugin|transcript), estimated, activity ({kind,label,tool} or None), waitReason, quiet, turnStart, model, ctx, ctxWindow, cacheExpires, cacheTtl, subagents [{id,role,type,label}], journal {turns,edits,commands,fixes,files}, bug, at, alerts (newest 3), alertCount`. The snapshot keeps the 1.0 page's keys (`now, seq, focus, agents, incidents, events, pinned, sessions`) and adds `records` and `limits`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_live.py`:

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest discover -s tests -p "test_live.py" -v`
Expected: ERROR `No module named 'mallow.live'`.

- [ ] **Step 3: Write minimal implementation**

Create `mallow/live.py`:

```python
"""Live sessions: what each Claude Code session is doing right now (spec 5.3).

Two sources, merged per session:
  transcripts     ~/.claude/projects/**/*.jsonl, read incrementally. Works for every session, but can't see
                  permission prompts or plan limits, so these records are marked "estimated".
  plugin reports  posted by the Mallow plugin inside each session (plugin_state.py). Exact. A fresh one wins."""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import alerts as A
from .transcripts import (AGENT_TOOLS, CHARS_PER_TOKEN, EDIT_TOOLS, activity_for, is_prompt_text, parse_ts,
                          pretty_model, role_for, text_len, tool_target, usage_parts)

LIVE_WINDOW_SECONDS = 6 * 3600     # files touched this recently are watched live
YOUR_TURN_SECONDS = 30 * 60        # "your turn" becomes idle after this long without a reply
COMMAND_TOOLS = ("Bash", "PowerShell")
OLD_STATUS = {"working": "working", "needs_ok": "working", "your_turn": "your_turn", "idle": "idle", "ended": "idle"}
TRANSCRIPT_STATE = {"working": "working", "thinking": "working", "your_turn": "your_turn", "idle": "idle"}


class LiveFile:
    """Incrementally reads one transcript file and keeps its live state."""

    def __init__(self, path, is_sub, parent_sid):
        self.path = path
        self.is_sub = is_sub
        self.parent_sid = parent_sid
        self.offset = 0
        self.partial = b""
        self.skip_partial = False
        self.mtime = 0.0
        self.sid = None
        self.cwd = None
        self.branch = None
        self.title = None
        self.summary = None
        self.pending = {}            # tool_use_id -> info
        self.last_kind = None        # prompt | tool_result | assistant_tool | assistant_text | assistant_end | interrupted
        self.last_ts = None
        self.first_ts = None
        self.turn_start = None
        self.last_call = None
        self.seen = set()
        self.ttl_1h = False
        self.journal = Counter()
        self.files = set()
        self.bash_failing = False
        self.stuck = A.StuckWatch()
        self.launches = []           # (ts, type, description, tool_use_id) for Agent tool calls
        self.last_status = None

    def active_at(self):
        """When the session last really did something. Claude Code sometimes touches old files
        (adding summaries), so the file's modified time alone can make a stale session look live."""
        return self.last_ts.timestamp() if self.last_ts else self.mtime

    def status(self, now):
        idle_for = now - self.active_at()
        if self.last_kind in ("assistant_end", "interrupted"):
            return "your_turn" if idle_for < YOUR_TURN_SECONDS else "idle"
        if self.pending:
            return "working" if idle_for < 900 else "idle"
        if self.last_kind in ("prompt", "tool_result"):
            return "thinking" if idle_for < 600 else "idle"
        if self.last_kind == "assistant_text":
            if idle_for < 6:
                return "thinking"
            return "your_turn" if idle_for < YOUR_TURN_SECONDS else "idle"
        if self.last_kind == "assistant_tool":
            return "working" if idle_for < 900 else "idle"
        return "idle"

    def current_activity(self):
        if not self.pending:
            return None
        tools = [i for i in self.pending.values() if i["name"] not in AGENT_TOOLS]
        if tools:
            info = max(tools, key=lambda i: i["seq"])
            return {"kind": info["kind"], "label": info["label"], "tool": info["name"]}
        n = len(self.pending)
        return {"kind": "agent", "label": f"working with {n} helper{'s' if n != 1 else ''}", "tool": "Agent"}


class Watcher:
    FULL_SCAN_EVERY = 15        # seconds between walks of the whole folder; known live files are checked every scan
    FIRST_READ_MAX = 32 << 20   # a long transcript opened for the first time: only its last 32 MB matter

    def __init__(self, root, alerts, reports, start=None, clock=time.time):
        self.root = Path(root)
        self.alerts = alerts
        self.reports = reports
        self.clock = clock
        self.start = clock() if start is None else start
        self.lock = threading.Lock()
        self.files = {}              # path -> LiveFile
        self.events = []             # recent transient events for the page's animations
        self.seq = 0
        self.tool_seq = 0
        self.walked = 0.0
        self.ctx_watch = {}          # session id -> alerts.ContextWatch
        self.ended = {}              # session id -> when its plugin said it ended

    # -- events and alerts --
    def emit(self, lf, rec_ts, etype, **data):
        if rec_ts is None or rec_ts.timestamp() < self.start - 2:
            return          # only react to things that happen while Mallow is open
        self.seq += 1
        self.events.append({"seq": self.seq, "type": etype, "session": lf.parent_sid or lf.sid, "sub": lf.is_sub, **data})
        if len(self.events) > 200:
            self.events = self.events[-200:]

    def _alert(self, lf, rec_ts, kind, hit):
        """Raise an alert from a rule's (title, detail), only for things that happen while Mallow is open."""
        if not hit or rec_ts is None or rec_ts.timestamp() < self.start - 2 or not lf.sid:
            return
        self.alerts.add(lf.sid, kind, hit[0], hit[1], at=rec_ts.timestamp())
        self.emit(lf, rec_ts, "incident", kind=kind)

    # -- scanning --
    def scan(self, now=None):
        now = self.clock() if now is None else now
        if self.root.exists():
            self._read_changed(now)
        self._after_scan(now)

    def _read_changed(self, now):
        if now - self.walked >= self.FULL_SCAN_EVERY:
            self.walked = now
            paths = []
            for dirpath, _dirs, filenames in os.walk(self.root):
                paths.extend(os.path.join(dirpath, fn) for fn in filenames if fn.endswith(".jsonl"))
            with self.lock:                             # forget files that went quiet long ago
                for p, lf in list(self.files.items()):
                    if now - lf.mtime > LIVE_WINDOW_SECONDS and lf.status(now) == "idle":
                        del self.files[p]
                        if not lf.is_sub and lf.sid:
                            self.alerts.end_session(lf.sid)
                            self.ctx_watch.pop(lf.sid, None)
        else:
            with self.lock:
                paths = set(self.files)
                live = [lf for lf in self.files.values() if now - lf.mtime < 3600]
            dirs = set()                                # new sessions and subagents appear next to live files
            for lf in live:
                d = os.path.dirname(lf.path)
                dirs.add(d)
                if not lf.is_sub:
                    dirs.add(os.path.join(d, Path(lf.path).stem, "subagents"))
            for d in dirs:
                try:
                    with os.scandir(d) as it:
                        paths.update(e.path for e in it if e.name.endswith(".jsonl"))
                except OSError:
                    continue
        for p in paths:
            try:
                st = os.stat(p)
            except OSError:
                continue
            if now - st.st_mtime > LIVE_WINDOW_SECONDS:
                continue
            lf = self.files.get(p)
            if lf is None:
                is_sub = "subagents" in Path(p).parts
                lf = LiveFile(p, is_sub, Path(p).parent.parent.name if is_sub else None)
                if st.st_size > self.FIRST_READ_MAX:
                    lf.offset = st.st_size - self.FIRST_READ_MAX
                    lf.skip_partial = True
                with self.lock:
                    self.files[p] = lf
            if st.st_size < lf.offset:                 # the file was rewritten
                lf.offset, lf.partial = 0, b""
            if st.st_size > lf.offset:
                self._read(lf)
            lf.mtime = st.st_mtime

    def _read(self, lf):
        try:
            with open(lf.path, "rb") as fh:
                fh.seek(lf.offset)
                chunk = fh.read()
                lf.offset = fh.tell()
        except OSError:
            return
        lines = (lf.partial + chunk).split(b"\n")
        lf.partial = lines.pop()
        if lf.skip_partial:                             # started mid-file: the first line is a fragment
            lf.skip_partial = False
            lines = lines[1:]
        with self.lock:
            for raw in lines:
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    rec = json.loads(raw.decode("utf-8", errors="replace"))
                except ValueError:
                    continue
                if isinstance(rec, dict):
                    self._process(lf, rec)

    def _process(self, lf, rec):
        ts = parse_ts(rec.get("timestamp"))
        if ts:
            lf.last_ts = ts
            lf.first_ts = lf.first_ts or ts
        lf.sid = lf.sid or rec.get("sessionId")
        lf.cwd = lf.cwd or rec.get("cwd")
        lf.branch = lf.branch or rec.get("gitBranch")
        rtype = rec.get("type")
        if rtype == "summary" and rec.get("summary"):
            lf.summary = rec["summary"]
            return
        if rec.get("isCompactSummary") or (rtype == "system" and rec.get("subtype") == "compact_boundary"):
            return                                       # compactions are a History finding, not a live alert
        msg = rec.get("message")
        if not isinstance(msg, dict):
            return
        side = lf.is_sub or bool(rec.get("isSidechain"))
        if rtype == "user":
            self._user(lf, rec, ts, msg.get("content"), side)
        elif rtype == "assistant":
            self._assistant(lf, rec, ts, msg, side)

    def _prompt_text(self, lf, rec, ts, text, side):
        t = (text or "").strip()
        if t.startswith("[Request interrupted"):
            lf.pending.clear()
            lf.last_kind = "interrupted"
        elif not rec.get("isMeta") and is_prompt_text(t):
            lf.title = lf.title or t.splitlines()[0][:90]
            if not side:
                lf.turn_start = ts
                self.emit(lf, ts, "prompt")
            lf.last_kind = "prompt"

    def _user(self, lf, rec, ts, content, side):
        if isinstance(content, str):
            self._prompt_text(lf, rec, ts, content, side)
            return
        if not isinstance(content, list):
            return
        for b in content:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "text":
                self._prompt_text(lf, rec, ts, b.get("text"), side)
            elif b.get("type") == "tool_result":
                self._tool_result(lf, ts, b, side)

    def _tool_result(self, lf, ts, b, side):
        info = lf.pending.pop(b.get("tool_use_id"), None)
        lf.last_kind = "tool_result"
        if not info:
            return
        err = bool(b.get("is_error"))
        name = info["name"]
        if name in COMMAND_TOOLS:
            lf.journal["commands"] += 1
            if err:
                if not lf.bash_failing:
                    self.emit(lf, ts, "bug", label=info["label"])
                lf.bash_failing = True
            elif lf.bash_failing:
                lf.bash_failing = False
                lf.journal["fixes"] += 1
                self.emit(lf, ts, "squash")
        elif name in EDIT_TOOLS:
            lf.journal["edits"] += 1
            if info.get("target"):
                lf.files.add(info["target"])
            self.emit(lf, ts, "edit_fail" if err else "edit_ok")
        if not side:
            self._alert(lf, ts, "stuck", lf.stuck.push(name, info["label"], err))
            toks = text_len(b.get("content")) // CHARS_PER_TOKEN
            self._alert(lf, ts, "big_result", A.big_result(info["label"], toks))

    def _assistant(self, lf, rec, ts, msg, side):
        usage = msg.get("usage") or {}
        key = (msg.get("id"), rec.get("requestId"))
        if usage and key != (None, None) and key not in lf.seen:
            lf.seen.add(key)
            u = usage_parts(usage)
            if u["cw1h"]:
                lf.ttl_1h = True
            if not side or lf.is_sub:
                lf.last_call = {"ts": ts, "model": msg.get("model") or "", "in": u["in"],
                                "cw": u["cw5"] + u["cw1h"], "cr": u["cr"]}
        had_tool = False
        content = msg.get("content")
        if isinstance(content, list):
            for b in content:
                if not (isinstance(b, dict) and b.get("type") == "tool_use"):
                    continue
                had_tool = True
                name = b.get("name", "?")
                inp = b.get("input") or {}
                kind, label = activity_for(name, inp)
                self.tool_seq += 1
                lf.pending[b.get("id")] = {"name": name, "kind": kind, "label": label, "seq": self.tool_seq,
                                           "target": tool_target(inp), "ts": ts}
                if name in AGENT_TOOLS and isinstance(inp, dict):
                    lf.launches.append((ts, inp.get("subagent_type") or "", inp.get("description") or "", b.get("id")))
                if not side:
                    self.emit(lf, ts, "tool", kind=kind, label=label)
        stop = msg.get("stop_reason")
        lf.last_kind = "assistant_tool" if had_tool else "assistant_end" if stop == "end_turn" else "assistant_text"

    def _after_scan(self, now):
        with self.lock:
            for lf in self.files.values():              # turn ends: a main file that went quiet after a reply
                st = lf.status(now)
                if lf.last_status in ("working", "thinking") and st == "your_turn" and not lf.is_sub:
                    end = lf.last_ts.timestamp() if lf.last_ts else now
                    begin = lf.turn_start.timestamp() if lf.turn_start else end
                    lf.journal["turns"] += 1
                    self.emit(lf, lf.last_ts or datetime.now(timezone.utc), "turn_end", secs=max(0, int(end - begin)))
                lf.last_status = st
        for sid, rep in self.reports.fresh().items():
            if rep["state"] == "ended" and sid not in self.ended:
                self.ended[sid] = rep["received"]
                self.alerts.end_session(sid)
                self.ctx_watch.pop(sid, None)
        for r in self.records(now):
            if r["at"] < self.start - 2:
                continue
            hit = self.ctx_watch.setdefault(r["id"], A.ContextWatch()).check(r["ctx"], r["ctxWindow"])
            if hit:
                self.alerts.add(r["id"], "context", hit[0], hit[1], at=now)
        self.alerts.prune()

    # -- one record per session --
    def records(self, now=None):
        now = self.clock() if now is None else now
        fresh = self.reports.fresh()
        out = {}
        with self.lock:
            for f in self.files.values():
                if f.is_sub or not f.sid or now - f.active_at() >= LIVE_WINDOW_SECONDS:
                    continue
                if f.sid in self.ended and f.active_at() <= self.ended[f.sid]:
                    continue
                if f.sid in out and out[f.sid]["at"] >= f.active_at():
                    continue                             # a session with two main files: keep the newer
                out[f.sid] = self._from_transcript(f, now)
        for sid, rep in fresh.items():
            if rep["state"] == "ended":
                out.pop(sid, None)
            else:
                out[sid] = self._from_report(rep, out.get(sid), now)
        recs = sorted(out.values(), key=lambda r: -r["at"])
        for r in recs:
            mine = self.alerts.for_session(r["id"])
            r["alerts"] = mine[:A.SHOW_PER_SESSION]
            r["alertCount"] = len(mine)
        return recs

    def _from_transcript(self, f, now):
        """A record from what the transcript shows (the caller holds the lock)."""
        st = f.status(now)
        lc = f.last_call
        ttl = 3600 if f.ttl_1h else 300
        ctx_tokens = (lc["in"] + lc["cw"] + lc["cr"]) if lc else 0
        model = (lc or {}).get("model", "")
        return {
            "id": f.sid, "title": f.summary or f.title or "Untitled session", "project": f.cwd or "",
            "branch": f.branch or "", "state": TRANSCRIPT_STATE[st], "status": st,
            "source": "transcript", "estimated": True,
            "activity": f.current_activity() if st == "working" else None, "waitReason": None,
            # transcripts don't record permission prompts; a tool that's quiet for a while may be one
            "quiet": st == "working" and now - f.active_at() > 20
                     and any(i["name"] not in AGENT_TOOLS for i in f.pending.values()),
            "turnStart": f.turn_start.timestamp() if f.turn_start else None,
            "model": pretty_model(model), "ctx": ctx_tokens,
            "ctxWindow": 1_000_000 if ("1m" in model.lower() or ctx_tokens > 200_000) else 200_000,
            "cacheExpires": (lc["ts"].timestamp() + ttl) if lc and lc["ts"] else None, "cacheTtl": ttl,
            "subagents": self._subagents(f, now),
            "journal": {"turns": f.journal["turns"], "edits": f.journal["edits"], "commands": f.journal["commands"],
                        "fixes": f.journal["fixes"], "files": len(f.files)},
            "bug": f.bash_failing, "at": f.active_at(),
        }

    def _subagents(self, focus, now):
        """One session's subagents that are still running (the caller holds the lock)."""
        subs = sorted([f for f in self.files.values() if f.is_sub and f.parent_sid == focus.sid],
                      key=lambda f: f.first_ts or datetime.min.replace(tzinfo=timezone.utc))
        used, out = set(), []
        for sf in subs:
            if sf.status(now) in ("idle", "your_turn"):
                continue
            meta = None
            for launch in focus.launches:              # earliest unused launch that came before this subagent
                if launch[3] in used:
                    continue
                if not sf.first_ts or not launch[0] or launch[0] <= sf.first_ts + timedelta(seconds=5):
                    meta = launch
                    break
            if meta:
                used.add(meta[3])
            act = sf.current_activity()
            out.append({"id": hashlib.sha1(sf.path.encode()).hexdigest()[:10], "role": role_for(meta[1] if meta else ""),
                        "type": meta[1] if meta else "", "label": (act or {}).get("label") or (meta[2] if meta else "thinking")})
        # agent calls still waiting on a result (older Claude Code keeps subagents in the main file)
        waiting = [tid for tid, info in focus.pending.items() if info["name"] in AGENT_TOOLS and tid not in used]
        missing = sum(1 for i in focus.pending.values() if i["name"] in AGENT_TOOLS) - len(out)
        for tid in waiting[:max(0, missing)]:
            launch = next((l for l in focus.launches if l[3] == tid), None)
            out.append({"id": (tid or "x")[:10], "role": role_for(launch[1] if launch else ""),
                        "type": launch[1] if launch else "", "label": launch[2] if launch else "working"})
        return out

    def _from_report(self, rep, base, now):
        """A record from a fresh plugin report, on top of the transcript's when there is one."""
        state = rep["state"]
        lte = rep["cache"]["lastTurnEnd"]
        if state == "your_turn" and lte and now - lte / 1000 > YOUR_TURN_SECONDS:
            state = "idle"
        r = dict(base) if base else {
            "title": "", "project": "", "branch": "", "turnStart": None, "model": "", "ctx": 0, "ctxWindow": 200_000,
            "cacheExpires": None, "cacheTtl": 300, "bug": False, "at": 0.0,
            "journal": {"turns": 0, "edits": 0, "commands": 0, "fixes": 0, "files": 0}}
        ttl = rep["cache"]["ttlSeconds"] or r["cacheTtl"] or 300
        r.update({
            "id": rep["session"], "title": rep["title"] or r["title"] or "Untitled session",
            "project": rep["cwd"] or r["project"], "state": state, "status": OLD_STATUS[state],
            "source": "plugin", "estimated": False,
            "activity": ({"kind": rep["activityKind"] or "other", "label": rep["activity"], "tool": ""}
                         if state == "working" and rep["activity"] else None),
            "waitReason": rep["waitReason"] if state == "needs_ok" else None,
            "quiet": state == "needs_ok",
            "model": pretty_model(rep["model"]) if rep["model"] else r["model"],
            "ctx": rep["context"]["tokens"] or r["ctx"], "ctxWindow": rep["context"]["window"] or r["ctxWindow"],
            "cacheExpires": (lte / 1000 + ttl) if lte else r["cacheExpires"], "cacheTtl": ttl,
            "subagents": [{"id": a["id"][:10], "role": role_for(a["type"]), "type": a["type"], "label": a["label"]}
                          for a in rep["subagents"]],
            "at": max(r["at"], rep["changed"]),
        })
        return r

    # -- for the page --
    def snapshot(self, since=0, want=None, now=None):
        now = self.clock() if now is None else now
        recs = self.records(now)
        active = [r for r in recs if r["state"] != "idle"]
        pool = active or [r for r in recs if now - r["at"] < 3600]
        focus = max(pool, key=lambda r: r["at"]) if pool else None
        pinned = next((r for r in recs if r["id"] == want), None) if want else None
        if pinned:
            focus = pinned
        agents = []
        if focus:
            agents = [{"kind": "subagent", **a} for a in focus["subagents"]]
            for other in active:                       # other sessions working at the same time
                if other is focus or other["state"] != "working":
                    continue
                agents.append({"id": other["id"][:10], "kind": "thread", "role": "thread", "type": "thread",
                               "label": (other["activity"] or {}).get("label") or other["title"][:40]})
        with self.lock:
            events = [e for e in self.events if e["seq"] > since]
            seq = self.seq
        return {
            "now": now, "seq": seq, "focus": focus, "agents": agents, "pinned": bool(pinned), "events": events,
            "incidents": [a for r in recs for a in r["alerts"]],
            "sessions": [{"id": r["id"], "title": r["title"], "project": r["project"], "status": r["status"],
                          "state": r["state"], "estimated": r["estimated"], "at": r["at"]} for r in recs[:12]],
            "records": recs, "limits": self.reports.latest_limits(),
        }
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest discover -s tests -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add mallow/live.py tests/test_live.py
git commit -m "Live watcher merges plugin reports; new alert rules; your turn lasts 30 minutes

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: claude_settings.py (switches and the trims hook)

**Files:**
- Create: `mallow/claude_settings.py`
- Test: `tests/test_claude_settings.py`

**Interfaces:**
- Consumes: `paths.claude_settings_path`, `paths.backups_dir`, `paths.state_dir`, `paths.read_json`, `paths.write_json_atomic`.
- Produces: `LOCK`; `SWITCHES` (list of 3); `read_settings() -> dict | None`; `edit_settings(change) -> (ok, message, backup_path | None)` where `change(data)` edits in place and returning `False` means nothing to change; `Switches()` with `state() -> list[{"id","title","desc","recommended","on"}]` and `set(tid, on) -> (ok, message)`; `is_trims_hook(hook) -> bool`; `remove_trims_hook() -> (status, backup_path | None)` with status `"removed" | "absent" | "unreadable"`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_claude_settings.py`:

```python
import json

from helpers import Sandbox

from mallow import claude_settings as C

OLD_HOOK = {"matcher": "Read|Bash", "hooks": [{"type": "command", "timeout": 10,
            "command": "C:/Users/X/Documents/Mallow/runtime/python/python.exe C:/Users/X/Documents/Mallow/harness.py"}]}


class Settings(Sandbox):
    def setUp(self):
        super().setUp()
        self.path = self.home / ".claude" / "settings.json"

    def write(self, data):
        self.path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")

    def read(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def test_switch_on_then_off_restores_exactly(self):
        self.write({"model": "opus", "promptSuggestionEnabled": True, "env": {"A": "1"}})
        before = self.read()
        s = C.Switches()
        for tid in ("suggestions", "checkins"):
            self.assertTrue(s.set(tid, True)[0])
        on = self.read()
        self.assertIs(on["promptSuggestionEnabled"], False)
        self.assertEqual(on["env"]["CLAUDE_CODE_GOAL_CHECKIN_MINUTES"], "0")
        self.assertEqual({x["id"]: x["on"] for x in s.state()}, {"suggestions": True, "checkins": True, "inbound": False})
        for tid in ("suggestions", "checkins"):
            self.assertTrue(s.set(tid, False)[0])
        self.assertEqual(self.read(), before)
        self.assertTrue(list((self.home / ".mallow" / "backups").glob("settings-*.json")))

    def test_unknown_switch(self):
        self.assertEqual(C.Switches().set("nope", True), (False, "unknown setting"))

    def test_unreadable_settings_are_left_alone(self):
        self.write("{not json")
        ok, msg = C.Switches().set("suggestions", True)
        self.assertFalse(ok)
        self.assertIn("can't read", msg)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{not json")

    def test_removes_the_old_string_form_hook(self):
        self.write({"model": "opus", "hooks": {"PreToolUse": [OLD_HOOK]}})
        status, backup = C.remove_trims_hook()
        self.assertEqual(status, "removed")
        self.assertEqual(self.read(), {"model": "opus"})
        self.assertIn("harness.py", backup.read_text(encoding="utf-8"))

    def test_removes_the_exec_form_hook_and_keeps_others(self):
        self.write({"hooks": {
            "PreToolUse": [{"matcher": "Read|Bash", "hooks": [
                {"type": "command", "command": "/usr/bin/python3", "args": ["/home/x/Mallow/harness.py"]},
                {"type": "command", "command": "lint.sh"}]}],
            "Stop": [{"hooks": [{"type": "command", "command": "say done"}]}]}})
        self.assertEqual(C.remove_trims_hook()[0], "removed")
        self.assertEqual(self.read(), {"hooks": {
            "PreToolUse": [{"matcher": "Read|Bash", "hooks": [{"type": "command", "command": "lint.sh"}]}],
            "Stop": [{"hooks": [{"type": "command", "command": "say done"}]}]}})

    def test_absent_hook_changes_nothing(self):
        self.write('{"model":"opus"}')
        self.assertEqual(C.remove_trims_hook(), ("absent", None))
        self.assertEqual(self.path.read_text(encoding="utf-8"), '{"model":"opus"}')

    def test_unreadable_file_is_reported(self):
        self.write("{nope")
        self.assertEqual(C.remove_trims_hook(), ("unreadable", None))
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{nope")

    def test_byte_order_mark_and_non_ascii_text_survive(self):
        text = json.dumps({"note": "a \u2014 b", "hooks": {"PreToolUse": [OLD_HOOK]}}, ensure_ascii=False)
        self.path.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
        self.assertEqual(C.remove_trims_hook()[0], "removed")
        out = self.path.read_text(encoding="utf-8")
        self.assertIn("a \u2014 b", out)
        self.assertEqual(json.loads(out), {"note": "a \u2014 b"})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest discover -s tests -p "test_claude_settings.py" -v`
Expected: ERROR `cannot import name 'claude_settings' from 'mallow'`.

- [ ] **Step 3: Write minimal implementation**

Create `mallow/claude_settings.py`:

```python
"""Safe edits of Claude Code's settings.json: the switches in Settings, and removing 1.0's trims hook.

All three switches were checked against Claude Code 2.1.322 on 2026-12-01 (the setting names exist)."""
from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path

from . import paths

LOCK = threading.Lock()

SWITCHES = [
    {"id": "suggestions", "key": "promptSuggestionEnabled", "on": False, "recommended": True,
     "title": "No prompt suggestions",
     "desc": "Claude Code stops guessing your next message after each reply. Each guess is a small extra request on the whole conversation. You lose the grey suggested text in the input box."},
    {"id": "checkins", "env": "CLAUDE_CODE_GOAL_CHECKIN_MINUTES", "on": "0", "recommended": False,
     "title": "No idle goal check-ins",
     "desc": "Only matters if you use /goal. While you're away, Claude won't start turns on its own to check background work. It checks when you next type."},
    {"id": "inbound", "key": "crossSessionInbound", "on": "hold", "recommended": False,
     "title": "Hold messages from other sessions",
     "desc": "Only matters if your sessions message each other. An idle session shows a notice instead of starting a turn. Leave this off if your sessions coordinate on their own."},
]


def _real_path() -> Path:
    path = paths.claude_settings_path()
    try:
        return path.resolve()                    # a symlinked settings file stays a symlink
    except OSError:
        return path


def read_settings():
    """The settings ({} when there's no file), or None when the file can't be read or isn't a JSON object."""
    try:
        text = _real_path().read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return {}
    except OSError:
        return None
    try:
        data = json.loads(text) if text.strip() else {}
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def edit_settings(change):
    """Change ~/.claude/settings.json safely: back it up to ~/.mallow/backups, leave anything unreadable or oddly
    shaped alone, write atomically, and report problems instead of crashing.
    change(data) edits the dict in place; returning False means there's nothing to change.
    Returns (ok, message, backup path or None)."""
    real = _real_path()
    try:
        text = real.read_text(encoding="utf-8-sig")   # Notepad may add a byte-order mark
        data = json.loads(text) if text.strip() else {}
    except FileNotFoundError:
        text, data = "", {}
    except ValueError:
        return False, "Your Claude Code settings file has something Mallow can't read, so he left it alone.", None
    except OSError as e:
        return False, f"Couldn't open the Claude Code settings: {e}", None
    if not isinstance(data, dict) or not isinstance(data.get("hooks", {}) or {}, dict) \
            or not isinstance(data.get("env", {}) or {}, dict):
        return False, "Your Claude Code settings are shaped in a way Mallow doesn't expect, so he left them alone.", None
    if data.get("hooks") is None:
        data.pop("hooks", None)
    if data.get("env") is None:
        data.pop("env", None)
    if change(data) is False:
        return True, "", None
    tmp = real.with_name(real.name + ".mallow-tmp")
    backup = None
    try:
        if text:
            backup = paths.backups_dir() / f"settings-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}.json"
            backup.parent.mkdir(parents=True, exist_ok=True)
            backup.write_text(text, encoding="utf-8")
        real.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(real)
    except (OSError, TypeError, ValueError) as e:
        try:
            tmp.unlink()
        except OSError:
            pass
        return False, f"Couldn't save the Claude Code settings ({e}). Nothing was changed.", backup
    return True, "", backup


class Switches:
    """Turning a switch on remembers what was there; turning it off puts exactly that back."""

    def __init__(self):
        self.file = paths.state_dir() / "tuneups.json"     # 1.0's file name, so switches it turned on still restore

    @staticmethod
    def _current(data, t):
        if "env" in t:
            env = data.get("env") or {}
            return t["env"] in env, env.get(t["env"])
        return t["key"] in data, data.get(t["key"])

    def state(self):
        data = read_settings() or {}
        out = []
        for t in SWITCHES:
            has, val = self._current(data, t)
            out.append({"id": t["id"], "title": t["title"], "desc": t["desc"], "recommended": t["recommended"],
                        "on": has and val == t["on"]})
        return out

    def set(self, tid, on):
        t = next((x for x in SWITCHES if x["id"] == tid), None)
        if not t:
            return False, "unknown setting"
        with LOCK:
            saved = paths.read_json(self.file, {})
            if not isinstance(saved, dict):
                saved = {}

            def change(data):
                has, val = self._current(data, t)
                box = data.setdefault("env", {}) if "env" in t else data
                name = t["env"] if "env" in t else t["key"]
                if on:
                    if not (has and val == t["on"]):
                        saved[tid] = {"had": has, "prev": val}
                    box[name] = t["on"]
                else:
                    prev = saved.pop(tid, {"had": False, "prev": None})
                    if prev.get("had"):
                        box[name] = prev.get("prev")
                    else:
                        box.pop(name, None)
                    if "env" in t and not box:
                        data.pop("env", None)

            ok, msg, _backup = edit_settings(change)
            if ok:
                paths.write_json_atomic(self.file, saved)
            return ok, msg


def is_trims_hook(h) -> bool:
    """1.0's trims hook: a command that runs harness.py from a Mallow folder (string or exec form)."""
    if not isinstance(h, dict):
        return False
    s = str(h.get("command", "")) + " " + " ".join(map(str, h.get("args") or []))
    return "harness.py" in s and "mallow" in s.lower()


def _has_trims_hook(data) -> bool:
    hooks = data.get("hooks") if isinstance(data.get("hooks"), dict) else {}
    return any(is_trims_hook(h) for g in (hooks.get("PreToolUse") or []) if isinstance(g, dict)
               for h in (g.get("hooks") or []))


def remove_trims_hook():
    """Removes 1.0's trims hook and nothing else. Returns ("removed" | "absent" | "unreadable", backup or None)."""
    data = read_settings()
    if data is None:
        return "unreadable", None
    if not _has_trims_hook(data):
        return "absent", None

    def change(d):
        hooks = d.get("hooks") or {}
        groups = []
        for g in hooks.get("PreToolUse") or []:
            if not isinstance(g, dict):
                groups.append(g)
                continue
            g = dict(g)
            g["hooks"] = [h for h in g.get("hooks") or [] if not is_trims_hook(h)]
            if g["hooks"]:
                groups.append(g)
        if groups:
            hooks["PreToolUse"] = groups
        else:
            hooks.pop("PreToolUse", None)
        if not hooks:
            d.pop("hooks", None)

    with LOCK:
        ok, _msg, backup = edit_settings(change)
    return ("removed" if ok else "unreadable"), backup
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest discover -s tests -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add mallow/claude_settings.py tests/test_claude_settings.py
git commit -m "Safe Claude Code settings edits: switches kept, trims hook removal added

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: migrate.py (the one-time cleanup and its notice)

**Files:**
- Create: `mallow/migrate.py`
- Test: `tests/test_migrate.py`

**Interfaces:**
- Consumes: `claude_settings.remove_trims_hook`, `paths.*`.
- Produces: `TRIMS = "trims-removal-1"`; `run() -> None` (idempotent); `notices() -> list[{"id","text"}]`; `ack(notice_id) -> None`. Record kept in `~/.mallow/migrations.json`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_migrate.py`:

```python
import json

from helpers import Sandbox

from mallow import migrate

HOOK = {"matcher": "Read|Bash", "hooks": [{"type": "command",
        "command": "C:/Users/X/Documents/Mallow/runtime/python/python.exe C:/Users/X/Documents/Mallow/harness.py"}]}


class Migrate(Sandbox):
    def setUp(self):
        super().setUp()
        self.settings = self.home / ".claude" / "settings.json"
        self.state = self.home / ".mallow"
        self.state.mkdir()

    def old_files(self):
        (self.state / "harness-rules.json").write_text("{}", encoding="utf-8")
        (self.state / "harness-rules.before-pause.json").write_text("{}", encoding="utf-8")
        (self.state / "harness-log.jsonl").write_text('{"kind": "read"}\n', encoding="utf-8")
        (self.state / "out").mkdir()
        (self.state / "out" / "1-npm-test.log").write_text("log", encoding="utf-8")

    def test_full_cleanup_once_with_a_notice(self):
        self.settings.write_text(json.dumps({"model": "opus", "hooks": {"PreToolUse": [HOOK]}}), encoding="utf-8")
        self.old_files()
        migrate.run()
        self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")), {"model": "opus"})
        backups = self.state / "backups"
        for name in ("harness-rules.json", "harness-rules.before-pause.json", "harness-log.jsonl"):
            self.assertTrue((backups / name).exists(), name)
            self.assertFalse((self.state / name).exists(), name)
        self.assertFalse((self.state / "out").exists())
        notes = migrate.notices()
        self.assertEqual(len(notes), 1)
        self.assertIn("removed his old trims hook", notes[0]["text"])
        self.settings.write_text(json.dumps({"hooks": {"PreToolUse": [HOOK]}}), encoding="utf-8")
        migrate.run()                                            # never runs twice
        self.assertIn("harness.py", self.settings.read_text(encoding="utf-8"))
        migrate.ack(notes[0]["id"])
        self.assertEqual(migrate.notices(), [])

    def test_hook_already_gone_but_old_files_moved(self):
        self.settings.write_text('{"model": "opus"}', encoding="utf-8")
        self.old_files()
        migrate.run()
        self.assertEqual(self.settings.read_text(encoding="utf-8"), '{"model": "opus"}')
        self.assertIn("wasn't in your Claude Code settings", migrate.notices()[0]["text"])

    def test_fresh_install_has_no_notice(self):
        migrate.run()
        self.assertEqual(migrate.notices(), [])
        self.assertIn(migrate.TRIMS, json.loads((self.state / "migrations.json").read_text(encoding="utf-8")))

    def test_unreadable_settings_change_nothing_and_say_so(self):
        self.settings.write_text("{nope", encoding="utf-8")
        migrate.run()
        self.assertEqual(self.settings.read_text(encoding="utf-8"), "{nope")
        self.assertIn("couldn't read", migrate.notices()[0]["text"])
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest discover -s tests -p "test_migrate.py" -v`
Expected: ERROR `cannot import name 'migrate' from 'mallow'`.

- [ ] **Step 3: Write minimal implementation**

Create `mallow/migrate.py`:

```python
"""One-time steps when Mallow 2.0 first starts (spec section 8.1). Each runs once, recorded in
~/.mallow/migrations.json, and may leave one notice for the page to show until it's acknowledged."""
from __future__ import annotations

import shutil
import time

from . import claude_settings, paths

TRIMS = "trims-removal-1"


def _file():
    return paths.state_dir() / "migrations.json"


def _record() -> dict:
    data = paths.read_json(_file(), {})
    return data if isinstance(data, dict) else {}


def _remove_trims() -> dict:
    status, backup = claude_settings.remove_trims_hook()
    state, backups = paths.state_dir(), paths.backups_dir()
    moved = []
    for src in sorted(state.glob("harness-rules*.json")) + [state / "harness-log.jsonl"]:
        if src.exists():
            try:
                backups.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(backups / src.name))
                moved.append(src.name)
            except OSError:
                pass
    shutil.rmtree(state / "out", ignore_errors=True)
    if status == "removed":
        notice = ("Mallow 2.0 no longer trims what Claude reads, so he removed his old trims hook from your "
                  f"Claude Code settings. A backup of the settings file is at {backup}.")
    elif status == "unreadable":
        notice = ("Mallow 2.0 no longer trims what Claude reads, but he couldn't read your Claude Code settings, so "
                  "he changed nothing there. If you used Mallow 1.0's trims, remove the PreToolUse hook that runs "
                  f"harness.py from {paths.claude_settings_path()}.")
    elif moved:
        notice = ("Mallow 2.0 no longer trims what Claude reads. His old trims hook wasn't in your Claude Code "
                  f"settings, so nothing changed there. His old trim records were moved to {backups}.")
    else:
        notice = None
    return {"at": time.time(), "status": status, "backup": str(backup) if backup else None, "moved": moved,
            "notice": notice, "seen": notice is None}


def run() -> None:
    done = _record()
    if TRIMS in done:
        return
    done[TRIMS] = _remove_trims()
    try:
        paths.write_json_atomic(_file(), done)
    except OSError:
        pass


def notices() -> list:
    return [{"id": k, "text": v["notice"]} for k, v in _record().items()
            if isinstance(v, dict) and v.get("notice") and not v.get("seen")]


def ack(nid: str) -> None:
    done = _record()
    if isinstance(done.get(nid), dict):
        done[nid]["seen"] = True
        try:
            paths.write_json_atomic(_file(), done)
        except OSError:
            pass
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest discover -s tests -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add mallow/migrate.py tests/test_migrate.py
git commit -m "One-time 2.0 cleanup: remove the trims hook, keep its records as backups, leave a notice

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: notify.py and shortcuts.py

**Files:**
- Create: `mallow/notify.py`, `mallow/shortcuts.py`
- Test: `tests/test_notify_shortcuts.py`

**Interfaces:**
- Consumes: `paths.state_dir`.
- Produces: `notify.command(title, body, platform=None) -> (argv, extra_env) | None`, `notify.notify(title, body) -> bool`; `shortcuts.PKG_PARENT`, `shortcuts.shortcut_spec(python_exe) -> {"target","args","workdir","icon","style"}`, `shortcuts.startup_link()`, `shortcuts.startup_enabled() -> bool`, `shortcuts.make_shortcut(link_expr) -> bool`, `shortcuts.set_startup(on) -> bool`, `shortcuts.add_to_desktop() -> None`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_notify_shortcuts.py`:

```python
import sys
import unittest
from pathlib import Path
from unittest import mock

from helpers import ROOT, Sandbox

from mallow import notify, shortcuts


class Notify(unittest.TestCase):
    def test_windows_text_travels_in_the_environment(self):
        argv, env = notify.command('Hi "there"', "a $(rm) b", platform="win32")
        self.assertEqual(argv[0], "powershell")
        self.assertNotIn("there", " ".join(argv))
        self.assertEqual(env, {"MALLOW_T": 'Hi "there"', "MALLOW_B": "a $(rm) b"})

    def test_macos_text_is_passed_as_arguments(self):
        argv, env = notify.command("Title", 'Body "x"', platform="darwin")
        self.assertEqual(argv[0], "osascript")
        self.assertEqual(argv[-2:], ["Title", 'Body "x"'])
        self.assertEqual(env, {})

    def test_linux_uses_notify_send_when_present(self):
        with mock.patch("mallow.notify.shutil.which", return_value="/usr/bin/notify-send"):
            argv, _ = notify.command("T", "B", platform="linux")
        self.assertEqual(argv, ["/usr/bin/notify-send", "--app-name=Mallow", "T", "B"])
        with mock.patch("mallow.notify.shutil.which", return_value=None):
            self.assertIsNone(notify.command("T", "B", platform="linux"))

    def test_long_text_is_cut(self):
        _, env = notify.command("t" * 500, "b" * 500, platform="win32")
        self.assertEqual((len(env["MALLOW_T"]), len(env["MALLOW_B"])), (200, 300))


class Shortcuts(Sandbox):
    def test_shortcut_starts_the_package(self):
        spec = shortcuts.shortcut_spec(Path(sys.executable))
        self.assertTrue(spec["args"].startswith("-m mallow --log "))
        self.assertIn(str(self.home / ".mallow" / "launch.log"), spec["args"])
        self.assertEqual(Path(spec["workdir"]), ROOT)
        self.assertTrue(Path(spec["icon"].rsplit(",", 1)[0]).is_file())
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest discover -s tests -p "test_notify_shortcuts.py" -v`
Expected: ERROR `cannot import name 'notify' from 'mallow'`.

- [ ] **Step 3: Write minimal implementation**

Create `mallow/notify.py`:

```python
"""Desktop notifications. The text never becomes part of a script: it travels as arguments or environment."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

WIN_PS = (
    "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
    "$x = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
    "$n = $x.GetElementsByTagName('text'); $n.Item(0).AppendChild($x.CreateTextNode($env:MALLOW_T)) > $null; $n.Item(1).AppendChild($x.CreateTextNode($env:MALLOW_B)) > $null;"
    "$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
    "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($x))"
)


def command(title, body, platform=None):
    """(argv, extra environment) that shows a notification on this system, or None when there's no way to."""
    plat = platform or sys.platform
    title, body = str(title)[:200], str(body)[:300]
    if plat.startswith("win"):
        return ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", WIN_PS], {"MALLOW_T": title, "MALLOW_B": body}
    if plat == "darwin":
        return (["osascript", "-e", "on run argv",
                 "-e", "display notification (item 2 of argv) with title (item 1 of argv)",
                 "-e", "end run", title, body], {})
    exe = shutil.which("notify-send")
    return ([exe, "--app-name=Mallow", title, body], {}) if exe else None


def notify(title, body) -> bool:
    cmd = command(title, body)
    if not cmd:
        return False
    argv, extra = cmd
    kw = {"creationflags": 0x08000000} if sys.platform.startswith("win") else {}   # no console window
    try:
        subprocess.Popen(argv, env={**os.environ, **extra}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
        return True
    except OSError:
        return False
```

Create `mallow/shortcuts.py`:

```python
"""Windows shortcuts: a desktop icon, and starting Mallow with Windows."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from . import paths

PKG_PARENT = Path(__file__).resolve().parent.parent       # the folder that holds the mallow package
ICON = Path(__file__).resolve().parent / "web" / "mallow.ico"


def shortcut_spec(python_exe: Path) -> dict:
    """What a shortcut runs: the windowless Python when there is one, so no console flashes."""
    pyw = Path(python_exe).with_name("pythonw.exe")
    exe = pyw if pyw.exists() else Path(python_exe)
    return {"target": str(exe), "args": f'-m mallow --log "{paths.state_dir() / "launch.log"}"',
            "workdir": str(PKG_PARENT), "icon": f"{ICON},0", "style": 1 if pyw.exists() else 7}


def startup_link():
    appdata = os.environ.get("APPDATA")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Mallow.lnk" if appdata else None


def startup_enabled() -> bool:
    link = startup_link()
    return bool(link and link.exists())


def make_shortcut(link_expr) -> bool:
    """Create a Windows shortcut. link_expr is 'DESKTOP' or a .lnk path. Paths travel in environment variables,
    so quotes or other odd characters in them can't break the script."""
    spec = shortcut_spec(Path(sys.executable))
    env = {**os.environ, "MALLOW_TARGET": spec["target"], "MALLOW_ARGS": spec["args"], "MALLOW_DIR": spec["workdir"],
           "MALLOW_ICON": spec["icon"], "MALLOW_LINK": str(link_expr)}
    ps = ("$l = if ($env:MALLOW_LINK -eq 'DESKTOP') { Join-Path ([Environment]::GetFolderPath('Desktop')) 'Mallow.lnk' } else { $env:MALLOW_LINK };"
          "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($l);"
          "$s.TargetPath=$env:MALLOW_TARGET;$s.Arguments=$env:MALLOW_ARGS;$s.WorkingDirectory=$env:MALLOW_DIR;"
          f"$s.IconLocation=$env:MALLOW_ICON;$s.WindowStyle={spec['style']};"
          "$s.Description='Mallow: mission control for Claude Code';$s.Save()")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], env=env,
                           capture_output=True, timeout=30, creationflags=0x08000000)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def set_startup(on) -> bool:
    link = startup_link()
    if not link:
        return False
    if not on:
        try:
            link.unlink()
        except OSError:
            pass
        return True
    make_shortcut(str(link))
    return link.exists()


def add_to_desktop() -> None:
    ok = make_shortcut("DESKTOP")
    print("Mallow is on your desktop. Keep this folder where it is, since the icon points here."
          if ok else "Couldn't make the desktop icon. You can still start Mallow with 'Open Mallow (Windows).bat'.")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest discover -s tests -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add mallow/notify.py mallow/shortcuts.py tests/test_notify_shortcuts.py
git commit -m "Notifications on Windows, macOS and Linux; shortcuts start the package

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: server.py

**Files:**
- Create: `mallow/server.py`
- Test: `tests/test_server.py`

**Interfaces:**
- Consumes: `Watcher.snapshot`, `HistoryIndex.refresh_async/report`, `PluginReports.accept`, `AlertBook.dismiss`, `migrate.notices/ack`, `claude_settings.Switches`, `shortcuts.startup_enabled/set_startup`, `notify.notify`, `plugin_state.MAX_BODY`.
- Produces: `App(watcher, history, reports, alerts, port=0)` with `last_request` and `quit()`; `settings_state() -> dict`; `make_handler(app) -> BaseHTTPRequestHandler subclass`. API: `GET /api/ping, /api/live?since=&focus=, /api/report, /api/settings`; `POST` (header `X-Mallow: 1`) `/api/plugin/state, /api/settings {action: "switch", id, enabled} | {action: "startup", enabled}, /api/ack {id}, /api/notices/ack {id}, /api/notify {title, body}, /api/quit`. `/api/harness` is gone.

- [ ] **Step 1: Write the failing test**

Create `tests/test_server.py`:

```python
import http.client
import json
import threading
from http.server import ThreadingHTTPServer

from helpers import Sandbox

from mallow.alerts import AlertBook
from mallow.history import HistoryIndex
from mallow.live import Watcher
from mallow.plugin_state import PluginReports
from mallow.server import App, make_handler


class Server(Sandbox):
    def setUp(self):
        super().setUp()
        alerts, reports = AlertBook(), PluginReports()
        self.app = App(Watcher(self.projects, alerts, reports), HistoryIndex(self.projects), reports, alerts)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.app.port = self.srv.server_address[1]
        self.quit_called = False
        self.app.quit = lambda: setattr(self, "quit_called", True)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def req(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.app.port, timeout=5)
        h = {"Content-Type": "application/json", "X-Mallow": "1"} if method == "POST" else {}
        h.update(headers or {})
        data = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
        conn.request(method, path, body=data, headers=h)
        r = conn.getresponse()
        raw = r.read()
        conn.close()
        try:
            js = json.loads(raw)
        except ValueError:
            js = None
        return r.status, js, r

    def test_ping(self):
        code, js, _ = self.req("GET", "/api/ping")
        self.assertEqual((code, js["app"], js["version"], js["release"]), (200, "mallow", 6, "2.0.0"))

    def test_live_report_and_settings(self):
        code, js, _ = self.req("GET", "/api/live?since=0")
        self.assertEqual(code, 200)
        for key in ("focus", "records", "incidents", "notices", "limits"):
            self.assertIn(key, js)
        code, js, _ = self.req("GET", "/api/report")
        self.assertEqual(code, 200)
        self.assertIn("building", js)
        code, js, _ = self.req("GET", "/api/settings")
        self.assertEqual([s["id"] for s in js["switches"]], ["suggestions", "checkins", "inbound"])

    def test_guards(self):
        self.assertEqual(self.req("GET", "/api/ping", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.req("POST", "/api/ack", {"id": "x"}, headers={"X-Mallow": "0"})[0], 403)
        self.assertEqual(self.req("GET", "/api/harness")[0], 404)

    def test_plugin_reports(self):
        body = {"v": 1, "session": "s1", "state": "needs_ok", "waitReason": "Bash wants approval", "cwd": "/w"}
        code, js, _ = self.req("POST", "/api/plugin/state", body)
        self.assertEqual((code, js), (200, {"ok": True}))
        recs = self.req("GET", "/api/live")[1]["records"]
        self.assertEqual([(r["id"], r["state"]) for r in recs], [("s1", "needs_ok")])
        self.assertEqual(self.req("POST", "/api/plugin/state", {"v": 1, "session": "s1", "state": "?"})[0], 400)
        self.assertEqual(self.req("POST", "/api/plugin/state", b"[1, 2]")[0], 400)
        big = json.dumps({"v": 1, "session": "s1", "state": "working", "title": "x" * 20_000}).encode()
        self.assertEqual(self.req("POST", "/api/plugin/state", big)[0], 413)

    def test_ack_dismisses_an_alert(self):
        a = self.app.alerts.add("s1", "stuck", "T", "D")
        self.assertEqual(self.req("POST", "/api/ack", {"id": a["id"]})[0], 200)
        self.assertEqual(self.app.alerts.for_session("s1"), [])

    def test_static_files_and_traversal(self):
        code, _, r = self.req("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn("default-src 'self'", r.getheader("Content-Security-Policy"))
        self.assertEqual(self.req("GET", "/../server.py")[0], 404)
        self.assertEqual(self.req("GET", "/%2e%2e/server.py")[0], 404)

    def test_quit(self):
        self.assertEqual(self.req("POST", "/api/quit", {})[0], 200)
        self.assertTrue(self.quit_called)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest discover -s tests -p "test_server.py" -v`
Expected: ERROR `No module named 'mallow.server'`.

- [ ] **Step 3: Write minimal implementation**

Create `mallow/server.py`:

```python
"""The local web server: the page and a small JSON API, on 127.0.0.1 only."""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import APP_VERSION, __version__, claude_settings, migrate, notify, paths, shortcuts
from .plugin_state import MAX_BODY

WEB = Path(__file__).resolve().parent / "web"
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml",
                 ".png": "image/png", ".jpg": "image/jpeg", ".ico": "image/x-icon", ".json": "application/json"}
CSP = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'"


class App:
    """Everything the handler serves from. cli.py builds the real one; tests build one in a temp folder."""

    def __init__(self, watcher, history, reports, alerts, port=0):
        self.watcher = watcher
        self.history = history
        self.reports = reports
        self.alerts = alerts
        self.port = port
        self.last_request = time.time()

    def quit(self):
        threading.Timer(0.2, lambda: os._exit(0)).start()


def settings_state() -> dict:
    return {"switches": claude_settings.Switches().state(), "startup": shortcuts.startup_enabled(),
            "platform": sys.platform, "settingsPath": str(paths.claude_settings_path())}


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        server_version = "Mallow"

        def log_message(self, *args):
            pass

        def _host_ok(self):
            return self.headers.get("Host", "") in (f"127.0.0.1:{app.port}", f"localhost:{app.port}")

        def _send(self, code, body, ctype="application/json", extra=None):
            if isinstance(body, (dict, list)):
                body = json.dumps(body).encode()
            elif isinstance(body, str):
                body = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _body(self, limit):
            """(posted JSON object, 200), or (None, 413) when too big, or (None, 400) when not an object."""
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return None, 400
            if length < 0 or length > limit:
                if 0 < length <= 1_000_000:            # read it anyway, so the refusal isn't lost to a reset
                    self.rfile.read(length)
                return None, 413
            try:
                data = json.loads(self.rfile.read(length) or b"{}")
            except (ValueError, OSError):
                return None, 400
            return (data, 200) if isinstance(data, dict) else (None, 400)

        def do_GET(self):
            if not self._host_ok():
                return self._send(403, {"error": "forbidden"})
            app.last_request = time.time()
            url = urlsplit(self.path)
            q = parse_qs(url.query)
            path = url.path
            if path == "/api/ping":
                return self._send(200, {"app": "mallow", "version": APP_VERSION, "release": __version__})
            if path == "/api/live":
                try:
                    since = int((q.get("since") or ["0"])[0])
                except ValueError:
                    since = 0
                want = (q.get("focus") or [""])[0][:80] or None
                snap = app.watcher.snapshot(since, want)
                snap["notices"] = migrate.notices()
                return self._send(200, snap)
            if path == "/api/report":
                app.history.refresh_async()
                return self._send(200, app.history.report())
            if path == "/api/settings":
                return self._send(200, settings_state())
            return self._static(unquote(path))

        def _static(self, path):
            if path == "/":
                path = "/index.html"
            target = (WEB / path.lstrip("/")).resolve()
            if WEB.resolve() not in target.parents or not target.is_file():
                return self._send(404, {"error": "not found"})
            extra = {"Content-Security-Policy": CSP} if target.suffix == ".html" else None
            return self._send(200, target.read_bytes(), CONTENT_TYPES.get(target.suffix, "application/octet-stream"), extra)

        def do_POST(self):
            if not self._host_ok() or self.headers.get("X-Mallow") != "1":
                return self._send(403, {"error": "forbidden"})
            app.last_request = time.time()
            path = urlsplit(self.path).path
            body, code = self._body(MAX_BODY)
            if body is None:
                return self._send(code, {"ok": False, "error": "too large" if code == 413 else "not a JSON object"})
            if path == "/api/plugin/state":
                ok, err = app.reports.accept(body)
                return self._send(200, {"ok": True}) if ok else self._send(400, {"ok": False, "error": err})
            if path == "/api/settings":
                act = body.get("action")
                if act == "switch":
                    ok, msg = claude_settings.Switches().set(str(body.get("id")), bool(body.get("enabled")))
                elif act == "startup":
                    ok, msg = shortcuts.set_startup(bool(body.get("enabled"))), ""
                else:
                    ok, msg = False, "unknown action"
                return self._send(200, {"ok": ok, "message": msg, **settings_state()})
            if path == "/api/ack":
                aid = str(body.get("id", ""))[:40]
                if aid:
                    app.alerts.dismiss(aid)
                return self._send(200, {"ok": True})
            if path == "/api/notices/ack":
                migrate.ack(str(body.get("id", ""))[:60])
                return self._send(200, {"ok": True})
            if path == "/api/notify":
                notify.notify(str(body.get("title", "Mallow"))[:80], str(body.get("body", ""))[:200])
                return self._send(200, {"ok": True})
            if path == "/api/quit":                    # a newer Mallow is taking over
                self._send(200, {"ok": True})
                app.quit()
                return None
            return self._send(404, {"error": "not found"})

    return Handler
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest discover -s tests -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add mallow/server.py tests/test_server.py
git commit -m "HTTP API on the new modules, with the plugin report endpoint

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: window.py, cli.py, launchers, and removing 1.0's files

**Files:**
- Create: `mallow/window.py`, `mallow/cli.py`, `mallow/__main__.py`
- Test: `tests/test_cli.py`
- Modify: `Open Mallow (Windows).bat`, `Open Mallow (Mac).command`, `Add Mallow to Desktop (Windows).bat`, `README.md`
- Delete: `mallow.py`, `harness.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `cli.DEFAULT_PORT=47321`, `cli.running_version(port)`, `cli.ask_to_quit(port)`, `cli.free_port(preferred) -> int` (negative = same or newer Mallow already there), `cli.write_app_file(port)`, `cli.parse_args(argv)`, `cli.main(argv=None)`; `window.NATIVE`, `window.show(url, args) -> bool`. `~/.mallow/app.json` = `{"port","pid","version","release"}` for the plugin.

- [ ] **Step 1: Write the failing test**

Create `tests/test_cli.py`:

```python
import json
import subprocess
import sys
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from helpers import ROOT, Sandbox, free_tcp_port

from mallow import cli


class Ports(unittest.TestCase):
    def test_free_port_returns_the_preferred_one_when_free(self):
        port = free_tcp_port()
        self.assertEqual(cli.free_port(port), port)

    def test_same_version_already_running_is_reused(self):
        class Ping(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                body = json.dumps({"app": "mallow", "version": 6}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Ping)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            port = srv.server_address[1]
            self.assertEqual(cli.free_port(port), -port)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_arguments(self):
        a = cli.parse_args(["--no-open", "--port", "5000"])
        self.assertTrue(a.no_open)
        self.assertEqual(a.port, 5000)
        self.assertIsNone(a.root)


class EndToEnd(Sandbox):
    def test_starts_serves_cleans_up_and_quits(self):
        port = free_tcp_port()
        p = subprocess.Popen([sys.executable, "-m", "mallow", "--no-open", "--stay", "--port", str(port)],
                             cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        try:
            info = None
            for _ in range(100):
                if p.poll() is not None:
                    break
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1) as r:
                        info = json.loads(r.read())
                        break
                except OSError:
                    time.sleep(0.1)
            if info is None:
                p.kill()
                self.fail("Mallow didn't start: " + p.stdout.read().decode(errors="replace"))
            self.assertEqual(info["version"], 6)
            app_file = json.loads((self.home / ".mallow" / "app.json").read_text(encoding="utf-8"))
            self.assertEqual(app_file["port"], port)
            self.assertTrue((self.home / ".mallow" / "migrations.json").exists())
            req = urllib.request.Request(f"http://127.0.0.1:{port}/api/quit", data=b"{}", method="POST",
                                         headers={"X-Mallow": "1", "Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=2).read()
            p.wait(timeout=10)
        finally:
            if p.poll() is None:
                p.kill()
            p.stdout.close()

    def test_old_files_are_gone(self):
        self.assertFalse((ROOT / "mallow.py").exists())
        self.assertFalse((ROOT / "harness.py").exists())
        bat = (ROOT / "Open Mallow (Windows).bat").read_text(encoding="utf-8")
        self.assertIn("-m mallow", bat)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest discover -s tests -p "test_cli.py" -v`
Expected: ERROR `cannot import name 'cli' from 'mallow'`.

- [ ] **Step 3: Write minimal implementation**

Create `mallow/window.py` from 1.0's window code:

```bash
printf '"""Showing Mallow: a native window (pywebview), else an Edge/Chrome app window, else a browser tab."""\nfrom __future__ import annotations\n\nimport os\nimport sys\nimport webbrowser\nfrom pathlib import Path\n\nfrom . import paths\n\n' > mallow/window.py
sed -n '1689,1769p' mallow.py >> mallow/window.py
```

Then make these exact edits in `mallow/window.py`:
1. `    icon = HERE / "mallow.ico"` → `    icon = Path(__file__).resolve().parent / "web" / "mallow.ico"`
2. `        STATE_DIR.mkdir(parents=True, exist_ok=True)` → `        paths.state_dir().mkdir(parents=True, exist_ok=True)`
3. `        webview.start(private_mode=False, storage_path=str(STATE_DIR / "window"),` → `        webview.start(private_mode=False, storage_path=str(paths.state_dir() / "window"),`

Create `mallow/cli.py`:

```python
"""Starting Mallow: python -m mallow."""
from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from . import APP_VERSION, __version__, migrate, paths, shortcuts, window
from .alerts import AlertBook
from .history import HistoryIndex
from .live import Watcher
from .plugin_state import PluginReports
from .server import App, make_handler

DEFAULT_PORT = 47321
IDLE_EXIT_SECONDS = 180          # browser windows only: quit when no page has asked for anything for this long


def running_version(port):
    """The version of the Mallow already on this port (0 for builds before versions), or None if it isn't Mallow."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1) as r:
            info = json.loads(r.read())
            return int(info.get("version") or 0) if info.get("app") == "mallow" else None
    except Exception:
        return None


def ask_to_quit(port) -> bool:
    """Ask an older Mallow to close so this one can take over. True once its port is free."""
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/quit", data=b"{}", method="POST",
                                     headers={"X-Mallow": "1", "Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=2).read()
    except Exception:
        pass
    for _ in range(30):
        time.sleep(0.1)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if not sys.platform.startswith("win"):
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return True
            except OSError:
                continue
    return False


def free_port(preferred) -> int:
    """A port to serve on. Negative means the same or a newer Mallow already runs there: just show it."""
    for p in [preferred] + list(range(preferred + 1, preferred + 20)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if not sys.platform.startswith("win"):     # a just-closed Mallow may leave the port briefly waiting
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                pass
        ver = running_version(p)
        if ver is None:
            continue                                   # something else uses this port
        if ver >= APP_VERSION:
            return -p
        if ask_to_quit(p):                             # an older Mallow: replace it
            return p
    return 0


def write_app_file(port) -> None:
    """Tells the plugin where to send its reports."""
    try:
        paths.write_json_atomic(paths.state_dir() / "app.json",
                                {"port": port, "pid": os.getpid(), "version": APP_VERSION, "release": __version__})
    except OSError:
        pass


def parse_args(argv=None):
    ap = argparse.ArgumentParser(prog="mallow", description="Mallow: mission control for Claude Code sessions.")
    ap.add_argument("--root", type=Path, default=None, help="transcripts folder (default ~/.claude/projects)")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--no-open", action="store_true", help="start without opening a window")
    ap.add_argument("--browser", action="store_true", help="open in a normal browser tab instead of an app window")
    ap.add_argument("--stay", action="store_true", help="keep running even when no window is open")
    ap.add_argument("--log", type=Path, help="append output and errors to this file")
    ap.add_argument("--add-to-desktop", action="store_true", help="Windows: put a Mallow icon on the desktop and exit")
    ap.add_argument("--version", action="version", version=f"Mallow {__version__}")
    return ap.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.add_to_desktop:
        shortcuts.add_to_desktop()
        return
    if args.log:
        try:
            args.log.parent.mkdir(parents=True, exist_ok=True)
            big = args.log.exists() and args.log.stat().st_size > 512_000
            fh = open(args.log, "w" if big else "a", encoding="utf-8", buffering=1)
            sys.stdout = sys.stderr = fh
        except OSError:
            pass

    port = free_port(args.port)
    if port < 0:                                       # Mallow is already running: just show it
        url = f"http://127.0.0.1:{-port}/"
        print(f"Mallow is already running at {url}")
        window.show(url, args)
        return
    if port == 0:
        sys.exit("Couldn't find a free local port.")

    migrate.run()
    root = (args.root or paths.projects_root()).expanduser()
    alerts, reports = AlertBook(), PluginReports()
    watcher = Watcher(root, alerts, reports)
    history = HistoryIndex(root)
    app = App(watcher, history, reports, alerts, port)
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    write_app_file(port)
    history.refresh_async(0)
    url = f"http://127.0.0.1:{port}/"

    def loop():
        last, last_error = time.time(), None
        while True:
            try:
                watcher.scan()
                last_error = None
            except Exception as e:                     # say it once, keep going
                if repr(e) != last_error:
                    last_error = repr(e)
                    print(f"Live scan failed: {last_error}")
            now = time.time()
            if now - last > 10:                        # the computer slept: give the page a moment to wake
                app.last_request = now
            last = now
            if not args.stay and not window.NATIVE["on"] and now - app.last_request > IDLE_EXIT_SECONDS:
                os._exit(0)
            time.sleep(1.0)

    threading.Thread(target=loop, daemon=True).start()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Mallow {__version__} is running at {url}  (it closes itself a few minutes after its window is closed)")
    if window.show(url, args):
        os._exit(0)                                    # the native window was closed: quit
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
```

Create `mallow/__main__.py`:

```python
from .cli import main

main()
```

Remove 1.0's files:

```bash
git rm -q mallow.py harness.py
```

Replace `Open Mallow (Windows).bat` with (keep CRLF line endings; `.gitattributes` enforces them):

```bat
@echo off
rem Starts Mallow. It uses the copy of Python in the runtime folder, so there is nothing to install.
cd /d "%~dp0"
set "PYW=%~dp0runtime\python\pythonw.exe"
set "MALLOW_DIR=%~dp0"
if exist "%PYW%" (
  rem Windows marks downloaded files as "from the internet", which stops the window library loading.
  rem Clearing that mark on Mallow's own files is a one-time step, remembered only once it works.
  if not exist "%~dp0runtime\.ready" (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath $env:MALLOW_DIR -Recurse -File | Unblock-File" >nul 2>nul && echo ok> "%~dp0runtime\.ready"
  )
  start "" "%PYW%" -m mallow --log "%USERPROFILE%\.mallow\launch.log"
  exit /b
)
where pyw >nul 2>nul && (start "" pyw -m mallow & exit /b)
where pythonw >nul 2>nul && (start "" pythonw -m mallow & exit /b)
echo The runtime folder is missing. Download Mallow again from GitHub, or install Python 3 from python.org.
pause
```

In `Open Mallow (Mac).command`: `  nohup python3 mallow.py >/dev/null 2>&1 &` → `  nohup python3 -m mallow >/dev/null 2>&1 &`

In `Add Mallow to Desktop (Windows).bat`: `  "%~dp0runtime\python\python.exe" "%~dp0mallow.py" --add-to-desktop` → `  "%~dp0runtime\python\python.exe" -m mallow --add-to-desktop` and `  py "%~dp0mallow.py" --add-to-desktop` → `  py -m mallow --add-to-desktop`

README edits (phase 5 rewrites the README; this keeps it truthful meanwhile):
1. In the second paragraph, replace `a few Claude Code settings that cut background requests, and an optional hook that trims oversized tool results.` with `and a few Claude Code settings that cut background requests.`
2. Under "Mac and Linux": `or run \`python3 mallow.py\` in this folder` → `or run \`python3 -m mallow\` in this folder`
3. Under "### Claude Code settings": `(backed up to \`~/.mallow\` first)` → `(backed up to \`~/.mallow/backups\` first)`
4. Delete the whole "### Trims" section (from the `### Trims` heading through the paragraph ending `the panel also shows how many trims Claude had to follow up on.`).
5. Under "## Privacy": `It writes to \`~/.mallow\` (its settings, logs and saved build logs)` → `It writes to \`~/.mallow\` (its settings, history index, logs and backups)`
6. Replace the "## Folder layout" code block with:

```
mallow/          the app (python -m mallow): reads sessions, serves the page
mallow/web/      the page, artwork and fonts
runtime/python/  Python 3.12 for Windows, with pywebview for the app window
tools/           build_sprites.py and build_plugin_assets.py, which pack new art
tests/           quick checks: python -m unittest discover -s tests
plugin/          the Claude Code side-pane plugin (claude plugin test plugin)
docs/            design spec, plans and measurements
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest discover -s tests -v`
Expected: all PASS. Also run once with the bundled Python on Windows: `runtime/python/python.exe -m mallow --version` → prints `Mallow 2.0.0`.

- [ ] **Step 5: Commit**

```bash
git add -A mallow tests "Open Mallow (Windows).bat" "Open Mallow (Mac).command" "Add Mallow to Desktop (Windows).bat" README.md mallow.py harness.py
git commit -m "Start with python -m mallow; remove the 1.0 monolith and the trims hook

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12: Keep the 1.0 page working on the new API

**Files:**
- Modify: `mallow/web/index.html`, `mallow/web/app.js`

**Interfaces:**
- Consumes: `GET/POST /api/settings`, `GET /api/report` (`building`, `progress`), `GET /api/live` (`notices`), `POST /api/notices/ack`.

- [ ] **Step 1: Write the failing check**

Add to `tests/test_server.py` (class `Server`):

```python
    def test_page_uses_no_removed_endpoints(self):
        js = (Path(__file__).resolve().parent.parent / "mallow" / "web" / "app.js").read_text(encoding="utf-8")
        html = (Path(__file__).resolve().parent.parent / "mallow" / "web" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("/api/harness", js)
        self.assertNotIn("hInstall", js + html)
        self.assertNotIn("<h3>Trims</h3>", html)
        self.assertIn("/api/notices/ack", js)
```

and add `from pathlib import Path` to its imports.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest discover -s tests -p "test_server.py" -v`
Expected: FAIL in `test_page_uses_no_removed_endpoints`.

- [ ] **Step 3: Write minimal implementation**

In `mallow/web/index.html`:
1. Delete the whole Trims block: the `<div class="h-block">` whose heading is `<h3>Trims</h3>`, through its closing `</div>` (it contains `hLead`, `hSaved`, `hInstall`, `hMsg`, `hMeasure`, `hRules`, `hRecent`), leaving the `<div class="h-foot h-app">` that follows it.
2. `<span>Windows notifications when Mallow's window is in the background</span>` → `<span>Desktop notifications when Mallow's window is in the background</span>`

In `mallow/web/app.js`, replace everything from the line `/* ================================================================ harness panel */` up to (not including) the line `/* ================================================================ report */` with:

```js
/* ================================================================ settings panel */
let sState = null;
async function settingsCall(body) {
  try {
    const r = body ? await fetch('/api/settings', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Mallow': '1' }, body: JSON.stringify(body) })
                   : await fetch('/api/settings', { cache: 'no-store' });
    sState = await r.json();
    renderSettings();
    return sState;
  } catch (e) { return null; }
}
function sw(attrs, on, label) {
  return `<label class="switch"><input type="checkbox" ${attrs} ${on ? 'checked' : ''} aria-label="${esc(label)}"><i></i></label>`;
}
function renderSettings() {
  if (!sState) return;
  $('#hTune').innerHTML = (sState.switches || []).map((t) => `<li><div class="what"><b>${esc(t.title)}${t.recommended ? '<span class="rec">recommended</span>' : ''}</b><span>${esc(t.desc)}</span></div>${sw(`data-tune="${esc(t.id)}"`, t.on, t.title)}</li>`).join('');
  $('#hStartup').checked = !!sState.startup;
  $('#hStartup').closest('.h-app').hidden = !String(sState.platform).startsWith('win');
  $('#hNotify').checked = settings.notifyCache;
  $('#hTips').checked = settings.tips;
}
$('#hStartup').addEventListener('change', (e) => settingsCall({ action: 'startup', enabled: e.target.checked }));
$('#hTune').addEventListener('change', async (e) => {
  const t = e.target; if (!t.dataset.tune) return;
  const r = await settingsCall({ action: 'switch', id: t.dataset.tune, enabled: t.checked });
  const msg = $('#tMsg'); msg.hidden = false;
  msg.textContent = r && !r.ok ? r.message : 'Saved. It applies to Claude Code sessions you start from now on, and your old setting is kept so switching it off puts it back.';
});
$('#hTips').addEventListener('change', (e) => { settings.tips = e.target.checked; store.set('tips', settings.tips); renderTip(); });
$('#hNotify').addEventListener('change', (e) => { settings.notifyCache = e.target.checked; store.set('notifyCache', settings.notifyCache); });

```

In `mallow/web/app.js`, in `notifyDesktop`, delete nothing; in `start()` replace

```js
  harnessCall();
  setInterval(() => harnessCall(), 60 * 1000);
```

with

```js
  settingsCall();
```

Replace the `renderTip` function and the `$('#tipOk')` listener (the block from `function renderTip() {` through the listener's closing `});`) with:

```js
let tipNotice = null;
function renderTip() {
  const n = live && live.notices && live.notices[0];
  const t = n ? { key: 'notice:' + n.id, text: n.text, notice: n.id } : currentTip(), box = $('#tip');
  if (!t || (!t.notice && store.get('tipsSeen', []).includes(t.key))) { box.hidden = true; tipKey = null; tipNotice = null; return; }
  box.hidden = false;
  if (t.key === tipKey) return;
  tipKey = t.key;
  tipNotice = t.notice || null;
  $('#tipText').textContent = t.text;
  if (t.nudge) {
    if (!busy()) say('Good moment for a /clear if the next task is something new.', 4500);
    notifyDesktop('Mallow: a good time to /clear?', `${base(live.focus.project) || 'Your session'} is carrying ${kTok(live.focus.ctx)} tokens. If your next task is unrelated, /clear first.`);
  }
}
$('#tipOk').addEventListener('click', () => {
  if (!tipKey) return;
  if (tipNotice) {
    const id = tipNotice;
    fetch('/api/notices/ack', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Mallow': '1' }, body: JSON.stringify({ id }) }).catch(() => {});
    if (live && live.notices) live.notices = live.notices.filter((x) => x.id !== id);
  } else {
    store.set('tipsSeen', [...store.get('tipsSeen', []), tipKey].slice(-100));
  }
  tipKey = null; tipNotice = null;
  renderTip();
});
```

In `loadReport`, directly after the line `    renderReport();` add:

```js
    if (report.building) {
      const p = report.progress || {};
      if (p.total) $('#repLead').textContent = `Reading your session history: ${p.done.toLocaleString()} of ${p.total.toLocaleString()} files. Mallow saves what he reads, so this is quick next time.`;
      setTimeout(loadReport, 3000);
    }
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest discover -s tests -v`
Expected: all PASS.

Then check the page in a browser with real transcripts but a temporary home, so nothing in the real `~/.mallow` is touched:

```bash
export MALLOW_TMP_HOME="$(mktemp -d)"
HOME="$MALLOW_TMP_HOME" USERPROFILE="$MALLOW_TMP_HOME" python -m mallow --no-open --stay --port 47400 --root "$USERPROFILE/.claude/projects"
```

(run it in the background; on Windows Git Bash `$USERPROFILE` in the `--root` argument is expanded before the override, so it points at the real projects folder.) Open `http://127.0.0.1:47400/` and confirm: the page loads with no console errors; the History section shows "Reading your session history: N of M files" and then the sessions; the Usage helpers panel shows the three settings switches and no Trims block; the "Needs a look" card shows at most 3 alerts per live session. Take a screenshot. Stop the server with `curl -X POST -H "X-Mallow: 1" http://127.0.0.1:47400/api/quit`.

- [ ] **Step 5: Commit**

```bash
git add mallow/web/index.html mallow/web/app.js tests/test_server.py
git commit -m "1.0 page on the new API: settings panel, history progress, one-time notice

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13: Measure on real data, record it, open the pull request

**Files:**
- Create: `docs/measurements.md`

- [ ] **Step 1: Cold and warm start on the owner's real history**

Make sure no other Mallow runs (`curl -s http://127.0.0.1:47321/api/ping` should fail). Then, with the real home folder (this runs the one-time cleanup for real, as approved in spec section 8.1):

```bash
python -m mallow --no-open --stay --port 47400 &
sleep 2
time (until curl -s http://127.0.0.1:47400/api/report | python -c "import json,sys; d=json.load(sys.stdin); sys.exit(0 if not d['building'] and d['sessions'] else 1)"; do sleep 1; done)
curl -s -X POST -H "X-Mallow: 1" http://127.0.0.1:47400/api/quit
```

Record the cold time. Start it again the same way and record the warm time (the index is now saved). Also record: `curl -s -o /dev/null -w '%{size_download}' http://127.0.0.1:47400/api/report` (report size), the number of alerts in `/api/live` (`incidents`), and, with the page open at a 1240 x 900 viewport, `document.documentElement.scrollHeight` and the alert card's height.

- [ ] **Step 2: Write `docs/measurements.md`**

```markdown
# Measurements

Numbers for the case study (`docs/case-study.md`, phase 5). Machine: the owner's Windows 11 PC,
1,420 transcript files, 13 GB, measured 2026-12-01.

| What | 1.0 | 2.0 phase 1 |
| --- | --- | --- |
| History, first load | 39 s | <cold time> (once, with progress shown) |
| History, next start | 39 s (nothing saved between runs) | <warm time> |
| Usage helpers request | 32 s, repeated about every minute while Claude works | gone (no replay) |
| Alerts on screen | 50 (card 9,463 px tall) | <n> (at most 3 per live session, gone after 12 h) |
| Page height at 1240 x 900 | 14,721 px | <height> px |
| Report size | 2.0 MB | <size> |
```

Replace each `<...>` with the measured value.

- [ ] **Step 3: Full test run**

Run: `python -m unittest discover -s tests -v`
Expected: all PASS. Paste the summary line into the pull request.

- [ ] **Step 4: Commit, push, open the pull request**

```bash
git add docs/measurements.md
git commit -m "Record phase 1 measurements

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push -u origin overhaul
gh pr create --base main --head overhaul --title "Mallow 2.0, phase 1: engine and cleanup" --body-file <file with the summary, test results and measurements, ending with the line: 🤖 Generated with [Claude Code](https://claude.com/claude-code)>
```

The pull request is for the owner to review and merge; never merge it.
