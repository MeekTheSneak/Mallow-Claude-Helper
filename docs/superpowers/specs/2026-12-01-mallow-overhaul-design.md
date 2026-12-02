# Mallow 2.0: design

Date: 2026-12-01
Status: approved in conversation, awaiting review of this written spec

## 1. Purpose

Mallow becomes **mission control for Claude Code**: one window that shows every running Claude Code
session at a glance (working, needs your OK, your turn, idle), plus honest live meters (context,
cache timer, 5-hour and weekly plan limits) and a history of where usage went.

The hamster stays, but as the status display itself: each live session is a hamster in the room,
and what it is doing tells you what that session is doing.

Mallow watches and advises. The only things it changes in Claude Code are a few opt-in settings
switches the person turns on themselves, each fully reversible, and a one-time removal of 1.0's
own trims hook (section 8.1).

## 2. Where it starts: audit of 1.0 (baseline for the case study)

Measured on 2026-12-01 against the owner's machine (1,420 transcript files, 13 GB):

| Problem | Measurement |
| --- | --- |
| Alerts pile up in one column | 50 unacknowledged alerts saved; the "Needs a look" card was 9,463 px tall and the page 14,721 px at a 1240 x 900 window |
| Most alerts are noise | 37 of 50 were "same file, third read" (normal when Claude edits a file; several were Claude's own scratchpad files); 13 were after-the-fact "cache went cold" |
| Slow history | First `/api/report` took 39 s and returned 2 MB |
| Background CPU | `/api/harness` took 32 s; it replays all sessions and re-runs whenever the report changes, so roughly every minute while Claude works |
| Broken install | `Documents\Mallow` mixes two builds: its log shows repeated `AttributeError: module 'harness' has no attribute 'command_key'` |
| Invented numbers | "Usage units" and the "Thrift score" are relative formulas, not dollars or plan limits |
| Trims hook can hurt work | Active in `~/.claude/settings.json`, pointing at the old copy; it cut 746 to 790-line design specs to their first 600 lines |
| Plugin opens itself | `$.ui.open` on every `session.start`; in the non-fullscreen terminal that lands inline in the conversation |
| Plugin can't draw Mallow on Windows | Terminal `Image` needs kitty, Ghostty or iTerm2; Windows Terminal shows the alt text |
| Plugin is noisy | Toasts and dings for cache cooling, cache expired, context 80/90%, limits 80/90%, /clear tips, alerts |
| Plugin cost per tool call | `git status -uall` and `git diff --numstat` after every edit or command |
| Duplicated logic | The same alert rules written in Python and TypeScript, already drifting |
| Repo | 26 MB Windows Python committed; `mallow.py` 1,840 lines and `web/app.js` 1,270 lines; no CI; no screenshots |

What works and is kept: the artwork, live session detection from transcripts, the transcript
parser, the local-only privacy model, both test suites (10 Python, 6 plugin, all passing).

## 3. Decisions (made with the owner)

1. Main job: session monitor plus usage meters. History is secondary.
2. The trims hook is removed. The Claude Code settings switches are kept.
3. Desktop layout: every live session is its own hamster in the room (option B).
4. Terminal: a quiet status line, plus a pane only when the person types `/mallow`.
5. Approach: restructure the existing stack (Python standard library backend, plain JS page,
   TypeScript plugin). No rewrite in another framework.
6. Work happens on the `overhaul` branch, one pull request per phase. The owner merges.
7. Git history is not rewritten (no force-push). The runtime folder leaves the current tree only.

## 4. Goals and non-goals

Goals
- Exact live state per session where the plugin is installed: working, needs your OK, your turn, idle.
- A window whose height is bounded no matter how many sessions, alerts or history items exist.
- Few alerts, each tied to one session, each with something the person can do now.
- Real numbers: tokens, API-equivalent dollars, plan-limit percentages.
- Works on Windows, macOS and Linux; plugin works in any terminal and in the Claude desktop app.
- Presentable as a portfolio project: clean modules, CI, README with visuals, a case study.

Non-goals
- Changing what Claude reads or does (no trimming, no rewriting tool calls, no model calls).
- Sending anything off the machine.
- Reconstructing plan-limit history from before the plugin was installed (the data does not exist).
- A mobile or web-hosted version.

## 5. Architecture

```
 Claude Code session (each one)                    Mallow desktop app (one per machine)
 +------------------------------+   HTTP POST      +-------------------------------------+
 | Mallow plugin                | ---------------> | /api/plugin/state  (127.0.0.1 only) |
 |  - watches session events    |  every change    |                                     |
 |  - status line               |  + every 15 s    |  live.py   merge plugin + transcript |
 |  - /mallow pane              |                  |  alerts.py the only alert rules     |
 +------------------------------+                  |  history.py + index (incremental)   |
                                                   |  server.py serves web/ and the API  |
 ~/.claude/projects/**/*.jsonl  --- read only ---> |  window.py native or browser window |
                                                   +-------------------------------------+
```

### 5.1 Plugin to app protocol

- The plugin sends `POST http://127.0.0.1:<port>/api/plugin/state` with headers
  `Content-Type: application/json` and `X-Mallow: 1`, and a JSON body:

```json
{
  "v": 1,
  "session": "uuid", "cwd": "C:/path", "title": "first prompt line or summary",
  "state": "working | needs_ok | your_turn | idle | ended",
  "activity": "running npm test",
  "activityKind": "bash",
  "waitReason": "Bash wants approval",
  "subagents": [{"id": "toolu_x", "type": "Explore", "label": "find the parser"}],
  "model": "claude-opus-5-5",
  "context": {"tokens": 120000, "window": 1000000, "percent": 12},
  "cache": {"lastTurnEnd": 1796140000000, "ttlSeconds": 3600, "hitRate": 0.94},
  "limits": [{"kind": "five_hour", "percent": 23, "resetsAt": "ISO"}, {"kind": "seven_day", "percent": 41, "resetsAt": "ISO"}],
  "costUsd": null,
  "sent": 1796140000000
}
```

- activityKind is the activity's kind (edit, read, bash, web, agent, plan, think, other), used to pick an icon.
- Sent on every state change and repeated every 15 s while the session lives, so an app opened
  mid-session catches up. `ended` is sent from `session.end`.
- Port: the app writes `~/.mallow/app.json` (`{"port": 47321, "pid": ..., "version": ...}`) at start.
  The plugin reads it with `$.fs.read` (reading only) and falls back to 47321. If the post fails, the
  plugin waits 60 s before trying again and never shows an error.
- The app accepts the post only with a matching `Host` header and `X-Mallow: 1`, caps the body at
  16 KB, validates every field's type and length, and ignores unknown fields.

### 5.2 How the plugin decides the state

| Event | State |
| --- | --- |
| `prompt.submit` | `working` ("thinking"), and the session's title |
| `turn.start` (main thread) | `working`, so a turn begun by a slash command, a skill or a wake-up shows too |
| an assistant row with a tool call (`session.append`, main thread) | `working`, activity from the tool |
| `classic.PermissionRequest`, or `classic.Notification` with `notification_type` meaning a permission prompt | `needs_ok`, `waitReason` from the message |
| that tool's result row from the same thread (the helper's own for a helper's prompt), after a `needs_ok` | back to `working`, or to `your_turn` if the main turn had already ended |
| `turn.complete` (main thread) | `your_turn` |
| `classic.Notification` meaning idle input | stays `your_turn` |
| `session.end` | `ended` |

`your_turn` becomes `idle` after 30 minutes with no reply. The exact `notification_type` values
are confirmed against the installed Claude Code build during phase 2, and the mapping is covered
by tests. Subagents are tracked from `Agent`/`Task` tool calls (start and finish). The plugin
watches conversation rows rather than hooking tool calls, so it never stops a tool from moving to
the background.

### 5.3 How the app merges sources

- Each session has one record: the plugin's report if one arrived in the last 45 s, otherwise the
  transcript watcher's estimate (today's logic, kept).
