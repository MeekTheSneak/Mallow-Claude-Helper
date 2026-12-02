# Mallow 2.0: a measured rebuild, built with AI agents

I made Mallow, a small desktop app for people who run Claude Code. The code in this repository was written by AI agents working under my direction. I was the product owner, the architect and the reviewer.

## What Mallow is

Mallow is mission control for Claude Code: one small window that shows every running session at a glance. Each session is a hamster in a room, and its pose is the session's state. On the wheel means working, holding a sign means it needs my OK, waving means it is my turn, asleep means idle.

![Mallow's Live tab with eight demo sessions](img/room.png)

Under the room, each session has rows for context used, the prompt-cache timer and the 5-hour and weekly plan limits. There are History and Settings tabs. Mallow is local only: it reads the transcript files Claude Code already writes, receives reports from a small plugin, never calls a model and never sends data anywhere. See the [README](../README.md) for install steps and the [repository](https://github.com/MeekTheSneak/Mallow-Claude-Helper) for the code.

Version 1.0 started in October 2026 as a hamster companion. Version 2.0 is a rebuild that began with a measurement, not a feature list.

## The problem, measured

I audited my own tool first. On 2026-12-01, on my machine (1,420 transcript files, 13 GB, counted for the audit), I measured this:

| Problem | Measurement |
| --- | --- |
| Alerts pile up in one column | 50 unacknowledged alerts saved; the "Needs a look" card was 9,463 px tall and the page 14,721 px at a 1240 x 900 window |
| Most alerts are noise | 37 of 50 were "same file, third read", which is normal when Claude edits a file; 13 were after-the-fact "cache went cold" |
| Slow history | The first `/api/report` took 39 s and returned 2 MB |
| Background CPU | `/api/harness` took 32 s; it replays all sessions and re-runs whenever the report changes, so about every minute while Claude works |
| Broken install | `Documents\Mallow` mixed two builds, and its log showed repeated `AttributeError` failures |
| Invented numbers | "Usage units" and the "Thrift score" were relative formulas, not dollars or plan limits |
| Trims hook can hurt work | It was active in `~/.claude/settings.json` and cut 746 to 790-line design specs to their first 600 lines |
| Plugin opens itself | It opened a pane on every session start, which landed inline in the conversation in the non-fullscreen terminal |
| Plugin cannot draw Mallow on Windows | Terminal images need kitty, Ghostty or iTerm2; Windows Terminal shows the alt text |
| Plugin is noisy | Toasts and dings for cache cooling, cache expired, context 80% and 90%, limits 80% and 90%, /clear tips and alerts |
| Plugin cost per tool call | `git status -uall` and `git diff --numstat` after every edit or command |
| Duplicated logic | The same alert rules were written in Python and TypeScript, and had already drifted apart |
| Repo | 26 MB of Windows Python committed; `mallow.py` at 1,840 lines and `web/app.js` at 1,270 lines; no CI; no screenshots |

What I kept: the artwork, live session detection from transcripts, the transcript parser, the local-only privacy model and both test suites (10 Python, 6 plugin, all passing).

A monitor that burns CPU and shows 50 stacked alerts works against the person it watches.

## How 2.0 works

The plugin in each Claude Code session posts its state to the app on 127.0.0.1 whenever the state changes and every 15 s. Where the plugin is not installed, the app estimates the state from transcripts and says "estimated". Every rule lives once, in Python. The window is a plain web page served by the app, shown in a native window or a browser on Windows, macOS and Linux.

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

History is built from the transcripts once and saved as an index in `~/.mallow`. The first load reads everything, with progress shown; later starts read only what changed. Dollar figures come from `pricing.py`: API-equivalent dollars from a price table that records its date and source. A model that is not in the table shows no figure at all.

## How decisions were made

The design spec made seven decisions, each argued from the audit:

1. Session monitor first, history second.
2. Remove the trims hook. The cleanup is reversible and backed up; the Claude Code settings switches stay.
3. The hamster becomes the status display: one hamster per session, with moods, streaks, pet and feed cut.
4. A quiet terminal: a status line, and a pane only when I type `/mallow`.
5. Restructure the existing stack (Python standard library, plain JS, a TypeScript plugin) rather than rewrite it in another framework.
6. One pull request per phase, and I merge them.
7. No history rewrite: the 26 MB of bundled Python leaves the tree, not the git history.

The plans added more. Dollar figures only for models on the official price page. Alerts capped at 3 per live session and cleared after 12 hours. The plugin never opens itself. Every rule has one source, and the rule is real numbers or none.

The layout has hard limits: the room takes at most 45% of the window height, there are at most 6 rows before "Show N more", at most 3 notes, and the window height never grows with the number of sessions or alerts. An automated browser test checks them. I wrote the trade-offs down too, for example that more than 6 sessions churn the room and that there is no smoothing.

## How I ran the AI-assisted build

Claude Code was the engineering team. These are the habits I changed:

| Common AI coding practice | What I did instead |
| --- | --- |
| Start by asking for features | Started with a measured audit; its numbers became the baseline |
| Prompt, look, re-prompt | One design spec, then one implementation plan per phase with interfaces, values and test cases |
| Trust the plan | The phase 3 planner built and ran the plan's code in a scratch copy first (176 Python and 29 Node tests) |
| One agent, one long context | A fresh agent per batch of tasks, given only its brief |
| The agent judges its own work | A separate reviewer per phase, plus a final whole-branch review on the strongest model |
| Decisions vanish in chat | A ledger file records progress and every judgment call as a "ruling", with its cost if wrong |
| Test on your real data | Every test and screenshot runs against a temporary home folder |
| "Looks fine to me" | Headless browser screenshots at 2 sizes and 3 themes; the build fails if the height rule breaks |
| Unlimited model spend | Measured about 44 million tokens for phases 1 and 2, then a leaner setup |
| Merge whatever the AI produces | Stacked branches, one pull request per phase; agents never merge; I review and merge in order |

The pull requests are [#1](https://github.com/MeekTheSneak/Mallow-Claude-Helper/pull/1), [#2](https://github.com/MeekTheSneak/Mallow-Claude-Helper/pull/2), [#3](https://github.com/MeekTheSneak/Mallow-Claude-Helper/pull/3) and [#4](https://github.com/MeekTheSneak/Mallow-Claude-Helper/pull/4), with phase 5 as [#5](https://github.com/MeekTheSneak/Mallow-Claude-Helper/pull/5). I also set a design direction with a WCAG 2.2 AA bar, and ran writing passes over the README and this document to strip out AI patterns.

The cost changed the setup:

| Setup | What changed | Why |
| --- | --- | --- |
| Phases 1 and 2 | About 44 million tokens, with long plans | Measured; too expensive for the size of the work |
| Phases 4 and 5 | Shorter plans written by a smaller model, one review per phase, the larger model only for the final check | Phase 4's plan is 529 lines and phase 5's is 396, against 3,618, 3,578 and 5,267 lines for phases 1 to 3 |

I do not have a token count for phases 3 to 5 yet.

Reviews caught real bugs. In phase 3 a review found false "finished" notifications for sessions that had no plugin. In phase 4 a review found that the warm refresh re-parsed live sessions, which made a warm refresh during live writes take 14.5 s; after the fix an idle warm refresh takes 0.1 s. Another found an unbounded parse cache, and another added secret redaction to Export.

## Skills this project shows

| Skill | Where it shows |
| --- | --- |
| Product judgment | Cutting pet and feed, the trims hook and the invented scores; monitor first |
| Measuring before deciding | The 1.0 audit and `docs/measurements.md` |
| Technical specification | A design spec and one plan per phase, with test cases |
| Software architecture | One source for every rule; plugin reports first, transcripts as fallback |
| Privacy and security design | 127.0.0.1 only, no model calls, no telemetry, redaction in Export, backups before any settings change |
| Directing AI agents | Briefs per batch, a ledger of rulings, reviews per phase |
| Cost management | The 44 million token measurement and the leaner setup |
| Quality engineering | Python and JS tests, a plugin test suite, a browser test for the height rule, CI |
| Accessibility | A WCAG 2.2 AA bar, with tab roles, labels and a table alternative to the chart |
| Release engineering | A Windows zip with embedded Python, pipx install, a draft release workflow |

The stack is the Python standard library for the app, a plain JS page, a TypeScript plugin, the Node test runner and GitHub Actions. Pillow is used only to make the README capture.

## Results

| What | Before (1.0) | After (2.0) |
| --- | --- | --- |
| History, first load | 39 s, page waits | 66.4 s cold build of 1,488 files (counted at the phase 4 build; the audit counted 1,420), once, with progress shown and the index saved as it goes |
| History, next start | 39 s again | 1.0 s from launch (phase 1 measurement) |
| Usage helpers request | 32 s, about every minute while Claude works | gone |
| Alerts on screen | 50 stacked | none stacked; at most 3 per live session, cleared after 12 h |
| Page height at 1240 x 900 | 14,721 px | 900 px |
| Report size | 2.0 MB | summary 2.7 KB, then pages on demand (fixture of 15 sessions) |
| Automated tests | 10 Python, 6 plugin | 316 Python (6 skipped), 46 JS, 61 plugin, plus the browser check |
| Cold-build memory | 451 MB (phase 1) | 117 MB |
| Warm refresh | not measured | 0.1 s (library call with nothing changed and no live writes; an earlier run took 14.5 s; the app path was not measured) |
| Bundled Python in the repo tree | 26 MB | removed; the zip carries it instead |

The phase 4 cold build is slower than phase 1's 32.9 s. It saves the index part-way through and frees each session's parsed data as it goes, which is how peak memory fell from 451 MB to 117 MB. I did not measure how much of the extra time that costs.

Not yet measured, and I will fill these in: the next-start time through the app on my real folder, the real summary and page sizes, my last-30-day API-equivalent dollar total, and the size of the Windows zip.

## What I would do differently

Phase 1's cold build used 451 MB until phase 4 fixed it, and the early plans were too long and too costly. I would write the lean plans from the start. Next, I still have to do the install from the release page and tag the release myself.
