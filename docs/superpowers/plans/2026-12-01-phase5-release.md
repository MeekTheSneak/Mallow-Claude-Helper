# Mallow 2.0 Phase 5: Packaging and Presentation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Take `runtime/` out of the tree, make Mallow installable with `pipx` and as a Windows zip built by CI, add CI, give the plugin an icon, and present the project with a real README, an animated capture and a case study.

**Architecture:** Packaging first (no bundled Python, launchers find Python on PATH, `pyproject.toml`, plugin icon, the phase 1 follow-ups), then the two workflows plus a tested `tools/build_release.py` that the release workflow calls, then presentation (capture tool, README, case study, writing passes). Everything the workflows do is a script in `tools/` that can be run and tested locally; the YAML only calls it.

**Tech Stack:** Python 3.9+ standard library in `mallow/` and the new tools (Pillow only in the capture tool, as `tools/build_sprites.py` already does); setuptools via `pyproject.toml`; GitHub Actions; Node 22+ for `tests/js` and `tools/page_check.mjs`; Claude Code CLI 2.1.322 for plugin checks.

**Spec:** `docs/superpowers/specs/2026-12-01-mallow-overhaul-design.md` (sections 2, 3, 11, 12, 13, 14 phase 5), `docs/superpowers/phase1-followups.md` ("Phase 5" and "Polish, any time"), `docs/measurements.md`, `README.md`.

## Execution batches

| Batch | Tasks | Delivers | Starts when |
| --- | --- | --- | --- |
| A | 1, 2, 3, 4 | `runtime/` gone and launchers working without it; `pyproject.toml` and a `mallow` command; plugin icon; settings-file permission fix and polish items | `phase5-release` is cut from `phase4-tabs` (see "Before Task 1") |
| B | 5, 6, 7, 8 | `tools/build_release.py` (tested offline); `ci.yml`; `release.yml`; capture tool (`page_check.mjs --frames`, `tools/make_capture.py`); tidy report | Batch A reviewed |
| C | 9, 10, 11, 12 | Capture and stills committed; README rewritten with diagram; `docs/case-study.md`; humanize and no-ai-tells passes; follow-up docs closed | Batch B reviewed |
| PR | 13 | Final verification, push, pull request, CI watch | Batch C reviewed |

Inside a batch, tasks run in order. One implementer per batch; one review after each batch.

**Before Task 1:** the other agent is reviewing `phase4-tabs`. Cut `phase5-release` from the current `phase4-tabs` head (`git switch phase4-tabs && git switch -c phase5-release`), or from `main` if phase 4 has been merged by then. Confirm the tree is clean, run `python -m unittest discover -s tests` and `node --test "tests/js/*.test.mjs"` and `claude plugin test plugin`, and write the three summary lines in the ledger as the baseline (phase 4 closed at 277 Python tests with 2 skipped, 44 JS, 61 plugin).

## Global Constraints

- `mallow/` and every new file under `tools/` that CI runs on 3.9 stays Python 3.9 standard library. No `X | Y` types at runtime, no `match`, no `tomllib` outside tests that skip below 3.11. Pillow is allowed only in `tools/make_capture.py`.
- Never run Mallow against the real home. Tests, demos and smoke runs use a temporary `HOME` and `USERPROFILE` (and `CLAUDE_CONFIG_DIR` when the CLI runs). Never write under `C:\Users\Chris\.claude\dev-mods`. Never run `python tools/demo.py real` (not permitted in this session; the owner runs it by hand).
- Every commit message ends with the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- No push and no pull request before Task 13. Never merge. Never create a tag, a release, or a draft release. The workflows are written and parsed here; they run for the first time on GitHub after the PR is pushed.
- No history rewrite: `git rm -r runtime`, nothing else.
- Downloads: the plan's local steps download nothing. Task 6 has one gated step (a dry run that downloads the Python embeddable zip and pywebview); do it only after the controller has the owner's yes.
- Text rules for README and case study: plain sentences, no emojis, no marketing words, numbers only from `docs/measurements.md` or measured in this phase. Minimum Claude Code for the plugin: 2.1.322.
- Repo URL used in docs and badges: `https://github.com/MeekTheSneak/Mallow-Claude-Helper`. Plugin install line stays `/plugin install mallow --marketplace MeekTheSneak/Mallow-Claude-Helper`.
- Existing facts to keep exact: default port 47321, `/api/ping` answers `"app": "mallow"`, `mallow.__version__ == "2.0.0"`, `plugin/.claude-plugin/plugin.json` version `2.0.0`.

## Decisions made in this plan (the controller may overrule)