- Transcript-only sessions can be `working`, `your_turn` or `idle`, never `needs_ok`, and are marked
  "estimated" in the session row, with a hint to install the plugin.
- Plan limits are account-wide: the app shows the newest report from any session in the top bar.

## 6. Desktop window

### 6.1 Layout (Live tab)

Top to bottom, fixed structure:
1. **Top bar**: logo, a one-line summary ("2 working, 1 needs you"), 5-hour and weekly meters with
   reset times (hidden when no plugin has reported), tabs: Live, History, Settings.
2. **Room**: the scene, at most about 45% of the window height.
3. **Session rows**: one compact row per live session (state chip, project name, title, current
   activity or wait reason, context %, cache timer when it is the person's turn, alert count,
   "estimated" mark). At most 6 rows show; the rest collapse behind "Show N more".
4. **Detail** for the selected session: meters (context, cache, model), current activity, subagents,
   and at most 3 notes (alerts).

Invariant, covered by a test: the Live tab's height does not grow with the number of sessions,
alerts or history items beyond the caps above. Minimum window 420 x 560; narrow windows stack.

### 6.2 The room

- Each live session is a hamster with its project name on a tag. Clicking a hamster or a row
  selects that session.
- Poses: on the wheel = working (the wheel holds 2 runners; more working sessions run on the floor
  beside it), holding the sign = needs your OK, waving at the door = your turn, asleep = idle,
  walks out the door = ended.
