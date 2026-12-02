# Mallow

[![CI](https://github.com/MeekTheSneak/Mallow-Claude-Helper/actions/workflows/ci.yml/badge.svg)](https://github.com/MeekTheSneak/Mallow-Claude-Helper/actions/workflows/ci.yml)

<img src="mallow.png" width="120" align="right" alt="Mallow the hamster">

Mallow shows every running Claude Code session as a hamster in a small room. A hamster on the wheel is working, one holding a sign needs your OK, one waving is waiting for you.

Under the room, each session has meters for context used, the prompt-cache timer and your 5-hour and weekly plan limits. A History tab reads your past sessions and prices them in API-equivalent dollars.

Mallow makes no model calls, so it uses none of your Claude usage. Everything stays on your computer.

![Mallow's room with three sessions: one working, one asking for approval, one waiting for the user](docs/img/mallow-room.gif)

| Live tab, eight demo sessions | History tab, demo data |
| --- | --- |
| ![The Live tab with eight sessions, a session list and the selected session's meters](docs/img/room.png) | ![The History tab with cost, cache hits, a plan-limit chart and where usage went](docs/img/history.png) |

The images come from the demo scenarios (`python tools/make_capture.py`), so they show made-up projects.

## Install

**Windows zip.** Download `Mallow-<version>-windows.zip` from the [Releases page](https://github.com/MeekTheSneak/Mallow-Claude-Helper/releases) (from v2.0.0; it is empty until the first release is tagged), extract it somewhere you will keep it, and double-click **Open Mallow (Windows).bat**. Python is inside, so there's nothing else to install. Windows asks "Do you want to run this file?" once, because the file came from the internet; click Run. If you want a desktop icon, run **Add Mallow to Desktop (Windows).bat** once.

**pipx, any OS, Python 3.9 or newer.**

```
pipx install git+https://github.com/MeekTheSneak/Mallow-Claude-Helper
mallow
```

On Windows, add the native window with `pipx install "mallow-claude-helper[window] @ git+https://github.com/MeekTheSneak/Mallow-Claude-Helper"`. Without it, Mallow opens a Chrome, Edge or Brave app window, or your browser if none is found.

**From a checkout.** Run `python -m mallow` in this folder, or double-click **Open Mallow (Mac).command** (on a Mac, right-click it and choose Open the first time). It needs Python 3.9 or newer and no packages.

If the Windows launcher can't find Python, it says so and points you to python.org (tick "Add python.exe to PATH") or to the zip. Mallow quits by itself a few minutes after you close its window.

## Claude Code plugin

The plugin adds a quiet status line under the prompt and a pane beside your session when you type `/mallow`. It needs Claude Code 2.1.322 or newer. At the prompt of a terminal session:

```
/plugin install mallow --marketplace MeekTheSneak/Mallow-Claude-Helper
```

Answer `y` to add the marketplace, then pick the user scope so it shows up in every session. From a shell, use `claude plugin install mallow --marketplace MeekTheSneak/Mallow-Claude-Helper`. In the desktop app, where `/plugin` doesn't run, click **+** next to the prompt box, then **Plugins**, then **Add marketplace** with `MeekTheSneak/Mallow-Claude-Helper`, then **Add plugin**.

- **Status line:** `Mallow: working · ctx 34% · cache 52m · 5h 23%`, `Mallow: needs your OK`, or `Mallow: your turn · cache 4m left`.
- **`/mallow`** opens the pane: a pixel-art Mallow in the terminal (the room in the desktop app and VS Code), what the session is doing, and its meters. It never opens by itself. `/mallow meter` prints the meters, `/mallow theme knight` and `/mallow outfit crown` change the look, `/mallow app` opens the desktop app when it is running.
- **One heads-up:** a toast when a plan limit passes 90%, once per limit window. No sounds.
- **Exact state for the app.** Each session tells the Mallow app what it is doing, so the room is exact instead of estimated.

The plugin only watches. Every tool call, prompt and turn passes through unchanged, and it adds nothing to what Claude reads. It talks only to the Mallow app on 127.0.0.1, and skips that quietly when the app isn't running.

## The room

Every open session is a hamster with its project name on a tag.

| You see | It means |
| --- | --- |
| A hamster on the wheel | The session is working. The wheel holds two; more run on the floor beside it |
| A hamster holding a sign | The session needs your OK |
| A hamster waving by the door | Claude finished; it's your turn |
| A hamster asleep | The session is idle |
| A hamster walking out of the door | The session ended |
| Baby hamsters next to a hamster | Its subagents (up to 3 drawn; the row counts them all) |

The oldest session gets golden fur and the outfit; the next ones get sky, rose, mint, lavender and cocoa, and each keeps its colour while it is in the room. The room fits 6 hamsters; when more sessions are open, the ones that need you get the places. Under the room, a row per session shows its state, what it is doing, its context, notes, and a cache timer on your turn when the cache is about to cool. Click a row or a hamster for that session's meters and subagents.

Themes are **Day**, **Night**, **Knight** and **Auto**, which follows your clock. Theme, outfit, sound and notifications live on the Settings tab. Click the floor to drop a seed for a hamster that isn't busy.

## History and settings

The **History** tab reads every transcript once, saves an index in `~/.mallow`, and after that only reads what changed. It shows sessions, API-equivalent cost, cache hits, plan-limit peaks by day and where usage went, and an **Export for Claude** button that copies a short list of fixes you can paste into a project. API-equivalent cost is what the tokens would cost at Anthropic's standard API prices (the page shows the date the table was checked). It isn't your bill, and a model without a known price shows no dollar figure.

The **Settings** tab has three switches for background requests Claude Code makes. Each edits `~/.claude/settings.json` after saving a backup to `~/.mallow/backups`, and puts the old value back when you switch it off.

- **No prompt suggestions** (recommended) turns off the grey guess at your next message.
- **No idle goal check-ins** only matters if you use `/goal`.
- **Hold messages from other sessions** only matters if your sessions message each other.

## How it works

```mermaid
flowchart LR
  subgraph CC["Claude Code"]
    SES["Sessions"]
    PLG["Mallow plugin (TypeScript hooks)<br/>status line and /mallow pane"]
  end
  FILES[("~/.claude/projects/*.jsonl<br/>transcripts")]
  subgraph APP["Mallow app (Python standard library)"]
    TR["transcripts.py"]
    PS["plugin_state.py"]
    LV["live.py<br/>live state"]
    AL["alerts.py and notify.py"]
    HI["history.py<br/>index and limits.jsonl"]
    HQ["history_query.py and pricing.py"]
    SRV["server.py<br/>127.0.0.1 only"]
    WEB["web/<br/>plain JS page"]
    WIN["window.py<br/>pywebview, Edge or Chrome app window, or a browser tab"]
    CS["claude_settings.py"]
  end
  SET[("~/.claude/settings.json")]
  SES -->|writes| FILES
  FILES --> TR
  TR --> LV
  TR --> HI
  PLG -->|"POST 127.0.0.1:47321/api/plugin/state"| SRV
  SRV --> PS
  PS --> LV
  LV --> AL
  HI --> HQ
  LV --> SRV
  AL --> SRV
  HQ --> SRV
  SRV --> WEB
  WEB --> WIN
  SRV <--> CS
  CS <-->|"backup first; switches, and the one-time 1.0 cleanup"| SET
```

Claude Code writes each session to a transcript file, and Mallow reads those. The plugin reports exact state to the app, which uses it in place of the transcript's estimate. The page is plain JavaScript served from 127.0.0.1 and shown in a native window, an app window or a browser tab. History is an index saved in `~/.mallow`, so only the first load reads everything. The same diagram is in [docs/architecture.md](docs/architecture.md), and the story of the build is in the [case study](docs/case-study.md).

## Privacy

- Mallow listens on `127.0.0.1` only, so other computers can't reach it.
- It reads `~/.claude/projects`. It writes to `~/.mallow` (settings, history index, logs, backups), to `~/.claude/settings.json` when you flip a switch and, once, on the first start of 2.0, to remove the old 1.0 trims hook (with a backup in `~/.mallow/backups`), and to a desktop or Startup shortcut only when you ask.
- Export for Claude copies text to your clipboard or saves a file. Nothing is uploaded.
- The plugin talks only to the app on 127.0.0.1. There are no model calls and no telemetry.

## Develop

```
python -m unittest discover -s tests
node --test "tests/js/*.test.mjs"
claude plugin test plugin
claude plugin validate plugin
python tools/demo.py three --open
python tools/demo.py --check --tabs
python tools/make_capture.py
python tools/build_release.py --out dist
```

`demo.py` runs on a temporary home, never your real one. `--check --tabs` needs Node 22+ (the global WebSocket) and Chrome or Edge. The pure-module `node --test` suite is run on Node 22 in CI and not checked on older versions. `make_capture.py` also needs Pillow. CI runs the Python tests on 3.12 on Windows, macOS and Linux and on 3.9 on Windows and Linux, the JS tests, the browser check on Windows and Linux, a packaging check, and `claude plugin validate` and `claude plugin test`.

```
mallow/             the app (python -m mallow): reads sessions, serves the page
mallow/web/         the page, artwork and fonts
plugin/             the Claude Code plugin
tools/              demo, capture, release build and art scripts
tests/              Python and JS tests
docs/               spec, plans, measurements, case study, images
.github/workflows/  CI and release
pyproject.toml      the mallow command and the optional window extra
```

To swap in new art, put the PNG sheets and `asset-manifest.json` in a folder and run `python tools/build_sprites.py path/to/folder`.

## Credits

- The Windows zip carries the official embeddable Python 3.12 from python.org (PSF License) and [pywebview](https://github.com/r0x0r/pywebview) (BSD) with pythonnet, clr_loader, cffi, pycparser, bottle, proxy_tools and typing_extensions. `THIRD-PARTY.txt` in the zip lists them.
- Fonts: Fredoka and Nunito (SIL Open Font License).
- Inspired by [mochi-crew](https://github.com/joeVenner/mochi-crew).

Mallow's own code is under the MIT License (see `LICENSE`).