1. **Icon location is `plugin/.claude-plugin/icon.png`**, not the repo-root `.claude-plugin/`. The plugin's folder is `plugin/` (marketplace `source: "./plugin"`), and `claude plugin validate plugin` looks inside it. The root `.claude-plugin/` only holds `marketplace.json`. `mallow.png` is already 512 x 512 RGBA (253 KB), so the "derive" script copies it after checking size; no new artwork.
2. **Release zip layout** puts Python at `Mallow\python\`, not `runtime\python\`; the launcher checks `python\` first, then PATH. The `._pth` file is rewritten to `..` (the Mallow folder) so `python -m mallow` works from anywhere.
3. **`claude plugin validate` and `claude plugin test` need no sign-in.** Checked on this machine with Claude Code 2.1.322 and an empty temporary home: `validate plugin` passes except ICON_MISSING, `validate .` (the marketplace) passes, `test plugin` runs 61 tests, all passing. They go into CI as a `plugin` job. Fallback if the first CI run says otherwise: delete the job, say so in the README, and run them before each PR.
4. **Browser check in CI** runs on `windows-latest` (Edge) and `ubuntu-latest` (Chrome), not macOS. `tools/demo.py --check --tabs` exits 3 when no browser is found; the job turns exit 3 into a notice and passes.
5. **Release uses the `gh` CLI**, not a third-party action: `gh release create --draft`. `release.yml` also has `workflow_dispatch` (builds and uploads the zip as a workflow artifact, creates no release), so the owner can dry-run it without tagging.
6. **Capture is an animated GIF** (Pillow, 128 colours, under 3.5 MB), plus two PNG stills (Live and History). `docs/img/`.
7. **pywebview is an optional extra for Windows only**: `window = ["pywebview>=5; sys_platform == 'win32'"]`. The zip pins `pywebview==6.2.1` (what `runtime/` carried).
8. **Nothing user-authored is deleted** except `runtime/` (asked for). Unreferenced sprites and the plan files are reported in Task 8, not removed.

## File map

| Path | Action | Responsibility |
| --- | --- | --- |
| `runtime/**` (198 files, 26 MB) | `git rm -r` | Bundled Windows Python (gone from the tree, still in history) |
| `Open Mallow (Windows).bat`, `Add Mallow to Desktop (Windows).bat` | Modify | Find Python (zip's `python\`, else `py -3`, `pythonw`, `python`), clear message if none |
| `Open Mallow (Mac).command` | Modify (small) | Same message wording; Linux note |
| `.gitattributes`, `.gitignore` | Modify | Drop `runtime/**`, `runtime/.ready`; add `dist/`, `build/`, `*.egg-info/`, `.unblocked` |
| `pyproject.toml` | Create | `mallow` command, package data, optional `window` extra, version from `mallow.__version__` |
| `tools/make_plugin_icon.py` | Create | Check `mallow.png` is square 512-2048 px and under 2 MB; write `plugin/.claude-plugin/icon.png` |
| `plugin/.claude-plugin/icon.png` | Create | The icon (copy of `mallow.png`) |
| `mallow/claude_settings.py` | Modify | Permissions on temp file and backup; exec-form arg matching |
| `tools/build_release.py` | Create | Build `dist/Mallow-<version>-windows.zip`; `--smoke` runs it on a temporary home |
| `.github/workflows/ci.yml`, `release.yml` | Create | CI and draft release |
| `tools/page_check.mjs` | Modify | `--frames N --interval MS` mode |
| `tools/make_capture.py` | Create | Drive `tools/demo.py` and `page_check.mjs` to make `docs/img/mallow-room.gif` and stills |
| `docs/img/mallow-room.gif`, `room.png`, `history.png` | Create | README images |
| `README.md` | Rewrite | See Task 10 |
| `docs/case-study.md` | Create | See Task 11 |
| `tests/test_launchers.py`, `test_packaging.py`, `test_build_release.py`, `test_plugin_icon.py`, `test_ci_files.py`, `test_capture_tool.py` | Create | One per tool or file group |
| `tests/test_paths.py` | Modify | Remove the `runtime` test; keep the version test |
| `tests/test_claude_settings.py`, `test_malformed.py`, `test_server.py` | Modify | Permission tests; polish items |
| `docs/superpowers/phase1-followups.md`, `docs/measurements.md` | Modify | Mark Phase 5 and Polish items done; final numbers |

---

# Batch A

### Task 1: Remove `runtime/`, make the launchers find Python

**Files:**
- Delete: `runtime/` (git rm)
- Modify: `Open Mallow (Windows).bat`, `Add Mallow to Desktop (Windows).bat`, `Open Mallow (Mac).command`, `.gitattributes`, `.gitignore`, `tests/test_paths.py`
- Create: `tests/test_launchers.py`

**Interfaces:**
- Produces: the launcher contract Task 6 relies on. In the release zip, `python\pythonw.exe` sits next to the `.bat`; `Open Mallow (Windows).bat` uses it when present, before anything on PATH. The env var `MALLOW_NO_PAUSE=1` makes the .bat skip its final `pause` (tests and CI).
- Produces: the exact "no Python" message, used by a test and by README: `Mallow needs Python 3.9 or newer, and none was found.` followed by `Install it from python.org (tick "Add python.exe to PATH"), or download the Windows zip from the Releases page: it has Python inside.`

- [ ] **Step 1: Write failing tests** in `tests/test_launchers.py` (read `tests/helpers.py` for `ROOT`):
  - `test_bat_files_have_no_runtime_references`: neither `.bat` contains `runtime`; both contain `python.org`.
  - `test_bat_files_use_crlf`: `git ls-files --eol` style check is not portable, so read bytes and assert `b"\r\n"` present and no bare `\n`. (`.gitattributes` has `*.bat text eol=crlf`; on a checkout from git this holds on Windows. On Linux CI it holds because eol=crlf forces CRLF in the working tree. If a runner differs, compare `Path.read_bytes().replace(b"\r\n", b"\n")` instead and assert the attribute line exists in `.gitattributes`.)
  - `test_windows_bat_says_so_when_python_is_missing`, `skipUnless(sys.platform == "win32")`: run `cmd /c "Open Mallow (Windows).bat"` with `env={"SystemRoot": os.environ["SystemRoot"], "PATH": os.environ["SystemRoot"] + "\\System32", "MALLOW_NO_PAUSE": "1", "USERPROFILE": tmp, "TEMP": tmp}` and `cwd=ROOT`. Assert the output contains `none was found` and the return code is 1. (The Windows Store `python.exe` stub lives under `WindowsApps`, which is not on that PATH, so this is deterministic.)
  - `test_command_file_checks_version`: the `.command` text contains `3, 9` and `python.org`.
- [ ] **Step 2: Run:** `python -m unittest tests.test_launchers -v`. Expected: FAIL (the .bat still names `runtime`).
- [ ] **Step 3: Rewrite `Open Mallow (Windows).bat`** with this logic (keep `rem` comments in plain words):
  ```bat
  @echo off
  cd /d "%~dp0"
  set "MALLOW_DIR=%~dp0"
  set "PYW="
  rem 1. the Windows zip carries its own Python next to this file
  if exist "%~dp0python\pythonw.exe" set "PYW=%~dp0python\pythonw.exe"
  rem 2. otherwise any Python 3.9+ on the PATH: py launcher, then pythonw, then python
  if not defined PYW call :find
  if not defined PYW goto :nopython
  rem Windows marks downloaded files "from the internet", which stops the window library loading; clear it once
  if exist "%~dp0python\pythonw.exe" if not exist "%~dp0.unblocked" (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath $env:MALLOW_DIR -Recurse -File | Unblock-File" >nul 2>nul && echo ok> "%~dp0.unblocked"
  )
  start "" "%PYW%" -m mallow --log "%USERPROFILE%\.mallow\launch.log"
  exit /b 0
  :find
  for %%C in ("py -3" pythonw python) do (
    %%~C -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul && (set "PYW=%%~C" & goto :eof)
  )
  goto :eof
  :nopython
  echo Mallow needs Python 3.9 or newer, and none was found.
  echo Install it from python.org (tick "Add python.exe to PATH"), or download the Windows zip from the Releases page: it has Python inside.
  if not defined MALLOW_NO_PAUSE pause
  exit /b 1
  ```
  Implementer notes: `start "" "%PYW%"` must also work when `PYW` is `py -3` or bare `pythonw` (no quotes around a multi-word value: use `start "" %PYW% -m mallow ...` for the PATH cases and the quoted form for the zip case; keep two branches). When `python` (console) is the only match, use `start "" /min` is not needed: `pythonw` ships next to `python.exe` in python.org installs, so prefer resolving `pythonw` from `where python`'s folder. Test by hand on this machine (Python 3.12 on PATH): the window opens against a temporary home: set `USERPROFILE` and `HOME` to a temp folder first, then run `cmd /c "Open Mallow (Windows).bat"` and `curl http://127.0.0.1:47321/api/ping`; stop it with the app's own quit or by killing that pid. Port 47321 must be free: if the owner's Mallow runs, use `--port` through a temporary copy of the .bat or skip the hand run and rely on the PATH-missing test plus Task 6's smoke run.
- [ ] **Step 4: `Add Mallow to Desktop (Windows).bat`:** same lookup (zip `python\python.exe`, else `py -3`, `python`), runs `-m mallow --add-to-desktop`, same message, `if not defined MALLOW_NO_PAUSE pause`; remove the `runtime\.ready` line. **`.command`:** change the failure text to start with `Mallow needs Python 3.9 or newer` and mention python.org; the Linux branch echoes the same words.
- [ ] **Step 5:** `git rm -r runtime`. In `.gitattributes` delete `runtime/** binary`. In `.gitignore` replace `runtime/.ready` with `.unblocked`, `dist/`, `build/`, `*.egg-info/`. In `tests/test_paths.py` delete `test_bundled_python_finds_the_package_from_any_folder` (and the `subprocess` import if unused). `tests/test_claude_settings.py`, `test_migrate.py`, `test_server.py` mention `runtime/python/python.exe` only as the text of 1.0's old hook: leave those strings.
- [ ] **Step 6:** Run the full Python suite and `grep -rn "runtime" --include=*.py --include=*.bat --include=*.command --include=*.md . | grep -v "docs/superpowers\|Python.Runtime"`; the only hits left are README (rewritten in Task 10) and the old-hook test strings. Expected: all pass; `git count-objects -vH` is unchanged (history keeps it).
- [ ] **Step 7: Commit:** `git add -A && git commit` with message `Remove the bundled runtime; launchers find Python on PATH` + trailer.

### Task 2: `pyproject.toml` and the `mallow` command

**Files:**
- Create: `pyproject.toml`, `tests/test_packaging.py`
- Modify: `.gitignore` (done in Task 1), `mallow/__init__.py` only if the version must be importable without side effects (it is)

**Interfaces:**
- Consumes: `mallow.cli:main(argv=None)` and `mallow.__version__` (read both first).
- Produces: console command `mallow`; wheel contents `mallow/web/**` (index.html, js, style.css, fonts, sprites, mallow.ico). Task 5's CI `package` job and Task 6's builder rely on `pip install .` working on 3.9.

- [ ] **Step 1: Write failing tests** (`tests/test_packaging.py`):
  - `test_versions_agree`: `mallow.__version__ == json.loads(plugin.json)["version"]`.
  - `test_pyproject_fields` (`skipUnless(sys.version_info >= (3, 11))`, uses `tomllib`): `project.name == "mallow-claude-helper"`, `project.scripts["mallow"] == "mallow.cli:main"`, `requires-python == ">=3.9"`, `project.dependencies == []`, `"window" in optional-dependencies`, `tool.setuptools.dynamic.version.attr == "mallow.__version__"`.
  - `test_wheel_has_the_page` (`skipUnless` pip and setuptools importable; slow-ish, mark with a short timeout): `python -m pip wheel . --no-deps --no-build-isolation -w <tmp>` is not safe offline; use `--no-build-isolation` only if `setuptools>=64` is importable, else skip. Open the wheel with `zipfile`; assert `mallow/web/index.html`, `mallow/web/js/main.js`, `mallow/web/fonts/fredoka-latin-600-normal.woff2`, `mallow/web/sprites/m-idle.png`, `mallow/web/mallow.ico`, `mallow/__main__.py` are present and nothing under `tests/`, `tools/`, `plugin/`.
- [ ] **Step 2: Run, expect FAIL**, then create `pyproject.toml`:
  ```toml
  [build-system]
  requires = ["setuptools>=64"]
  build-backend = "setuptools.build_meta"

  [project]
  name = "mallow-claude-helper"
  dynamic = ["version"]
  description = "Mallow: a hamster who lives next to your Claude Code sessions, with usage meters and a history report."
  readme = "README.md"
  requires-python = ">=3.9"
  license = { text = "MIT" }
  dependencies = []
  classifiers = ["License :: OSI Approved :: MIT License", "Programming Language :: Python :: 3", "Operating System :: OS Independent"]

  [project.optional-dependencies]
  window = ["pywebview>=5; sys_platform == 'win32'"]

  [project.scripts]
  mallow = "mallow.cli:main"

  [project.urls]
  Homepage = "https://github.com/MeekTheSneak/Mallow-Claude-Helper"

  [tool.setuptools.dynamic]
  version = { attr = "mallow.__version__" }

  [tool.setuptools.packages.find]
  include = ["mallow*"]

  [tool.setuptools.package-data]
  mallow = ["web/**/*"]
  ```
  If a wheel lacks nested web files (older setuptools glob handling), list them with `web/*`, `web/*/*`; the test is the judge.
- [ ] **Step 3: Real install check** in a throwaway venv under the scratchpad, never the user site: `python -m venv V && V\Scripts\pip install . && V\Scripts\mallow --version` prints `Mallow 2.0.0`. Then `V\Scripts\python -c "import mallow, pathlib; print((pathlib.Path(mallow.__file__).parent/'web'/'index.html').exists())"` prints True. Use `HOME` temp. If Python 3.9 is installed (`py -3.9 --version`), repeat once with it; if not, say so in the ledger (CI covers it).
- [ ] **Step 4: Commit:** `Add pyproject.toml: pipx install gives a mallow command` + trailer.

### Task 3: Plugin icon

**Files:**
- Create: `tools/make_plugin_icon.py`, `plugin/.claude-plugin/icon.png`, `tests/test_plugin_icon.py`

**Interfaces:**
- Produces: `make_icon(src: Path, dest: Path) -> None` raising `ValueError("icon must be square, 512 to 2048 px, under 2 MB: ...")` when `src` fails; reads the PNG header with `struct` (IHDR width/height at bytes 16-24); `main()` uses `mallow.png` and `plugin/.claude-plugin/icon.png`.

- [ ] **Step 1: Tests:** `make_icon` copies a 512 x 512 PNG made in the test (write a minimal PNG with `zlib`/`struct`); raises on 300 x 300, on 600 x 500, on a file over 2 MB (pad the bytes after IEND), and on a non-PNG; `test_committed_icon_is_valid`: the committed `plugin/.claude-plugin/icon.png` is square, 512-2048, under 2 MB, and byte-identical to `mallow.png`.
- [ ] **Step 2:** Implement (stdlib only), run `python tools/make_plugin_icon.py`.
- [ ] **Step 3: Validate with a temp home:** `T=$(mktemp -d); HOME=$T USERPROFILE=$T CLAUDE_CONFIG_DIR=$T/.claude claude plugin validate plugin` must end `Validation passed` and no longer print ICON_MISSING. Also `claude plugin validate .` (marketplace) passes and `claude plugin test plugin` still passes 61.
- [ ] **Step 4: Commit:** `Plugin icon from mallow.png (clears ICON_MISSING)` + trailer.

### Task 4: Phase 5 follow-ups and polish items

**Files:**
- Modify: `mallow/claude_settings.py`, `tests/test_claude_settings.py`, `tests/test_malformed.py`, `tests/test_server.py`

**Interfaces:**
- Produces: `edit_settings` keeps its signature `(change) -> (ok, message, backup_or_None)`; behaviour added: on POSIX the temp file is created with mode 0o600 then gets the real file's mode via `shutil.copymode(real, tmp)` when `real` exists; the backup file is chmod 0o600 and `paths.backups_dir()` 0o700 (all in `try/except OSError`, no-ops on Windows). `is_trims_hook(h)` treats each item of `h["args"]` as one token (a folder name with spaces matches); the string `command` is still split on whitespace and quotes (unquoted spaces stay unmatched, safe).

- [ ] **Step 1: Failing tests** in `tests/test_claude_settings.py` (all `@unittest.skipUnless(os.name == "posix", ...)` for the mode ones):
  - real file mode 0o600 with an `env` secret: after a switch toggle, `stat.S_IMODE(real.stat().st_mode) == 0o600`, and the backup in `~/.mallow/backups` is 0o600.
  - real file 0o644 stays 0o644 (copymode, not forced 0o600).
  - no real file yet: the new file is 0o600.
  - `is_trims_hook({"command": "python", "args": ["C:/Users/X/My Docs/Mallow Helper/harness.py"]})` is True; the same path as one unquoted `command` string with spaces is False; the quoted form is True; `{"args": ["/x/notmallow/harness.py"]}` is False.
- [ ] **Step 2:** Run, see them fail on POSIX (on this Windows machine the mode tests skip: say so; the `is_trims_hook` tests run). Implement. For the tmp file: `fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)` then `os.fdopen(fd, "w", encoding="utf-8")`; keep the existing unlink-on-error path.
- [ ] **Step 3: Polish items** (phase1-followups "Polish, any time"):
  - `tests/test_malformed.py` and the server 500 test (`test_handler_exception_is_500_json`, `tests/test_server.py:134`): wrap the noisy call in `contextlib.redirect_stderr(io.StringIO())` (the pattern already used at `test_malformed.py:212`), and assert the log line is in the captured text where it is the point of the test. Run the suite and confirm no stray `Traceback` or `Mallow:` lines print.
  - `HookMatching(Settings)` re-runs the symlink test: move `test_symlinked_settings_stay_a_link_and_the_target_is_cleaned` to a small `class Symlinks(Sandbox)` or add `@unittest.skip` in the subclass. Confirm `python -m unittest tests.test_claude_settings -v` runs it once.
- [ ] **Step 4:** Full Python suite passes (count: baseline + new tests, same 2 skips plus POSIX-only skips on Windows).
- [ ] **Step 5: Commit:** `Settings file keeps its permissions; polish: quiet expected logs, symlink test runs once` + trailer.

**Batch A review gate:** `git ls-files | wc -l` drops by 198; `pip install .` check output pasted into the ledger.

---

# Batch B

### Task 5: `tools/build_release.py` (the Windows zip) with offline tests

**Files:**
- Create: `tools/build_release.py`, `tests/test_build_release.py`

**Interfaces:**
- Produces:
  - `PY_VERSION = "3.12.10"`, `PY_EMBED_URL = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"`, `PY_EMBED_SHA256 = "<64 hex>"`, `PYWEBVIEW = "6.2.1"`.
  - `assemble(stage: Path, embed_zip: Path, site_dir: Path, version: str) -> Path`: builds the tree under `stage/Mallow/`: `python/` from the embed zip, `python/python312._pth` rewritten, `python/Lib/site-packages/` copied from `site_dir`, `mallow/` (no `__pycache__`), the two `.bat` files, the `.command` file, `README.md`, `LICENSE`, `mallow.png`, `THIRD-PARTY.txt`. Returns `stage/Mallow`.
  - `make_zip(root: Path, out_dir: Path, version: str) -> Path`: `Mallow-<version>-windows.zip` with top folder `Mallow/`, deflated, CRLF untouched.
  - `build(out_dir, version=None, embed_zip=None, site_dir=None) -> Path`: when `embed_zip` is None download `PY_EMBED_URL` and check `PY_EMBED_SHA256`; when `site_dir` is None run `sys.executable -m pip install --target <tmp> --only-binary=:all: pywebview==6.2.1` (must be run with Python 3.12 on win_amd64: the workflow guarantees it).
  - `smoke(zip_path: Path) -> None`: extract into a new temp folder, set `USERPROFILE`, `HOME`, `APPDATA`, `LOCALAPPDATA` to another temp folder, run `python\python.exe -m mallow --version` (expect `Mallow <version>`), `python\python.exe -c "import webview"`, then start `python\python.exe -m mallow --no-open --stay --port <free port>`, poll `GET /api/ping` up to 15 s for JSON with `"app": "mallow"`, terminate it. Raises `SystemExit(1)` with the reason on any failure.
  - CLI: `python tools/build_release.py --out dist [--embed-zip F] [--site-packages DIR] [--smoke]`; version read from `mallow.__version__` (import it from `ROOT`, not the cwd).
  - `THIRD-PARTY.txt` text: lists Python 3.12.10 (PSF, `python\LICENSE.txt`), pywebview (BSD) with pythonnet (MIT), clr_loader (MIT), cffi (MIT), pycparser (BSD), bottle (MIT), proxy_tools (BSD), typing_extensions (PSF) and says their licenses are in `python\Lib\site-packages\*.dist-info`; fonts Fredoka and Nunito (SIL OFL, files in `mallow\web\fonts`).
  - The `._pth` content written (relative to `python\`): `python312.zip`, `.`, `Lib\site-packages`, `..`, then `# site is left off on purpose so nothing outside this folder is picked up.` (do not add `import site`).

- [ ] **Step 1: Failing tests** with fakes (no network): build a fake embed zip in a temp folder (`python.exe`, `pythonw.exe`, `python312.zip`, `python312._pth` with the stock lines, `LICENSE.txt`) and a fake `site_dir` containing `webview/__init__.py` and `webview-6.2.1.dist-info/LICENSE`. Tests: `assemble` result has `python/pythonw.exe`, `Lib/site-packages/webview/__init__.py`, `mallow/__main__.py`, no `__pycache__` anywhere, the `.bat` files with CRLF, the `._pth` equals the content above exactly, `THIRD-PARTY.txt` names pywebview; `make_zip` name is `Mallow-2.0.0-windows.zip`, every entry starts with `Mallow/`, and contains no path with `runtime`; `build` with the fakes returns that zip; `build` with a wrong-hash download is exercised by calling the internal `_fetch(url, sha256, dest)` against a `file://` URL and a wrong hash, expecting `SystemExit`. `smoke` is not unit-tested (needs a real interpreter); a `skipUnless(sys.platform == "win32" and os.environ.get("MALLOW_SMOKE_ZIP"))` test runs it on a zip path from the environment.
- [ ] **Step 2:** Implement until green. Pin `PY_EMBED_SHA256` only from a real download: see Step 3.
- [ ] **Step 3 (gated: needs the owner's yes through the controller):** dry run on this machine into the scratchpad, never into the repo: `python tools/build_release.py --out <scratchpad>\dist --smoke`. It downloads about 10 MB from python.org and pywebview wheels from PyPI. Before the first run, set `PY_EMBED_SHA256` by downloading the zip once with `curl` into a new empty folder, hashing it with `python -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" FILE`, and comparing its MD5 with the one printed on `https://www.python.org/downloads/release/python-31210/` for "Windows embeddable package (64-bit)". If the owner says no, leave the constant as the value found by the first CI run is not possible either, so instead make the first run of `release.yml`'s `workflow_dispatch` the place where it is filled: write the constant as `None`, have `_fetch` print the computed hash and exit 1 when the constant is `None`, and record "fill `PY_EMBED_SHA256` from the first dispatch run" in the ledger and in Task 13.
- [ ] **Step 4:** If the dry run happened: confirm the zip is under 40 MB, lists `Mallow/python/pythonw.exe`, and `smoke` printed ping success. Record size and file count in the ledger (the case study cites size).
- [ ] **Step 5: Commit:** `tools/build_release.py: Windows zip with embedded Python and pywebview` + trailer.

### Task 6: CI and release workflows

**Files:**
- Create: `.github/workflows/ci.yml`, `.github/workflows/release.yml`, `tests/test_ci_files.py`

**Interfaces:**
- Consumes: `tools/build_release.py` (Task 5), `tools/demo.py --check --tabs` exit codes (0 pass, 1 problem, 3 no browser/Node), `tests/` (unittest, run from the repo root with `python -m unittest discover -s tests`), `tests/js` (`node --test "tests/js/*.test.mjs"`), `claude plugin validate|test`.

- [ ] **Step 1: Failing tests** (`tests/test_ci_files.py`, stdlib only, no YAML library): read the two files as text and assert:
  - ci.yml contains `windows-latest`, `macos-latest`, `ubuntu-latest`, `"3.9"`, `"3.12"`, `python -m unittest discover -s tests`, `node --test`, `tools/demo.py --check --tabs`, `claude plugin validate plugin`, `claude plugin validate .`, `claude plugin test plugin`, `@anthropic-ai/claude-code@2.1.322`, and `exit 3` handling (`-eq 3`).
  - release.yml contains `tags:` with `v*`, `workflow_dispatch`, `contents: write`, `gh release create`, `--draft`, `tools/build_release.py`, `--smoke`, and never contains `--latest` or `--prerelease=false` or `git tag` or `git push`.
  - Both files: no tab characters; every `uses:` line is pinned to a major version (`@v4`, `@v5`) and is one of `actions/checkout`, `actions/setup-python`, `actions/setup-node`, `actions/upload-artifact`.
  - Version check in release.yml compares `${GITHUB_REF_NAME#v}` with `mallow.__version__` and the plugin.json version (grep for `__version__`).
- [ ] **Step 2: `ci.yml`.** Triggers `push` (branches `main`, `phase*`, `overhaul`) and `pull_request`; `concurrency` cancel in progress; `permissions: contents: read`. Jobs:
  - `python`: `strategy.fail-fast: false`, matrix `os: [windows-latest, macos-latest, ubuntu-latest]` x `python: ["3.9", "3.12"]`; steps: checkout@v4, setup-python@v5 (`python-version: ${{ matrix.python }}`), `python -m unittest discover -s tests` (env `PYTHONUTF8: "1"`). If `3.9` has no macOS arm64 build on the runner, switch only that cell to `macos-13` via `include`/`exclude` and say why in a comment.
  - `node`: ubuntu-latest, setup-node@v4 `node-version: 22`, `node --test "tests/js/*.test.mjs"`.
  - `package`: ubuntu-latest, Python 3.9: `python -m pip install .`, `mallow --version`, `python -m pip wheel . --no-deps -w wheelhouse`, then a python one-liner asserting `mallow/web/index.html` is in the wheel.
  - `browser`: `os: [windows-latest, ubuntu-latest]`, Python 3.12 + Node 22; run (bash shell on both) `python tools/demo.py --check --tabs --out shots || { c=$?; if [ "$c" -eq 3 ]; then echo "::notice::no Chrome or Edge on this runner, browser check skipped"; else exit "$c"; fi; }`, then `upload-artifact@v4` of `shots/` with `if: always()` and `if-no-files-found: ignore`. Check `python tools/demo.py --help` for the real output flag name before writing this (the check writes screenshots to a temp folder today; if there is no `--out`, add one in `tools/demo.py` with a test in `tests/test_demo_tool.py`, default unchanged). On Linux set `MALLOW_CHECK_NO_SANDBOX=1`, and in `tools/page_check.mjs` add `--no-sandbox` to the browser args only when that variable is `1` (one line; document it in the file header).
  - `plugin`: ubuntu-latest, setup-node@v4 20, `npm install -g @anthropic-ai/claude-code@2.1.322`, then with `HOME` and `CLAUDE_CONFIG_DIR` pointed at a fresh `$RUNNER_TEMP` folder and `DISABLE_AUTOUPDATER: "1"`: `claude plugin validate plugin`, `claude plugin validate .`, `claude plugin test plugin`. Comment in the file: checked signed out on 2.1.322 with an empty home (Task 3); remove the job if CI shows otherwise.
- [ ] **Step 3: `release.yml`.** Triggers `push: tags: ["v*"]` and `workflow_dispatch`. One job on `windows-latest`, `permissions: contents: write`. Steps: checkout@v4; setup-python@v5 `3.12`; "check the tag matches" (`if: startsWith(github.ref, 'refs/tags/v')`, bash: fail unless `${GITHUB_REF_NAME#v}` equals `python -c "import mallow;print(mallow.__version__)"` and plugin.json's version); run the Python tests (`python -m unittest discover -s tests`); `python tools/build_release.py --out dist --smoke`; `upload-artifact@v4` `dist/*.zip`; "draft release" (`if: startsWith(github.ref, 'refs/tags/v')`, env `GH_TOKEN: ${{ github.token }}`): `gh release create "$GITHUB_REF_NAME" dist/*.zip --draft --title "Mallow ${GITHUB_REF_NAME#v}" --notes-file docs/release-notes.md` if that file exists, else `--generate-notes`. Do not create `docs/release-notes.md` in this phase.
- [ ] **Step 4:** Check both files parse as YAML with `python -c "import yaml"` if PyYAML happens to be installed, otherwise with Node: `node -e "..."` is not available either, so rely on the text tests plus `actionlint` if present (`where actionlint`). Do not install tools. Run `python -m unittest tests.test_ci_files`.
- [ ] **Step 5: Commit:** `CI and release workflows` + trailer. (Nothing runs until the PR is pushed; Task 13 watches the first run.)

### Task 7: Capture tool

**Files:**
- Modify: `tools/page_check.mjs`
- Create: `tools/make_capture.py`, `tests/test_capture_tool.py`

**Interfaces:**
- Consumes: `tools/demo.py` (`Demo`, `scenario_reports`, `post`, `prepare_home`, `free_port`, `wait_for_ping`, `TAB_SCENARIOS`; read it first) and `page_check.mjs` (read its header: `--url`, `--out`, `--name`, `--sizes`, `--themes`, `--tab`).
- Produces: `page_check.mjs --frames N --interval MS`: instead of the measure-and-screenshot pass, saves `N` PNGs named `<name>-f000.png` ... into `--out`, one every `MS` milliseconds, at the first size and theme, and prints one JSON line per frame (`{"frame": i, "file": "..."}`); exit codes as before. Python: `make_capture.build_gif(frames: list[Path], out: Path, fps: int = 8, colors: int = 128, max_bytes: int = 3_500_000) -> int` (returns bytes written; if over budget it retries with fewer colours (96, 64) then drops every second frame; raises `ValueError` if still over) and `timeline(now_ms) -> list[tuple[float, str, int]]` giving `(seconds, state, session_index)` flips applied during the capture.
- CLI: `python tools/make_capture.py [--out docs/img] [--seconds 10] [--no-gif]` produces `mallow-room.gif` (Live tab, 3 sessions then a flip to "needs OK" and "your turn", 1000 x 760 viewport, day theme), `room.png` (still of `eight` at 1240 x 900, day) and `history.png` (the `history` scenario History tab at 1240 x 900). Exits 3 with a clear message when Node or Edge/Chrome is missing, like `demo.py --check`.

- [ ] **Step 1: Tests** (no browser needed): `build_gif` on five generated 80 x 60 RGB PNGs (Pillow, `skipUnless` Pillow importable) writes a GIF with `n_frames == 5` and `is_animated`; the byte budget path: with `max_bytes=1` raises `ValueError`; `timeline(...)` is sorted by seconds, all states in `{"working","needs_ok","your_turn","idle"}`, indexes within 0-2; `make_capture.py --help` exits 0 and mentions `--out`. Plus a source check that `page_check.mjs` mentions `--frames` in its header.
- [ ] **Step 2:** Implement `--frames` in `page_check.mjs` (reuse its CDP `Page.captureScreenshot` helper; a short sleep between frames; no measuring), then `make_capture.py`: start `Demo` for scenario `three` on a temporary HOME (never the real one), spawn `node tools/page_check.mjs --url <demo url> --out <tmp> --name room --frames 60 --interval 125 --sizes 1000x760 --themes day` as a child, and in the parent post the `timeline` flips with `demo.post(port, body)` at their times (reports built with `scenario_reports`-style bodies; reuse its helpers, do not duplicate the schema). Then `build_gif`. Stills: run the same page_check in normal mode for `eight` and for `history --tab history`.
- [ ] **Step 3: Run it for real** (headless Edge here, temp HOME; no real transcripts): `python tools/make_capture.py --out <scratchpad>\img`. Look at the three outputs with the Read tool: hamsters visible, a state change happens in the GIF (compare first and last frame), no real project names or paths from the owner's machine (the demo uses its own fake names), size under 3.5 MB. If the GIF looks dithered, try `--colors 192`. Do not commit images in this task; Task 9 does.
- [ ] **Step 4: Commit:** `Capture tool: animated GIF and stills from the demo scenarios` + trailer.

### Task 8: Tidy report

**Files:**
- Modify: `docs/superpowers/phase1-followups.md` (only after the work is done: mark Phase 5 items and Polish items `Done (<sha>)` in the same style as the earlier sections)

- [ ] **Step 1: Candidates** (inspect, do not delete, except `runtime/` in Task 1). Write the results into `.superpowers/sdd/2026-12-01-phase5-release/tidy.md` (git-ignored) and into the PR body in Task 13:
  - Sprites in `mallow/web/sprites/` not named in `sprites.json`, `mallow/web/js/*.js`, `index.html`, `style.css` or `plugin/hooks/assets.ts`: `python - <<EOF` script walks the folder and greps; list names and bytes. Do not delete (art the owner made; needs a ruling).
  - `mallow/web/sprites/icon.png` (468 x 456, used by the page header and favicon) vs `mallow.png` (512 x 512, README and plugin icon) vs `mallow/web/mallow.ico`: keep all three, each has a use.
  - `docs/superpowers/plans/*.md` (four plans, plus this one): keep, the case study links them.
  - `tools/*.py` and `tools/page_check.mjs`: all used by tests or docs; keep.
  - Untracked clutter: `git status --ignored --short` for `__pycache__` and `*.log` only; nothing tracked.
  - Stale text: `grep -rn "cold cache\|hold up a sign\|runtime/" README.md docs/*.md` and the `.command` and `.bat` comments.
- [ ] **Step 2:** Fix only stale text in files this plan already touches. Any proposed deletion goes into the PR body as "needs a ruling".
- [ ] **Step 3:** Close the follow-ups doc (Phase 5 section: `claude_settings` permissions Done with the Task 4 sha; "README still says a cold cache..." Done in Task 10, so mark it then). Commit: `Tidy report; follow-ups closed so far` + trailer.

**Batch B review gate:** `python -m unittest discover -s tests` green; `tests/test_ci_files.py` green; the reviewer reads both workflows against the Global Constraints (no tag, no push, no release creation outside the tag-gated draft step).

---

# Batch C

### Task 9: Images and the architecture diagram

**Files:**
- Create: `docs/img/mallow-room.gif`, `docs/img/room.png`, `docs/img/history.png`, `docs/architecture.md` (diagram source and one paragraph; README embeds the same mermaid block)

**Interfaces:**
- Consumes: `tools/make_capture.py` (Task 7).

- [ ] **Step 1:** `python tools/make_capture.py --out docs/img`. Open each file with Read; re-run with other knobs if bad. Confirm total `docs/img` size under 5 MB (`du -sh docs/img`). The History still must come from the demo `history` scenario (fake projects), never real data.
- [ ] **Step 2: Diagram** as a mermaid `flowchart LR` (GitHub renders it). Nodes and edges, with the module names as they are in the tree (check each with `ls mallow/`, and the endpoints with `grep -n '"/api/' mallow/server.py`):
  - `Claude Code` writes `~/.claude/projects/*.jsonl` (transcripts) -> `transcripts.py` -> `live.py` (live state) and `history.py` (index, `~/.mallow/index.json`, `limits.jsonl`).
  - `Mallow plugin (TypeScript hooks)` -> `POST 127.0.0.1:47321/api/plugin/state` -> `plugin_state.py` -> `live.py` (exact state beats the transcript's estimate).
  - `live.py` -> `alerts.py` and `notify.py`; `pricing.py` and `history_query.py` read `history.py`.
  - `server.py` (stdlib HTTP, 127.0.0.1 only) serves `web/` (plain JS page) and the JSON API; `window.py` shows it in pywebview, an Edge/Chrome app window, or a browser tab.
  - `claude_settings.py` <-> `~/.claude/settings.json` (backup first), only when a switch is flipped.
  Keep it to about 12 nodes; subgraphs "Your computer", "Claude Code", "Mallow app". The plugin side shows `/mallow` pane and status line. Verify the syntax by pasting the block into a quick `mcp__visualize__show_widget` render only if available; otherwise check against the mermaid flowchart grammar by eye (quote labels that contain `/`, `~`, `:` or parentheses).
- [ ] **Step 3: Commit:** `Capture images and architecture diagram` + trailer.

### Task 10: README rewrite

**Files:**
- Modify: `README.md` (full rewrite; `mallow.png` stays at the root)

**Interfaces:**
- Consumes: Task 9 images, Task 5's zip name `Mallow-<version>-windows.zip` and release URL `https://github.com/MeekTheSneak/Mallow-Claude-Helper/releases`.

- [ ] **Step 1: Structure** (in this order; keep what is still true from the old README, cut the rest):
  1. Title, CI badge (`[![CI](https://github.com/MeekTheSneak/Mallow-Claude-Helper/actions/workflows/ci.yml/badge.svg)](https://github.com/MeekTheSneak/Mallow-Claude-Helper/actions/workflows/ci.yml)`), small `mallow.png`, three lines on what it does: watches your Claude Code sessions as hamsters; shows context, cache and plan-limit meters; reads your history and prices it in API-equivalent dollars. One line: needs no model calls, uses none of your usage.
  2. The capture: `![Mallow's room with three sessions](docs/img/mallow-room.gif)` with real alt text, and the two stills in a table.
  3. **Install**, three ways, each with a one-line "what you get":
     - Windows zip: Releases page, `Mallow-<version>-windows.zip`, extract, double-click `Open Mallow (Windows).bat`; Python is inside. Windows asks "Do you want to run this file?" once; click Run. Optional `Add Mallow to Desktop (Windows).bat`.
     - pipx (any OS, Python 3.9+): `pipx install git+https://github.com/MeekTheSneak/Mallow-Claude-Helper`, then `mallow`. Windows native window: `pipx install "mallow-claude-helper[window] @ git+https://github.com/MeekTheSneak/Mallow-Claude-Helper"`. Without it, Mallow opens a Chrome, Edge or Brave app window, else the browser.
     - From a checkout: `python -m mallow` (or the Mac `.command`).
     - Missing Python on Windows: say what the launcher message says.
  4. **Claude Code plugin:** the existing install text (`/plugin install mallow --marketplace MeekTheSneak/Mallow-Claude-Helper`, CLI form, desktop-app steps), **minimum Claude Code 2.1.322**, what it adds (status line, `/mallow`, one heads-up), what it never does. Keep it to the existing facts.
  5. **The room** (table of hamster states) and **Settings and Usage helpers**: keep, shortened to what 2.0 really has; check every claim against `mallow/web/index.html` tabs and `claude_settings.SWITCHES` (three switches, same names). Remove the "What a cold cache is" sign text and any "holds up a sign when the cache goes cold" claim; keep an honest short paragraph on the cache timer only if the Live tab still shows one (check `grep -n "cache" mallow/web/js/*.js | head`).
  6. **How it works:** the mermaid block from Task 9 plus four sentences (reads transcripts; plugin reports exact state; page is plain JS served from 127.0.0.1; History is an index saved in `~/.mallow`).
  7. **Privacy** (keep the old three bullets, check each against the code: listens on 127.0.0.1 only; reads `~/.claude/projects`; writes `~/.mallow`, `~/.claude/settings.json` only when a switch is flipped, a shortcut only on request; Export copies text, uploads nothing; the plugin talks only to the app on 127.0.0.1; no model calls; no telemetry).
  8. **Develop:** `python -m unittest discover -s tests`, `node --test "tests/js/*.test.mjs"`, `claude plugin test plugin`, `claude plugin validate plugin`, `python tools/demo.py three --open`, `python tools/demo.py --check --tabs` (needs Node 22+ and Chrome or Edge), `python tools/make_capture.py`, `python tools/build_release.py --out dist`. Folder layout (no `runtime/`; add `docs/img`, `.github/workflows`, `pyproject.toml`). Say what CI covers: Python 3.9 and 3.12 on Windows, macOS and Linux; JS tests; the browser check on Windows and Linux; plugin validate and test (state this only if Task 6 kept the `plugin` job).
  9. **Credits:** Python (PSF) and pywebview with its dependencies "in the Windows zip" (list as in `THIRD-PARTY.txt`), Fredoka and Nunito (SIL OFL), mochi-crew, MIT for Mallow's code.
- [ ] **Step 2: Checks:** every relative link and image path exists (script: regex `\]\(([^)#]+)\)` over README, `Path.exists()` for non-http); no remaining `runtime`, `hold up a sign`, `cold cache` text; `README.md` starts with `# Mallow`; length under 220 lines; commands in the Develop section actually run (try each cheap one; skip the browser one if no Edge).
- [ ] **Step 3:** Mark the phase 1 follow-up "README still says a cold cache..." Done. **Commit:** `README: install paths, capture, architecture, privacy` + trailer.

### Task 11: Case study

**Files:**
- Create: `docs/case-study.md`
- Modify: `docs/measurements.md` (only to add the Phase 5 numbers below and fix wording)

**Interfaces:**
- Consumes: spec section 2 (baseline table, copy numbers exactly), `docs/measurements.md` (all three columns), `docs/superpowers/plans/*`, the PR list (#1 to #4, #5 once opened), `git log --oneline` (70 commits at the time of writing: recount), `.superpowers/sdd/*/progress.md` (read for facts about the process; the folder is git-ignored, so don't link to it and don't paste private paths).
- The owner has a draft as a Claude doc (https://claude.ai/artifact/5nQp71xLCBpvsy6chQDXYN) that you cannot read. This plan fixes the structure; do not guess at its wording and do not invent anecdotes, quotes, hours or costs. The only process figure you may state is the owner's: about 44 million tokens for phases 1 and 2, after which the setup was made leaner (shorter plans written by a smaller model, one review per phase, the larger model only for the final check). If a section needs a fact you don't have, leave the sentence out and list the gap in the ledger.

- [ ] **Step 1: Write in the first person, as the owner** ("I audited my own tool first."), plain and specific, about 1,500 to 2,200 words, with these sections in this order and these headings:
  1. **What Mallow is** (one paragraph, the screenshot `docs/img/room.png`, link to the repo and README). A hamster per live Claude Code session; meters; history in dollars.
  2. **The problem, measured.** The 1.0 audit as the spec's section 2 table (13 rows: copy the numbers; say it was measured on 2026-12-01 on my machine, 1,420 transcript files, 13 GB). Then three sentences on why it mattered: a monitor that burned CPU and showed 50 alerts was working against the person it watched.
  3. **How 2.0 works.** The architecture diagram, the plugin-to-app protocol in three sentences (plugin posts exact state to 127.0.0.1; the app falls back to transcripts and says "estimated"), the saved history index (first load once, warm start about a second), where the numbers come from (`pricing.py`, API-equivalent dollars, price table with a date and source, unknown model shows no figure).
  4. **Decisions.** The seven from spec section 3, each as one line with the reason: session monitor first; trims hook removed; one hamster per session; quiet status line and a pane only on `/mallow`; restructure the same stack rather than rewrite; one pull request per phase, I merge; no history rewrite. Add the later ones from the plans (pricing only for models on the official page; alerts capped at 3 per live session and cleared after 12 hours; plugin never opens itself).
  5. **How I ran the AI-assisted build.** The process as it really went: a written design spec; a plan per phase; plans executed in batches by separate agents, one batch per implementer; a review after each batch and a whole-branch review before each PR; a ledger of rulings (decisions made when a review or an agent found a choice the spec did not settle) so nothing was decided twice; five stacked pull requests, each against `main`, merged in order by me; tests and demos always on a temporary home so the real `~/.claude` was never touched; headless Edge screenshots and a height check as the visual test (spec section 13); real-data runs only when I chose to. Cost: about 44 million tokens for phases 1 and 2, then I changed the setup (shorter plans, one review per phase, the large model only at the end). A table "Setup / What changed / Why" with those two rows only.
  6. **Skills and tools I used.** One line each, only those actually used in the repo's history or ledger: brainstorming and writing-plans (spec and plans), subagent-driven-development (batches), requesting-code-review, verification-before-completion, test-driven-development, systematic-debugging, design-craft (every UI task), dataviz (the plan-limit chart), plugin-authoring (the plugin), humanize and no-ai-tells (this document and the README). Check `git log` and `.superpowers/sdd` for each before listing it; drop any you can't confirm.
  7. **Results.** The measurements table with the 1.0 and 2.0 columns merged into "Before / After" (use phase 4 numbers where measured, cite phase 1 where phase 4 didn't re-measure): history first load 39 s -> 53.7 s cold build of 1,483 files, once, with progress and the index saved as it goes; next start 39 s -> 1.0 s (phase 1 measurement); usage-helper request 32 s repeated -> gone; alerts 50 stacked -> none stacked (max 3 per live session); page height 14,721 px -> 900 px at 1240 x 900; report 2.0 MB -> summary 2.7 KB plus pages on demand (fixture); tests 10 Python and 6 plugin -> 277 Python, 44 JS, 61 plugin, plus the browser check; cold-build memory 451 MB -> 100 MB; repo without `runtime/`: 26 MB fewer in the tree; release zip size from Task 5 if measured. Add a short "Not yet measured" note listing exactly what `docs/measurements.md` lists as unmeasured (next start through the app on the real folder, real payload sizes, the last-30-day dollar total), and say I will fill them in. Do not fill them yourself.
  8. **What I would do differently / what's next.** Only claims supported by the repo: e.g. phase 1's cold build was 451 MB until phase 4 fixed it; the first plans were long and costly. Then next steps: the owner's install replacement and the release tag are mine to do.
  Every number in sections 2 and 7 must trace to the spec or `docs/measurements.md`; add a final script check (Step 2).
- [ ] **Step 2: Number check:** a throwaway script lists every number with a unit in `docs/case-study.md` (`\d[\d,.]*\s?(s|ms|MB|KB|px|%|tests?)`) and every one must appear in `docs/measurements.md` or the spec section 2 or Task 5's recorded zip size; print the strays and fix them. Link check as in Task 10.
- [ ] **Step 3:** Update `docs/measurements.md` header sentence ("Numbers for the case study") only if wrong; add a row "Repo size in the tree" (26 MB runtime removed; `git ls-files | wc -l` before and after) if measured in Task 1. **Commit:** `Case study` + trailer.

### Task 12: Writing passes and follow-up docs

**Files:**
- Modify: `README.md`, `docs/case-study.md`, `docs/superpowers/phase1-followups.md`

- [ ] **Step 1:** Invoke the `humanize:humanize` skill on `README.md` and on `docs/case-study.md`, one file at a time; apply its rewrites in place. Keep every command, number, link and table intact (diff the numbers with Task 11's script afterwards).
- [ ] **Step 2:** Invoke the `no-ai-tells:no-ai-tells` skill on both files and on the three images' alt text and the diagram labels; fix what it flags (copy patterns: stock phrases, triplet lists, em-dash runs, "seamless", "robust", headings that are slogans; visual patterns in the images if it flags any). The case study stays first person.
- [ ] **Step 3:** Re-run Task 10 Step 2 and Task 11 Step 2 checks; `python -m unittest discover -s tests` and `node --test "tests/js/*.test.mjs"` green.
- [ ] **Step 4:** `docs/superpowers/phase1-followups.md`: Phase 5 and Polish sections all marked `Done (<sha>)` with the real shas (`git log --oneline`). **Commit:** `Writing passes; follow-ups closed` + trailer.

**Batch C review gate:** the reviewer opens the README rendered locally (`python -m http.server` is not needed; read the Markdown) and checks each command, link, number and claim against the code.

---

### Task 13: Final verification and the pull request

**Files:** none new.

- [ ] **Step 1: Verify before claiming anything** (superpowers:verification-before-completion): `python -m unittest discover -s tests`; `node --test "tests/js/*.test.mjs"`; `claude plugin test plugin`; `claude plugin validate plugin` (no ICON_MISSING) and `claude plugin validate .`, each with a temporary `HOME`; `python tools/demo.py --check --tabs` (Edge here); `git ls-files | grep -c '^runtime/'` prints 0; `git status` clean; `git log phase4-tabs..HEAD --oneline` all end with the trailer (`git log --format=%B phase4-tabs..HEAD | grep -c "Co-Authored-By: Claude Opus 5.5"` equals the commit count).
- [ ] **Step 2:** Push the branch and open the PR against `main` (stacked: base `main`, body says "built on `phase4-tabs`; merge #1 to #4 first"), using the push and `gh pr create` recipe in `.superpowers/overall-progress.md` (account MeekTheSneak). PR body: what changed, the tidy report (deletions needing a ruling), the batch ledger summary, and the line `🤖 Generated with [Claude Code](https://claude.com/claude-code)`. Never merge; never tag; never `gh release`.
- [ ] **Step 3:** Watch the first CI run (`gh run watch`, then `gh run view --log-failed`). Fix real failures in new commits. Expected first-run surprises: the Python 3.9 macOS cell, Chrome sandbox on Ubuntu, `claude plugin` in CI. If the `plugin` job fails for sign-in reasons, remove it, say so in the README and PR, and keep running the checks locally.
- [ ] **Step 4:** Trigger the `workflow_dispatch` dry run of `release.yml` on the branch if the owner agrees (`gh workflow run release.yml --ref phase5-release`); it uploads a zip artifact and creates nothing else. If `PY_EMBED_SHA256` is still `None`, fill it from that run's printed hash in a new commit and re-run.
- [ ] **Step 5: Report to the owner** (do not do without a yes): (1) tag `v2.0.0` and publish the draft release; (2) replace `C:\Users\Chris\Documents\Mallow` with the release build, old copy kept as `Mallow-1.0-backup`, desktop shortcut pointed there, plugin reinstalled from the marketplace; (3) run `python tools/demo.py real` by hand to fill the three unmeasured cells in `docs/measurements.md` and the case study; (4) rulings on the unreferenced-sprite list; (5) the owner's own case-study draft: compare wording, keep whichever voice they prefer.

## Self-review (done while writing)

- Spec section 12 and phase 5: release zip (Tasks 5, 6), pipx (2), CI (6), README with capture, diagram, install steps, privacy, badge (7, 9, 10), case study (11), owner's machine (13, asks only). Clean-user-folder zip run: `smoke` in Task 5, run on the runner in Task 6.
- Owner scope: `runtime/` removal and launchers (1); ci.yml with matrix, Node, gated browser check, plugin checks researched (decision 3, 6); release.yml draft on `v*` (6); pyproject (2); icon (3, decision 1); README items incl. min Claude Code 2.1.322 and stale text removal (10); case study structure (11); tidy (8); humanize and no-ai-tells (12); phase 5 follow-ups and Polish (4, 12).
- Names used across tasks: `build_release.assemble/make_zip/build/smoke`, `make_capture.build_gif/timeline`, `make_icon`, `MALLOW_NO_PAUSE`, `MALLOW_CHECK_NO_SANDBOX`, `PY_EMBED_SHA256`: each defined once in its task's Interfaces.
- Open risks: GitHub-hosted runner behaviour (3.9 on macOS arm64, Chrome sandbox, CLI install) is only testable after the push; Task 13 Step 3 covers it.