- Every hamster uses Mallow's poses. Furs come in a fixed order: Mallow's own fur first, then five
  tints made with an SVG color filter (chosen in phase 3 with the design-craft skill). A new session
  takes the first fur not in use and keeps it until it ends, so a hamster never changes color while
  you watch. Whoever wears Mallow's own fur is Mallow; outfits apply to him.
- Subagents are babies next to their session's hamster, at most 3 drawn per session; the row shows
  the full count.
- At most 6 hamsters in the room. When there are more sessions, places go first to needs your OK,
  then your turn, then working, then idle; ties by first seen. The rest are in the rows only.
- Themes Day, Night, Knight and Auto stay. In Knight, working means fighting the dragon.
  Outfits stay. Clicking the floor drops a seed that a free hamster eats.
- `prefers-reduced-motion` stops running and walking animation; poses still change.
- Cut: mood, energy, streak, the journal counts ("bugs squashed"), Pet/Feed/Dance buttons, the
  "files touched" list.

### 6.3 Alerts

| Alert | Rule | Where |
| --- | --- | --- |
| Stuck | Same tool and label failed 3 times in a row, or 5 of the last 6 tool calls failed | Live |
| Huge tool result | One main-thread tool result over 20,000 tokens | Live |
| Context filling up | Context passes 80% of the window (once per session per crossing) | Live |
| Cache cooling | Shown as a timer on the row when it's the person's turn and the cache has 5 min or less (1 min on a 5-min cache); not an alert | Live row |
| Re-read file | Same file read in full 3+ times with no edit to it between reads, excluding scratchpad and temp paths | History only |
| Cold cache | After the fact | History only |
| Compaction | Context compacted | History only |

The context window is known without the plugin only above 200,000 tokens, where it must be 1,000,000 (or when the model id says 1m);
below that, the app can't tell a 200,000 window from a 1,000,000 one, so "Context filling up" waits for
the plugin's report (or the transcript's own window figure when it has one).

Lifecycle: an alert belongs to one session; it shows on that session's row (count) and in its
detail (newest 3). It clears when dismissed, when the session ends, or after 12 hours. Alerts are
kept in memory and in `~/.mallow/state.json` only for those 12 hours, so nothing piles up across
restarts. There is no global alert stack.

### 6.4 Notifications

Off by default. One switch in Settings: "Tell me when a session needs my OK or finishes", only
for sessions other than the selected one, or for any session while the window is in the background.
Windows: toast via PowerShell (as today). macOS: `osascript` notification. Linux: `notify-send`
when present, otherwise nothing.

## 7. History tab

- **Index**: `~/.mallow/index.json` holds one summary per transcript file, keyed by path, size and
  modified time. At start the app loads the index and parses only new or changed files, in a
  background thread, with progress shown ("Reading 12 new sessions"). Target: under 3 s to first
  paint on the owner's 13 GB history after the first run; the first run shows progress.
- **Cost in dollars**: API-equivalent cost per call from a pricing table (`pricing.py`) covering input,
  5-minute cache writes, 1-hour cache writes, cache reads and output per model family. Prices are
  taken from Anthropic's official pricing reference during phase 4 and the table records its source
  date. Models without a price in the table get no dollar figure; a session with some priced calls shows
  the priced part as "at least". Labeled "API-equivalent cost" everywhere, never "you paid".
- **Plan limit chart**: the app appends plugin-reported limits to `~/.mallow/limits.jsonl` (at most
  one sample per limit kind per 5 minutes, kept 90 days) and charts the daily peak of the 5-hour and
  weekly percentages for the chosen range. Empty state explains it starts when the plugin is installed.
- **Summary**: sessions, API-equivalent cost and cache hit rate for the range (7d, 30d, 90d, all).
  The Thrift score is removed.
- **Where usage went**: the top 5 findings across the range, each with a one-line fix and a link to its
  session.
- **Projects and sessions**: per-project totals, then sessions (25 per project, "Show all" to expand).
- **Export for Claude**: kept, using the same findings rules.

## 8. Settings tab

- Theme and outfit.
- Start Mallow with Windows (Windows only).
- Notifications switch (section 6.4).
- Sound (off by default).
- Claude Code settings switches, each reversible exactly as today: "No prompt suggestions",
  "No idle goal check-ins", "Hold messages from other sessions". In phase 1 each underlying setting
  is checked against the current Claude Code build; any that no longer exists is removed.
- Plugin status: "Installed: live status is exact" or "Not installed: install it for exact status
  and plan limits", with the install line and a copy button. Detected from plugin reports seen in the
  last 7 days.

### 8.1 One-time cleanup of the old trims

On first start of 2.0:
1. Read `~/.claude/settings.json` (following a symlink). If any `PreToolUse` hook entry's command or
   args contain `harness.py` inside a Mallow folder, copy the file to `~/.mallow/backups/` and remove
   only those entries (and any group left empty).
2. Move `~/.mallow/harness-rules*.json` and `~/.mallow/harness-log.jsonl` into `~/.mallow/backups/`
   (the log is kept for the case study) and delete `~/.mallow/out/`.
3. Record the cleanup in `~/.mallow/migrations.json` so it never runs twice, and show a one-time
   notice saying what was removed and where the backup is.
If the settings file can't be read or parsed, change nothing and say so in the notice. "Change nothing"
also covers the old trims files: when the hook can't be removed, its rules and logs stay where the hook
reads them. Settings then offers a retry.

## 9. Plugin (Claude Code)

- **Never opens itself.** `session.start` registers `/mallow`, loads saved prefs and starts reporting.
- **Status line**: `$.ui.status(...)`, at most about 60 characters, for example
  `Mallow: working · ctx 34% · cache 52m · 5h 23%`, or `Mallow: needs your OK` /
  `Mallow: your turn · cache 4m left`. Updated on state changes and every 15 s.
- **Pop-ups**: one toast when a plan limit passes 90%, once per limit window. No other toasts, no sounds.
- **`/mallow`** opens the pane. Subcommands: `meter` (prints the meters as text), `theme <name>`,
  `outfit <name>`, `app` (opens the desktop app if it is running).
- **Pane, terminal**: a pixel-art Mallow drawn as a `Raster` of half-block characters (top pixel as
  foreground, bottom pixel as background, transparent cells use the terminal default), about 24
  columns by 12 rows, with poses for idle, working (2 frames, swapped with `$.ui.blit` only while the
  pane is open), needs OK, your turn and asleep. Below it: state, activity, meters as `Progress`
  elements, subagents, and a link to the desktop app. The cell data is generated at build time from
  `web/sprites` by `tools/build_plugin_assets.py`.
- **Pane, desktop app / VS Code**: this session's room as an `Svg` (today's scene code, trimmed to one
  session), the same text below it. When the pane is a widget (`placement: "widget"`), it shows the
  hamster and one status line only.
- **Fallbacks**: a hook that uses an element an older build lacks has a `.catch` that draws text.
- **Cut**: pet, feed, dance, mood, energy, streak, journal, changed-files list and its `git` calls,
  `ding`/`chirp` sounds, the cache-expired toast on prompt submit, context and /clear toasts, and all
  alert logic (alerts live in the app).
- Plugin version 2.0.0.

## 10. Code layout

```
mallow/                 Python package (standard library only; pywebview optional on Windows)
  __main__.py           python -m mallow
  cli.py                arguments, single-instance check, start-up
  transcripts.py        parse transcript lines into calls, tool uses, results
  live.py               transcript watcher + plugin reports -> session records
  alerts.py             the alert rules in section 6.3
  history.py            index, per-session analysis, findings, export brief
  pricing.py            price table and API-equivalent cost
  limits.py             limit samples (limits.jsonl)
  claude_settings.py    safe edits of ~/.claude/settings.json, switches, trims cleanup
  notify.py             Windows, macOS, Linux notifications
  server.py             HTTP API and static files
  window.py             native window, app window or browser
  web/                  index.html, style.css, js/ (api, room, sessions, history, settings), sprites, fonts
plugin/                 Claude Code plugin
  hooks/register.tsx    wiring only
  hooks/state.ts        event -> state machine (pure, tested)
  hooks/report.ts       posts to the app
  hooks/status.ts       status line text (pure, tested)
  hooks/pane.tsx        pane for terminal and desktop
  hooks/pixels.ts       generated Raster cell data
  hooks/scene.ts        SVG room for one session
tests/                  Python tests with fixture transcripts
tools/                  sprite and plugin asset builders, release build script
docs/                   case-study.md, architecture.md, screenshots
.github/workflows/      ci.yml, release.yml
pyproject.toml          `mallow` command for pipx
```

`mallow.py`, `harness.py` and `runtime/` are removed. Launchers call `python -m mallow`.
The app's single-instance `VERSION` goes to 6 so a running 1.0 is asked to step aside.

## 11. Environments

| Environment | Expected behavior |
| --- | --- |
| Windows 10/11, release zip | Native window (WebView2); without WebView2, an Edge app window |
| Windows, Python installed, source | Same, using `pywebview` if installed, else an app window |
| macOS, Python 3.9+ | Chrome, Edge or Brave app window, else the default browser |
| Linux, Python 3.9+ | Same as macOS |
| Plugin in Windows Terminal, PowerShell console, macOS Terminal, iTerm2, Linux terminals | Text status line; pane with the Raster hamster |
| Plugin in the Claude desktop app Code tab | Pane or widget with the SVG room |
| Plugin in VS Code | As the desktop app where `Svg` is drawn, else the terminal pane |
| Plugin, app not running | Status line and pane work alone; reports are skipped quietly |

## 12. Packaging, CI and presentation

- **Release**: `.github/workflows/release.yml` runs on a `v*` tag. It downloads the official Windows
  embeddable Python 3.12 from python.org, installs `pywebview` into it, adds the package and
  launchers, zips it as `Mallow-<version>-windows.zip` and attaches it to the GitHub release.
- **pipx**: `pipx install git+https://github.com/MeekTheSneak/Mallow-Claude-Helper` gives a
  `mallow` command on any OS.
- **CI**: `.github/workflows/ci.yml` runs the Python tests on Windows, macOS and Linux with Python
  3.9 and 3.12. Plugin `validate` and `test` run in CI if the Claude Code CLI can run them there
  without signing in; otherwise they run locally before each pull request and the README says so.
- **README**: an animated capture of the room with several sessions, three lines on what Mallow does,
  install steps per OS, the plugin install line, an architecture diagram, privacy, a CI badge.
- **Case study**: `docs/case-study.md` with the section 2 baseline, the decisions in section 3, and
  measured results after each phase.
- **Owner's machine** (phase 5): replace `Documents\Mallow` with the release build (old copy kept as
  `Documents\Mallow-1.0-backup`), keep the desktop shortcut pointing there, and reinstall the plugin
  from the marketplace.

## 13. Testing

- **Python**: unit tests per module against small fixture transcripts (normal session, subagents,
  interrupted turn, compaction, broken lines, a resumed session spread over two files). Tests for the
  settings cleanup (hook present, absent, unreadable file, symlink), the protocol validator, the
  alert rules and lifecycle, the index (unchanged, changed and deleted files), and pricing.
- **Speed**: a test builds a synthetic history of 1,000 files and checks that a start with a warm
  index (nothing changed) finishes loading history in under 2 s, so the slow load can't come back
  unnoticed.
- **Plugin**: `claude plugin test` cases for the state machine, status line text, report payloads,
  "never opens itself", the pane on `terminal` (Raster) and `desktop` (Svg), the widget form, and
  the 90% toast firing once.
- **End to end**: run the app, post fake plugin reports for each state, and screenshot: 1, 3 and 8
  sessions; needs OK; 50 alerts. Check that the Live tab's height stays within its bound.
- **Real data**: one run on the owner's history, with load time recorded for the case study.

## 14. Phases (one pull request each)

1. **Engine and cleanup**: the `mallow/` package (transcripts, live, alerts, history index,
   claude_settings, notify, server, window, cli), new alert rules, trims cleanup, settings switches
   verified. The 1.0 page keeps working on the new API where it can; visible changes are the fixes.
   Done when: Python tests pass, cleanup tested, history second start under budget.
2. **Plugin**: state machine, reporting, status line, `/mallow` pane (Raster and Svg), cuts.
   Done when: plugin tests pass, `claude plugin validate` passes, and the app shows exact state from
   a real session.
3. **Desktop window**: multi-hamster room, fixed layout, session rows and detail, notifications
   switch, built with the design-craft skill. Done when: the screenshot set in section 13 passes the
   height check and looks right to the owner.
4. **History and Settings tabs**: pricing, limits chart, findings, export, settings, plugin status.
   Done when: dollar figures match the pricing table on fixtures and the tabs render on real data.
5. **Packaging and presentation**: release and CI workflows, pyproject, README, case study, the
   owner's install replaced. Done when: CI is green, a release zip runs on a clean Windows user
   folder, and the README shows the capture.

## 15. Risks

- **Event names differ between Claude Code builds.** Mitigation: state mapping isolated in
  `state.ts`, tested, `.catch` fallbacks; transcripts remain the backstop.
- **Posting to localhost from a plugin could be refused in some setups.** Mitigation: failures are
  silent; the app falls back to transcripts and shows "estimated".
- **Raster colors on terminals without true color.** The terminal maps colors; if a terminal draws it
  badly the pane still has all its text.
- **Pricing changes.** The table records its date and source; models without a price show no dollar figure.
- **WebView2 missing on some Windows machines.** The app-window fallback is kept.
