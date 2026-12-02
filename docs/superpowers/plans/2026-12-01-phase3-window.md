# Phase 3: The New Desktop Window Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the 1.0 Live page with Mallow 2.0's window: a fixed-height Live tab (top bar with summary and plan-limit meters, a room where every live session is a hamster, at most 6 session rows, a detail panel), the History and Settings content moved under their tabs, notifications decided by the app, and an automated screenshot and height check.

**Architecture:** The backend gains a `firstSeen` time per record, state-change events (used by a new `Notifier` in `notify.py` and by the page), `POST /api/view` (the page says which session is selected and whether the window is in front) and a notifications switch saved in `~/.mallow/settings.json`. The page becomes plain ES modules under `mallow/web/js/`: pure modules (`logic.js`, `furs.js`, `layout.js`) hold every rule and are unit-tested with Node's built-in runner; DOM modules (`room.js`, `sessions.js`, `history.js`, `settings.js`, `main.js`) only draw. `tools/demo.py` runs Mallow on a temporary home folder with fake plugin reports, and `tools/page_check.mjs` drives headless Edge over the DevTools protocol for screenshots and the height check.

**Tech Stack:** Python 3.9+ standard library (`mallow/`); plain JavaScript ES modules, no build step, no packages; Node 22+ `node --test` (the global WebSocket is what needs 22; older versions are not checked) for the pure modules (Node 24.14.1 here); headless Microsoft Edge (or Chrome) driven by `tools/page_check.mjs` with Node's own `fetch` and `WebSocket`.

**Spec:** `docs/superpowers/specs/2026-12-01-mallow-overhaul-design.md` (sections 1, 3, 4, 6.1 to 6.4, 10, 13, 14 phase 3) and the "Phase 3" section of `docs/superpowers/phase1-followups.md`. Phase 4 (History and Settings redesign) is out of scope: this phase moves that content under the tabs unchanged apart from the fixes named below.

## Execution batches

| Batch | Tasks | What | Can start when |
| --- | --- | --- | --- |
| A | 1, 2 | Backend: `firstSeen`, state events, trimmed `/api/live`; `Notifier`, `/api/view`, notifications switch, notices cache, `notify-send --`, `cli.build_app` | now |
| B | 3, 4, 5 | Page logic and tooling with no DOM: `logic.js`, `furs.js`, `layout.js`, `art.js` and `rooms.js` as modules, Node tests, `tools/demo.py`, `tools/page_check.mjs` | now (A and B share no file; run them in separate worktrees if in parallel) |
| C | 6, 7, 8 | The page: shell, tabs, History and Settings moved, styles (6); rows, detail, top bar (7); the room (8) | A and B are merged |
| D | 9, 10, 11 | The height check in the test suite and the README's room section (9); visual polish against the design direction (10); pull request (11) | C is done |

Inside a batch, tasks run in order: 2 uses `Watcher.listeners` from 1; 4 imports `byFirstSeen` from 3's `logic.js`; 7 and 8 extend 6's `main.js`.

## Global Constraints

- Python: 3.9 compatible; `mallow/` stays standard library only; every module starts with `from __future__ import annotations`.
- Page: plain ES modules in `mallow/web/js/`, loaded by `<script type="module" src="js/main.js">`. No build step, no npm packages, no CDN, no external fonts. The server's CSP is `default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'`: no inline `<script>`, no `eval`, no `new Function`; inline `style` attributes are allowed (used for the meter custom property `--p`).
- Every POST from the page sends headers `Content-Type: application/json` and `X-Mallow: 1` (the server refuses others).
- Spec numbers, exactly: room at most 45% of the window height (this plan uses `42dvh`); at most 6 rows before "Show N more"; at most 3 notes in the detail; at most 6 hamsters; the wheel holds 2 runners; at most 3 babies drawn per session (the row shows the full count); minimum window 420 x 560; notifications off by default; the row's cache timer shows only on the person's turn (your turn, or idle after a turn: decision 16) and only when 5 minutes or less are left on a 1-hour cache (1 minute on a 5-minute cache); room priority `needs_ok` > `your_turn` > `working` > `idle`, ties by first seen; furs in fixed order: Mallow's own, then 5 SVG colour-filter tints; outfits apply to whoever wears Mallow's own fur.
- Words, exactly: state labels `Working`, `Needs your OK`, `Your turn`, `Idle`; the notifications switch label `Tell me when a session needs my OK or finishes`; tabs `Live`, `History`, `Settings`.
- Copy (design-craft): sentence case; digits, not words; no em dashes; no meta strings joined by middle dots in new UI; errors say how to fix; no stock verbs.
- Cut from the page: mood, energy, streak, journal counts, Pet/Feed/Dance buttons and keys, the files-touched list, the 1.0 badge, beetle, confetti, z particles, random idle routines, /clear and cold-cache tips.
- Accessibility: WCAG 2.2 AA contrast (pairs computed below); rows are a listbox and tabs a tablist with arrow keys; visible focus ring `3px solid var(--focus)`; an `aria-live="polite"` region announces needs-your-OK, your-turn and ended changes; state is never colour alone (chip text and icon, hamster pose).
- DOM contract (used by `tools/page_check.mjs`; keep these exact): `#panel-live` (the Live tab panel), `#room` (the room frame), `#rows [role="option"]` (one per shown row), `#rowsMore` (the "Show N more" button, `hidden` when nothing is behind it), `#detail .d-note` (one per note shown), `#actors .hamster:not(.leaving)` (one per hamster), `#summaryText`, and on `<html>`: `data-ready="1"` once the first poll succeeded and the sprites loaded, `data-settled="1"` while no hamster is walking, hopping, entering or leaving.
- Never run Mallow against the real home folder: tests use the `Sandbox` helper; manual runs and screenshots use `tools/demo.py`, which starts Mallow with `HOME` and `USERPROFILE` on a new temporary folder.
- Test commands (from the repo root) and their time here: `python -m unittest discover -s tests` about 14 s before this phase (145 tests, `OK (skipped=2)`); one file: `python -m unittest discover -s tests -p test_live.py -v`; JavaScript: `node --test "tests/js/*.test.mjs"` (under a second). After Task 9 the Python suite also runs the browser check (adds about 40 s; `MALLOW_SKIP_BROWSER=1` skips it).
- Tools confirmed on this machine (2026-12-01): Node 24.14.1 with npm 11.12.1 (global packages: only `@anthropic-ai/claude-code` and `codex`); Python 3.12.10 (no `playwright`, no `pywebview`, no `brotli`); Microsoft Edge at `C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe`. No Playwright browsers. Headless Edge driven over CDP with Node's built-in `WebSocket` was tried and works: exact viewport via `Emulation.setDeviceMetricsOverride`, reduced motion via `Emulation.setEmulatedMedia`, `--remote-debugging-port=0` writes `DevToolsActivePort` into the profile folder.
- Branch: `phase3-window`, cut from `phase2-plugin`. Every commit message ends with the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Do not push or open a pull request before Task 11. Never merge.

## Decisions this plan makes inside the spec

1. **Furs belong to room places.** A session keeps its fur while it has a hamster in the room. With 6 sessions or fewer that is exactly "until it ends" (spec 6.2). With more, a session pushed out of the room by a higher-priority one gives its fur up; if it comes back it takes the first free fur. Simultaneous arrivals take furs oldest first, so the oldest session is Mallow.
2. **The rows are the room's cast.** The 6 rows shown are exactly the sessions with a hamster, listed in first-seen order (rows never jump when a state changes). The rest wait behind "Show N more", in first-seen order, under a "Not in the room" label.
3. **Default selection** is the session that most needs the person (room priority order) until the person picks one; a picked session stays selected while it lives.
4. **Notifications are decided by the app, not the page,** so they still work while the window is minimised and WebView2 throttles the page. The page posts `{selected, foreground}` to `/api/view` on every change and every 10 s while in front; no report for 30 s means "in the background". "Finishes" means a turn ended (working or needs OK, then your turn). At most one notification per session per 20 s; never for a session's first appearance. The switch is saved in `~/.mallow/settings.json` (`{"notify": true}`).
5. **`firstSeen`** is the earliest of the transcript's first line and the moment the app first listed the session; it never moves later and is forgotten 6 hours after the session leaves.
6. **`/api/live` becomes `{now, seq, events, records, limits, notices}`.** The 1.0 keys (`focus`, `agents`, `pinned`, `incidents`, `sessions`) and the `focus` query leave with the 1.0 page. `POST /api/notify` goes (the app decides notifications). New events: `{"type": "state", "session", "from", "to", "project", "title", "waitReason"}` and `{"type": "ended", "session", "from", "project"}`.
7. **Theme, outfit and sound move into the Settings tab** (the 1.0 header and dock are gone). The 1.0 single-key shortcuts go (P, F, D are cut features; single-character shortcuts also fail WCAG 2.1.4 without a way to turn them off).
8. **The migration notice** (spec 8.1) gets its own banner under the top bar; "Got it" hides it at once and keeps it hidden even if a poll in flight still returns it (fixes the 1.0 notice-ack race).
9. **Name tags in a narrow room.** At a room width of 640 px or more every hamster shows its tag. Narrower, only the selected session, sessions that need an OK and the hovered hamster show one (6 tags overlap there); the rows carry every name.
10. **The scene is `aria-hidden`.** The rows are its accessible equivalent (the same set of sessions), so keyboard and screen-reader users lose nothing; clicking hamsters and dropping seeds are pointer conveniences.
11. **History keeps 1.0's report** (phase 4 redesigns it) minus the per-session mood face (spec 6.2's cut list), with two 1.0 bugs fixed: one progress timer at a time, and the date range is not flipped to "All" while history is still being read.
12. **Babies wear their parent's fur** (the ginger baby sprite through the parent's filter), so a family reads at a glance; role gear stays unfiltered.
13. **First paint has everyone in place.** On the first poll after the window opens, hamsters appear at their places; later arrivals walk in from the door.
14. **Sounds** (off by default, unchanged switch): a ding when a session needs your OK, a chime when it's your turn, a pop and chirp for seeds. Knight hit, oops and bug sounds go.
15. **Idle hamsters sleep** (spec 6.2), so 1.0's random routines (stroll, mug, book, dance, stretch), z particles, confetti, beetle, activity badge and bug squash go. The activity now lives in the row and the detail.
16. **The cache timer counts idle as the person's turn.** Spec 5.2 shows a turn that ended over 30 minutes ago as idle, so the last 5 minutes of a 1-hour cache (55 to 60 minutes after the turn) always fall in idle; without this, spec 6.3's row timer could never show on a 1-hour cache. Working and needs-your-OK sessions never show it.

---

## Design direction (design-craft, Operate mode)

Made with the `design-craft` skill on 2026-12-01, steps 1 to 7 at design level; steps 7 and 8 on the built page are Task 10. Implementers do not re-decide anything below; Task 10 may tune the marked numbers by screenshot.

### Step 1: the system

The project's own tokens (1.0 `style.css`) are the system: mint ground, cream panels, ink-brown 3 px outlines matching the sprites' outlines, Fredoka for display and Nunito for text, Day / Night / Knight token sets. Decision: **preserve and extend**. Extensions: state colours, selection and focus, an `--edge` colour for control outlines in Night (the 1.0 `--line` is invisible on Night panels: 1.36:1), spacing, radius and motion tokens. Mandated patterns (exempt from the tell count): the cream panel ground, the 3 px ink outlines and hard offset shadow on the room frame, Fredoka display type, pill-shaped segmented controls.

Measured fact that shapes the type rules: Nunito's digits are already tabular (`1111` and `0000` both 96.0 px wide at 40 px, with or without `tabular-nums`); Fredoka's are proportional and it has no `tnum` (61.3 px vs 91.5 px). So **every changing number uses Nunito 800** with `font-variant-numeric: tabular-nums`; Fredoka is for the wordmark, project names and headings only.

### Step 3: plan

```
Subject:   a status window beside the terminal for every running Claude Code session, where each session is a hamster
Audience:  one developer with 1 to 8 sessions open, glancing over from the terminal; portfolio visitors seeing screenshots
Question:  which session needs me right now, and what is each one doing?
Mode:      Operate
Alignment: everything hangs on the 16 px gutter line: brand, room frame (centred, full width up to 2.87 x its height),
           rows panel; inside rows the text column starts after the portrait and chip columns
Bold move: none, because this is a screen people operate. The one memorable element: every row and the detail start
           with that session's own hamster portrait in its fur, the same set and order as the room (the list is the
           room's cast). Everything else stays quiet.
Default:   the default here is a dark monitoring dashboard: a status table with traffic-light dots, a list and detail
           split, grey cards, Inter, a pulsing "live" dot.
Differs:   the list is the room's cast (portrait in its fur); the state colours are sampled from the room art (the sign's
           gold, the rug's green, the window's sky blue); the sprites' ink outline weight carries into panels and chips.
```

Similar-prompt test: a generic "agent monitor" prompt lands on the dashboard default; this plan only works with these hamsters and this art. First draft had a coloured dot column; replaced by labelled chips with icons (colour is never the only signal). Moves log: a recent move gave list rows their item's own colour chip. This is close in kind; kept because the portrait is the session's actual character in the room (the spec needs furs to tell hamsters apart), and logged in Task 10 as "list doubles as the illustrated scene's cast".

Wireframe, 1240 x 900 (wide, 880 px and up):

```
+------------------------------------------------------------------------------------------------------+
| (o) Mallow  * 1 needs your OK, 2 working      5-hour  23%      Week  41%      ( Live | History | Settings ) |  60
|                                               [==---] 4:10 pm  [====-] Fri 9 am                       |
+------------------------------------------------------------------------------------------------------+
|        .----------------------------------- room frame ----------------------------------------.     |
|        |  [wheel: 2 runners]  run  run      sign       sleep         wave   wave   [house=door] |     | 42dvh
|        '----------------------------------------------------------------------------------------'     |
| .- Sessions 8 -------------------------------------------.  .- detail --------------------------.    |
| | (pic) [Working      ] clip-hunter  Retry the VOD...  34%|  | (PIC) clip-hunter     [Working]   |    |
| |                       Run npm test        2 subagents   |  |       Retry the VOD download...   |    |
| | (pic) [Needs your OK] portfolio-site ...                |  | [>_] Run npm test                  |    |
| |  ... 6 rows max ...                                     |  | [Context 34%][Cache 52:10][Model]  |    |
| | [ Show 2 more ]                                         |  | Subagents 2   Notes newest 3 of 20 |    |
| '---------------------------------------------------------'  '-----------------------------------'    |
+------------------------------------------------------------------------------------------------------+
```

Narrow (below 880 px the deck stacks into one scroll area; below 600 px the top bar takes three lines):

```
420 x 560
| (o) Mallow            ( Live | History | Settings ) |
| * 1 needs your OK, 2 working                        |
| 5-hour 23% [==--] 4:10 pm   Week 41% [===-] Fri     |
| .------------- room (170 px) -------------.         |
| deck, scrolls inside: rows, then the detail          |
```

### Tokens

Existing tokens are unchanged; new ones are marked new. Contrast computed with design-craft's `scripts/oklch.py contrast` (WCAG 2.x).

| Token | Day | Night | Knight | Use |
| --- | --- | --- | --- | --- |
| `--bg` | `#E8F3EA` | `#1A1E3A` | `#EDE7F6` | page ground |
| `--panel` | `#FFFDF8` | `#252B55` | `#FFFCF4` | panels, room frame |
| `--soft` | `#F1F7F2` | `#2D3462` | `#F5F0FA` | meters, notes, settings rows |
| `--ink` | `#3D2A1E` | `#F6EEDC` | `#3A2846` | text (13.34:1 on Day panel, 11.69:1 Night) |
| `--dim` | `#6E5A4C` | `#B4B9DA` | `#6B5A78` | secondary text (6.40:1 Day panel, 7.00:1 Night, 6.10:1 Knight) |
| `--line` | `#4A2A17` | `#0E1230` | `#3A2846` | panel outlines (1.0) |
| `--edge` (new) | `#4A2A17` | `#8B92C9` | `#3A2846` | control outlines: buttons, bars, portraits (Night 4.53:1 on panel) |
| `--rule` | `#E3D9CC` | `#3A4278` | `#E2DAEC` | dashed separators |
| `--gold` | `#FFCD4D` | `#FFCD4D` | `#FFD45E` | the sign colour |
| `--warn` | `#C2412A` | `#FF9A84` | `#B83A4E` | note counts, hot meters (5.06:1 Day panel) |
| `--bar` | `#6CC49A` | `#8FB5E8` | `#9C86D8` | meter fill (bars have a 2 px `--edge` border; the number carries the value) |
| `--st-work-bg` / `-fg` (new) | `#D9F0E1` / `#1E6A41` | `#1F4A3E` / `#9FE6BF` | as Day | Working chip (5.48:1, 6.90:1) |
| `--st-ok-bg` / `-fg` (new) | `#FFCD4D` / `#3D2A1E` | `#FFCD4D` / `#1A1E3A` | `#FFD45E` / `#3A2846` | Needs your OK chip (9.10:1, 10.92:1) plus a 2 px `--edge` ring |
| `--st-turn-bg` / `-fg` (new) | `#D8EAF8` / `#1D5689` | `#1E3F66` / `#A9D4FA` | as Day | Your turn chip (6.21:1, 6.89:1) |
| `--st-idle-bg` / `-fg` (new) | `#F0E8DA` / `#6E5A4C` | `#323A6C` / `#B4B9DA` | `#EFE7F7` / `#6B5A78` | Idle chip (5.34:1, 5.56:1) |
| `--row-hover` (new) | `#F6F1E7` | `#2D3462` | `#F5F0FA` | row hover |
| `--row-sel` (new) | `#FFF3CF` | `#3A4380` | `#FFF3CF` | selected row (ink 12.25:1 Day, 7.92:1 Night) |
| `--sel-edge` (new) | `#4A2A17` | `#FFCD4D` | `#3A2846` | selected row ring, selected tag ring (Night 6.14:1 on `--row-sel`) |
| `--focus` (new) | `#2563C9` | `#FFCD4D` | `#2563C9` | focus ring (5.57:1 Day panel, 4.97:1 Day bg, 4.68:1 Knight bg, 9.06:1 Night panel) |
| `--meter-mid` / `--meter-hot` (new) | `#FFCD4D` / `#C2412A` | `#FFCD4D` / `#FF9A84` | `#FFD45E` / `#B83A4E` | limit meters at 70% and 90% |
| `--tag-bg` / `--tag-fg` (new) | `#4A2A17` / `#FFFDF8` | `#0E1230` / `#F6EEDC` | `#3A2846` / `#FFFCF4` | hamster name tags (12.64:1 Day) |

Scales (new): space `--s1..--s6` = 4, 8, 12, 16, 24, 32 px; `--gutter` 16 px (12 px at 520 px wide and below); `--bw` 3 px panel border; radius `--r-panel` 22 px, `--r-inner` 11 px (= 22 - 3 border - 8 padding, the nested-radius rule), `--r-room` 26 px, pills 999 px. Motion: `--dur-micro` 100 ms (press), `--dur-small` 180 ms (tag fade), `--dur-medium` 250 ms (meter fill), `--ease-out cubic-bezier(.23,1,.32,1)`.

### Type

| Role | Face | Size / line | Weight |
| --- | --- | --- | --- |
| Wordmark "Mallow" | Fredoka | 22 / 1 | 600 |
| Summary line | Nunito | 15 / 1.3 | 800 |
| Panel title ("Sessions") | Fredoka | 15 / 1.2 | 600 |
| Row project name | Fredoka | 15 / 1.25 | 600 |
| Row title, activity | Nunito | 13 / 1.3 | 600 (activity 800 when it needs your OK) |
| Chip label | Nunito | 12.5 / 1 | 800 |
| Numbers (context %, timers, counts, meters) | Nunito, tabular | 12.5 to 17 | 800 |
| Detail project name | Fredoka | 20 / 1.2 | 600 |
| Body in History and Settings (moved) | Nunito | 16 / 1.5 | 400 (as 1.0) |

### Components

- **Top bar** (min height 60 px): grid areas `brand summary limits tabs`. Brand: `sprites/icon.png` 36 px circle + wordmark, 8 px gap. Summary: a 10 px dot in the tone of the most urgent state (gold with a 2 px `--edge` ring for needs OK, `--st-turn-fg`, `--st-work-fg`, `--dim`; `--warn` when not connected), then the one-line text, ellipsis on overflow. Limits: one block per meter, 2 rows: name (`5-hour` or `Week`, 12 px `--dim`) + percent (14 px ink, right); a 72 x 10 px bar (2 px `--edge` border, fill `--bar`, `--meter-mid` from 70%, `--meter-hot` from 90%) + `resets 4:10 pm` (12 px `--dim`). Hidden when no plugin reported limits. Tabs: 1.0 segmented pill (3 px `--line` border, 4 px padding), buttons 36 px tall, selected = ink fill and panel text (Night: gold fill, navy text). Below 900 px: `"brand summary tabs" / "limits limits limits"`; below 600 px: `"brand tabs" / "summary summary" / "limits limits"`, tab height 32 px.
- **Notice banner**: under the top bar, panel fill, 2.5 px gold border, radius 14 px, text + "Got it" small button.
- **Room frame**: height `min(42dvh, (100vw - 2 x gutter) x 0.428)`, width `min(100%, height x 2.87)` (keeps the vertical crop under 80 scene units, so the wheel and heads never cut off), centred, 3 px `--line` border, radius 26 px, `box-shadow: 0 4px 0 var(--line)`. SVG `preserveAspectRatio="xMidYMax slice"` (the floor always shows). Hover title: "Click a hamster to see its session. Click the floor to drop a seed."
- **Name tags** (HTML over the scene): ink pill, 11.5 px Nunito 800, max 132 px with ellipsis, radius 8 px, 3 x 8 px padding; a 14 px gold "!" disc before the name when the session needs your OK; the selected session's tag inverts (panel fill, ink text, 2 px `--sel-edge` ring). The selected hamster on the floor also gets a dashed `--focus` ellipse at its feet.
- **Session rows** (`#rows`, listbox): rows 50 px min (6 rows and the "Show 2 more" button fit a 900 px window without scrolling), padding 6 x 10 px, radius `--r-inner`, 4 px gap. Grid `36px 132px minmax(0,1fr) auto`, areas `"pic chip l1 m1" "pic chip l2 m2"`. Portrait 36 px circle (2 px `--edge`, `--soft` fill, the m-idle sprite cropped to the head through the session's fur filter); a row outside the room shows a dashed empty circle. Line 1: project name + title (dim, ellipsis); line 2: activity or wait reason. Meta line 1: context (`34%`, or `120k` when the window is a guess) and the note count (`2 notes` in `--warn` with a warning icon); meta line 2: the cache timer pill (the person's turn only, `--st-turn` colours with a timer icon), `N subagents`, `estimated` (dashed pill). Hover: `--row-hover`, no transition. Selected: `--row-sel` fill and `inset 0 0 0 2.5px var(--sel-edge)`. Focus: 3 px `--focus` outline at -6 px offset. Container query below 460 px: `32px auto minmax(0,1fr) auto`, areas `"pic l1 l1 m1" "pic chip l2 m2"`, title hidden, chip 22 px tall.
- **State chips** (`.state`): 26 px pill, 8 / 10 px side padding, 14 px stroke icon (stroke 2, `vector-effect: non-scaling-stroke`) + label. Icons: Working = two circling arrows, Needs your OK = exclamation, Your turn = speech bubble, Idle = a Z.
- **"Show N more"**: full width, 36 px, 2 px dashed `--rule`, `--dim` text, hover ink on `--row-hover`. Expanded rows start with a "Not in the room" label; the button reads "Show fewer".
- **Detail** (`#detail`): padding 12 px, 12 px gaps. Head: 52 px portrait, project name (Fredoka 20), title (2-line clamp), meta line (branch, "Exact, from the plugin" or "Estimated from the transcript"), the state chip at the right. Activity line: 18 px icon + text on `--soft`, radius `--r-inner`; on needs OK it takes the gold chip colours, on your turn the blue ones. Meters: 3 equal tiles (Context, Cache, Model) on `--soft`: label 12 px dim, value 17 px Nunito 800 tabular, 10 px bar (Context and Cache), note 12 px dim; context tile turns hot at 80%; cache tile turns `--st-idle-bg` when cold. Below 520 px: 2 columns. Subagents: heading + up to 3 rows (28 px baby thumbnail in the parent's fur, role name, label) + "and N more". Notes: heading with count ("newest 3 of 20" when more), each note on `--soft`: title (800), detail (13 px dim), a "Dismiss" small button. Estimated sessions end with the install hint and a Copy button.
- **Small buttons** (`.btn-s`): min 32 x 44 px, 2 px `--edge` border, pill, 13 px 800, press `scale(.97)` over 100 ms.
- **Empty states**: no sessions: the rows panel shows a sleeping Mallow (64 px) + "No Claude Code sessions right now" (Fredoka 17) + "Start Claude Code in any project and its hamster walks into the room." The detail hides and the rows panel takes the full width. Not connected: the summary says "Not connected to Mallow" with a `--warn` dot (or "Open Mallow with its launcher" on `file:`).

### The room with 6 sessions (home theme, scene units 1000 x 428)

| Pose | State | Where (x) | Notes |
| --- | --- | --- | --- |
| On the wheel | working, first 2 by first seen | wheel centre 185; feet at 22 degrees either side of the bottom, size 0.7 | runners face left; the wheel spins (faster with 2); the second runner's tag sits 30 units above the first's |
| Running on the floor | working, 3rd and later | 400, 476, 552, 628 | face the wheel, run cycle in place |
| Holding the sign | needs your OK | 560, 644, 476, 728, 392, 812 | centre stage first |
| Waving at the door | your turn | 796, 712, 628, 544, 460, 376 | the house at 868 is the door; queue leftwards |
| Asleep | idle | 430, 514, 598, 682, 766, 850 | |

Floor hamsters are then spread at least 104 x scale units apart inside x 330 to 950 (`layout.js` `spread`), alternate front (y 376) and back (y 352, size x 0.94) rows by x order, and scale with the head count: 1 up to 3 hamsters, 0.92 for 4, 0.84 for 5 or 6. Babies (up to 3) stand 54 + 36 n units beside their hamster, toward the middle of the room, or in front of the wheel stand (x 92 to 168 for runner 1, 210 to 286 for runner 2). Knight: working hamsters all fight the dragon at 548, 470, 392, 314, 236, 158 (no wheel); the door is at 112 (your turn queues from 176 rightwards); the sign at 400, 320, 480, 240, 560, 160; asleep at 220, 300, 140, 380, 460, 540; bounds 80 to 600. Task 10 may tune these numbers by screenshot; the tests check invariants, not pixels.

### The five fur tints

Each tint is sampled from a colour already painted in the room art, so every hamster belongs in it. Recipe (`furs.js`): an SVG filter with `color-interpolation-filters="sRGB"`: an `feColorMatrix` that turns each pixel into its luminance (0.2126 R + 0.7152 G + 0.0722 B), then an `feComponentTransfer` table of 11 stops per channel at luminance 0, 0.1 ... 1: `[ink x 0.6, ink x 0.8, ink, ink, mix(ink, shade, 0.5), mix(ink, shade, 0.8), shade, mix(shade, fur, 0.5), fur, light, white]`. Mallow's outline (luminance 0.23) lands on the tint's ink, his fur (0.80) on the tint's fur, white stays white. Applied to the body `<image>` only (never the shadow, hats or gear). Rendered and checked in headless Edge on m-idle, m-alert, m-sleep, k-swing1 and a baby: every tint distinct, the held sign still reads as a sign with "!".

| # | Fur | Ink | Shade | Fur | Light | From the room |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | Mallow's own (no filter) | | | | | Mallow |
| 1 | Sky | `#24405E` | `#6FA3CF` | `#9CC8EC` | `#D3E8F8` | the window's sky |
| 2 | Rose | `#5E2433` | `#D9828F` | `#F2A7B3` | `#FAD6DC` | the curtains |
| 3 | Mint | `#234A36` | `#5FAE84` | `#8FD0A8` | `#D6EFDD` | the rug |
| 4 | Lavender | `#3A2C5E` | `#9A86CF` | `#BFAEEB` | `#E2D9F7` | Mallow's nightcap |
| 5 | Cocoa | `#3A2216` | `#7A4F35` | `#A47454` | `#D9BBA3` | the floorboards |

The order puts the tints most unlike Mallow's gold first (sky, rose), since most people run 1 to 3 sessions.

### Motion (Operate caps)

| What | Motion | Reduced motion |
| --- | --- | --- |
| Hamster walking, running, hopping, wheel spin, knight swings, dragon flames | frame cycles from the sprites (state display, spec 6.2) | stopped: hamsters appear at their places, first frame only, wheel still |
| Waving, sign bob, sleepy breathing | CSS loops on the sprite (they show state) | off |
| Leaving through the door, a baby leaving | opacity to 0 over 300 ms after the walk | 150 ms fade, no walk |
| Tag show and hide | opacity 180 ms | 150 ms |
| Meter fills | `transform: scaleX()` 250 ms | 150 ms |
| Button press | `scale(.97)` 100 ms | colour only |
| Tabs, row hover, row selection, keyboard-driven anything | none (0 ms) | none |

No `transition: all`, no animated width or height, no smooth scroll. Keyboard input sets `html[data-input="keyboard"]`, which zeroes transition durations.

### Copy

Summary: `1 needs your OK, 2 working, 1 ready for you, 3 idle` (counts in that order; `need` for 2 or more); `No sessions right now`. Activity: the tool's label with a capital first letter (`Run npm test`), `Thinking`, the wait reason or `Waiting for your OK`, `Waiting for your reply`, `Idle since 3:40 pm`. Cache tile: `52:10` with `Reply before it runs out to keep the next message cheap` (your turn or idle) or `Kept warm while Claude works`; cold: `Cold`, `Expired 12 min ago. The next message re-sends the conversation at full price.`; unknown: `-`, `No cache yet`. Context tile: `34%` with `340k of 1M tokens`; window unknown: `120k` with `Window size not known yet`. Notes heading: `Notes 2` or `Notes newest 3 of 20`; button `Dismiss` (accessible name `Dismiss: <title>`). Estimated hint: `Estimated from the transcript, so Mallow can't see permission prompts here. Install the Mallow plugin in Claude Code for exact status:` + the install line + `Copy` / `Copied`. Notifications: needs OK: title `<project> needs your OK`, body the wait reason or `Claude is waiting for your approval.`; finished: title `Your turn in <project>`, body `Claude finished: <title>`. Announcements: `<project> needs your OK`, `Your turn in <project>`, `<project> ended`.

### Polish checklist, decided up front (Task 10 verifies each on the build)

| # | Item | Decision |
| --- | --- | --- |
| 1 | Filler badges | only status pills (chips, `estimated`, timer) |
| 2 | Redundant labels | rows carry one `aria-label`; no placeholder repeats a label |
| 3 | Random bold | weight only on whole elements; the needs-OK activity line is the one emphasis |
| 4 | Mono | only the install command (`code`) |
| 5 | System | every colour, space and radius from the tokens above |
| 6 | Real product | the room is the product's own art and live data |
| 7 | Main feature | the room is the largest element; rows second |
| 8 | Spacing groups | 4 px inside rows, 12 px between panels, 16 px gutter |
| 9, 10 | Headline, CTA | no marketing headline; no primary CTA in Live (Operate) |
| 11 | Accent | one accent family per state; no extra hues |
| 12 | Icons | one stroke set (1.0 `ICONS` + chip icons), stroke 2, non-scaling |
| 13 | Embellishments | none (no blur, glow, gradient text) |
| 14 | Nested radius | rows 11 px inside 22 px panels with 3 px border and 8 px padding |
| 15 | Contrast | pairs in the token table |
| 16 | Wrapping | titles ellipsis or 2-line clamp; no `<br>` |
| 17 | Optical alignment | chip icon centred on the cap height (Task 10 checks zoomed) |
| 18 | Tabular numbers | every number in Nunito with `tabular-nums` |
| 19 | Loading states | "Connecting to Mallow", "Not connected to Mallow", empty room state, History's 1.0 progress text |
| 20 | Feedback | press scale, optimistic dismiss, "Copied", announcements |

Planned tell count: 0 to 1 (the cream panels are the mandated system; no pulsing dot, no middle-dot meta strings, no stats row, no eyebrow labels).

---

## File map

| File | Responsibility |
| --- | --- |
| `mallow/live.py` | `firstSeen` per record, state-change events and listeners, trimmed `snapshot()` |
| `mallow/notify.py` | notification commands (`--` for `notify-send`) and the `Notifier` (spec 6.4 rules, saved switch) |
| `mallow/server.py` | `/api/view`, the `notify` settings action, notices cached, `/api/notify` removed, `/api/live` without `focus` |
| `mallow/cli.py` | `build_app(root, port)` wires the notifier to the watcher |
| `mallow/web/index.html` | the shell: top bar, tabs, Live panel, History and Settings panels, export dialog |
| `mallow/web/style.css` | tokens, layout, components, room art, moved History and Settings styles |
| `mallow/web/js/package.json` | `{"type": "module"}` so Node reads the page files as ES modules |
| `mallow/web/js/logic.js` | pure rules and text: room priority, rows, furs, selection, summary, timers, meters, labels, theme |
| `mallow/web/js/furs.js` | the six furs, the SVG filters, portraits |
| `mallow/web/js/layout.js` | pure room layout: places, spreading, babies, which tags show |
| `mallow/web/js/art.js` | sprites and character markup (1.0 `art.js` as a module, plus fur filters and two icons) |
| `mallow/web/js/rooms.js` | room backgrounds and props (1.0 `rooms.js` as a module, theme passed in) |
| `mallow/web/js/api.js` | fetch wrappers for every endpoint the page uses |
| `mallow/web/js/prefs.js` | theme, outfit and sound kept in this browser profile |
| `mallow/web/js/main.js` | boot, tabs, the poll loop, notices, view reports, wiring |
| `mallow/web/js/sessions.js` | top bar summary and meters, rows, detail, keyboard, announcements |
| `mallow/web/js/room.js` | the room: hamsters, babies, dragon, seeds, tags, bubble, sounds |
| `mallow/web/js/history.js` | the History tab (1.0 report moved) |
| `mallow/web/js/settings.js` | the Settings tab (look and sound, notifications, moved Claude Code switches) |
| `tools/demo.py` | fake sessions on a temporary home; `--check` runs the screenshots and the height check |
| `tools/page_check.mjs` | headless Edge or Chrome over CDP: wait, measure, screenshot |
| `tests/js/logic.test.mjs`, `furs.test.mjs`, `layout.test.mjs` | Node tests for the pure modules |
| `tests/test_page_logic.py` | runs the Node tests inside the Python suite; checks page files resolve and no inline script |
| `tests/test_demo_tool.py` | the demo's scenario data and the height-check rules |
| `tests/test_window_layout.py` | runs `tools/demo.py --check` (skips without Node or a browser) |
| `tests/test_live.py`, `test_server.py`, `test_notify_shortcuts.py`, `test_cli.py` | backend tests |
| `README.md` | "The room" section |

Removed: `mallow/web/app.js`, `mallow/web/art.js`, `mallow/web/rooms.js` (Task 6).

---
### Task 1: Live records: first seen, state-change events, the page's snapshot

**Files:**
- Modify: `mallow/live.py` (`Watcher.__init__`, `emit`, `_after_scan`, `records`, `_from_transcript`, `snapshot`; new `_push`, `_transitions`, module function `_project_name`)
- Modify: `mallow/server.py` (`/api/live` no longer reads a `focus` query)
- Test: `tests/test_live.py`, `tests/test_server.py`

**Interfaces:**
- Consumes: `PluginReports.accept/fresh/recent/latest_limits` (phase 2), `AlertBook`.
- Produces:
  - every record from `Watcher.records(now)` has `firstSeen` (float, Unix seconds).
  - `Watcher.listeners`: list of callables, each called after every scan with that scan's list of new events (possibly empty).
  - events appended to `Watcher.events` and returned by `snapshot()`: `{"seq", "type": "state", "session", "from": str | None, "to", "project": str, "title": str, "waitReason": str | None}` and `{"seq", "type": "ended", "session", "from", "project"}`. `project` is the last folder of the record's `project` path.
  - `Watcher.snapshot(since=0, now=None) -> {"now", "seq", "events", "records", "limits"}` (the server adds `notices`).
  - `Watcher.first_seen`: dict session id -> `(first seen, last listed)`.

- [ ] **Step 0: Branch**

Run: `git switch phase2-plugin` then `git switch -c phase3-window` (skip if `git branch --show-current` already prints `phase3-window`).

- [ ] **Step 1: Write the failing tests**

In `tests/test_live.py`, change the transcripts import to:

```python
from mallow.transcripts import parse_ts, role_for
```

Replace `test_snapshot_keeps_the_1_0_shape` with:

```python
    def test_snapshot_is_records_events_and_limits(self):
        t = self.t()
        t.prompt("fix it")
        for _ in range(3):
            t.result(t.tool("Bash", {"command": "cargo build"}), content="error", is_error=True)
        t.write(self.projects / "-w" / "s1.jsonl")
        self.w.scan(self.now)
        snap = self.w.snapshot(0, self.now)
        self.assertEqual(sorted(snap), ["events", "limits", "now", "records", "seq"])
        self.assertEqual([(r["id"], r["state"], r["alertCount"]) for r in snap["records"]], [("s1", "working", 1)])
```

Delete `test_thread_agents_of_sessions_with_a_shared_prefix_stay_apart` (thread agents were the 1.0 page's crew; the new page shows every session itself).

Add to class `Live`:

```python
    def _clocked(self):
        clock = [self.now]
        reports = PluginReports(clock=lambda: clock[0])
        return clock, reports, Watcher(self.projects, self.alerts, reports, start=self.now - 3600)

    def test_records_carry_when_the_session_was_first_seen(self):
        t = self.t()
        first = t.prompt("go")
        t.tool("Bash", {"command": "make"})
        t.write(self.projects / "-w" / "s1.jsonl")
        self.w.scan(self.now)
        self.assertEqual(self.rec()["firstSeen"], parse_ts(first["timestamp"]).timestamp())

    def test_a_plugin_only_session_is_first_seen_when_first_listed(self):
        self.reports.accept(report("p1", "working"))
        self.assertEqual(self.rec("p1")["firstSeen"], self.now)
        self.assertEqual(self.rec("p1", now=self.now + 100)["firstSeen"], self.now)

    def test_state_changes_are_events_for_the_page_and_the_listeners(self):
        clock, reports, w = self._clocked()
        heard = []
        w.listeners.append(heard.extend)
        reports.accept(report("s1", "working", cwd="C:\\work\\clip-hunter"))
        w.scan(clock[0])
        self.assertEqual([e for e in w.events if e["type"] in ("state", "ended")], [])   # the first scan only records
        reports.accept(report("s1", "needs_ok", cwd="C:\\work\\clip-hunter", waitReason="Bash wants approval"))
        w.scan(clock[0])
        ev = [e for e in w.events if e["type"] == "state"]
        self.assertEqual([(e["session"], e["from"], e["to"], e["project"], e["waitReason"]) for e in ev],
                         [("s1", "working", "needs_ok", "clip-hunter", "Bash wants approval")])
        self.assertEqual(heard, ev)
        self.assertEqual(w.snapshot(0, clock[0])["events"][-1]["to"], "needs_ok")

    def test_a_session_that_arrives_later_comes_from_nothing(self):
        clock, reports, w = self._clocked()
        w.scan(clock[0])
        reports.accept(report("s9", "working"))
        w.scan(clock[0])
        self.assertEqual([(e["session"], e["from"], e["to"]) for e in w.events if e["type"] == "state"],
                         [("s9", None, "working")])

    def test_a_session_that_ends_is_an_ended_event(self):
        clock, reports, w = self._clocked()
        reports.accept(report("s1", "your_turn"))
        reports.accept(report("s2", "working"))
        w.scan(clock[0])
        reports.accept(report("s1", "ended"))
        w.scan(clock[0])
        self.assertEqual([(e["session"], e["from"], e["project"]) for e in w.events if e["type"] == "ended"],
                         [("s1", "your_turn", "app")])

    def test_a_listener_that_fails_is_logged_once_and_scans_go_on(self):
        clock, reports, w = self._clocked()
        w.listeners.append(lambda events: 1 / 0)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            for state in ("working", "your_turn", "working"):
                reports.accept(report("s1", state))
                w.scan(clock[0])
        self.assertEqual(err.getvalue().count("state listener"), 1)
        self.assertEqual(len([e for e in w.events if e["type"] == "state"]), 2)

    def test_first_seen_is_forgotten_six_hours_after_the_session_left(self):
        clock, reports, w = self._clocked()
        reports.accept(report("s1", "working"))
        w.scan(clock[0])
        self.assertIn("s1", w.first_seen)
        reports.accept(report("s1", "ended"))
        clock[0] += 7 * 3600
        w.scan(clock[0])
        self.assertNotIn("s1", w.first_seen)
```

In `tests/test_server.py`, `test_live_report_and_settings`, change the key loop to:

```python
        for key in ("records", "events", "notices", "limits", "now", "seq"):
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `python -m unittest discover -s tests -p test_live.py -v`
Expected: FAIL. `KeyError: 'firstSeen'`, `AttributeError: 'Watcher' object has no attribute 'listeners'`, and the snapshot test lists the old keys.

- [ ] **Step 3: Implement**

In `mallow/live.py`, add after `_short_id`:

```python
def _project_name(path):
    """The last folder of a project path, with either separator ("" for none)."""
    parts = [p for p in str(path or "").replace("\\", "/").split("/") if p]
    return parts[-1] if parts else ""
```

In `Watcher.__init__`, after `self._logged = set()`, add:

```python
        self.first_seen = {}         # session id -> (first seen, last listed): fur order and ties (spec 6.2)
        self.last_state = {}         # session id -> its state at the last scan
        self.last_project = {}       # session id -> its project name at the last scan
        self.primed = False          # the first scan only records states; changes count from the second
        self.listeners = []          # called after each scan with that scan's state events (the notifier)
```

Replace `emit` with `emit` plus `_push`:

```python
    def emit(self, lf, rec_ts, etype, **data):
        if rec_ts is None or rec_ts.timestamp() < self.start - 2:
            return          # only react to things that happen while Mallow is open
        self._push(etype, lf.parent_sid or lf.sid, sub=lf.is_sub, **data)

    def _push(self, etype, session, **data):
        """Append one page event and return it (the caller holds the lock)."""
        self.seq += 1
        ev = {"seq": self.seq, "type": etype, "session": session, **data}
        self.events.append(ev)
        if len(self.events) > 200:
            self.events = self.events[-200:]
        return ev
```

In `_after_scan`, replace everything from `for r in self.records(now):` to the end of the method with:

```python
        recs = self.records(now)
        for r in recs:
            if r["at"] < self.start - 2:
                continue
            if not r["ctxKnown"]:
                continue                                  # a guessed window would warn 1M sessions at 160k
            hit = self.ctx_watch.setdefault(r["id"], A.ContextWatch()).check(r["ctx"], r["ctxWindow"])
            if hit:
                self.alerts.add(r["id"], "context", hit[0], hit[1], at=now)
        self.alerts.prune()
        self._transitions(recs, now)

    def _transitions(self, recs, now):
        """Each session's state change since the last scan: a page event, and handed to the listeners (spec 6.4)."""
        current = {r["id"]: r for r in recs}
        changes = []
        with self.lock:
            if self.primed:
                for sid, r in current.items():
                    old = self.last_state.get(sid)
                    if old != r["state"]:
                        changes.append(self._push("state", sid, **{"from": old, "to": r["state"]},
                                                  project=_project_name(r["project"]), title=r["title"][:120],
                                                  waitReason=r.get("waitReason")))
                for sid, old in self.last_state.items():
                    if sid not in current:
                        changes.append(self._push("ended", sid, **{"from": old},
                                                  project=self.last_project.get(sid, "")))
            self.last_state = {sid: r["state"] for sid, r in current.items()}
            self.last_project = {sid: _project_name(r["project"]) for sid, r in current.items()}
            self.primed = True
            self.first_seen = {k: v for k, v in self.first_seen.items() if now - v[1] <= LIVE_WINDOW_SECONDS}
        for listener in list(self.listeners):
            try:
                listener(changes)
            except Exception as e:                       # a listener's problem must not stop the scan
                self._log_once("state listener", e)
```

In `records`, replace the line `recs = sorted(out.values(), key=lambda r: -r["at"])` with:

```python
        with self.lock:                                  # first seen: never later than any earlier sighting
            for r in out.values():
                seen = self.first_seen.get(r["id"])
                start = r.get("firstSeen") or now
                first = start if seen is None else min(seen[0], start)
                self.first_seen[r["id"]] = (first, now)
                r["firstSeen"] = first
        recs = sorted(out.values(), key=lambda r: -r["at"])
```

In `_from_transcript`, add this entry to the returned dict, after `"bug": f.bash_failing, "at": f.active_at(),`:

```python
            "firstSeen": f.first_ts.timestamp() if f.first_ts else f.active_at(),
```

(`_from_report` copies the transcript record when there is one, so a merged record keeps the transcript's start; a plugin-only record has none and gets `now`.)

Replace `snapshot` with:

```python
    # -- for the page --
    def snapshot(self, since=0, now=None):
        """What the page polls: every live record, the events after `since`, and the newest plan limits."""
        now = self.clock() if now is None else now
        recs = self.records(now)
        with self.lock:
            events = [e for e in self.events if e["seq"] > since]
            seq = self.seq
        return {"now": now, "seq": seq, "events": events, "records": recs, "limits": self.reports.latest_limits()}
```

In `mallow/server.py`, in `_get`, replace the `/api/live` block with:

```python
            if path == "/api/live":
                try:
                    since = int((q.get("since") or ["0"])[0])
                except ValueError:
                    since = 0
                snap = app.watcher.snapshot(since)
                snap["notices"] = migrate.notices()
                return self._send(200, snap)
```

- [ ] **Step 4: Run the tests to see them pass**

Run: `python -m unittest discover -s tests -p test_live.py -v` and `python -m unittest discover -s tests -p test_server.py -v` and `python -m unittest discover -s tests -p test_malformed.py`
Expected: all `OK`. Then the whole suite: `python -m unittest discover -s tests`, expected `OK (skipped=2)`.

- [ ] **Step 5: Commit**

```bash
git add mallow/live.py mallow/server.py tests/test_live.py tests/test_server.py
git commit -m "Live records: first seen, state-change events, the page's snapshot

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Notifications decided by the app; the page's view; notices read once

**Files:**
- Modify: `mallow/notify.py` (`command` for Linux; new `Notifier`, `settings_file`, constants)
- Modify: `mallow/server.py` (`App`, `settings_state`, `_get`, `_post`)
- Modify: `mallow/cli.py` (new `build_app`; `main` uses it)
- Test: `tests/test_notify_shortcuts.py`, `tests/test_server.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: `Watcher.listeners` and the `state` events from Task 1; `paths.read_json`, `paths.write_json_atomic`, `paths.state_dir`.
- Produces:
  - `notify.Notifier(path=None, clock=time.time, send=None)` with `.enabled` (bool), `.set_enabled(on) -> bool` (saved to `~/.mallow/settings.json` as `{"notify": bool}`, merged with what is there), `.view(selected, foreground)`, `.handle(events)`, `.message(event) -> (title, body) | None`, `.selected`, `.foreground`.
  - `notify.VIEW_STALE_SECONDS = 30`, `notify.SESSION_GAP_SECONDS = 20`.
  - `App(watcher, history, reports, alerts, port=0, notifier=None)`; `App.notices() -> list`, `App.ack_notice(nid)`.
  - `GET /api/settings` adds `"notify": bool`; `POST /api/settings {"action": "notify", "enabled": bool}`; `POST /api/view {"selected": str | null, "foreground": bool}` -> `{"ok": true}`; `POST /api/notify` is gone (404).
  - `cli.build_app(root, port) -> App` (the watcher's listeners include `app.notifier.handle`).

- [ ] **Step 1: Write the failing tests**

In `tests/test_notify_shortcuts.py`, add `import json` at the top, change the Linux expectation to:

```python
        self.assertEqual(argv, ["/usr/bin/notify-send", "--app-name=Mallow", "--", "T", "B"])
```

and add:

```python
class Notifications(Sandbox):
    def setUp(self):
        super().setUp()
        self.t = [1000.0]
        self.sent = []
        self.n = notify.Notifier(clock=lambda: self.t[0], send=lambda title, body: self.sent.append((title, body)))

    def ev(self, sid, old, new, **kw):
        return {"type": "state", "session": sid, "from": old, "to": new, "project": "clip-hunter",
                "title": "Fix the retry", "waitReason": None, **kw}

    def test_off_by_default(self):
        self.assertFalse(self.n.enabled)
        self.n.handle([self.ev("s1", "working", "needs_ok")])
        self.assertEqual(self.sent, [])

    def test_needs_ok_for_another_session_while_the_window_is_in_front(self):
        self.n.set_enabled(True)
        self.n.view("s2", True)
        self.n.handle([self.ev("s1", "working", "needs_ok", waitReason="Bash wants approval")])
        self.assertEqual(self.sent, [("clip-hunter needs your OK", "Bash wants approval")])

    def test_the_selected_session_only_while_the_window_is_in_the_background(self):
        self.n.set_enabled(True)
        self.n.view("s1", True)
        self.n.handle([self.ev("s1", "working", "needs_ok")])
        self.assertEqual(self.sent, [])
        self.n.view("s1", False)
        self.n.handle([self.ev("s1", "working", "needs_ok")])
        self.assertEqual(self.sent, [("clip-hunter needs your OK", "Claude is waiting for your approval.")])

    def test_a_window_that_stopped_reporting_counts_as_in_the_background(self):
        self.n.set_enabled(True)
        self.n.view("s1", True)
        self.t[0] += notify.VIEW_STALE_SECONDS + 1
        self.n.handle([self.ev("s1", "working", "needs_ok")])
        self.assertEqual(len(self.sent), 1)

    def test_finishes_means_a_turn_ended(self):
        self.n.set_enabled(True)
        self.n.handle([self.ev("s1", "working", "your_turn")])
        self.assertEqual(self.sent, [("Your turn in clip-hunter", "Claude finished: Fix the retry")])
        self.n.handle([self.ev("s2", "idle", "your_turn"), self.ev("s3", None, "needs_ok"),
                       self.ev("s4", "your_turn", "idle"), {"type": "ended", "session": "s5", "project": "x"}])
        self.assertEqual(len(self.sent), 1)

    def test_one_per_session_every_20_seconds(self):
        self.n.set_enabled(True)
        self.n.handle([self.ev("s1", "working", "needs_ok")])
        self.t[0] += 5
        self.n.handle([self.ev("s1", "needs_ok", "your_turn")])
        self.assertEqual(len(self.sent), 1)
        self.t[0] += notify.SESSION_GAP_SECONDS
        self.n.handle([self.ev("s1", "your_turn", "needs_ok")])
        self.assertEqual(len(self.sent), 2)

    def test_the_switch_is_remembered(self):
        self.assertTrue(self.n.set_enabled(True))
        self.assertTrue(notify.Notifier().enabled)
        data = json.loads((self.home / ".mallow" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(data, {"notify": True})
```

In `tests/test_server.py`, add `from mallow.notify import Notifier` to the imports and add to class `Server`:

```python
    def test_the_page_says_what_it_shows(self):
        self.assertEqual(self.req("POST", "/api/view", {"selected": "s1", "foreground": True})[0], 200)
        self.assertEqual((self.app.notifier.selected, self.app.notifier.foreground), ("s1", True))
        self.req("POST", "/api/view", {"selected": 5, "foreground": "yes"})
        self.assertEqual((self.app.notifier.selected, self.app.notifier.foreground), (None, False))

    def test_the_notifications_switch(self):
        self.assertFalse(self.req("GET", "/api/settings")[1]["notify"])
        code, js, _ = self.req("POST", "/api/settings", {"action": "notify", "enabled": True})
        self.assertEqual((code, js["ok"], js["notify"]), (200, True, True))
        self.assertTrue(Notifier().enabled)

    def test_the_page_can_no_longer_ask_for_a_notification(self):
        self.assertEqual(self.req("POST", "/api/notify", {"title": "x"})[0], 404)

    def test_notices_are_read_once_until_one_is_acknowledged(self):
        calls = []

        def fake():
            calls.append(1)
            return [{"id": "trims-removal-1", "text": "hi"}]

        with mock.patch.object(server.migrate, "notices", side_effect=fake), \
                mock.patch.object(server.migrate, "ack") as ack:
            self.assertEqual(self.req("GET", "/api/live")[1]["notices"], [{"id": "trims-removal-1", "text": "hi"}])
            self.req("GET", "/api/live")
            self.assertEqual(len(calls), 1)
            self.assertEqual(self.req("POST", "/api/notices/ack", {"id": "trims-removal-1"})[0], 200)
            ack.assert_called_once_with("trims-removal-1")
            self.req("GET", "/api/live")
            self.assertEqual(len(calls), 2)
```

In `tests/test_cli.py`, add:

```python
class Wiring(Sandbox):
    def test_the_notifier_hears_the_watcher(self):
        app = cli.build_app(self.projects, 0)
        self.assertIn(app.notifier.handle, app.watcher.listeners)
        self.assertIs(app.watcher.reports, app.reports)
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `python -m unittest discover -s tests -p "test_notify_shortcuts.py" -v`, then the same for `test_server.py` and `test_cli.py`.
Expected: FAIL (`AttributeError: module 'mallow.notify' has no attribute 'Notifier'`, `AttributeError: 'App' object has no attribute 'notifier'`, `AttributeError: module 'mallow.cli' has no attribute 'build_app'`, the Linux argv lacks `--`).

- [ ] **Step 3: Implement `notify.py`**

Replace `mallow/notify.py` with:

```python
"""Desktop notifications (spec 6.4). The text never becomes part of a script: it travels as arguments or environment.

Notifier decides when: off by default, one switch, and only for sessions other than the selected one, or for any
session while the window is in the background. The app decides (not the page), so a minimised window whose page the
browser engine has throttled still gets them on time."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time

from . import paths

WIN_PS = (
    "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
    "$x = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
    "$n = $x.GetElementsByTagName('text'); $n.Item(0).AppendChild($x.CreateTextNode($env:MALLOW_T)) > $null; $n.Item(1).AppendChild($x.CreateTextNode($env:MALLOW_B)) > $null;"
    "$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
    "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($x))"
)
VIEW_STALE_SECONDS = 30      # a window that hasn't said what it shows for this long counts as in the background
SESSION_GAP_SECONDS = 20     # at most one notification per session this often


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
    return ([exe, "--app-name=Mallow", "--", title, body], {}) if exe else None   # "--": a title starting with "-" stays text


def notify(title, body) -> bool:
    cmd = command(title, body)
    if not cmd:
        return False
    argv, extra = cmd
    kw = {"creationflags": 0x08000000} if sys.platform.startswith("win") else {}   # no console window
    try:
        subprocess.Popen(argv, env={**os.environ, **extra}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
        return True
    except (OSError, ValueError):
        return False


def settings_file():
    return paths.state_dir() / "settings.json"


class Notifier:
    """Which state changes become a desktop notification (spec 6.4)."""

    def __init__(self, path=None, clock=time.time, send=None):
        self.path = path or settings_file()
        self.clock = clock
        self.send = send or notify
        self.lock = threading.Lock()
        self.selected = None           # the session the page shows
        self.foreground = False        # whether the window is in front
        self.view_at = None            # when the page last said so
        self.last_sent = {}            # session id -> when it was last notified
        data = paths.read_json(self.path, {})
        self.enabled = isinstance(data, dict) and data.get("notify") is True

    def set_enabled(self, on) -> bool:
        """Switch notifications on or off and remember it. False when the choice couldn't be saved."""
        with self.lock:
            self.enabled = bool(on)
            data = paths.read_json(self.path, {})
            data = data if isinstance(data, dict) else {}
            data["notify"] = self.enabled
            try:
                paths.write_json_atomic(self.path, data)
                return True
            except OSError:
                return False

    def view(self, selected, foreground) -> None:
        """What the page shows: the selected session, and whether the window is in front."""
        with self.lock:
            self.selected = selected if isinstance(selected, str) and selected else None
            self.foreground = foreground is True
            self.view_at = self.clock()

    def _in_front(self, now):
        return self.foreground and self.view_at is not None and now - self.view_at <= VIEW_STALE_SECONDS

    @staticmethod
    def message(ev):
        """(title, body) for a state event worth telling, else None. Never for a session's first appearance."""
        if ev.get("type") != "state" or ev.get("from") is None:
            return None
        project = ev.get("project") or "A session"
        if ev.get("to") == "needs_ok":
            return f"{project} needs your OK", ev.get("waitReason") or "Claude is waiting for your approval."
        if ev.get("to") == "your_turn" and ev.get("from") in ("working", "needs_ok"):
            title = ev.get("title") or ""
            return f"Your turn in {project}", (f"Claude finished: {title}" if title else "Claude finished.")
        return None

    def handle(self, events) -> None:
        """Called by the watcher after each scan with that scan's events."""
        now = self.clock()
        for ev in events:
            msg = self.message(ev)
            if not msg:
                continue
            sid = ev.get("session")
            with self.lock:
                if not self.enabled:
                    return
                if sid == self.selected and self._in_front(now):
                    continue
                if now - self.last_sent.get(sid, float("-inf")) < SESSION_GAP_SECONDS:
                    continue
                self.last_sent = {k: v for k, v in self.last_sent.items() if now - v < 3600}
                self.last_sent[sid] = now
            self.send(*msg)
```

- [ ] **Step 4: Implement the server and cli changes**

In `mallow/server.py`:

Change the imports to:

```python
from . import APP_VERSION, __version__, claude_settings, migrate, paths, shortcuts
from .notify import Notifier
from .plugin_state import MAX_BODY
```

Replace `class App` and `settings_state` with:

```python
class App:
    """Everything the handler serves from. cli.py builds the real one; tests build one in a temp folder."""

    def __init__(self, watcher, history, reports, alerts, port=0, notifier=None):
        self.watcher = watcher
        self.history = history
        self.reports = reports
        self.alerts = alerts
        self.port = port
        self.notifier = notifier or Notifier()
        self.last_request = time.time()
        self._notices = None

    def notices(self) -> list:
        """The one-time notices (migrations.json), read once and kept until one is acknowledged."""
        if self._notices is None:
            self._notices = migrate.notices()
        return [dict(n) for n in self._notices]

    def ack_notice(self, nid) -> None:
        migrate.ack(nid)
        self._notices = None

    def quit(self):
        threading.Timer(0.2, lambda: os._exit(0)).start()


def settings_state(app) -> dict:
    return {"switches": claude_settings.Switches().state(), "startup": shortcuts.startup_enabled(),
            "notify": app.notifier.enabled, "platform": sys.platform,
            "settingsPath": str(paths.claude_settings_path())}
```

In `_get`: change `snap["notices"] = migrate.notices()` to `snap["notices"] = app.notices()`, and `return self._send(200, settings_state())` to `return self._send(200, settings_state(app))`.

In `_post`, replace the `/api/settings` block through the `/api/notify` block (everything between `if path == "/api/settings":` and `if path == "/api/quit":`) with:

```python
            if path == "/api/settings":
                act = body.get("action")
                if act == "switch":
                    ok, msg = claude_settings.Switches().set(str(body.get("id")), body.get("enabled") is True)
                elif act == "startup":
                    ok, msg = shortcuts.set_startup(body.get("enabled") is True), ""
                elif act == "notify":
                    ok = app.notifier.set_enabled(body.get("enabled") is True)
                    msg = "" if ok else "Mallow couldn't save this choice, so it lasts only until he closes."
                else:
                    ok, msg = False, "unknown action"
                return self._send(200, {"ok": ok, "message": msg, **settings_state(app)})
            if path == "/api/view":
                sel = body.get("selected")
                app.notifier.view(sel[:80] if isinstance(sel, str) else None, body.get("foreground") is True)
                return self._send(200, {"ok": True})
            if path == "/api/ack":
                aid = str(body.get("id", ""))[:40]
                if aid:
                    app.alerts.dismiss(aid)
                return self._send(200, {"ok": True})
            if path == "/api/notices/ack":
                app.ack_notice(str(body.get("id", ""))[:60])
                return self._send(200, {"ok": True})
```

In `mallow/cli.py`, add `from .notify import Notifier` to the imports, add after `write_app_file`:

```python
def build_app(root, port):
    """The live parts wired together: alerts, plugin reports, the watcher (whose state changes reach the
    notifier), history and the notifier."""
    alerts, reports, notifier = AlertBook(), PluginReports(), Notifier()
    watcher = Watcher(root, alerts, reports)
    watcher.listeners.append(notifier.handle)
    return App(watcher, HistoryIndex(root), reports, alerts, port, notifier)
```

and in `main`, replace the five lines from `alerts, reports = AlertBook(), PluginReports()` to `app = App(watcher, history, reports, alerts, port)` with:

```python
    app = build_app(root, port)
    watcher, history = app.watcher, app.history
```

- [ ] **Step 5: Run the tests to see them pass**

Run: `python -m unittest discover -s tests -p "test_notify_shortcuts.py" -v`, `python -m unittest discover -s tests -p test_server.py -v`, `python -m unittest discover -s tests -p test_cli.py -v`, then `python -m unittest discover -s tests`.
Expected: each `OK`; the whole suite `OK (skipped=2)`.

- [ ] **Step 6: Commit**

```bash
git add mallow/notify.py mallow/server.py mallow/cli.py tests/test_notify_shortcuts.py tests/test_server.py tests/test_cli.py
git commit -m "Notifications decided by the app; the page's view; notices read once; notify-send --

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 3: The page's rules as a pure module (`logic.js`), and Node tests in the Python suite

**Files:**
- Create: `mallow/web/js/package.json`, `mallow/web/js/logic.js`
- Create: `tests/js/logic.test.mjs`, `tests/test_page_logic.py`

**Interfaces:**
- Consumes: the record fields from `/api/live` (`id, state, firstSeen, project, title, activity {kind,label}, waitReason, ctx, ctxWindow, ctxKnown, cacheExpires, cacheTtl, alerts, alertCount, subagents, estimated, at, model, branch`) and limits (`{kind, percent, resetsAt}`).
- Produces (all exported from `mallow/web/js/logic.js`):
  - constants `PRIORITY`, `ROOM_MAX` (6), `NOTES_MAX` (3), `FUR_COUNT` (6), `STATE_LABEL`.
  - text helpers `esc(s)`, `plural(n, one, many?)`, `cap(s)`, `baseName(path)`, `kTok(tokens)`.
  - ordering `byFirstSeen(a, b)`, `byPriority(a, b)`, `pickRoom(records, max?) -> ids`, `rowsView(records, roomIds) -> {shown, rest}`, `assignFurs(prev: Map, roomRecords, count?) -> Map`, `defaultSelection(records, current) -> id | null`.
  - text `summaryText(records)`, `summaryTone(records) -> 'needs_ok'|'your_turn'|'working'|'idle'`, `clockFmt(secs)`, `cacheLeft(rec, nowSec)`, `rowCacheTimer(rec, nowSec) -> string | null`, `ctxInfo(rec) -> {short, value, note, share, hot}`, `cacheInfo(rec, nowSec) -> {value, note, share, cold}`, `agoText(secs)`, `activityText(rec, nowSec, timeZone?)`, `timeText(ms, timeZone?)`, `resetText(iso, nowMs, timeZone?)`, `limitMeters(limits, nowMs, timeZone?) -> [{kind, name, pct, level, reset}]`, `rowLabel(rec, nowSec)`, `effectiveTheme(choice, date?)`.
  - `tests/test_page_logic.py`: `PageLogic.test_node_unit_tests_pass` (skips without Node) and `test_module_imports_resolve`.

- [ ] **Step 1: Write the failing tests**

Create `mallow/web/js/package.json`:

```json
{ "type": "module" }
```

Create `tests/js/logic.test.mjs`:

```js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  pickRoom, rowsView, assignFurs, defaultSelection, summaryText, summaryTone, clockFmt, cacheLeft, rowCacheTimer,
  ctxInfo, cacheInfo, activityText, timeText, resetText, limitMeters, rowLabel, effectiveTheme, esc, baseName, kTok,
  plural, cap,
} from '../../mallow/web/js/logic.js';

const rec = (id, state, firstSeen, extra = {}) => ({ id, state, firstSeen, project: `C:\\work\\${id}`, title: `Title ${id}`, ...extra });

test('the room takes needs-your-OK first, then your turn, working, idle; ties by first seen; at most 6', () => {
  const rs = [rec('a', 'idle', 1), rec('b', 'working', 2), rec('c', 'needs_ok', 9), rec('d', 'your_turn', 4),
    rec('e', 'working', 1), rec('f', 'idle', 0), rec('g', 'your_turn', 3), rec('h', 'needs_ok', 5)];
  assert.deepEqual(pickRoom(rs), ['h', 'c', 'g', 'd', 'e', 'b']);
  assert.deepEqual(pickRoom(rs.slice(0, 2)), ['b', 'a']);
});

test('rows are the room set in first-seen order; the rest wait behind Show N more', () => {
  const rs = [rec('a', 'idle', 1), rec('b', 'working', 2), rec('c', 'needs_ok', 9)];
  const v = rowsView(rs, ['c', 'b']);
  assert.deepEqual(v.shown.map((r) => r.id), ['b', 'c']);
  assert.deepEqual(v.rest.map((r) => r.id), ['a']);
});

test('a newcomer takes the first free fur, oldest first', () => {
  let furs = assignFurs(new Map(), [rec('b', 'working', 2), rec('a', 'idle', 1)]);
  assert.deepEqual([...furs].sort(), [['a', 0], ['b', 1]]);
  furs = assignFurs(furs, [rec('b', 'working', 2), rec('c', 'working', 3)]);   // a left: its fur is free again
  assert.deepEqual([...furs].sort(), [['b', 1], ['c', 0]]);
  furs = assignFurs(furs, [rec('b', 'working', 2), rec('c', 'working', 3), rec('d', 'idle', 4)]);
  assert.equal(furs.get('d'), 2);
});

test('a fur never changes while its session stays in the room', () => {
  const steps = [['a'], ['a', 'b'], ['b'], ['b', 'c', 'd'], ['a', 'b', 'c', 'd', 'e', 'f'], ['b', 'f']];
  let furs = new Map();
  let prev = new Set();
  for (const ids of steps) {
    const before = new Map(furs);
    furs = assignFurs(furs, ids.map((id) => rec(id, 'working', id.charCodeAt(0))));
    for (const id of ids) if (prev.has(id)) assert.equal(furs.get(id), before.get(id), id);
    assert.equal(new Set(furs.values()).size, ids.length);
    for (const f of furs.values()) assert.ok(f >= 0 && f < 6);
    prev = new Set(ids);
  }
});

test('the selection stays while its session lives, else goes to the one that needs the person most', () => {
  const rs = [rec('a', 'working', 1), rec('b', 'your_turn', 2)];
  assert.equal(defaultSelection(rs, 'a'), 'a');
  assert.equal(defaultSelection(rs, 'gone'), 'b');
  assert.equal(defaultSelection(rs, null), 'b');
  assert.equal(defaultSelection([], 'a'), null);
});

test('the summary line names the states in order of urgency', () => {
  assert.equal(summaryText([]), 'No sessions right now');
  assert.equal(summaryText([rec('a', 'working', 1), rec('b', 'working', 2), rec('c', 'needs_ok', 3)]), '1 needs your OK, 2 working');
  assert.equal(summaryText([rec('a', 'needs_ok', 1), rec('b', 'needs_ok', 2), rec('c', 'your_turn', 3), rec('d', 'idle', 4)]),
    '2 need your OK, 1 ready for you, 1 idle');
  assert.equal(summaryTone([rec('a', 'working', 1), rec('c', 'your_turn', 3)]), 'your_turn');
  assert.equal(summaryTone([]), 'idle');
});

test('clock times', () => {
  assert.equal(clockFmt(59), '0:59');
  assert.equal(clockFmt(252.9), '4:12');
  assert.equal(clockFmt(3725), '1:02:05');
  assert.equal(clockFmt(-5), '0:00');
});

test("the row shows the cache timer only on the person's turn, near the end of the cache", () => {
  const now = 1000;
  const r = (state, left, ttl) => rec('a', state, 1, { cacheExpires: now + left, cacheTtl: ttl });
  assert.equal(rowCacheTimer(r('your_turn', 240, 3600), now), '4:00');
  assert.equal(rowCacheTimer(r('your_turn', 360, 3600), now), null);
  assert.equal(rowCacheTimer(r('working', 240, 3600), now), null);
  assert.equal(rowCacheTimer(r('needs_ok', 240, 3600), now), null);
  assert.equal(rowCacheTimer(r('idle', 240, 3600), now), '4:00');   // a turn over 30 minutes old shows as idle
  assert.equal(rowCacheTimer(r('your_turn', 50, 300), now), '0:50');
  assert.equal(rowCacheTimer(r('your_turn', 90, 300), now), null);
  assert.equal(rowCacheTimer(r('your_turn', -5, 300), now), null);
  assert.equal(rowCacheTimer(rec('a', 'your_turn', 1), now), null);
  assert.equal(cacheLeft(rec('a', 'idle', 1), now), null);
});

test('context: a share of a known window, tokens only when the window is a guess', () => {
  const known = ctxInfo(rec('a', 'working', 1, { ctx: 340000, ctxWindow: 1000000, ctxKnown: true }));
  assert.equal(known.short, '34%');
  assert.equal(known.note, '340k of 1M tokens');
  assert.equal(known.hot, false);
  assert.equal(ctxInfo(rec('a', 'working', 1, { ctx: 170000, ctxWindow: 200000, ctxKnown: true })).hot, true);
  const guess = ctxInfo(rec('a', 'working', 1, { ctx: 120000, ctxWindow: 200000, ctxKnown: false }));
  assert.equal(guess.short, '120k');
  assert.equal(guess.share, 0);
  assert.equal(guess.note, 'Window size not known yet');
  assert.equal(ctxInfo(rec('a', 'working', 1, { ctx: 0 })).short, '');
});

test('the cache meter', () => {
  const now = 10000;
  const warm = cacheInfo(rec('a', 'your_turn', 1, { cacheExpires: now + 3130, cacheTtl: 3600 }), now);
  assert.equal(warm.value, '52:10');
  assert.equal(warm.cold, false);
  assert.ok(Math.abs(warm.share - 3130 / 3600) < 1e-9);
  assert.match(cacheInfo(rec('a', 'working', 1, { cacheExpires: now + 10, cacheTtl: 300 }), now).note, /warm while Claude works/);
  const cold = cacheInfo(rec('a', 'idle', 1, { cacheExpires: now - 720, cacheTtl: 300 }), now);
  assert.equal(cold.value, 'Cold');
  assert.match(cold.note, /^Expired 12 min ago\./);
  assert.equal(cacheInfo(rec('a', 'idle', 1), now).value, '-');
});

test('the activity line for each state', () => {
  assert.equal(activityText(rec('a', 'needs_ok', 1, { waitReason: 'Bash wants approval' }), 0), 'Bash wants approval');
  assert.equal(activityText(rec('a', 'needs_ok', 1), 0), 'Waiting for your OK');
  assert.equal(activityText(rec('a', 'working', 1, { activity: { kind: 'bash', label: 'run npm test' } }), 0), 'run npm test');
  assert.equal(activityText(rec('a', 'working', 1), 0), 'Thinking');
  assert.equal(activityText(rec('a', 'your_turn', 1), 0), 'Waiting for your reply');
  assert.equal(activityText(rec('a', 'idle', 1, { at: Date.UTC(2026, 11, 1, 15, 40) / 1000 }), 0, 'UTC'), 'Idle since 3:40 pm');
  assert.equal(cap('run npm test'), 'Run npm test');
});

test('times and limit resets read like a person wrote them', () => {
  assert.equal(timeText(Date.UTC(2026, 11, 1, 16, 10), 'UTC'), '4:10 pm');
  assert.equal(timeText(Date.UTC(2026, 11, 1, 9, 0), 'UTC'), '9 am');
  assert.equal(timeText(Date.UTC(2026, 11, 1, 0, 5), 'UTC'), '12:05 am');
  const now = Date.UTC(2026, 11, 1, 12, 0);   // a Tuesday
  assert.equal(resetText('2026-12-01T16:10:00Z', now, 'UTC'), '4:10 pm');
  assert.equal(resetText('2026-12-04T09:00:00Z', now, 'UTC'), 'Fri 9 am');
  assert.equal(resetText('not a date', now, 'UTC'), '');
});

test('plan-limit meters: 5-hour and weekly only, with a level and a reset time', () => {
  const now = Date.UTC(2026, 11, 1, 12, 0);
  const ms = limitMeters([
    { kind: 'seven_day', percent: 71.4, resetsAt: '2026-12-04T09:00:00Z' },
    { kind: 'five_hour', percent: 92.6, resetsAt: '2026-12-01T16:10:00Z' },
    { kind: 'seven_day_opus', percent: 5, resetsAt: null }], now, 'UTC');
  assert.deepEqual(ms, [
    { kind: 'five_hour', name: '5-hour', pct: 93, level: 'hot', reset: '4:10 pm' },
    { kind: 'seven_day', name: 'Week', pct: 71, level: 'mid', reset: 'Fri 9 am' }]);
  assert.deepEqual(limitMeters([], now), []);
  assert.equal(limitMeters([{ kind: 'five_hour', percent: 23 }], now)[0].level, 'ok');
});

test('a row reads as one sentence to a screen reader', () => {
  const r = rec('clip-hunter', 'needs_ok', 1, { waitReason: 'Bash wants approval', ctx: 340000, ctxWindow: 1000000,
    ctxKnown: true, alertCount: 2, subagents: [{}], estimated: false });
  assert.equal(rowLabel(r, 0), 'clip-hunter, Needs your OK, Bash wants approval, context 34%, 2 notes, 1 subagent');
});

test('Auto is Day from 7 am to 7 pm', () => {
  assert.equal(effectiveTheme('auto', new Date(2026, 11, 1, 6, 59)), 'night');
  assert.equal(effectiveTheme('auto', new Date(2026, 11, 1, 7, 0)), 'day');
  assert.equal(effectiveTheme('auto', new Date(2026, 11, 1, 19, 0)), 'night');
  assert.equal(effectiveTheme('knight', new Date(2026, 11, 1, 3, 0)), 'knight');
  assert.equal(effectiveTheme('nonsense', new Date(2026, 11, 1, 12, 0)), 'day');
});

test('small text helpers', () => {
  assert.equal(esc('<a href="x">&\'</a>'), '&lt;a href=&quot;x&quot;&gt;&amp;&#39;&lt;/a&gt;');
  assert.equal(baseName('C:\\work\\clip-hunter\\'), 'clip-hunter');
  assert.equal(baseName('/home/me/app'), 'app');
  assert.equal(baseName(''), '');
  assert.equal(kTok(999), '999');
  assert.equal(kTok(120000), '120k');
  assert.equal(kTok(1000000), '1M');
  assert.equal(kTok(1500000), '1.5M');
  assert.equal(plural(1, 'note'), '1 note');
  assert.equal(plural(3, 'note'), '3 notes');
});
```

Create `tests/test_page_logic.py`:

```python
"""The page's pure JavaScript (mallow/web/js) is tested with Node's own test runner; this runs it with the rest,
and checks that the page's modules import only files that exist."""
import re
import shutil
import subprocess
import unittest

from helpers import ROOT

WEB = ROOT / "mallow" / "web"


class PageLogic(unittest.TestCase):
    def test_node_unit_tests_pass(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is not installed")
        files = sorted(str(p) for p in (ROOT / "tests" / "js").glob("*.test.mjs"))
        self.assertTrue(files)
        r = subprocess.run([node, "--test", *files], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout[-4000:] + r.stderr[-2000:])

    def test_module_imports_resolve(self):
        for js in sorted((WEB / "js").glob("*.js")):
            text = js.read_text(encoding="utf-8")
            for spec in re.findall(r"""^\s*import\b[^'"]*['"](\.[^'"]+)['"]""", text, re.M):
                self.assertTrue((js.parent / spec).resolve().is_file(), f"{js.name} imports {spec}")
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `node --test "tests/js/*.test.mjs"`
Expected: FAIL with `Cannot find module ... mallow/web/js/logic.js`.

- [ ] **Step 3: Implement `logic.js`**

Create `mallow/web/js/logic.js`:

```js
/* The window's rules and words, with no DOM: which sessions get a place in the room, furs, rows, selection,
   the summary line, timers, meters and labels (spec 6.1 to 6.3). Tested under Node (tests/js). */

export const PRIORITY = { needs_ok: 0, your_turn: 1, working: 2, idle: 3 };
export const ROOM_MAX = 6;          // hamsters in the room (spec 6.2)
export const NOTES_MAX = 3;         // notes in the detail (spec 6.3)
export const FUR_COUNT = 6;         // Mallow's own fur, then five tints
export const STATE_LABEL = { working: 'Working', needs_ok: 'Needs your OK', your_turn: 'Your turn', idle: 'Idle' };

const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ESC[c]);
export const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
export const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);

export function baseName(p) {
  const parts = String(p || '').split(/[\\/]/).filter(Boolean);
  return parts.length ? parts[parts.length - 1] : '';
}

export function kTok(t) {
  if (t >= 1e6) return `${+(t / 1e6).toFixed(1)}M`;
  if (t >= 1000) return `${Math.round(t / 1000)}k`;
  return String(Math.round(t || 0));
}

export function byFirstSeen(a, b) {
  return (a.firstSeen ?? 0) - (b.firstSeen ?? 0) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
}

export function byPriority(a, b) {
  return (PRIORITY[a.state] ?? 9) - (PRIORITY[b.state] ?? 9) || byFirstSeen(a, b);
}

/** Ids of the sessions that get a hamster: needs your OK, then your turn, working, idle; ties by first seen. */
export function pickRoom(records, max = ROOM_MAX) {
  return [...records].sort(byPriority).slice(0, max).map((r) => r.id);
}

/** Rows: the sessions in the room, in the order they were first seen; the rest wait behind "Show N more". */
export function rowsView(records, roomIds) {
  const inRoom = new Set(roomIds);
  const ordered = [...records].sort(byFirstSeen);
  return { shown: ordered.filter((r) => inRoom.has(r.id)), rest: ordered.filter((r) => !inRoom.has(r.id)) };
}

/** Furs for the hamsters in the room. A hamster keeps its fur while it stays; a newcomer takes the first fur
    nobody wears, oldest session first. Maps session id -> fur index (0 = Mallow's own). */
export function assignFurs(prev, roomRecords, count = FUR_COUNT) {
  const next = new Map();
  for (const r of roomRecords) if (prev.has(r.id)) next.set(r.id, prev.get(r.id));
  const used = new Set(next.values());
  for (const r of [...roomRecords].sort(byFirstSeen)) {
    if (next.has(r.id)) continue;
    let fur = 0;
    while (used.has(fur)) fur += 1;
    if (fur >= count) continue;
    next.set(r.id, fur);
    used.add(fur);
  }
  return next;
}

/** Keep the selection while that session lives; otherwise the session that most needs the person. */
export function defaultSelection(records, current) {
  if (current && records.some((r) => r.id === current)) return current;
  const top = [...records].sort(byPriority)[0];
  return top ? top.id : null;
}

/** The top bar's one line, most urgent first: "1 needs your OK, 2 working, 1 ready for you". */
export function summaryText(records) {
  const n = { needs_ok: 0, your_turn: 0, working: 0, idle: 0 };
  for (const r of records) if (r.state in n) n[r.state] += 1;
  const parts = [];
  if (n.needs_ok) parts.push(`${n.needs_ok} ${n.needs_ok === 1 ? 'needs' : 'need'} your OK`);
  if (n.your_turn) parts.push(`${n.your_turn} ready for you`);
  if (n.working) parts.push(`${n.working} working`);
  if (n.idle) parts.push(`${n.idle} idle`);
  return parts.length ? parts.join(', ') : 'No sessions right now';
}

export function summaryTone(records) {
  for (const s of ['needs_ok', 'your_turn', 'working']) if (records.some((r) => r.state === s)) return s;
  return 'idle';
}

/** m:ss, or h:mm:ss from an hour up. */
export function clockFmt(secs) {
  const s = Math.max(0, Math.floor(secs));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), ss = String(s % 60).padStart(2, '0');
  return h ? `${h}:${String(m).padStart(2, '0')}:${ss}` : `${m}:${ss}`;
}

/** Seconds of cache left (negative once cold), or null when not known. */
export function cacheLeft(rec, nowSec) {
  return rec && rec.cacheExpires ? rec.cacheExpires - nowSec : null;
}

/** The row's cache timer (spec 6.3): only on the person's turn, and only in the last 5 minutes of a 1-hour
    cache or the last minute of a 5-minute one. A turn that ended over 30 minutes ago shows as idle (spec 5.2)
    but is still the person's turn, so idle counts too: otherwise a 1-hour cache could never show its last 5. */
export function rowCacheTimer(rec, nowSec) {
  if (!rec || (rec.state !== 'your_turn' && rec.state !== 'idle')) return null;
  const left = cacheLeft(rec, nowSec);
  if (left === null || left <= 0) return null;
  const lead = (rec.cacheTtl || 300) > 600 ? 300 : 60;
  return left <= lead ? clockFmt(left) : null;
}

/** Context: a share of the window when the window is known, otherwise only the tokens. */
export function ctxInfo(rec) {
  const tokens = rec.ctx || 0, win = rec.ctxWindow || 0;
  if (!tokens) return { short: '', value: '-', note: 'Nothing sent yet', share: 0, hot: false };
  if (rec.ctxKnown && win) {
    const share = Math.min(1, tokens / win), pct = `${Math.round(share * 100)}%`;
    return { short: pct, value: pct, note: `${kTok(tokens)} of ${kTok(win)} tokens`, share, hot: share >= 0.8 };
  }
  return { short: kTok(tokens), value: kTok(tokens), note: 'Window size not known yet', share: 0, hot: false };
}

export function agoText(secs) {
  const m = secs / 60, h = m / 60, d = h / 24;
  if (m < 1) return 'just now';
  if (m < 60) return `${Math.round(m)} min ago`;
  if (h < 24) return `${Math.round(h)} h ago`;
  return `${plural(Math.round(d), 'day')} ago`;
}

/** The detail's cache tile. */
export function cacheInfo(rec, nowSec) {
  const left = cacheLeft(rec, nowSec);
  if (left === null) return { value: '-', note: 'No cache yet', share: 0, cold: false };
  if (left > 0) {
    const busy = rec.state === 'working' || rec.state === 'needs_ok';
    return { value: clockFmt(left), note: busy ? 'Kept warm while Claude works' : 'Reply before it runs out to keep the next message cheap',
      share: Math.min(1, left / (rec.cacheTtl || 300)), cold: false };
  }
  return { value: 'Cold', note: `Expired ${agoText(-left)}. The next message re-sends the conversation at full price.`, share: 0, cold: true };
}

function dateParts(ms, timeZone, opts) {
  const out = {};
  for (const p of new Intl.DateTimeFormat('en-US', { timeZone, ...opts }).formatToParts(new Date(ms))) out[p.type] = p.value;
  return out;
}

/** "4:10 pm", "9 am". */
export function timeText(ms, timeZone) {
  const p = dateParts(ms, timeZone, { hour: 'numeric', minute: '2-digit', hourCycle: 'h12' });
  return `${p.hour}${p.minute === '00' ? '' : `:${p.minute}`} ${String(p.dayPeriod || '').toLowerCase()}`;
}

/** When a limit resets: "4:10 pm" today, "Fri 9 am" on another day. */
export function resetText(iso, nowMs, timeZone) {
  const t = Date.parse(iso);
  if (!Number.isFinite(t)) return '';
  const day = (ms) => { const p = dateParts(ms, timeZone, { year: 'numeric', month: '2-digit', day: '2-digit' }); return `${p.year}-${p.month}-${p.day}`; };
  const time = timeText(t, timeZone);
  return day(t) === day(nowMs) ? time : `${dateParts(t, timeZone, { weekday: 'short' }).weekday} ${time}`;
}

/** What the session is doing, in one line. */
export function activityText(rec, nowSec, timeZone) {
  if (rec.state === 'needs_ok') return rec.waitReason || 'Waiting for your OK';
  if (rec.state === 'working') return rec.activity && rec.activity.label ? rec.activity.label : 'Thinking';
  if (rec.state === 'your_turn') return 'Waiting for your reply';
  return rec.at ? `Idle since ${timeText(rec.at * 1000, timeZone)}` : 'Idle';
}

const LIMIT_NAMES = { five_hour: '5-hour', seven_day: 'Week' };

/** The top bar's plan-limit meters: 5-hour then weekly; [] hides them (no plugin has reported). */
export function limitMeters(limits, nowMs, timeZone) {
  const out = [];
  for (const kind of ['five_hour', 'seven_day']) {
    const l = (limits || []).find((x) => x.kind === kind);
    if (!l) continue;
    const pct = Math.max(0, Math.min(100, Math.round(l.percent)));
    out.push({ kind, name: LIMIT_NAMES[kind], pct, level: pct >= 90 ? 'hot' : pct >= 70 ? 'mid' : 'ok',
      reset: l.resetsAt ? resetText(l.resetsAt, nowMs, timeZone) : '' });
  }
  return out;
}

/** A row as one sentence for screen readers. */
export function rowLabel(rec, nowSec) {
  const bits = [baseName(rec.project) || 'Session', STATE_LABEL[rec.state] || 'Idle', activityText(rec, nowSec)];
  const ctx = ctxInfo(rec).short;
  if (ctx) bits.push(`context ${ctx}`);
  const timer = rowCacheTimer(rec, nowSec);
  if (timer) bits.push(`cache cools in ${timer}`);
  if (rec.alertCount) bits.push(plural(rec.alertCount, 'note'));
  const subs = (rec.subagents || []).length;
  if (subs) bits.push(plural(subs, 'subagent'));
  if (rec.estimated) bits.push('estimated');
  return bits.join(', ');
}

/** Day, Night or Knight as chosen; Auto (or anything unknown) is Day from 7 am to 7 pm. */
export function effectiveTheme(choice, date = new Date()) {
  if (choice === 'day' || choice === 'night' || choice === 'knight') return choice;
  const h = date.getHours();
  return h >= 7 && h < 19 ? 'day' : 'night';
}
```

- [ ] **Step 4: Run the tests to see them pass**

Run: `node --test "tests/js/*.test.mjs"` then `python -m unittest discover -s tests -p test_page_logic.py -v`
Expected: Node prints `ℹ fail 0`; Python `OK`.

- [ ] **Step 5: Commit**

```bash
git add mallow/web/js/package.json mallow/web/js/logic.js tests/js/logic.test.mjs tests/test_page_logic.py
git commit -m "Page rules as a pure module, tested with Node inside the Python suite

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Furs, the room layout, and the art as modules

**Files:**
- Create: `mallow/web/js/art.js` (from `mallow/web/art.js`), `mallow/web/js/rooms.js` (from `mallow/web/rooms.js`), `mallow/web/js/furs.js`, `mallow/web/js/layout.js`
- Create: `tests/js/furs.test.mjs`, `tests/js/layout.test.mjs`
- The 1.0 files `mallow/web/art.js` and `mallow/web/rooms.js` stay until Task 6 (the 1.0 page still loads them).

**Interfaces:**
- Consumes: `byFirstSeen` from `logic.js` (Task 3); `sprites/sprites.json`.
- Produces:
  - `art.js`: `INK`, `SPR` (live binding, filled by `loadSprites()`), `loadSprites()`, `WORLD`, `kFor(kind)`, `HAT_SPRITE`, `GEAR_SPRITE`, `mallowPose(look, cls, frame, blink, knight)`, `babyPose(look, cls, frame)`, `hasOwnHelmet(name)`, `characterMarkup(name, {k, faceRight, wear, shadow, ref, filter})` (`filter` = an SVG filter id applied to the body image only), `propMarkup(name, height, extraClass?)`, `propWidth(name, height)`, `ICONS` (adds `note` and `timer`), `icon(kind, size?, color?)`.
  - `rooms.js`: `SCENE_H`, `LAYOUT`, `layoutFor(theme)`, `wheelGeom()`, `roomMarkup(theme)`, `floorShadow(w)`, `wheelMarkup(theme)`.
  - `furs.js`: `FURS` (6 entries `{id, name, tint}`), `filterId(fur) -> 'fur-sky' | null`, `tableValues(tint) -> [r, g, b]` (strings of 11 numbers), `furFilterDefs() -> string`, `portraitMarkup(fur, size?) -> string`.
  - `layout.js`: `BABIES_SHOWN` (3), `WHEEL_RUNNERS` (2), `WHEEL_ANGLES`, `WHEEL_SIZE`, `SPOTS`, `roomLayout(hamsters, theme) -> Map id -> {pose, inWheel, slot, x, y, rot, size, flip}` (`pose` one of `wheel run fight sign wave sleep`), `spread(wants, gap, lo, hi) -> xs`, `babySpots(where, count, x, theme) -> [{x, y}]`, `visibleTags(hamsters, selectedId, roomPx, hoveredId?) -> Set`.

- [ ] **Step 1: Write the failing tests**

Create `tests/js/furs.test.mjs`:

```js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { FURS, filterId, tableValues, furFilterDefs, portraitMarkup } from '../../mallow/web/js/furs.js';

test("six furs: Mallow's own, then five tints", () => {
  assert.equal(FURS.length, 6);
  assert.equal(FURS[0].tint, null);
  assert.deepEqual(FURS.map((f) => f.id), ['mallow', 'sky', 'rose', 'mint', 'lavender', 'cocoa']);
  assert.equal(filterId(0), null);
  assert.equal(filterId(1), 'fur-sky');
  assert.equal(filterId(9), null);
  assert.equal(filterId(undefined), null);
});

test('a tint keeps white white and maps the fur and the outline to its own colours', () => {
  const [r, g, b] = tableValues(FURS[1].tint).map((s) => s.split(' ').map(Number));
  for (const ch of [r, g, b]) { assert.equal(ch.length, 11); assert.equal(ch[10], 1); }
  assert.deepEqual([r[8], g[8], b[8]], [0.612, 0.784, 0.925]);   // luminance 0.8, Mallow's fur: #9CC8EC
  assert.deepEqual([r[2], g[2], b[2]], [0.141, 0.251, 0.369]);   // luminance 0.2, the outline: #24405E
});

test('filter markup: one sRGB filter per tint, none for Mallow', () => {
  const defs = furFilterDefs();
  assert.equal((defs.match(/<filter /g) || []).length, 5);
  assert.equal((defs.match(/color-interpolation-filters="sRGB"/g) || []).length, 5);
  assert.ok(defs.includes('id="fur-cocoa"'));
  assert.ok(!defs.includes('fur-mallow'));
});

test('portraits wear their fur; a session outside the room gets an empty frame', () => {
  assert.match(portraitMarkup(2), /filter="url\(#fur-rose\)"/);
  assert.doesNotMatch(portraitMarkup(0), /filter=/);
  assert.match(portraitMarkup(undefined), /class="portrait none"/);
  assert.match(portraitMarkup(1, 'lg'), /class="portrait lg"/);
});
```

Create `tests/js/layout.test.mjs`:

```js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { roomLayout, spread, babySpots, visibleTags, SPOTS, BABIES_SHOWN } from '../../mallow/web/js/layout.js';

const h = (id, state, firstSeen) => ({ id, state, firstSeen });

test('the wheel holds two runners; more working hamsters run on the floor beside it', () => {
  const p = roomLayout([h('a', 'working', 1), h('b', 'working', 2), h('c', 'working', 3), h('d', 'working', 4)], 'day');
  assert.deepEqual(['a', 'b', 'c', 'd'].map((id) => p.get(id).pose), ['wheel', 'wheel', 'run', 'run']);
  assert.deepEqual([p.get('a').slot, p.get('b').slot], [0, 1]);
  assert.ok(p.get('a').inWheel && !p.get('c').inWheel);
  assert.ok(p.get('c').x < 700 && p.get('d').x < 700, 'beside the wheel');
});

test('poses follow the state', () => {
  const p = roomLayout([h('a', 'needs_ok', 1), h('b', 'your_turn', 2), h('c', 'idle', 3)], 'night');
  assert.deepEqual(['a', 'b', 'c'].map((id) => p.get(id).pose), ['sign', 'wave', 'sleep']);
  assert.ok(p.get('b').x > p.get('a').x, 'your turn waits by the door, on the right');
});

test('in Knight everyone working fights the dragon and nobody is in a wheel', () => {
  const p = roomLayout([h('a', 'working', 1), h('b', 'working', 2), h('c', 'working', 3)], 'knight');
  for (const id of ['a', 'b', 'c']) { assert.equal(p.get(id).pose, 'fight'); assert.equal(p.get(id).inWheel, false); }
});

test('six hamsters never stand on each other and stay inside the room', () => {
  const states = ['needs_ok', 'your_turn', 'working', 'idle'];
  for (const theme of ['day', 'knight']) {
    const S = theme === 'knight' ? SPOTS.knight : SPOTS.home;
    for (let mask = 0; mask < 4 ** 6; mask += 37) {
      const hs = Array.from({ length: 6 }, (_, i) => h(`s${i}`, states[Math.floor(mask / 4 ** i) % 4], i));
      const p = roomLayout(hs, theme);
      const floor = [...p.values()].filter((q) => !q.inWheel).map((q) => q.x).sort((x, y) => x - y);
      for (let i = 1; i < floor.length; i++) assert.ok(floor[i] - floor[i - 1] >= S.gap * 0.84 - 0.5, `${theme} ${mask}`);
      for (const x of floor) assert.ok(x >= S.lo && x <= S.hi, `${theme} ${mask} x=${x}`);
      assert.ok([...p.values()].filter((q) => q.inWheel).length <= 2);
    }
  }
});

test('the layout depends on the sessions, not the order they arrive in', () => {
  const hs = [h('a', 'working', 3), h('b', 'needs_ok', 1), h('c', 'working', 2), h('d', 'idle', 5)];
  assert.deepEqual([...roomLayout(hs, 'day')].sort(), [...roomLayout([...hs].reverse(), 'day')].sort());
});

test('hamsters get smaller as the room fills', () => {
  const sizes = (n) => [...roomLayout(Array.from({ length: n }, (_, i) => h(`s${i}`, 'idle', i)), 'day').values()]
    .map((q) => q.size / (q.y === SPOTS.home.back ? 0.94 : 1));
  assert.ok(sizes(3).every((s) => s === 1));
  assert.ok(sizes(6).every((s) => Math.abs(s - 0.84) < 1e-9));
});

test('spread keeps the order, the gap and the bounds', () => {
  assert.deepEqual(spread([500, 500, 500], 80, 0, 1000), [500, 580, 660]);
  assert.deepEqual(spread([990, 995], 80, 0, 1000), [920, 1000]);
  assert.deepEqual(spread([10, 20, 30, 40], 100, 0, 150), [0, 50, 100, 150]);   // too tight: the gap shrinks to fit
  assert.deepEqual(spread([300, 100], 80, 0, 1000), [300, 100]);                 // answers in the order given
  assert.deepEqual(spread([], 80, 0, 100), []);
});

test('babies: at most 3; beside their hamster toward the middle, or in front of the wheel by slot', () => {
  const floorPlace = { inWheel: false, slot: 0, size: 1, y: 376 };
  const near = babySpots(floorPlace, 5, 430, 'day');
  assert.equal(near.length, BABIES_SHOWN);
  assert.ok(near.every((s) => s.x > 430));
  assert.ok(babySpots(floorPlace, 2, 800, 'day').every((s) => s.x < 800));
  const w0 = babySpots({ inWheel: true, slot: 0, size: 0.7, y: 0 }, 3, 0, 'day');
  const w1 = babySpots({ inWheel: true, slot: 1, size: 0.7, y: 0 }, 3, 0, 'day');
  assert.ok(Math.max(...w0.map((s) => s.x)) < Math.min(...w1.map((s) => s.x)));
});

test('name tags: everyone in a wide room; selected, needs-your-OK and hovered in a narrow one', () => {
  const hs = [h('a', 'working', 1), h('b', 'needs_ok', 2), h('c', 'idle', 3)];
  assert.deepEqual([...visibleTags(hs, 'c', 900)].sort(), ['a', 'b', 'c']);
  assert.deepEqual([...visibleTags(hs, 'c', 400)].sort(), ['b', 'c']);
  assert.deepEqual([...visibleTags(hs, 'c', 400, 'a')].sort(), ['a', 'b', 'c']);
});
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `node --test "tests/js/*.test.mjs"`
Expected: FAIL with `Cannot find module ... furs.js` and `... layout.js` (logic tests still pass).

- [ ] **Step 3: Create `art.js` and `rooms.js` as modules**

Create `mallow/web/js/art.js`:

```js
/* Mallow artwork: hand-made sprites (web/sprites) placed in an SVG scene.
   sprites.json holds each sprite's pixel size and measured anchors:
   headX / headW = where the head sits and how wide it is, facing = which way it looks. */

export const INK = '#5A3424';
export let SPR = {};                                   // filled from sprites/sprites.json by loadSprites()

export async function loadSprites() {
  const r = await fetch('sprites/sprites.json');
  if (!r.ok) throw new Error(`sprites.json: ${r.status}`);
  SPR = await r.json();
  // warm the image cache so the first pose changes don't flash
  for (const name of Object.keys(SPR)) if (!name.startsWith('room-')) { const i = new Image(); i.src = `sprites/${name}.png`; }
}

/* world height (scene units) of each kind of character, measured on a reference pose */
export const WORLD = { mallow: 118, baby: 64, dragon: 212 };
export function kFor(kind) {
  const ref = kind === 'mallow' ? 'm-idle' : kind === 'baby' ? 'b-ginger-idle' : 'd-awake';
  return WORLD[kind] / SPR[ref].h;
}

/* where hats and gear sit. w = width as a share of head width; dy = share of the sprite's height
   from the top to the item's bottom edge (head items) or center (eye and neck items); dx = sideways nudge */
const WEAR = {
  'h-party': { w: 0.40, dy: 0.17 }, 'h-crown': { w: 0.50, dy: 0.15 }, 'h-flowers': { w: 0.84, dy: 0.17 },
  'h-bow': { w: 0.36, dy: 0.16, dx: 0.30 }, 'h-beanie': { w: 0.86, dy: 0.30 }, 'h-chef': { w: 0.60, dy: 0.18 },
  'h-helmet': { w: 1.06, dy: 0.40 },
  'g-explorer': { w: 1.02, dy: 0.25 }, 'g-hardhat': { w: 0.84, dy: 0.25 }, 'g-cap': { w: 0.84, dy: 0.24 },
  'g-guard': { w: 0.92, dy: 0.40 }, 'g-knight': { w: 0.9, dy: 0.40 },
  'g-goggles': { w: 0.80, dy: 0.45, eyes: true }, 'g-glasses': { w: 0.78, dy: 0.46, eyes: true },
  'g-scarf': { w: 0.80, dy: 0.66, neck: true }, 'g-bandana': { w: 0.56, dy: 0.70, neck: true },
  // side views (running): drawn facing left like the runners, so they flip with the body
  'gs-explorer': { w: 0.94, dy: 0.31 }, 'gs-hardhat': { w: 0.84, dy: 0.30 }, 'gs-cap': { w: 0.9, dy: 0.29, dx: -0.08 },
  'gs-guard': { w: 0.9, dy: 0.46 }, 'gs-knight': { w: 0.9, dy: 0.47 },
  'gs-goggles': { w: 0.44, dy: 0.50, eyes: true, ex: 0.04 }, 'gs-glasses': { w: 0.44, dy: 0.51, eyes: true, ex: 0.04 },
};
/* head center as a share of sprite width, where the measured value is pulled off by a sword or a side view */
const HEAD_FIX = { 'k-swing': 0.57, 'k-victory': 0.57 };
/* side views: the crown of the head sits this far from the body's anchor, as a share of head width
   (negative = toward the face). Mallow's body is longer than a baby's, so his head is nearer the middle. */
const SIDE_HEAD = { m: -0.06, b: -0.2 };
export const HAT_SPRITE = { party: 'h-party', crown: 'h-crown', flowers: 'h-flowers', bow: 'h-bow', beanie: 'h-beanie', chef: 'h-chef', helmet: 'h-helmet' };
export const GEAR_SPRITE = { explore: 'g-explorer', plan: 'g-hardhat', test: 'g-goggles', review: 'g-glasses', docs: 'g-glasses', dev: 'g-cap', security: 'g-guard', knight: 'g-knight' };
const SIDE_GEAR = { 'g-explorer': 'gs-explorer', 'g-hardhat': 'gs-hardhat', 'g-cap': 'gs-cap', 'g-guard': 'gs-guard', 'g-knight': 'gs-knight', 'g-goggles': 'gs-goggles', 'g-glasses': 'gs-glasses' };

/* Four-frame cycles from the second art round, with the older two-frame poses as a fallback. */
function cycle(prefix, frame, old) {
  const name = prefix + ((frame % 4) + 1);
  return SPR[name] ? name : old[frame % old.length];
}

/* Which picture to show for a hamster right now. */
export function mallowPose(look, cls, frame, blink, knight) {
  if (cls === 'sleep' || look.face === 'sleep') return 'm-sleep';
  if (cls === 'walk') return cycle('m-walk', frame, ['m-walk1', 'm-walk2']);
  if (cls === 'run') return cycle('m-run', frame, ['m-run1', 'm-run2']);
  if (knight) {
    if (cls === 'fight') return cycle('k-swing', frame, ['k-swing', 'k-ready']);
    if (cls === 'cheer' || look.face === 'cheer') return 'k-victory';
    if (look.item === 'sword' && cls === 'groom') return 'k-polish';
    if (cls === 'idle' && !look.item && look.face === 'normal') return blink ? 'm-blink' : 'k-ready';
  }
  if (cls === 'wave') return 'm-wave';
  if (cls === 'cheer') return 'm-cheer';
  if (cls === 'dance') return 'm-dance';
  if (cls === 'stretch') return 'm-stretch';
  if (cls === 'chew' || look.item === 'seed') return 'm-eat';
  if (cls === 'alertpose' || look.item === 'sign') return 'm-alert';
  if (look.item === 'mug') return 'm-sip';
  if (look.item === 'book') return 'm-read';
  if (look.face === 'worried') return 'm-worried';
  if (look.face === 'happy' || look.face === 'cheer') return 'm-blink';
  return blink ? 'm-blink' : 'm-idle';
}

export function babyPose(look, cls, frame = 0) {
  const f = look.fur || 'ginger';
  if (cls === 'run' || cls === 'walk') return cycle(`b-${f}-run`, frame, [`b-${f}-run`]);
  if (cls.startsWith('wave')) return `b-${f}-wave`;
  if (cls === 'fight') return `b-${f}-sword`;
  return `b-${f}-idle`;
}

/* poses that already have their gear drawn in */
export function hasOwnHelmet(name) { return /^k-swing\d$/.test(name); }

/* the x of the body's fixed point inside a sprite (sequence frames carry one; others use the middle) */
function anchorOf(spr) { return spr.anchorX != null ? spr.anchorX : spr.w / 2; }

/* An overlay (hat or gear) drawn on a sprite, in the sprite's own local box. */
function wearMarkup(item, spr, k, w, h, ref, name) {
  const sideView = spr.facing === 'left' && spr.anchorX != null;     // a running or walking frame
  const side = sideView && SIDE_GEAR[item] && SPR[SIDE_GEAR[item]];
  if (side) item = SIDE_GEAR[item];
  const meta = SPR[item], p = WEAR[item];
  if (!meta || !p) return '';
  if (p.eyes && !side && spr.facing !== 'front') return '';    // front glasses only make sense on a front-facing face
  // size and height come from the character's reference pose, so raised arms or a sign don't stretch the hat
  const headW = ref ? ref.headW : spr.headW, refH = (ref ? ref.h : spr.h) * k;
  const iw = headW * k * p.w, ih = iw * meta.h / meta.w;
  const ax = anchorOf(spr);
  let cx;
  if (sideView) cx = ((SIDE_HEAD[name[0]] ?? -0.15) + (p.dx || 0) + (p.ex || 0)) * headW * k;
  else {
    const fix = HEAD_FIX[name] || HEAD_FIX[name.replace(/\d$/, '')];
    const headX = fix ? fix * spr.w : spr.headX;
    cx = (headX - ax) * k + (p.dx || 0) * headW * k;
  }
  if (p.neck) cx = 0;
  const top = -spr.h * k;                     // the sprite's own top, since a running or sitting body is lower than standing
  const hh = sideView ? spr.h * k : refH;
  const y = p.eyes || p.neck ? top + p.dy * hh - ih / 2 : top + p.dy * hh - ih;
  return `<image href="sprites/${item}.png" x="${(cx - iw / 2).toFixed(1)}" y="${y.toFixed(1)}" width="${iw.toFixed(1)}" height="${ih.toFixed(1)}"/>`;
}

/* Full markup for a character standing with its feet at (0, 0). opts.filter: an SVG filter id for the body
   only (a fur tint); the shadow, hats and gear keep their own colours. */
export function characterMarkup(name, opts) {
  const spr = SPR[name];
  if (!spr) return '';
  const k = opts.k;
  const w = spr.w * k, h = spr.h * k, ax = anchorOf(spr) * k;
  const facing = spr.facing;
  const mirror = (facing === 'left' && opts.faceRight) || (facing === 'right' && !opts.faceRight);
  const bodyW = Math.min(w, (spr.headW || spr.w) * k * 1.05);
  const filter = opts.filter ? ` filter="url(#${opts.filter})"` : '';
  let s = opts.shadow === false ? '' : `<ellipse class="shadow" cx="0" cy="-1" rx="${(bodyW * 0.36).toFixed(1)}" ry="${Math.max(3, bodyW * 0.06).toFixed(1)}"/>`;
  s += `<g class="spr"><g${mirror ? ' transform="scale(-1 1)"' : ''}>`;
  s += `<image href="sprites/${name}.png" x="${(-ax).toFixed(1)}" y="${(-h).toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}"${filter}/>`;
  const ref = opts.ref ? SPR[opts.ref] : null;
  for (const item of opts.wear || []) s += wearMarkup(item, spr, k, w, h, ref, name);
  s += '</g></g>';
  return s;
}

/* A prop or critter with its base at (0, 0), scaled to a target height in scene units. */
export function propMarkup(name, height, extraClass = '') {
  const m = SPR[name];
  if (!m) return '';
  const h = height, w = m.w * h / m.h;
  return `<image class="${extraClass}" href="sprites/${name}.png" x="${(-w / 2).toFixed(1)}" y="${(-h).toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}"/>`;
}
export function propWidth(name, height) { const m = SPR[name]; return m ? m.w * height / m.h : 0; }

/* tiny icons drawn in a 24 x 24 box */
export const ICONS = {
  edit: '<path d="M4 20l4-1 11-11-3-3L5 16z"/><path d="M14 6l3 3"/>',
  bash: '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M7 10l3 2-3 2M12 15h5"/>',
  read: '<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5"/>',
  web: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c3 3 3 14 0 17M12 3.5c-3 3-3 14 0 17"/>',
  agent: '<circle cx="8" cy="9" r="3"/><circle cx="16" cy="9" r="3"/><path d="M3 19c1-3 3-4 5-4s4 1 5 4M11 19c1-3 3-4 5-4s4 1 5 4"/>',
  plan: '<path d="M7 4h10v16H7z"/><path d="M10 9h4M10 13h4M10 17h2"/>',
  think: '<path d="M7 17a5 5 0 1 1 3-9 5 5 0 0 1 9 3 4 4 0 0 1-2 6z"/><circle cx="6" cy="21" r="1.2"/>',
  other: '<circle cx="12" cy="12" r="8"/><path d="M12 8v5l3 2"/>',
  note: '<path d="M12 3.5 2.8 20h18.4z"/><path d="M12 10v4.5"/><path d="M12 17.5v.01"/>',
  timer: '<circle cx="12" cy="13.5" r="7.5"/><path d="M12 10v3.5l2.5 1.5M10 2.5h4"/>',
};
export function icon(kind, size = 20, color = INK) {
  return `<svg class="ic" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${ICONS[kind] || ICONS.other}</svg>`;
}
```

Create `mallow/web/js/rooms.js`:

```js
/* Rooms: a painted background plus the props characters interact with.
   The scene is 1000 x 428 units (the backgrounds are 1916 x 821 px). */
import { SPR, INK, propMarkup, propWidth } from './art.js';

export const SCENE_H = 428;
/* Where things are. floor is where characters walk; props sit a little further back. door: where hamsters
   come in and leave (the house in the home rooms, the castle door in Knight). */
export const LAYOUT = {
  home: {
    floor: 372, back: 352,
    wheel: { cx: 185, cy: 214, d: 250 },        // d = outer diameter
    house: { x: 868, h: 158 }, bowl: { x: 692, h: 40 }, bottle: { x: 736, top: 196, h: 124 },
    plant: { x: 28, h: 96 }, clock: { x: 880, y: 92, d: 78 },
    door: 868, work: 342,
  },
  knight: {
    floor: 368, back: 340,
    door: 112, work: 560, dragon: { x: 840, y: 366 },
  },
};
export function layoutFor(theme) { return theme === 'knight' ? LAYOUT.knight : LAYOUT.home; }

/* The wheel's rim is ~13% of its radius, so the running surface is a bit inside the outer edge. */
export function wheelGeom() {
  const w = LAYOUT.home.wheel, r = w.d / 2;
  return { cx: w.cx, cy: w.cy, r, rin: r * 0.865 };
}

export function floorShadow(w) { return `<ellipse cx="0" cy="-1" rx="${(w / 2).toFixed(1)}" ry="${Math.max(3, w * 0.06).toFixed(1)}" fill="rgba(60,30,10,.16)"/>`; }

export function roomMarkup(t) {
  const bg = `<image href="sprites/room-${t}.jpg" x="0" y="0" width="1000" height="${SCENE_H}" preserveAspectRatio="none"/>`;
  if (t === 'knight') return bg;
  const H = LAYOUT.home;
  const tint = t === 'night' ? ' class="night-prop"' : '';
  let s = `${bg}<g${tint}>`;
  // wall clock with real hands
  const c = H.clock;
  s += `<g transform="translate(${c.x} ${c.y + c.d / 2})">${propMarkup('p-clock', c.d)}</g>`;
  s += `<g transform="translate(${c.x} ${c.y})"><path class="clock-h" d="M0 0 V${-c.d * 0.2}" stroke="${INK}" stroke-width="4.5" stroke-linecap="round"/><path class="clock-m" d="M0 0 V${-c.d * 0.3}" stroke="${INK}" stroke-width="3.2" stroke-linecap="round"/><circle r="3.6" fill="#E98B8B" stroke="${INK}" stroke-width="2"/></g>`;
  // water bottle on the wall, hung from a little hook
  const b = H.bottle;
  s += `<g transform="translate(${b.x} ${b.top + b.h})">${propMarkup('p-bottle', b.h)}</g>`;
  // floor props, back row
  s += `<g transform="translate(${H.plant.x} ${H.back})">${floorShadow(propWidth('p-plant', H.plant.h) * 0.7)}${propMarkup('p-plant', H.plant.h)}</g>`;
  s += `<g transform="translate(${H.house.x} ${H.back})">${floorShadow(propWidth('p-house', H.house.h) * 0.9)}${propMarkup('p-house', H.house.h)}</g>`;
  s += `<g transform="translate(${H.bowl.x} ${H.back + 10})">${floorShadow(propWidth('p-bowl', H.bowl.h) * 0.9)}${propMarkup('p-bowl', H.bowl.h)}</g>`;
  return `${s}</g>`;
}

/* the stand sits behind the characters; the wheel itself spins in front of the stand */
export function wheelMarkup(t) {
  if (t === 'knight') return '';
  const g = wheelGeom(), W = SPR.wheel, S = SPR['wheel-stand'];
  const k = g.r * 2 / W.w;                                         // stand and wheel were drawn at the same scale
  const sw = S.w * k, sh = S.h * k;
  const tint = t === 'night' ? ' class="night-prop"' : '';
  let s = `<g${tint}>`;
  s += `<g transform="translate(${g.cx} ${g.cy + sh})">${floorShadow(sw * 0.9)}</g>`;
  s += `<image href="sprites/wheel-stand.png" x="${(g.cx - sw / 2).toFixed(1)}" y="${g.cy.toFixed(1)}" width="${sw.toFixed(1)}" height="${sh.toFixed(1)}"/>`;
  s += `<g class="wheel-spin" style="transform-origin:${g.cx}px ${g.cy}px"><image href="sprites/wheel.png" x="${(g.cx - g.r).toFixed(1)}" y="${(g.cy - W.h * k / 2).toFixed(1)}" width="${(g.r * 2).toFixed(1)}" height="${(W.h * k).toFixed(1)}"/></g>`;
  return `${s}</g>`;
}
```

- [ ] **Step 4: Create `furs.js` and `layout.js`**

Create `mallow/web/js/furs.js`:

```js
/* Furs (spec 6.2): Mallow's own, then five tints made with an SVG colour filter. Each tint is a colour already
   painted in the room art. The filter maps each pixel's luminance onto the tint: the outline (luminance ~0.23)
   becomes the tint's ink, the fur (~0.80) its fur colour, and white stays white. */

export const FURS = [
  { id: 'mallow', name: "Mallow's own", tint: null },
  { id: 'sky', name: 'Sky', tint: { ink: '#24405E', shade: '#6FA3CF', fur: '#9CC8EC', light: '#D3E8F8' } },
  { id: 'rose', name: 'Rose', tint: { ink: '#5E2433', shade: '#D9828F', fur: '#F2A7B3', light: '#FAD6DC' } },
  { id: 'mint', name: 'Mint', tint: { ink: '#234A36', shade: '#5FAE84', fur: '#8FD0A8', light: '#D6EFDD' } },
  { id: 'lavender', name: 'Lavender', tint: { ink: '#3A2C5E', shade: '#9A86CF', fur: '#BFAEEB', light: '#E2D9F7' } },
  { id: 'cocoa', name: 'Cocoa', tint: { ink: '#3A2216', shade: '#7A4F35', fur: '#A47454', light: '#D9BBA3' } },
];

/** The SVG filter id for a fur index, or null for Mallow's own fur (and for no fur). */
export function filterId(fur) {
  const f = FURS[fur];
  return f && f.tint ? `fur-${f.id}` : null;
}

const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
const mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);

/** feComponentTransfer tables (R, G, B), 11 stops at luminance 0, 0.1 ... 1. */
export function tableValues(tint) {
  const K = rgb(tint.ink), S = rgb(tint.shade), F = rgb(tint.fur), L = rgb(tint.light), W = [1, 1, 1];
  const stops = [K.map((v) => v * 0.6), K.map((v) => v * 0.8), K, K, mix(K, S, 0.5), mix(K, S, 0.8), S, mix(S, F, 0.5), F, L, W];
  return [0, 1, 2].map((c) => stops.map((s) => +s[c].toFixed(3)).join(' '));
}

/** <filter> elements for the five tints, for a <defs> the whole page can reference. */
export function furFilterDefs() {
  const LUM = '.2126 .7152 .0722 0 0  .2126 .7152 .0722 0 0  .2126 .7152 .0722 0 0  0 0 0 1 0';
  return FURS.filter((f) => f.tint).map((f) => {
    const [r, g, b] = tableValues(f.tint);
    return `<filter id="fur-${f.id}" color-interpolation-filters="sRGB"><feColorMatrix type="matrix" values="${LUM}"/>`
      + `<feComponentTransfer><feFuncR type="table" tableValues="${r}"/><feFuncG type="table" tableValues="${g}"/>`
      + `<feFuncB type="table" tableValues="${b}"/></feComponentTransfer></filter>`;
  }).join('');
}

/** A round portrait of a session's hamster in its fur; a session without a hamster gets an empty frame. */
export function portraitMarkup(fur, size = '') {
  const cls = size ? `portrait ${size}` : 'portrait';
  if (fur === undefined || fur === null || !FURS[fur]) return `<span class="${cls} none" aria-hidden="true" title="Not in the room"></span>`;
  const f = filterId(fur);
  return `<span class="${cls}" aria-hidden="true"><svg viewBox="36 18 230 230" focusable="false"><image href="sprites/m-idle.png" width="302" height="317"${f ? ` filter="url(#${f})"` : ''}/></svg></span>`;
}
```

Note: `tableValues` rounds each value with `+x.toFixed(3)`, so `1` prints as `1` and `0.612` as `0.612`; the test compares numbers.

Create `mallow/web/js/layout.js`:

```js
/* Where each hamster stands (spec 6.2). Pure: room.js walks them there. Scene units, 1000 x 428.
   Working: on the wheel (2 runners), then running on the floor beside it; Knight: fighting the dragon.
   Needs your OK: holding the sign, centre stage. Your turn: waving at the door. Idle: asleep. */
import { byFirstSeen } from './logic.js';
import { wheelGeom } from './rooms.js';

export const BABIES_SHOWN = 3;
export const WHEEL_RUNNERS = 2;
export const WHEEL_ANGLES = [22, -22];       // degrees from the bottom of the wheel
export const WHEEL_SIZE = 0.7;
export const SPOTS = {
  home: {
    lo: 330, hi: 950, gap: 104, floor: 376, back: 352,
    run: [400, 476, 552, 628], sign: [560, 644, 476, 728, 392, 812],
    wave: [796, 712, 628, 544, 460, 376], sleep: [430, 514, 598, 682, 766, 850],
  },
  knight: {
    lo: 80, hi: 600, gap: 104, floor: 372, back: 348,
    fight: [548, 470, 392, 314, 236, 158], sign: [400, 320, 480, 240, 560, 160],
    wave: [176, 264, 352, 440, 528, 600], sleep: [220, 300, 140, 380, 460, 540],
  },
};

/** Positions as close as possible to the wanted ones, at least `gap` apart (less when they can't fit), inside
    [lo, hi]. Answers in the order given. */
export function spread(wants, gap, lo, hi) {
  const n = wants.length;
  if (!n) return [];
  const idx = wants.map((_, i) => i).sort((a, b) => wants[a] - wants[b] || a - b);
  const g = n > 1 ? Math.min(gap, (hi - lo) / (n - 1)) : gap;
  const xs = idx.map((i) => Math.min(hi, Math.max(lo, wants[i])));
  for (let k = 1; k < n; k++) xs[k] = Math.max(xs[k], xs[k - 1] + g);
  if (xs[n - 1] > hi) {
    xs[n - 1] = hi;
    for (let k = n - 2; k >= 0; k--) xs[k] = Math.min(xs[k], xs[k + 1] - g);
  }
  const out = new Array(n);
  idx.forEach((i, k) => { out[i] = Math.round(Math.max(lo, xs[k]) * 10) / 10; });
  return out;
}

/** Where each hamster goes. hamsters: [{id, state, firstSeen}] (at most 6), any order.
    Returns Map id -> {pose, inWheel, slot, x, y, rot, size, flip}. */
export function roomLayout(hamsters, theme) {
  const knight = theme === 'knight';
  const S = knight ? SPOTS.knight : SPOTS.home;
  const scale = hamsters.length <= 3 ? 1 : hamsters.length === 4 ? 0.92 : 0.84;
  const out = new Map(), floor = [], taken = {};
  let runners = 0;
  for (const h of [...hamsters].sort(byFirstSeen)) {
    let pose = 'sleep';
    if (h.state === 'needs_ok') pose = 'sign';
    else if (h.state === 'your_turn') pose = 'wave';
    else if (h.state === 'working') pose = knight ? 'fight' : 'run';
    if (pose === 'run' && runners < WHEEL_RUNNERS) {
      const slot = runners++, g = wheelGeom(), deg = WHEEL_ANGLES[slot], a = (deg * Math.PI) / 180;
      out.set(h.id, { pose: 'wheel', inWheel: true, slot, x: g.cx + Math.sin(a) * g.rin, y: g.cy + Math.cos(a) * g.rin,
        rot: -deg, size: WHEEL_SIZE, flip: -1 });
      continue;
    }
    const list = S[pose], i = taken[pose] || 0;
    taken[pose] = i + 1;
    floor.push({ id: h.id, pose, want: list[Math.min(i, list.length - 1)] });
  }
  const xs = spread(floor.map((f) => f.want), S.gap * scale, S.lo, S.hi);
  floor.map((f, i) => i).sort((a, b) => xs[a] - xs[b]).forEach((i, rank) => {
    const f = floor[i], back = rank % 2 === 1;
    out.set(f.id, { pose: f.pose, inWheel: false, slot: rank, x: xs[i], y: back ? S.back : S.floor, rot: 0,
      size: scale * (back ? 0.94 : 1), flip: f.pose === 'run' ? -1 : 1 });
  });
  return out;
}

/** Where a hamster's babies stand: beside it, toward the middle of the room, or in front of the wheel stand
    while it runs in the wheel. where: {inWheel, slot, size, y}; x: the hamster's current x. */
export function babySpots(where, count, x, theme) {
  const n = Math.min(BABIES_SHOWN, count);
  const S = theme === 'knight' ? SPOTS.knight : SPOTS.home;
  const out = [];
  if (where.inWheel) {
    const start = where.slot === 0 ? 92 : 210;
    for (let i = 0; i < n; i++) out.push({ x: start + i * 38, y: S.floor + 10 });
    return out;
  }
  const dir = x > (S.lo + S.hi) / 2 ? -1 : 1;
  for (let i = 0; i < n; i++) out.push({ x: x + dir * (54 + i * 36) * (where.size || 1), y: where.y + 10 });
  return out;
}

/** Which hamsters show a name tag: all of them in a room 640 px wide or more; in a narrower one only the
    selected session, those that need an OK, and the hovered hamster. */
export function visibleTags(hamsters, selectedId, roomPx, hoveredId = null) {
  if (roomPx >= 640) return new Set(hamsters.map((h) => h.id));
  return new Set(hamsters.filter((h) => h.id === selectedId || h.id === hoveredId || h.state === 'needs_ok').map((h) => h.id));
}
```

- [ ] **Step 5: Run the tests to see them pass**

Run: `node --test "tests/js/*.test.mjs"` then `python -m unittest discover -s tests -p test_page_logic.py -v`
Expected: Node `ℹ fail 0`; Python `OK`.

- [ ] **Step 6: Commit**

```bash
git add mallow/web/js/art.js mallow/web/js/rooms.js mallow/web/js/furs.js mallow/web/js/layout.js tests/js/furs.test.mjs tests/js/layout.test.mjs
git commit -m "Furs, the room layout, and the art as modules

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 5: Demo sessions on a temporary home, and the headless browser check

**Files:**
- Create: `tools/demo.py`, `tools/page_check.mjs`
- Create: `tests/test_demo_tool.py`

**Interfaces:**
- Consumes: the app's `--no-open --stay --port` flags; `POST /api/plugin/state`; `~/.mallow/state.json` alert format (`AlertBook._valid`); `mallow.plugin_state.validate`; the DOM contract in Global Constraints.
- Produces:
  - `python tools/demo.py <scenario> [--open] [--seconds N]`: Mallow with fake sessions on a temporary home until Ctrl+C (or N seconds).
  - `python tools/demo.py --check [--out DIR] [--sizes 1240x900,420x560] [--themes day] [--browser PATH] [--eval FILE]`: every scenario in `CHECK_ORDER`, screenshots `DIR/<scenario>-<theme>-<w>x<h>.png` (the `three` scenario also in `night` and `knight`), a summary table, `height check: passed` and exit 0, or `FAIL ...` lines and exit 1; exit 3 when Node or a browser is missing.
  - In `demo.py`: `SCENARIOS`, `TRANSCRIPT_ONLY`, `ALERT_COUNTS`, `EXPECT_ROWS`, `CHECK_ORDER`, `sid_for(name, i)`, `scenario_reports(name, start_ms, now_ms)`, `scenario_alerts(name, now)`, `write_transcripts(home, name, now)`, `check_measures(rows) -> [str]`, class `Demo`.
  - `node tools/page_check.mjs --url URL --out DIR --name NAME [--sizes ...] [--themes ...] [--browser PATH] [--eval FILE] [--tab history|settings] [--reduced 1]`: one JSON line per screenshot with `name, theme, vw, vh, docW, docH, liveTop, liveH, liveBottom, roomH, rows, notes, hamsters, more, summary, wheelOn, settled, checks, file`; exit 3 without a browser, exit 1 if the page never sets `data-ready`. `--eval FILE` runs a script in the page before the screenshot (returns design-craft's `designChecks.runAll()` when the script defines it).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_demo_tool.py`:

```python
"""tools/demo.py: its fake sessions are valid plugin reports, its 50 alerts load, and its height-check rules."""
import importlib.util
import unittest

from helpers import ROOT

from mallow.alerts import AlertBook
from mallow.plugin_state import validate

_spec = importlib.util.spec_from_file_location("demo", ROOT / "tools" / "demo.py")
D = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(D)

NOW = 1_796_140_000.0


class Scenarios(unittest.TestCase):
    def test_the_spec_set(self):
        self.assertEqual(sorted(D.SCENARIOS), ["alerts", "eight", "needs-ok", "one", "three"])
        self.assertEqual(D.CHECK_ORDER, ["one", "three", "eight", "needs-ok", "alerts"])

    def test_reports_are_valid_and_distinct(self):
        for name in D.SCENARIOS:
            reps = D.scenario_reports(name, NOW * 1000, NOW * 1000)
            for rep in reps:
                clean, err = validate(rep)
                self.assertIsNone(err, (name, rep["session"]))
            self.assertEqual(len({r["session"] for r in reps}), len(reps))

    def test_eight_has_one_session_known_only_from_its_transcript(self):
        self.assertEqual(len(D.scenario_reports("eight", NOW * 1000, NOW * 1000)), 7)
        self.assertEqual(len(D.SCENARIOS["eight"]), 8)

    def test_three_has_a_cache_about_to_cool(self):
        rep = next(r for r in D.scenario_reports("three", NOW * 1000, NOW * 1000) if r["state"] == "your_turn")
        ttl = rep["cache"]["ttlSeconds"]
        left = rep["cache"]["lastTurnEnd"] / 1000 + ttl - NOW
        self.assertTrue(0 < left <= (300 if ttl > 600 else 60), left)

    def test_the_alerts_scenario_saves_50_alerts_the_app_will_load(self):
        items = D.scenario_alerts("alerts", NOW)
        self.assertEqual(len(items), 50)
        self.assertTrue(all(AlertBook._valid(a, NOW) for a in items))
        self.assertEqual(len({a["id"] for a in items}), 50)
        self.assertEqual({a["session"] for a in items}, {D.sid_for("alerts", i) for i in range(8)})
        self.assertEqual(D.scenario_alerts("three", NOW), [])


class HeightCheck(unittest.TestCase):
    GOOD = dict(name="three", theme="day", vw=1240, vh=900, docW=1240, docH=900, liveTop=84, liveH=804,
                liveBottom=888, roomH=378, rows=3, notes=1, hamsters=3, more="", summary="")

    def test_a_good_page_passes(self):
        self.assertEqual(D.check_measures([self.GOOD]), [])

    def test_each_broken_rule_is_named(self):
        bad = dict(self.GOOD, docH=1400, liveBottom=1300, roomH=500, rows=7, notes=4, hamsters=5)
        text = "\n".join(D.check_measures([bad]))
        for words in ("page scrolls", "runs past the window", "room is", "7 rows", "4 notes", "hamsters", "expected 3 rows"):
            self.assertIn(words, text)

    def test_the_live_tab_must_keep_its_height(self):
        eight = dict(self.GOOD, name="eight", rows=6, hamsters=6, more="Show 2 more", liveH=900)
        self.assertTrue(any("height changes" in m for m in D.check_measures([self.GOOD, eight])))

    def test_more_than_six_sessions_need_show_more(self):
        eight = dict(self.GOOD, name="eight", rows=6, hamsters=6, more="")
        self.assertTrue(any("Show 2 more" in m for m in D.check_measures([eight])))
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `python -m unittest discover -s tests -p test_demo_tool.py -v`
Expected: FAIL (`FileNotFoundError` for `tools/demo.py`).

- [ ] **Step 3: Implement `tools/demo.py`**

Create `tools/demo.py`:

```python
"""Run Mallow on a temporary home folder with fake plugin reports: to look at the window, or to check it.

  python tools/demo.py three              Mallow with 3 fake sessions until Ctrl+C; open the address it prints
  python tools/demo.py eight --open       the same with 8 sessions, opened in your browser
  python tools/demo.py three --seconds 60 stop by itself after a minute
  python tools/demo.py --check            every scenario at 1240x900 and 420x560 in headless Edge or Chrome:
                                          screenshots, then the height check (spec 6.1); exit 1 on a problem

Scenarios (spec 13): one, three, eight (one of them known only from its transcript, so "estimated"), needs-ok,
alerts (eight sessions holding 50 alerts). Mallow runs with HOME and USERPROFILE on a new temporary folder, never
the real one. The check needs Node.js 22+ and Edge or Chrome; it exits 3 when either is missing."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PROJECTS = ["mallow-claude-helper", "clip-hunter", "ai-civilization", "portfolio-site",
            "neoforge-mod", "job-search", "roblox-obby", "dotfiles"]
TITLES = ["Phase 3: the new desktop window", "Retry the VOD download when Twitch drops it",
          "Spec review for the settlement sim", "Swap the hero for the 3D banner",
          "Mixin crash on world load", "Tailor the cover letter for Polaris",
          "Checkpoint saves in the obby", "Tidy the PowerShell profile"]
WORK = [("edit", "edit web/js/room.js"), ("bash", "run npm test"), ("read", "read docs/spec.md"),
        ("web", "fetch docs.anthropic.com"), ("agent", "start Explore agent"), ("think", "thinking")]
SHARES = [0.06, 0.34, 0.81, 0.12, 0.55, 0.23, 0.67, 0.18]          # context used, per session
SUBAGENTS = {0: [("Explore", "find the parser"), ("general-purpose", "review the CSS")],
             4: [("Explore", "map the mixins"), ("Plan", "plan the fix"), ("code-reviewer", "review the patch"),
                 ("test-runner", "run the game tests"), ("Explore", "read the crash log")]}
SCENARIOS = {
    "one": ["working"],
    "three": ["working", "needs_ok", "your_turn"],
    "eight": ["working", "needs_ok", "your_turn", "idle", "working", "working", "your_turn", "idle"],
    "needs-ok": ["needs_ok", "needs_ok", "your_turn"],
    "alerts": ["working", "needs_ok", "your_turn", "idle", "working", "working", "your_turn", "idle"],
}
TRANSCRIPT_ONLY = {"eight": [7]}           # no plugin in this session: Mallow reads its transcript ("estimated")
ALERT_COUNTS = {"alerts": [20, 12, 6, 4, 3, 2, 2, 1]}
LIMITS = {"eight": (92, 71)}               # 5-hour and weekly percent; the others use (23, 41)
EXPECT_ROWS = {"one": 1, "three": 3, "eight": 6, "needs-ok": 3, "alerts": 6}
CHECK_ORDER = ["one", "three", "eight", "needs-ok", "alerts"]
ALERT_TEXT = [
    ("stuck", "Claude keeps hitting the same error",
     "The same step failed 3 times in a row (run npm test). If Claude isn't getting closer, press Esc and point it "
     "in a new direction. Every retry re-sends the whole conversation."),
    ("big_result", "A huge tool result",
     "read logs/build.log returned about 48,000 tokens. It now rides along on every later message in this session."),
    ("context", "Context is filling up",
     "This session is 81% full (162k of 200k tokens). A /clear between tasks keeps every message cheaper."),
]


def _iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat().replace("+00:00", "Z")


def sid_for(name, i):
    return f"{'a' if name == 'alerts' else 's'}{i + 1}-demo"


def scenario_reports(name, start_ms, now_ms):
    """The plugin reports for a scenario, as the plugin would post them now (the turns ended relative to start)."""
    five, week = LIMITS.get(name, (23, 41))
    start = start_ms / 1000
    limits = [{"kind": "five_hour", "percent": five, "resetsAt": _iso(start + 2 * 3600 + 600)},
              {"kind": "seven_day", "percent": week, "resetsAt": _iso(start + 3 * 86400)}]
    out = []
    for i, state in enumerate(SCENARIOS[name]):
        if i in TRANSCRIPT_ONLY.get(name, []):
            continue
        window = 1_000_000 if i % 2 == 0 else 200_000
        cooling = state == "your_turn" and i == 2         # session 3 is on a 5-minute cache with a minute left
        turn_ago_min = 4 if cooling else 20
        rep = {"v": 1, "session": sid_for(name, i), "cwd": f"C:/work/{PROJECTS[i]}", "title": TITLES[i], "state": state,
               "model": "claude-sonnet-5" if i % 3 == 1 else "claude-opus-5-5",
               "context": {"tokens": int(window * SHARES[i]), "window": window, "percent": round(SHARES[i] * 100)},
               "cache": {"lastTurnEnd": int(start_ms - turn_ago_min * 60_000), "ttlSeconds": 300 if cooling else 3600,
                         "hitRate": 0.94},
               "limits": limits, "sent": int(now_ms)}
        if state == "working":
            kind, label = WORK[i % len(WORK)]
            rep.update(activity=label, activityKind=kind,
                       subagents=[{"id": f"toolu_demo_{i}_{k}", "type": t, "label": lab}
                                  for k, (t, lab) in enumerate(SUBAGENTS.get(i, []))])
        if state == "needs_ok":
            rep["waitReason"] = "Bash wants approval: npm run build"
        out.append(rep)
    return out


def scenario_alerts(name, now):
    """Alerts saved in ~/.mallow/state.json before Mallow starts; the 'alerts' scenario has 50 of them."""
    out = []
    for i, n in enumerate(ALERT_COUNTS.get(name, [])):
        for k in range(n):
            kind, title, detail = ALERT_TEXT[k % len(ALERT_TEXT)]
            out.append({"id": hashlib.sha1(f"{name}|{i}|{k}".encode()).hexdigest()[:12], "session": sid_for(name, i),
                        "kind": kind, "title": title, "detail": detail, "at": now - 60 * (n - k)})
    return out


def write_transcripts(home, name, now):
    """A transcript for each session the plugin doesn't report: replied 40 minutes ago, so idle and estimated."""
    usage = {"input_tokens": 5, "cache_creation_input_tokens": 1200, "cache_read_input_tokens": 41000,
             "output_tokens": 300, "cache_creation": {"ephemeral_5m_input_tokens": 1200, "ephemeral_1h_input_tokens": 0}}
    for i in TRANSCRIPT_ONLY.get(name, []):
        sid, cwd, t0 = sid_for(name, i), f"C:/work/{PROJECTS[i]}", now - 45 * 60
        lines = [
            {"type": "user", "sessionId": sid, "cwd": cwd, "timestamp": _iso(t0),
             "message": {"role": "user", "content": TITLES[i]}},
            {"type": "assistant", "sessionId": sid, "cwd": cwd, "timestamp": _iso(t0 + 300), "requestId": "r-demo-1",
             "message": {"id": "m-demo-1", "model": "claude-opus-5-5", "stop_reason": "end_turn", "usage": usage,
                         "content": [{"type": "text", "text": "Done."}]}},
        ]
        path = home / ".claude" / "projects" / f"C--work-{PROJECTS[i]}" / f"{sid}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")


def check_measures(rows):
    """Problems (strings) in page_check's measurements; [] when the Live tab keeps its shape (spec 6.1)."""
    bad = []
    for m in rows:
        where = f"{m['name']} {m['theme']} {m['vw']}x{m['vh']}"
        if m["docH"] > m["vh"] + 1 or m["docW"] > m["vw"] + 1:
            bad.append(f"{where}: the page scrolls ({m['docW']}x{m['docH']})")
        if m["liveBottom"] > m["vh"] + 1:
            bad.append(f"{where}: the Live tab runs past the window ({m['liveBottom']:.0f} > {m['vh']})")
        if m["roomH"] > 0.45 * m["vh"] + 1:
            bad.append(f"{where}: the room is {m['roomH']:.0f}px, over 45% of the window")
        if m["rows"] > 6:
            bad.append(f"{where}: {m['rows']} rows shown (at most 6)")
        if m["notes"] > 3:
            bad.append(f"{where}: {m['notes']} notes shown (at most 3)")
        if m["hamsters"] != m["rows"]:
            bad.append(f"{where}: {m['hamsters']} hamsters for {m['rows']} rows (the room shows the rows' sessions)")
        want = EXPECT_ROWS.get(m["name"])
        if want is not None and m["rows"] != want:
            bad.append(f"{where}: expected {want} rows, saw {m['rows']}")
        if m["name"] in ("eight", "alerts") and m["more"].strip() != "Show 2 more":
            bad.append(f"{where}: expected a 'Show 2 more' button, saw {m['more']!r}")
    sizes = {}
    for m in rows:
        sizes.setdefault((m["theme"], m["vw"], m["vh"]), []).append(m["liveH"])
    for (theme, w, h), hs in sizes.items():
        if max(hs) - min(hs) > 1:
            bad.append(f"{theme} {w}x{h}: the Live tab's height changes with the content ({min(hs):.0f} to {max(hs):.0f}px)")
    return bad


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def post(port, body):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/plugin/state", data=json.dumps(body).encode(),
                                 method="POST", headers={"Content-Type": "application/json", "X-Mallow": "1"})
    with urllib.request.urlopen(req, timeout=5) as r:
        r.read()


def wait_for_ping(port, seconds):
    end = time.time() + seconds
    while time.time() < end:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1) as r:
                if json.loads(r.read()).get("app") == "mallow":
                    return
        except (OSError, ValueError):
            time.sleep(0.2)
    raise RuntimeError(f"Mallow did not start on port {port}")


class Demo:
    """One scenario: a temporary home, Mallow on a free port, and the plugin reports repeated every 10 s."""

    def __init__(self, scenario):
        self.scenario = scenario
        self.home = Path(tempfile.mkdtemp(prefix="mallow-demo-"))
        self.port = free_port()
        self.url = f"http://127.0.0.1:{self.port}/"
        self.stop = threading.Event()
        self.proc = None
        self.log = None
        self.start_ms = time.time() * 1000

    def __enter__(self):
        if self.home.resolve() == Path.home().resolve():
            raise RuntimeError("refusing to run Mallow on the real home folder")
        now = time.time()
        (self.home / ".claude" / "projects").mkdir(parents=True)
        alerts = scenario_alerts(self.scenario, now)
        if alerts:
            (self.home / ".mallow").mkdir()
            (self.home / ".mallow" / "state.json").write_text(json.dumps({"alerts": alerts}), encoding="utf-8")
        write_transcripts(self.home, self.scenario, now)
        env = {**os.environ, "HOME": str(self.home), "USERPROFILE": str(self.home)}
        env.pop("CLAUDE_CONFIG_DIR", None)
        self.log = open(self.home / "demo.log", "w", encoding="utf-8")
        self.proc = subprocess.Popen([sys.executable, "-m", "mallow", "--no-open", "--stay", "--port", str(self.port)],
                                     cwd=ROOT, env=env, stdout=self.log, stderr=subprocess.STDOUT)
        try:
            wait_for_ping(self.port, 20)
            self.post_all()
        except Exception:
            self.__exit__(None, None, None)
            raise
        threading.Thread(target=self._beat, daemon=True).start()
        time.sleep(2.0)                    # two watcher scans: transcripts read, states recorded
        return self

    def post_all(self):
        for rep in scenario_reports(self.scenario, self.start_ms, time.time() * 1000):
            post(self.port, rep)

    def _beat(self):
        while not self.stop.wait(10):
            try:
                self.post_all()
            except OSError:
                return

    def __exit__(self, *exc):
        self.stop.set()
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if self.log:
            self.log.close()
        shutil.rmtree(self.home, ignore_errors=True)
        return False


def run_check(args):
    node = shutil.which("node")
    if not node:
        print("The check needs Node.js 22 or newer on PATH.")
        return 3
    out = (args.out or Path(tempfile.mkdtemp(prefix="mallow-shots-"))).resolve()
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for name in CHECK_ORDER:
        themes = args.themes.split(",")
        if name == "three":
            themes = sorted(set(themes) | {"night", "knight"})
        with Demo(name) as d:
            cmd = [node, str(ROOT / "tools" / "page_check.mjs"), "--url", d.url, "--out", str(out), "--name", name,
                   "--sizes", args.sizes, "--themes", ",".join(themes)]
            if args.browser:
                cmd += ["--browser", args.browser]
            if args.eval_file:
                cmd += ["--eval", str(Path(args.eval_file).resolve())]
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
        if r.returncode == 3:
            print(r.stderr.strip() or "No Edge or Chrome found.")
            return 3
        if r.returncode != 0:
            print(f"page_check failed on '{name}':\n{r.stdout}\n{r.stderr}")
            return 2
        rows += [json.loads(line) for line in r.stdout.splitlines() if line.startswith("{")]
    for m in rows:
        print(f"{m['name']:9} {m['theme']:6} {m['vw']}x{m['vh']}  live {m['liveH']:.0f}px  room {m['roomH']:.0f}px  "
              f"rows {m['rows']}  hamsters {m['hamsters']}  notes {m['notes']}  {m['more']}  | {m['summary']}")
        if m.get("checks"):
            print(f"          design checks: {json.dumps(json.loads(m['checks']).get('counts'))}")
    print(f"screenshots: {out}")
    bad = check_measures(rows)
    for b in bad:
        print("FAIL", b)
    print("height check: " + ("passed" if not bad else f"{len(bad)} problem(s)"))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Mallow with fake sessions on a temporary home folder.")
    ap.add_argument("scenario", nargs="?", default="three", choices=sorted(SCENARIOS))
    ap.add_argument("--open", action="store_true", help="open the page in your browser")
    ap.add_argument("--seconds", type=float, default=0, help="stop after this many seconds")
    ap.add_argument("--check", action="store_true", help="screenshots and the height check for every scenario")
    ap.add_argument("--out", type=Path, default=None, help="folder for the screenshots")
    ap.add_argument("--sizes", default="1240x900,420x560")
    ap.add_argument("--themes", default="day")
    ap.add_argument("--browser", default=None, help="path to Edge or Chrome")
    ap.add_argument("--eval", dest="eval_file", default=None, help="a script to run in the page (design checks)")
    args = ap.parse_args(argv)
    if args.check:
        return run_check(args)
    with Demo(args.scenario) as d:
        print(f"Mallow demo '{args.scenario}' at {d.url} (temporary home {d.home}). Ctrl+C stops it.", flush=True)
        if args.open:
            webbrowser.open(d.url)
        end = time.time() + args.seconds if args.seconds else None
        try:
            while end is None or time.time() < end:
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Implement `tools/page_check.mjs`**

Create `tools/page_check.mjs`:

```js
#!/usr/bin/env node
/* Opens Mallow in a headless Edge or Chrome over the DevTools protocol (Node's own fetch and WebSocket, no
   packages), waits until the room has settled, measures the Live tab, and saves a screenshot per theme and size.

   node tools/page_check.mjs --url http://127.0.0.1:PORT/ --out DIR --name three
        [--sizes 1240x900,420x560] [--themes day,night] [--browser PATH] [--eval FILE] [--tab history|settings]
        [--reduced 1]

   Prints one JSON line per screenshot. Exit 3: no browser found. Exit 1: the page never got ready.
   --tab opens that tab before the screenshots (for looking; the Live measurements then read 0).
   --reduced 1 emulates prefers-reduced-motion: reduce. */
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const BROWSERS = {
  win32: ['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', 'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
    'C:/Program Files/Google/Chrome/Application/chrome.exe', 'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
    `${process.env.LOCALAPPDATA || ''}/Google/Chrome/Application/chrome.exe`],
  darwin: ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    '/Applications/Chromium.app/Contents/MacOS/Chromium'],
  linux: ['/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser',
    '/usr/bin/microsoft-edge'],
};

const MEASURE = `(() => {
  const box = (s) => { const e = document.querySelector(s); return e ? e.getBoundingClientRect() : null; };
  const live = box('#panel-live'), room = box('#room'), more = document.querySelector('#rowsMore');
  return {
    vw: innerWidth, vh: innerHeight,
    docW: document.documentElement.scrollWidth, docH: document.documentElement.scrollHeight,
    liveTop: live ? live.top : -1, liveH: live ? live.height : -1, liveBottom: live ? live.bottom : -1,
    roomH: room ? room.height : -1,
    rows: document.querySelectorAll('#rows [role="option"]').length,
    notes: document.querySelectorAll('#detail .d-note').length,
    hamsters: document.querySelectorAll('#actors .hamster:not(.leaving)').length,
    more: more && !more.hidden ? more.textContent.trim() : '',
    summary: (document.querySelector('#summaryText') || {}).textContent || '',
    wheelOn: !!document.querySelector('.wheel-spin.on'),
  };
})()`;

const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));

function parseArgs(argv) {
  const out = {};
  for (let i = 0; i < argv.length; i++) if (argv[i].startsWith('--')) { out[argv[i].slice(2)] = argv[i + 1]; i += 1; }
  return out;
}

function findBrowser(given) {
  const list = [given, process.env.MALLOW_BROWSER, ...(BROWSERS[process.platform] || BROWSERS.linux)].filter(Boolean);
  return list.find((p) => existsSync(p)) || null;
}

async function connect(profile) {
  const file = join(profile, 'DevToolsActivePort');
  let port = null;
  for (let i = 0; i < 150 && !port; i++) {
    if (existsSync(file)) port = readFileSync(file, 'utf8').split(/\r?\n/)[0].trim() || null;
    if (!port) await sleep(100);
  }
  if (!port) throw new Error('the browser never opened its DevTools port');
  let page = null;
  for (let i = 0; i < 50 && !page; i++) {
    try { page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find((t) => t.type === 'page'); } catch { /* not yet */ }
    if (!page) await sleep(100);
  }
  if (!page) throw new Error('the browser has no page to drive');
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((ok, fail) => { ws.onopen = ok; ws.onerror = () => fail(new Error('could not reach the page')); });
  let id = 0;
  const waiting = new Map();
  const errors = [];                     // the page's uncaught errors and console errors, for a failure message
  ws.onmessage = (m) => {
    const d = JSON.parse(m.data);
    if (d.id && waiting.has(d.id)) { waiting.get(d.id)(d); waiting.delete(d.id); }
    if (d.method === 'Runtime.exceptionThrown') errors.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
    if (d.method === 'Runtime.consoleAPICalled' && d.params.type === 'error') errors.push(d.params.args.map((x) => x.value ?? x.description).join(' '));
  };
  const send = (method, params = {}) => new Promise((ok, fail) => {
    const n = ++id;
    waiting.set(n, (d) => (d.error ? fail(new Error(`${method}: ${d.error.message}`)) : ok(d.result)));
    ws.send(JSON.stringify({ id: n, method, params }));
  });
  const evaluate = async (expression) => {
    const r = await Promise.race([send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true }),
      sleep(10000).then(() => { throw new Error('the page did not answer'); })]);
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };
  return { send, evaluate, errors, close: () => ws.close() };
}

async function waitFor(cdp, expression, ms) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    try { if (await cdp.evaluate(expression)) return true; } catch { /* the page is loading */ }
    await sleep(200);
  }
  return false;
}

async function main() {
  const a = parseArgs(process.argv.slice(2));
  const browser = findBrowser(a.browser);
  if (!browser) { console.error('No Edge or Chrome found. Pass --browser PATH or set MALLOW_BROWSER.'); process.exit(3); }
  const sizes = (a.sizes || '1240x900,420x560').split(',').map((s) => s.split('x').map(Number));
  const themes = (a.themes || 'day').split(',');
  mkdirSync(a.out, { recursive: true });
  const profile = mkdtempSync(join(tmpdir(), 'mallow-check-'));
  const proc = spawn(browser, ['--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
    '--remote-debugging-port=0', `--user-data-dir=${profile}`, 'about:blank'], { stdio: 'ignore' });
  let cdp = null;
  try {
    cdp = await connect(profile);
    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    if (a.reduced) await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
    const ready = "document.documentElement.dataset.ready === '1'";
    const load = async () => {              // forget the old page's flag first, so we never read it after navigating
      for (let attempt = 0; attempt < 2; attempt++) {
        await cdp.evaluate('delete document.documentElement.dataset.ready; true').catch(() => {});
        await cdp.send('Page.navigate', { url: a.url });
        if (await waitFor(cdp, ready, 15000)) return true;
      }
      console.error(`page errors: ${cdp.errors.slice(-5).join(' | ') || 'none'}`);
      return false;
    };
    for (const theme of themes) {
      await cdp.send('Emulation.setDeviceMetricsOverride', { width: sizes[0][0], height: sizes[0][1], deviceScaleFactor: 1, mobile: false });
      if (!(await load())) { console.error('Mallow never got ready (no data-ready="1").'); process.exitCode = 1; return; }
      await cdp.evaluate(`localStorage.setItem('mallow.theme', ${JSON.stringify(JSON.stringify(theme))}); true`);
      if (!(await load())) { console.error('Mallow never got ready after the theme change.'); process.exitCode = 1; return; }
      if (a.tab) { await cdp.evaluate(`document.getElementById('tab-${a.tab}').click(); true`); await sleep(1500); }
      for (const [w, h] of sizes) {
        await cdp.send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: false });
        await sleep(w === sizes[0][0] && h === sizes[0][1] ? 1500 : 300);       // the first size: let big images decode
        const settled = await waitFor(cdp, "document.documentElement.dataset.settled === '1'", 15000);
        await sleep(400);
        const m = await cdp.evaluate(MEASURE);
        let checks = null;
        if (a.eval) {          // a script to run before the screenshot; with design-craft's checks.js it returns their result
          checks = await cdp.evaluate(`${readFileSync(a.eval, 'utf8')}\n;typeof designChecks !== 'undefined' ? JSON.stringify(designChecks.runAll()) : null`);
          await sleep(300);
        }
        const shot = await cdp.send('Page.captureScreenshot', { format: 'png' });
        const file = join(a.out, `${a.name}-${theme}-${w}x${h}.png`);
        writeFileSync(file, Buffer.from(shot.data, 'base64'));
        console.log(JSON.stringify({ name: a.name, theme, ...m, settled, checks, file }));
      }
    }
  } finally {
    if (cdp) cdp.close();
    proc.kill();
    await sleep(500);
    try { rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch { /* Windows may still hold a file */ }
  }
}

main().catch((e) => { console.error(e.message || e); process.exit(2); });
```

- [ ] **Step 5: Run the tests to see them pass, and try the demo**

Run: `python -m unittest discover -s tests -p test_demo_tool.py -v`
Expected: `OK`.

Run: `node --check tools/page_check.mjs`
Expected: no output, exit 0.

Run (in the background, it stops by itself): `python tools/demo.py three --seconds 25`, and while it runs, `curl -s http://127.0.0.1:<port>/api/live` with the port it printed.
Expected: the JSON has 3 `records` with states `working`, `needs_ok`, `your_turn`, each with a `firstSeen` (after Batch A is merged; before that the records lack `firstSeen`), and `limits` with `five_hour` 23 and `seven_day` 41. The full `--check` waits for Task 6 (the 1.0 page never sets `data-ready`).

- [ ] **Step 6: Commit**

```bash
git add tools/demo.py tools/page_check.mjs tests/test_demo_tool.py
git commit -m "Demo sessions on a temporary home, and a headless-browser check of the window

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 6: The shell: top bar, tabs, styles, History and Settings moved

**Files:**
- Replace: `mallow/web/index.html`, `mallow/web/style.css`
- Create: `mallow/web/js/api.js`, `mallow/web/js/prefs.js`, `mallow/web/js/main.js`, `mallow/web/js/history.js`, `mallow/web/js/settings.js`
- Delete: `mallow/web/app.js`, `mallow/web/art.js`, `mallow/web/rooms.js`
- Test: `tests/test_server.py` (`test_page_uses_no_removed_endpoints`), `tests/test_page_logic.py`

**Interfaces:**
- Consumes: Batch A (`/api/live` shape, `/api/view`, the `notify` setting); Batch B (`logic.js`, `art.js`, `rooms.js`, `tools/demo.py --check`).
- Produces:
  - the DOM ids and classes in Global Constraints and the Design direction (`#summary`, `#summaryText`, `#limits`, `#tab-*`, `#panel-*`, `#notice`, `#room`, `#scene` with `#roomArt #wheelLayer #floorLayer #actors #fx`, `#furDefs`, `#tags`, `#bubble`, `.deck`, `#rowsTitle`, `#rowsCount`, `#rows`, `#rowsMore`, `#rowsEmpty`, `#detail`, `#announcer`; Settings `#themes #outfit #sound #notify #notifyMsg #hTune #tMsg #startupRow #hStartup`; History and the export dialog keep their 1.0 ids).
  - `api.js`: `getLive(since)`, `getReport()`, `getSettings()`, `postSettings(body)`, `ack(id)`, `ackNotice(id)`, `sendView(selected, foreground)`.
  - `prefs.js`: `prefs` (`{theme, hat, sound}`), `setPref(key, value)`, `THEMES`, `OUTFITS`, `OUTFIT_NAMES`.
  - `history.js`: `class History { show() }`; `settings.js`: `class Settings({onTheme, onHat, onSound}) { show(), renderLook() }`.
  - `main.js` (first version): boot, tabs, poll loop, notice banner, view reports, theme; sets `html[data-ready]` and `html[data-settled]`.

- [ ] **Step 1: Write the failing tests**

In `tests/test_server.py`, replace `test_page_uses_no_removed_endpoints` with:

```python
    def test_page_uses_no_removed_endpoints(self):
        web = Path(__file__).resolve().parent.parent / "mallow" / "web"
        js = "".join(p.read_text(encoding="utf-8") for p in sorted((web / "js").glob("*.js")))
        html = (web / "index.html").read_text(encoding="utf-8")
        for gone in ("/api/harness", "/api/notify", "hInstall", "bPet", "bFeed", "bDance", "journal", "<h3>Trims</h3>"):
            self.assertNotIn(gone, js + html, gone)
        for used in ("/api/notices/ack", "/api/view", "/api/ack"):
            self.assertIn(used, js, used)
        for old in ("app.js", "art.js", "rooms.js"):
            self.assertFalse((web / old).exists(), old)
```

In `tests/test_page_logic.py`, add to class `PageLogic`:

```python
    def test_the_page_loads_only_files_that_exist_and_has_no_inline_script(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        refs = re.findall(r'(?:src|href)="([^"#:]+)"', html)
        self.assertIn("js/main.js", refs)
        for ref in refs:
            self.assertTrue((WEB / ref).is_file(), ref)
        self.assertEqual(re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", html), [])     # the CSP allows no inline script
        self.assertNotRegex(html, r"\son[a-z]+=")                                     # nor inline handlers

    def test_the_dom_contract_for_the_page_check(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        for needed in ('id="panel-live"', 'id="room"', 'id="rows"', 'role="listbox"', 'id="rowsMore"', 'id="detail"',
                       'id="actors"', 'id="summaryText"', 'id="furDefs"', 'aria-live="polite"'):
            self.assertIn(needed, html)
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `python -m unittest discover -s tests -p test_server.py -k removed -v` and `python -m unittest discover -s tests -p test_page_logic.py -v`
Expected: FAIL (`app.js` still exists; `index.html` has no `js/main.js` and no `id="panel-live"`).

- [ ] **Step 3: Write `index.html`**

Replace `mallow/web/index.html` with:

```html
<!doctype html>
<html lang="en" data-theme="day">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mallow</title>
<link rel="icon" href="sprites/icon.png" type="image/png">
<link rel="stylesheet" href="style.css">
<script type="module" src="js/main.js"></script>
</head>
<body>
<svg class="defs" aria-hidden="true" focusable="false"><defs id="furDefs"></defs></svg>
<div class="shell">
  <header class="topbar">
    <div class="brand"><img src="sprites/icon.png" width="36" height="36" alt=""><span class="wordmark">Mallow</span></div>
    <p class="summary" id="summary" data-tone="idle"><span class="dot" aria-hidden="true"></span><span id="summaryText">Connecting to Mallow</span></p>
    <div class="limits" id="limits" hidden></div>
    <div class="tabs" role="tablist" aria-label="Mallow">
      <button type="button" role="tab" id="tab-live" aria-controls="panel-live" aria-selected="true">Live</button>
      <button type="button" role="tab" id="tab-history" aria-controls="panel-history" aria-selected="false" tabindex="-1">History</button>
      <button type="button" role="tab" id="tab-settings" aria-controls="panel-settings" aria-selected="false" tabindex="-1">Settings</button>
    </div>
  </header>

  <div class="notice" id="notice" role="status" hidden><p id="noticeText"></p><button type="button" class="btn-s" id="noticeOk">Got it</button></div>

  <main class="panels">
    <section class="panel live" id="panel-live" role="tabpanel" aria-labelledby="tab-live">
      <div class="room" id="room" title="Click a hamster to see its session. Click the floor to drop a seed.">
        <svg id="scene" viewBox="0 0 1000 428" preserveAspectRatio="xMidYMax slice" aria-hidden="true" focusable="false">
          <g id="roomArt"></g><g id="wheelLayer"></g><g id="floorLayer"></g><g id="actors"></g><g id="fx" class="fx"></g>
        </svg>
        <div class="tags" id="tags" aria-hidden="true"></div>
        <div class="bubble" id="bubble" aria-hidden="true"></div>
      </div>
      <div class="deck">
        <section class="rows-panel" aria-labelledby="rowsTitle">
          <h2 class="panel-title" id="rowsTitle">Sessions <span class="count" id="rowsCount"></span></h2>
          <ul class="rows" id="rows" role="listbox" aria-labelledby="rowsTitle"></ul>
          <button type="button" class="rows-more" id="rowsMore" aria-expanded="false" hidden></button>
          <div class="empty" id="rowsEmpty" hidden>
            <img src="sprites/m-sleep.png" width="64" height="63" alt="">
            <div><span class="empty-t">No Claude Code sessions right now</span><p>Start Claude Code in any project and its hamster walks into the room.</p></div>
          </div>
        </section>
        <section class="detail" id="detail" aria-labelledby="detailTitle" hidden></section>
      </div>
      <div class="sr" id="announcer" aria-live="polite"></div>
    </section>

    <section class="panel scroll" id="panel-history" role="tabpanel" aria-labelledby="tab-history" hidden>
      <div class="page report" id="report">
        <h2 class="big">How your sessions went</h2>
        <p class="lead" id="repLead">Loading your session history.</p>
        <div class="stats card">
          <div class="dial">
            <div class="ring"><svg width="112" height="112" viewBox="0 0 112 112" aria-hidden="true"><circle cx="56" cy="56" r="44" fill="none" stroke="var(--soft)" stroke-width="14"/><circle id="dialArc" cx="56" cy="56" r="44" fill="none" stroke="var(--gold)" stroke-width="14" stroke-linecap="round" stroke-dasharray="0 277" transform="rotate(-90 56 56)"/><circle cx="56" cy="56" r="52" fill="none" stroke="var(--line)" stroke-width="3"/><circle cx="56" cy="56" r="36" fill="none" stroke="var(--line)" stroke-width="3"/></svg><b id="dialV">-</b></div>
            <div><div class="display" style="font-size:21px">Thrift score</div><div class="note" style="font-size:14px">Mostly cache hits, with some credit for keeping waste low.</div></div>
          </div>
          <div class="figs">
            <div class="fig"><span>Cache hits</span><b id="fHit">-</b></div>
            <div class="fig"><span>Usage</span><b id="fUse">-</b></div>
            <div class="fig"><span>Wasted</span><b class="warn" id="fWaste">-</b></div>
            <div class="fig"><span>Sessions</span><b id="fCount">-</b></div>
          </div>
        </div>
        <div class="controls">
          <div class="seg" id="range" role="group" aria-label="Date range">
            <button type="button" data-v="7" aria-pressed="false">7d</button><button type="button" data-v="30" aria-pressed="true">30d</button><button type="button" data-v="90" aria-pressed="false">90d</button><button type="button" data-v="all" aria-pressed="false">All</button>
          </div>
          <label>Project <select id="fProject"></select></label>
          <label>Sort <select id="fSort"><option value="new">Newest</option><option value="cost">Most usage</option><option value="waste">Most waste</option></select></label>
          <label class="grow"><span class="sr">Search sessions</span><input id="fQ" type="search" placeholder="Search sessions"></label>
          <button type="button" class="btn" id="exportAll">Export for Claude</button>
        </div>
        <h2 class="big" style="font-size:24px;margin-top:22px">Where usage went</h2>
        <div class="findings" id="findings"></div>
        <h2 class="big" style="font-size:24px;margin-top:26px">Sessions</h2>
        <div id="sessions"></div>
      </div>
    </section>

    <section class="panel scroll" id="panel-settings" role="tabpanel" aria-labelledby="tab-settings" hidden>
      <div class="page">
        <section class="card s-block" aria-labelledby="sLook">
          <h2 id="sLook">Look and sound</h2>
          <div class="s-row">
            <span class="s-what"><span class="s-name" id="themeLabel">Theme</span><span>Auto is Day from 7 am to 7 pm and Night after.</span></span>
            <div class="seg" id="themes" role="group" aria-labelledby="themeLabel">
              <button type="button" data-pick="auto" aria-pressed="false">Auto</button><button type="button" data-pick="day" aria-pressed="false">Day</button><button type="button" data-pick="night" aria-pressed="false">Night</button><button type="button" data-pick="knight" aria-pressed="false">Knight</button>
            </div>
          </div>
          <div class="s-row">
            <label class="s-what" for="outfit"><span class="s-name">Mallow's outfit</span><span>Worn by whichever hamster has Mallow's own golden fur.</span></label>
            <select class="s-select" id="outfit"></select>
          </div>
          <div class="s-row">
            <span class="s-what"><span class="s-name" id="soundLabel">Sound</span><span>A ding when a session needs your OK, a chime when it's your turn.</span></span>
            <label class="switch"><input type="checkbox" id="sound" aria-labelledby="soundLabel"><i></i></label>
          </div>
        </section>

        <section class="card s-block" aria-labelledby="sNotify">
          <h2 id="sNotify">Notifications</h2>
          <div class="s-row">
            <span class="s-what"><span class="s-name" id="notifyLabel">Tell me when a session needs my OK or finishes</span><span>Only for sessions you aren't looking at, or for any session while Mallow is in the background. Off until you switch it on.</span></span>
            <label class="switch"><input type="checkbox" id="notify" aria-labelledby="notifyLabel"><i></i></label>
          </div>
          <p class="h-msg" id="notifyMsg" role="status" hidden></p>
        </section>

        <section class="card harness" aria-labelledby="hTitle">
          <div>
            <h2 id="hTitle">Claude Code settings</h2>
            <p class="meta">These cut requests Claude Code makes in the background. They don't change what Claude reads or how it thinks. They apply to sessions you start after switching them, and switching one off puts your old setting back.</p>
          </div>
          <ul class="rules" id="hTune"></ul>
          <div class="h-msg" id="tMsg" role="status" hidden></div>
          <div class="h-foot h-app" id="startupRow" hidden>
            <label class="toggle"><input type="checkbox" id="hStartup"> <span>Start Mallow with Windows</span></label>
          </div>
        </section>
      </div>
    </section>
  </main>
</div>

<dialog id="exp" aria-labelledby="expTitle">
  <h3 id="expTitle">Export for Claude</h3>
  <div class="note" id="expScope"></div>
  <textarea id="expText" readonly aria-label="Brief for Claude"></textarea>
  <div class="exp-row">
    <button type="button" class="btn" id="expCopy">Copy</button>
    <button type="button" class="btn ghost" id="expDl">Download .md</button>
    <button type="button" class="btn ghost" id="expClose">Close</button>
    <span class="ok-msg" id="expOk"></span>
  </div>
</dialog>
</body>
</html>
```

- [ ] **Step 4: Write `style.css`**

Replace `mallow/web/style.css` with:

```css
/* Mallow 2.0's window. Tokens per theme, then the shell, the Live tab (top bar, room, rows, detail), the room art,
   and the History and Settings styles moved from 1.0. Numbers that change use Nunito: its digits are already
   tabular; Fredoka's are not and it has no tnum, so Fredoka is for the wordmark, names and headings only. */
@font-face{font-family:Fredoka;font-weight:500;font-display:swap;src:url(fonts/fredoka-latin-500-normal.woff2) format("woff2")}
@font-face{font-family:Fredoka;font-weight:600;font-display:swap;src:url(fonts/fredoka-latin-600-normal.woff2) format("woff2")}
@font-face{font-family:Fredoka;font-weight:700;font-display:swap;src:url(fonts/fredoka-latin-700-normal.woff2) format("woff2")}
@font-face{font-family:Nunito;font-weight:400;font-display:swap;src:url(fonts/nunito-latin-400-normal.woff2) format("woff2")}
@font-face{font-family:Nunito;font-weight:600;font-display:swap;src:url(fonts/nunito-latin-600-normal.woff2) format("woff2")}
@font-face{font-family:Nunito;font-weight:700;font-display:swap;src:url(fonts/nunito-latin-700-normal.woff2) format("woff2")}
@font-face{font-family:Nunito;font-weight:800;font-display:swap;src:url(fonts/nunito-latin-800-normal.woff2) format("woff2")}

/* ------------------------------------------------------------ tokens */
:root{
  --s1:4px;--s2:8px;--s3:12px;--s4:16px;--s5:24px;--s6:32px;
  --gutter:16px;--bw:3px;--r-panel:22px;--r-inner:11px;--r-room:26px;
  --font-display:Fredoka,Nunito,system-ui,sans-serif;--font-body:Nunito,system-ui,sans-serif;
  --dur-micro:100ms;--dur-small:180ms;--dur-medium:250ms;--ease-out:cubic-bezier(.23,1,.32,1);
}
:root,[data-theme="day"]{
  color-scheme:light;
  --bg:#E8F3EA;--panel:#FFFDF8;--soft:#F1F7F2;--ink:#3D2A1E;--dim:#6E5A4C;--line:#4A2A17;--edge:#4A2A17;--rule:#E3D9CC;
  --accent:#D2452B;--accent-ink:#FFFFFF;--gold:#FFCD4D;--good:#3F8A5A;--warn:#C2412A;--chip:#F3EBDD;--bar:#6CC49A;
  --st-work-bg:#D9F0E1;--st-work-fg:#1E6A41;--st-ok-bg:#FFCD4D;--st-ok-fg:#3D2A1E;
  --st-turn-bg:#D8EAF8;--st-turn-fg:#1D5689;--st-idle-bg:#F0E8DA;--st-idle-fg:#6E5A4C;
  --row-hover:#F6F1E7;--row-sel:#FFF3CF;--sel-edge:#4A2A17;--focus:#2563C9;
  --meter-mid:#FFCD4D;--meter-hot:#C2412A;--tag-bg:#4A2A17;--tag-fg:#FFFDF8;
}
[data-theme="night"]{
  color-scheme:dark;
  --bg:#1A1E3A;--panel:#252B55;--soft:#2D3462;--ink:#F6EEDC;--dim:#B4B9DA;--line:#0E1230;--edge:#8B92C9;--rule:#3A4278;
  --accent:#FFCD4D;--accent-ink:#1A1E3A;--gold:#FFCD4D;--good:#8CD9A8;--warn:#FF9A84;--chip:#323A6C;--bar:#8FB5E8;
  --st-work-bg:#1F4A3E;--st-work-fg:#9FE6BF;--st-ok-bg:#FFCD4D;--st-ok-fg:#1A1E3A;
  --st-turn-bg:#1E3F66;--st-turn-fg:#A9D4FA;--st-idle-bg:#323A6C;--st-idle-fg:#B4B9DA;
  --row-hover:#2D3462;--row-sel:#3A4380;--sel-edge:#FFCD4D;--focus:#FFCD4D;
  --meter-mid:#FFCD4D;--meter-hot:#FF9A84;--tag-bg:#0E1230;--tag-fg:#F6EEDC;
}
[data-theme="knight"]{
  color-scheme:light;
  --bg:#EDE7F6;--panel:#FFFCF4;--soft:#F5F0FA;--ink:#3A2846;--dim:#6B5A78;--line:#3A2846;--edge:#3A2846;--rule:#E2DAEC;
  --accent:#B83A4E;--accent-ink:#FFFFFF;--gold:#FFD45E;--good:#3F8A5A;--warn:#B83A4E;--chip:#EFE7F7;--bar:#9C86D8;
  --st-work-bg:#D9F0E1;--st-work-fg:#1E6A41;--st-ok-bg:#FFD45E;--st-ok-fg:#3A2846;
  --st-turn-bg:#D8EAF8;--st-turn-fg:#1D5689;--st-idle-bg:#EFE7F7;--st-idle-fg:#6B5A78;
  --row-hover:#F5F0FA;--row-sel:#FFF3CF;--sel-edge:#3A2846;--focus:#2563C9;
  --meter-mid:#FFD45E;--meter-hot:#B83A4E;--tag-bg:#3A2846;--tag-fg:#FFFCF4;
}
@media (max-width:520px){:root{--gutter:12px}}

/* ------------------------------------------------------------ base */
*{box-sizing:border-box}
html,body{height:100%}
body{margin:0;overflow:hidden;background:var(--bg);color:var(--ink);font:600 14px/1.45 var(--font-body);-webkit-font-smoothing:antialiased}
button,select,input{font:inherit;color:inherit}
::selection{background:var(--gold);color:#3D2A1E}
:focus-visible{outline:3px solid var(--focus);outline-offset:2px}
[data-input="keyboard"] *,[data-input="keyboard"] *::before,[data-input="keyboard"] *::after{transition-duration:0ms!important}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.defs{position:absolute;width:0;height:0;overflow:hidden}
.ic *{vector-effect:non-scaling-stroke}
.display{font-family:var(--font-display);font-weight:600}
[hidden]{display:none!important}

/* ------------------------------------------------------------ shell and top bar */
.shell{height:100vh;height:100dvh;display:flex;flex-direction:column;gap:var(--s3);padding:0 var(--gutter) var(--gutter)}
.topbar{display:grid;grid-template-columns:auto minmax(0,1fr) auto auto;grid-template-areas:"brand summary limits tabs";align-items:center;column-gap:var(--s5);min-height:60px}
.brand{grid-area:brand;display:flex;align-items:center;gap:var(--s2)}
.brand img{display:block;border-radius:50%}
.wordmark{font:600 22px/1 var(--font-display)}
.summary{grid-area:summary;margin:0;display:flex;align-items:center;gap:var(--s2);min-width:0;font:800 15px/1.3 var(--font-body)}
.summary #summaryText{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.summary .dot{width:10px;height:10px;flex:none;border-radius:50%;background:var(--st-idle-fg)}
.summary[data-tone="needs_ok"] .dot{background:var(--gold);box-shadow:0 0 0 2px var(--edge)}
.summary[data-tone="your_turn"] .dot{background:var(--st-turn-fg)}
.summary[data-tone="working"] .dot{background:var(--st-work-fg)}
.summary[data-tone="offline"] .dot{background:var(--warn)}
.limits{grid-area:limits;display:flex;gap:var(--s4)}
.limit{display:grid;grid-template-columns:auto auto;align-items:center;column-gap:var(--s2);row-gap:3px;min-width:128px}
.limit-name{font:800 12px/1 var(--font-body);color:var(--dim)}
.limit-pct{justify-self:end;font:800 14px/1 var(--font-body);font-variant-numeric:tabular-nums}
.limit-bar{width:72px;height:10px;border:2px solid var(--edge);border-radius:999px;background:var(--panel);overflow:hidden}
.limit-bar i{display:block;height:100%;background:var(--bar);transform-origin:left;transform:scaleX(var(--p,0));transition:transform var(--dur-medium) var(--ease-out)}
.limit[data-level="mid"] .limit-bar i{background:var(--meter-mid)}
.limit[data-level="hot"] .limit-bar i{background:var(--meter-hot)}
.limit-reset{font:700 12px/1 var(--font-body);color:var(--dim);white-space:nowrap;font-variant-numeric:tabular-nums}
.tabs{grid-area:tabs;justify-self:end;display:flex;gap:3px;padding:4px;background:var(--panel);border:var(--bw) solid var(--line);border-radius:999px}
.tabs [role="tab"]{height:36px;padding:0 16px;border:0;border-radius:999px;background:transparent;font:800 14px/1 var(--font-body);cursor:pointer}
.tabs [role="tab"]:hover{background:var(--row-hover)}
.tabs [role="tab"][aria-selected="true"]{background:var(--line);color:var(--panel)}
[data-theme="night"] .tabs [role="tab"][aria-selected="true"]{background:var(--gold);color:#1A1E3A}
@media (max-width:899px){
  .topbar{grid-template-columns:auto minmax(0,1fr) auto;grid-template-areas:"brand summary tabs" "limits limits limits";row-gap:var(--s2);padding-top:var(--s2)}
}
@media (max-width:599px){
  .topbar{grid-template-columns:auto 1fr;grid-template-areas:"brand tabs" "summary summary" "limits limits"}
  .tabs [role="tab"]{height:32px;padding:0 12px}
}
.notice{display:flex;align-items:center;gap:var(--s3);padding:var(--s2) var(--s3);border:2.5px solid var(--gold);border-radius:14px;background:var(--panel)}
.notice p{flex:1;margin:0;font-size:14px;line-height:1.45}
.btn-s{display:inline-flex;align-items:center;justify-content:center;min-height:32px;min-width:44px;padding:0 12px;border:2px solid var(--edge);border-radius:999px;background:var(--panel);color:var(--ink);font:800 13px/1 var(--font-body);cursor:pointer;transition:transform var(--dur-micro) var(--ease-out)}
.btn-s:hover{background:var(--row-hover)}
.btn-s:active{transform:scale(.97)}

/* ------------------------------------------------------------ panels */
.panels{flex:1 1 0;min-height:0;position:relative}
.panel{height:100%;min-height:0}
.panel.scroll{overflow:auto;scrollbar-gutter:stable;font:400 16px/1.5 var(--font-body)}
.page{max-width:1180px;margin:0 auto;padding:4px 0 var(--s5);display:flex;flex-direction:column;gap:var(--s4)}

/* ------------------------------------------------------------ Live: room */
.live{display:grid;grid-template-rows:auto minmax(0,1fr);row-gap:var(--s3)}
.room{--room-h:min(42vh,calc((100vw - 2 * var(--gutter)) * .428));--room-h:min(42dvh,calc((100vw - 2 * var(--gutter)) * .428));
  position:relative;justify-self:center;width:min(100%,calc(var(--room-h) * 2.87));height:var(--room-h);margin-bottom:4px;
  border:var(--bw) solid var(--line);border-radius:var(--r-room);overflow:hidden;background:var(--panel);box-shadow:0 4px 0 var(--line)}
#scene{display:block;width:100%;height:100%;cursor:pointer;user-select:none;touch-action:manipulation}
.tags{position:absolute;inset:0;pointer-events:none}
.tag{position:absolute;left:0;top:0;transform:translate(-50%,-100%);display:flex;align-items:center;gap:4px;max-width:132px;padding:3px 8px;border-radius:8px;background:var(--tag-bg);color:var(--tag-fg);font:800 11.5px/1.25 var(--font-body);white-space:nowrap;pointer-events:auto;cursor:pointer;transition:opacity var(--dur-small) var(--ease-out)}
.tag span{overflow:hidden;text-overflow:ellipsis}
.tag .bang{display:grid;place-items:center;width:14px;height:14px;flex:none;border-radius:50%;background:var(--gold);color:#3D2A1E;font:800 10px/1 var(--font-body)}
.tag[data-selected]{background:var(--panel);color:var(--ink);box-shadow:0 0 0 2px var(--sel-edge)}
.tag.off{opacity:0;pointer-events:none}
.sel-ring{fill:none;stroke:var(--focus);stroke-width:3;stroke-dasharray:7 5}
.bubble{position:absolute;z-index:5;transform:translate(-50%,-100%);max-width:min(260px,calc(100% - 24px));min-width:96px;padding:8px 12px;border:3px solid #4A2A17;border-radius:18px;background:#FFFDF8;color:#3D2A1E;font:500 15px/1.35 var(--font-display);text-align:center;pointer-events:none;visibility:hidden;opacity:0;transition:opacity var(--dur-small) var(--ease-out),visibility 0s linear var(--dur-small)}
.bubble.show{visibility:visible;opacity:1;transition:opacity var(--dur-small) var(--ease-out)}
.bubble::after{content:"";position:absolute;left:50%;bottom:-10px;width:14px;height:14px;margin-left:-7px;background:#FFFDF8;border-right:3px solid #4A2A17;border-bottom:3px solid #4A2A17;transform:rotate(45deg)}

/* ------------------------------------------------------------ Live: deck, rows, detail */
.deck{min-height:0;display:grid;grid-template-columns:minmax(0,7fr) minmax(0,5fr);column-gap:var(--s3)}
.deck[data-empty]{grid-template-columns:minmax(0,1fr)}
.rows-panel,.detail{min-height:0;overflow:auto;scrollbar-gutter:stable;background:var(--panel);border:var(--bw) solid var(--line);border-radius:var(--r-panel)}
.rows-panel{padding:var(--s2);container-type:inline-size}
@media (max-width:879px){
  .deck{display:block;overflow:auto;scrollbar-gutter:stable}
  .rows-panel,.detail{overflow:visible}
  .detail{margin-top:var(--s3)}
}
.panel-title{display:flex;align-items:baseline;gap:var(--s2);margin:0 6px 6px;font:600 15px/1.2 var(--font-display)}
.count{font:800 12px/1 var(--font-body);color:var(--dim);font-variant-numeric:tabular-nums}
.rows{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:var(--s1)}
.row{position:relative;display:grid;grid-template-columns:36px 132px minmax(0,1fr) auto;grid-template-areas:"pic chip l1 m1" "pic chip l2 m2";column-gap:10px;row-gap:1px;align-items:center;min-height:50px;padding:6px 10px;border-radius:var(--r-inner);cursor:pointer}
.row:hover{background:var(--row-hover)}
.row[aria-selected="true"]{background:var(--row-sel);box-shadow:inset 0 0 0 2.5px var(--sel-edge)}
.row:focus-visible{outline:3px solid var(--focus);outline-offset:-6px}
.row[data-rest-first]{margin-top:22px}
.row[data-rest-first]::before{content:"Not in the room";position:absolute;left:6px;top:-18px;font:800 12px/1 var(--font-body);color:var(--dim)}
.row .portrait{grid-area:pic}
.row .state{grid-area:chip}
.r-l1{grid-area:l1;display:flex;align-items:baseline;gap:var(--s2);min-width:0}
.r-proj{flex:0 1 auto;max-width:55%;font:600 15px/1.25 var(--font-display);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.r-title{flex:1 1 0;min-width:0;font-size:13px;color:var(--dim);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.r-l2{grid-area:l2;min-width:0;font-size:13px;line-height:1.3;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.row[data-state="needs_ok"] .r-l2{font-weight:800}
.r-m1,.r-m2{display:flex;justify-content:flex-end;align-items:center;gap:var(--s2);font:800 12.5px/1.2 var(--font-body);font-variant-numeric:tabular-nums;white-space:nowrap}
.r-m1{grid-area:m1}
.r-m2{grid-area:m2;color:var(--dim)}
.r-notes{display:inline-flex;align-items:center;gap:3px;color:var(--warn)}
.r-timer{display:inline-flex;align-items:center;gap:3px;padding:1px 7px;border-radius:999px;background:var(--st-turn-bg);color:var(--st-turn-fg)}
.r-est{padding:0 6px;border:1.5px dashed currentColor;border-radius:999px;font-weight:700}
@container (max-width:460px){
  .row{grid-template-columns:32px auto minmax(0,1fr) auto;grid-template-areas:"pic l1 l1 m1" "pic chip l2 m2"}
  .row .portrait{width:32px;height:32px}
  .r-title{display:none}
  .r-proj{max-width:100%}
  .row .state{height:22px;padding:0 8px 0 6px;font-size:12px}
}
.state{display:inline-flex;align-items:center;justify-self:start;gap:5px;height:26px;padding:0 10px 0 8px;border-radius:999px;background:var(--st-idle-bg);color:var(--st-idle-fg);font:800 12.5px/1 var(--font-body);white-space:nowrap}
.state[data-state="working"]{background:var(--st-work-bg);color:var(--st-work-fg)}
.state[data-state="needs_ok"]{background:var(--st-ok-bg);color:var(--st-ok-fg);box-shadow:inset 0 0 0 2px var(--edge)}
.state[data-state="your_turn"]{background:var(--st-turn-bg);color:var(--st-turn-fg)}
.portrait{display:block;width:36px;height:36px;flex:none;border-radius:50%;background:var(--soft);border:2px solid var(--edge);overflow:hidden}
.portrait svg{display:block;width:100%;height:100%}
.portrait.lg{width:52px;height:52px}
.portrait.none{background:transparent;border:2px dashed var(--rule)}
.rows-more{display:block;width:100%;height:36px;margin-top:var(--s1);border:2px dashed var(--rule);border-radius:var(--r-inner);background:transparent;color:var(--dim);font:800 13px/1 var(--font-body);cursor:pointer}
.rows-more:hover{background:var(--row-hover);color:var(--ink)}
.empty{display:flex;align-items:center;gap:var(--s4);padding:var(--s4) var(--s3)}
.empty img{flex:none}
.empty-t{display:block;font:600 17px/1.3 var(--font-display)}
.empty p{max-width:46ch;margin:2px 0 0;color:var(--dim)}
.detail{display:flex;flex-direction:column;gap:var(--s3);padding:var(--s3) var(--s3) var(--s4)}
.d-head{display:flex;align-items:flex-start;gap:var(--s3)}
.d-id{flex:1;min-width:0}
.d-name{margin:0;font:600 20px/1.2 var(--font-display);overflow-wrap:anywhere}
.d-name:focus,.d-sec h3:focus{outline:none}
.d-title{margin:2px 0 0;font-size:14px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.d-meta{display:flex;flex-wrap:wrap;gap:2px var(--s3);margin:var(--s1) 0 0;font-size:12.5px;color:var(--dim)}
.d-activity{display:flex;align-items:center;gap:var(--s2);min-width:0;margin:0;padding:var(--s2) var(--s3);border-radius:var(--r-inner);background:var(--soft);font-weight:700}
.d-activity span{min-width:0;overflow-wrap:anywhere}
.d-activity[data-state="needs_ok"]{background:var(--st-ok-bg);color:var(--st-ok-fg);box-shadow:inset 0 0 0 2px var(--edge)}
.d-activity[data-state="your_turn"]{background:var(--st-turn-bg);color:var(--st-turn-fg)}
.d-meters{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:var(--s2)}
@media (max-width:519px){.d-meters{grid-template-columns:1fr 1fr}}
.m{min-width:0;padding:var(--s2) 10px;border-radius:var(--r-inner);background:var(--soft)}
.m-l{display:flex;justify-content:space-between;align-items:baseline;gap:6px;font:800 12px/1.2 var(--font-body);color:var(--dim)}
.m-v{font:800 17px/1.2 var(--font-body);color:var(--ink);font-variant-numeric:tabular-nums;white-space:nowrap}
.m-model{display:block;margin-top:2px;font-size:15px;overflow:hidden;text-overflow:ellipsis}
.m-bar{height:10px;margin-top:6px;border:2px solid var(--edge);border-radius:999px;background:var(--panel);overflow:hidden}
.m-bar i{display:block;height:100%;background:var(--bar);transform-origin:left;transform:scaleX(var(--p,0));transition:transform var(--dur-medium) var(--ease-out)}
.m.hot .m-bar i{background:var(--meter-hot)}
.m.cold{background:var(--st-idle-bg)}
.m-n{margin-top:var(--s1);font-size:12px;line-height:1.3;color:var(--dim)}
.d-sec h3{display:flex;align-items:baseline;gap:var(--s2);margin:0 0 6px;font:600 15px/1.2 var(--font-display)}
.helpers,.d-notes{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:var(--s1)}
.helpers li{display:flex;align-items:center;gap:var(--s2);min-width:0;font-size:13px}
.helpers .h-role{flex:none;font-weight:800}
.helpers .h-label{min-width:0;color:var(--dim);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.thumb{display:block;width:28px;height:28px;flex:none}
.thumb svg{display:block;width:100%;height:100%}
.d-more{margin:var(--s1) 0 0;font-size:12.5px;color:var(--dim)}
.d-note{display:grid;grid-template-columns:minmax(0,1fr) auto;column-gap:var(--s3);align-items:center;padding:var(--s2) 10px;border-radius:var(--r-inner);background:var(--soft)}
.d-note-t,.d-note p{grid-column:1}
.d-note-t{font-weight:800}
.d-note p{margin:2px 0 0;font-size:13px;color:var(--dim)}
.d-note .btn-s{grid-column:2;grid-row:1 / span 2}
.d-est{margin:0;font-size:13px;line-height:1.6;color:var(--dim)}
.d-est code{padding:1px 6px;border-radius:6px;background:var(--soft);color:var(--ink);font:12.5px/1.4 ui-monospace,Consolas,Menlo,monospace;overflow-wrap:anywhere}

/* ------------------------------------------------------------ room art */
.actor{cursor:pointer}
.shadow{fill:rgba(60,30,10,.17)}
.spr{transform-box:fill-box;transform-origin:50% 100%}
.actor.idle .spr{animation:breathe 2.8s ease-in-out infinite}
@keyframes breathe{50%{transform:scale(1.02,.975)}}
.actor.wave .spr{animation:hopsmall .7s ease-in-out infinite}
@keyframes hopsmall{50%{transform:translateY(-6px)}}
.actor.cheer .spr{animation:cheer .5s ease-in-out infinite}
@keyframes cheer{50%{transform:translateY(-14px) scale(.97,1.04)}}
.actor.sleep .spr{animation:sleepy 3.6s ease-in-out infinite}
@keyframes sleepy{50%{transform:scale(1.03,.96)}}
.actor.chew .spr{animation:chew .22s ease-in-out infinite}
@keyframes chew{50%{transform:scale(1.03,.97)}}
.actor.baby.fight .spr{animation:lunge .72s ease-in-out infinite}
@keyframes lunge{40%{transform:translateX(12px) translateY(-6px) rotate(4deg)}60%{transform:translateX(14px)}}
.actor.alertpose .spr{animation:alertbob 1s ease-in-out infinite}
@keyframes alertbob{50%{transform:translateY(-4px) rotate(-2deg)}}
.actor.fade{opacity:0;transition:opacity .3s}
.dragon.sleep .spr{animation:sleepy 4.2s ease-in-out infinite}
.dragon.dizzy .spr{animation:wobble 1.2s ease-in-out infinite}
@keyframes wobble{25%{transform:rotate(-3deg)}75%{transform:rotate(3deg)}}
.night-prop{filter:brightness(.72) saturate(.82) hue-rotate(-12deg)}
.wheel-spin.on{animation:spin 1.1s linear infinite}
.wheel-spin.on.fast{animation-duration:.7s}
@keyframes spin{to{transform:rotate(-360deg)}}
.fx{pointer-events:none}
.fx-float{animation:fxfloat 1.3s ease-out forwards}
@keyframes fxfloat{to{transform:translate(var(--dx,0px),-70px);opacity:0}}
.fx-pop{transform-box:fill-box;transform-origin:center;animation:fxpop .5s ease-out forwards}
@keyframes fxpop{0%{transform:scale(.3)}60%{transform:scale(1.15);opacity:1}100%{transform:scale(1.3);opacity:0}}
.seed-drop{animation:seeddrop .4s ease-in}   /* a falling seed speeds up: scene physics, not a UI response */
@keyframes seeddrop{from{transform:translateY(-120px)}}

/* ------------------------------------------------------------ History and Settings (moved from 1.0) */
.card{background:var(--panel);border:var(--bw) solid var(--line);border-radius:24px;padding:16px 20px}
.card h2{margin:0;font:600 21px/1.25 var(--font-display)}
.meta{color:var(--dim);font-size:14px;overflow-wrap:anywhere}
.btn{height:46px;padding:0 22px;border:3px solid var(--line);border-radius:999px;background:var(--accent);color:var(--accent-ink);font:600 17px var(--font-display);cursor:pointer;box-shadow:0 4px 0 var(--line);display:inline-flex;align-items:center;gap:8px}
.btn:active{transform:translateY(3px);box-shadow:0 1px 0 var(--line)}
.btn.ghost{background:var(--panel);color:var(--ink)}
.btn.small{height:38px;font-size:15px;padding:0 14px;box-shadow:0 3px 0 var(--line)}
.seg{display:flex;gap:3px;padding:4px;background:var(--panel);border:2.5px solid var(--line);border-radius:999px}
.seg button{border:0;background:transparent;border-radius:999px;height:40px;padding:0 14px;font-weight:800;font-size:14px;font-variant-numeric:tabular-nums;cursor:pointer;display:flex;align-items:center;gap:6px}
.seg button[aria-pressed="true"]{background:var(--line);color:var(--panel)}
[data-theme="night"] .seg button[aria-pressed="true"]{background:var(--gold);color:#1A1E3A}
.report h2.big{margin:10px 0 0;font:600 30px var(--font-display)}
.report .lead{margin:2px 0 0;color:var(--dim)}
.stats{display:flex;flex-wrap:wrap;align-items:center;gap:16px;margin-top:14px}
.dial{display:flex;align-items:center;gap:18px;flex:1 1 300px}
.dial .ring{position:relative;width:112px;height:112px;flex:none}
.dial .ring b{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font:600 34px var(--font-display)}
.figs{flex:2 1 380px;display:grid;grid-template-columns:repeat(auto-fit,minmax(118px,1fr));gap:4px 18px}
.fig{padding:8px 0;border-bottom:2px dashed var(--rule)}
.fig span{display:block;font-size:13px;font-weight:800;color:var(--dim)}
.fig b{font:600 24px var(--font-display)}
.fig b.warn{color:var(--warn)}
.controls{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin-top:16px;padding:8px 10px 8px 14px;background:var(--panel);border:3px solid var(--line);border-radius:999px}
.controls label{display:flex;align-items:center;gap:8px;font-weight:800;font-size:14px}
.controls select,.controls input{height:42px;border:2.5px solid var(--line);border-radius:999px;background:var(--soft);padding:0 12px;font-weight:700;font-size:14px;min-width:0}
.controls .grow{flex:1 1 180px}
.controls .grow input{width:100%}
@media (max-width:640px){.controls{border-radius:24px}}
.findings{display:flex;flex-direction:column;gap:12px;margin-top:14px}
.finding{display:flex;gap:16px;align-items:flex-start;background:var(--panel);border:3px solid var(--line);border-radius:22px;padding:14px 18px;text-align:left;width:100%;cursor:pointer}
.finding.static{cursor:default}
.finding .ico{width:48px;height:48px;flex:none;border-radius:16px;border:2.5px solid var(--line);display:flex;align-items:center;justify-content:center;background:#FFF0BF}
.finding .ico.claude{background:#FFE0D7}
.finding .main{flex:1;min-width:0}
.finding .k{display:flex;flex-wrap:wrap;align-items:center;gap:8px;font:600 19px var(--font-display)}
.finding .d{font-weight:700;margin-top:2px;overflow-wrap:anywhere}
.finding .f{font-size:14px;color:var(--dim);margin-top:2px}
.finding .in{font-size:13px;color:var(--dim);margin-top:4px;font-style:italic}
.finding .amt{text-align:right;flex:none;font:600 26px/1 var(--font-display);color:var(--warn)}
.finding .amt small{display:block;font:800 12px var(--font-body);color:var(--dim);margin-top:4px}
.chip{font:800 12px/1.2 var(--font-body);padding:3px 10px;border-radius:999px;border:2px solid var(--line);white-space:nowrap}
.chip.claude{background:var(--accent);color:var(--accent-ink)}
.chip.you{background:var(--gold);color:#3D2A1E}
.chip.info{background:var(--chip)}
.also{color:var(--dim);font-size:14px;margin:4px 0 0}
.proj{margin-top:18px}
.proj-head{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin-bottom:8px}
.proj-head h3{margin:0;font:600 21px var(--font-display);overflow-wrap:anywhere}
.proj .more{margin:8px 0 4px}
details.sess{background:var(--panel);border:3px solid var(--line);border-radius:22px;margin:10px 0;overflow:hidden;scroll-margin-top:20px}
details.sess.flash{animation:flash 1.1s}
@keyframes flash{30%{background:var(--chip)}}
details.sess summary{cursor:pointer;list-style:none;display:flex;flex-wrap:wrap;align-items:center;gap:10px;padding:12px 16px}
details.sess summary::-webkit-details-marker{display:none}
details.sess summary .t{flex:1 1 240px;min-width:0;font-weight:800;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.mini{background:var(--chip);border-radius:999px;padding:3px 10px;font-weight:700;font-size:13px;white-space:nowrap}
.mini.bad{background:#FFD9CF;color:#8A3A28}
.sess-body{border-top:2.5px dashed var(--rule);padding:14px 16px;display:flex;flex-direction:column;gap:10px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px}
.tiles div{background:var(--soft);border-radius:14px;padding:8px 12px}
.tiles span{display:block;font-size:12px;font-weight:800;color:var(--dim)}
.tiles b{font:600 18px var(--font-display)}
.note{font-size:13px;color:var(--dim);overflow-wrap:anywhere}
.box-empty{padding:18px;color:var(--dim);background:var(--panel);border:3px dashed var(--rule);border-radius:22px}
dialog{border:3px solid var(--line);border-radius:28px;background:var(--panel);color:var(--ink);padding:24px;width:min(720px,calc(100vw - 32px));box-shadow:0 6px 0 var(--line)}
dialog::backdrop{background:rgba(30,20,12,.45)}
dialog h3{margin:0;font:600 24px var(--font-display)}
dialog textarea{width:100%;height:320px;margin:12px 0;border:2.5px dashed var(--rule);border-radius:18px;background:var(--soft);color:var(--ink);font:12.5px/1.6 ui-monospace,Menlo,Consolas,monospace;padding:14px;resize:vertical}
.exp-row{display:flex;flex-wrap:wrap;align-items:center;gap:10px}
.ok-msg{color:var(--good);font-weight:800;font-size:14px}
.s-block,.harness{display:flex;flex-direction:column;gap:var(--s3)}
.s-row{display:flex;align-items:center;justify-content:space-between;gap:var(--s4);padding:10px 12px;border-radius:14px;background:var(--soft)}
.s-what{display:flex;flex-direction:column;min-width:0}
.s-what span{font-size:13px;color:var(--dim)}
.s-what .s-name{font-size:15px;font-weight:800;color:var(--ink)}
.s-select{height:40px;padding:0 12px;border:2.5px solid var(--line);border-radius:999px;background:var(--panel);font-weight:700;font-size:14px}
.rules{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}
.rules li{display:flex;align-items:center;gap:12px;background:var(--soft);border-radius:14px;padding:10px 12px}
.rules li .what{flex:1;min-width:0}
.rules li b{display:block;font-size:14px;overflow-wrap:anywhere}
.rules li span{display:block;font-size:13px;color:var(--dim)}
.rules li .rec{display:inline-block;margin-left:6px;font:700 11px var(--font-body);color:var(--good);border:2px solid currentColor;border-radius:999px;padding:0 6px;vertical-align:2px}
.switch{position:relative;width:46px;height:28px;flex:none}
.switch input{position:absolute;inset:0;opacity:0;cursor:pointer;margin:0}
.switch i{position:absolute;inset:0;border-radius:999px;background:var(--chip);border:2.5px solid var(--edge);transition:background var(--dur-micro)}
.switch i::after{content:"";position:absolute;top:3px;left:3px;width:17px;height:17px;border-radius:50%;background:var(--edge);transition:transform var(--dur-micro)}
.switch input:checked+i{background:var(--bar)}
.switch input:checked+i::after{transform:translateX(18px)}
.switch input:focus-visible+i{outline:3px solid var(--focus);outline-offset:2px}
.h-msg{border:2.5px dashed var(--rule);border-radius:14px;padding:8px 12px;font-size:14px;margin:0}
.h-foot{display:flex;flex-wrap:wrap;gap:18px}
.h-app{border-top:2.5px dashed var(--rule);padding-top:12px}
.toggle{display:flex;align-items:center;gap:8px;font-weight:700;font-size:14px;cursor:pointer}
.toggle input{width:18px;height:18px;accent-color:var(--accent)}

/* ------------------------------------------------------------ reduced motion: nobody walks or runs */
@media (prefers-reduced-motion:reduce){
  .spr,.wheel-spin.on,.seed-drop,.fx-float,.fx-pop,details.sess.flash{animation:none!important}
  .fx{display:none}
  *,*::before,*::after{transition-duration:150ms!important;transition-delay:0ms!important}
}
```

- [ ] **Step 5: Write `api.js`, `prefs.js`, `settings.js`, `history.js` and the first `main.js`**

Create `mallow/web/js/api.js`:

```js
/* Every call the page makes to the app. POSTs carry X-Mallow: 1, which the app requires. */
const POST_HEADERS = { 'Content-Type': 'application/json', 'X-Mallow': '1' };

async function get(path) {
  const r = await fetch(path, { cache: 'no-store' });
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}

async function post(path, body) {
  const r = await fetch(path, { method: 'POST', headers: POST_HEADERS, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}

export const getLive = (since) => get(`/api/live?since=${encodeURIComponent(since)}`);
export const getReport = () => get('/api/report');
export const getSettings = () => get('/api/settings');
export const postSettings = (body) => post('/api/settings', body);
export const ack = (id) => post('/api/ack', { id });
export const ackNotice = (id) => post('/api/notices/ack', { id });
export const sendView = (selected, foreground) => post('/api/view', { selected, foreground });
```

Create `mallow/web/js/prefs.js`:

```js
/* Choices kept in this browser profile (the native window keeps its storage between launches). */
export const THEMES = ['auto', 'day', 'night', 'knight'];
export const OUTFITS = ['none', 'party', 'flowers', 'bow', 'beanie', 'chef', 'crown'];
export const OUTFIT_NAMES = { none: 'No hat', party: 'Party hat', flowers: 'Flower crown', bow: 'Bow', beanie: 'Beanie', chef: 'Chef hat', crown: 'Crown' };

function read(key, fallback, allowed) {
  try {
    const raw = localStorage.getItem(`mallow.${key}`);
    const v = raw === null ? fallback : JSON.parse(raw);
    return allowed.includes(v) ? v : fallback;
  } catch (e) {
    return fallback;
  }
}

export const prefs = { theme: read('theme', 'auto', THEMES), hat: read('hat', 'none', OUTFITS), sound: read('sound', false, [true, false]) };

export function setPref(key, value) {
  prefs[key] = value;
  try { localStorage.setItem(`mallow.${key}`, JSON.stringify(value)); } catch (e) { /* storage unavailable: it lasts this visit */ }
}
```

Create `mallow/web/js/settings.js`:

```js
/* The Settings tab: look and sound, the notifications switch (spec 6.4), and Mallow 1.0's Claude Code switches
   and start-up option, moved here. Phase 4 redesigns this tab. */
import { getSettings, postSettings } from './api.js';
import { esc } from './logic.js';
import { prefs, OUTFITS, OUTFIT_NAMES } from './prefs.js';

const $ = (s) => document.querySelector(s);
const SAVED = 'Saved. It applies to Claude Code sessions you start from now on, and your old setting is kept so switching it off puts it back.';
const UNREACHABLE = "Mallow isn't reachable, so nothing changed. Is his window still open?";

export class Settings {
  constructor({ onTheme, onHat, onSound }) {
    this.state = null;
    $('#outfit').innerHTML = OUTFITS.map((o) => `<option value="${o}">${esc(OUTFIT_NAMES[o])}</option>`).join('');
    document.querySelectorAll('#themes button').forEach((b) => b.addEventListener('click', () => { onTheme(b.dataset.pick); this.renderLook(); }));
    $('#outfit').addEventListener('change', (e) => onHat(e.target.value));
    $('#sound').addEventListener('change', (e) => onSound(e.target.checked));
    $('#notify').addEventListener('change', (e) => this.setNotify(e.target));
    $('#hStartup').addEventListener('change', (e) => this.call({ action: 'startup', enabled: e.target.checked }));
    $('#hTune').addEventListener('change', async (e) => {
      const t = e.target;
      if (!t.dataset.tune) return;
      const r = await this.call({ action: 'switch', id: t.dataset.tune, enabled: t.checked });
      const msg = $('#tMsg');
      msg.hidden = false;
      msg.textContent = !r ? UNREACHABLE : r.ok ? SAVED : r.message;
    });
    this.renderLook();
  }

  show() { this.call(); }

  async call(body) {
    try {
      this.state = await (body ? postSettings(body) : getSettings());
      this.render();
      return this.state;
    } catch (e) {
      return null;
    }
  }

  async setNotify(box) {
    const r = await this.call({ action: 'notify', enabled: box.checked });
    const msg = $('#notifyMsg');
    msg.hidden = false;
    if (!r) { box.checked = !box.checked; msg.textContent = UNREACHABLE; return; }
    msg.textContent = !r.ok ? r.message : r.notify ? "On. Mallow tells you through your computer's notifications." : 'Off.';
  }

  render() {
    const s = this.state;
    if (!s) return;
    $('#hTune').innerHTML = (s.switches || []).map((t) => `<li><div class="what"><b>${esc(t.title)}${t.recommended ? '<span class="rec">recommended</span>' : ''}</b><span>${esc(t.desc)}</span></div>`
      + `<label class="switch"><input type="checkbox" data-tune="${esc(t.id)}" ${t.on ? 'checked' : ''} aria-label="${esc(t.title)}"><i></i></label></li>`).join('');
    $('#hStartup').checked = !!s.startup;
    $('#startupRow').hidden = !String(s.platform).startsWith('win');
    $('#notify').checked = !!s.notify;
  }

  renderLook() {
    document.querySelectorAll('#themes button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.pick === prefs.theme)));
    $('#outfit').value = prefs.hat;
    $('#sound').checked = !!prefs.sound;
  }
}
```

Create `mallow/web/js/history.js` (the 1.0 report code from `app.js`, wrapped in a class; logic unchanged except where the comments say):

```js
/* The History tab: Mallow 1.0's report of past sessions, moved here as it was (phase 4 redesigns it), minus the
   per-session mood face (spec 6.2's cut list). Two 1.0 bugs fixed on the way: one progress timer at a time, and
   the date range isn't switched to "All" while history is still being read. */
import { getReport } from './api.js';
import { esc, baseName as base, kTok } from './logic.js';
import { icon } from './art.js';

const $ = (s) => document.querySelector(s);
const pct = (x) => `${Math.round(x * 100)}%`;
const fmtU = (u) => (u >= 1e6 ? `${(u / 1e6).toFixed(1)}M` : u >= 1e3 ? `${Math.round(u / 1e3)}k` : String(Math.round(u)));
const fmtDate = (s) => (s ? new Date(s).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : '');
const fmtDay = (s) => (s ? new Date(s).toLocaleDateString([], { month: 'short', day: 'numeric' }) : '');
const fmtDur = (m) => (m >= 60 ? `${Math.floor(m / 60)}h ${m % 60}m` : `${m}m`);
const KIND_ICON = { 'Cold cache': 'other', 'Big tool result': 'read', 'Re-read file': 'read', 'Heavy start': 'plan', 'Long session': 'think', 'Subagent heavy': 'agent' };
const PAGE = 25;

function thrift(hit, wr) { return Math.max(0, Math.min(100, Math.round(100 * (0.7 * Math.min(hit / 0.9, 1) + 0.3 * Math.max(0, 1 - wr * 3))))); }
function prettyModel(m) { return m.replace(/^claude-/, '').replace(/(\d+)-(\d+)/g, '$1.$2').split('-').map((w) => (/^[a-z]+$/.test(w) ? w[0].toUpperCase() + w.slice(1) : w)).join(' '); }
function chipFor(w) { return w === 'claude' ? '<span class="chip claude">Claude can fix</span>' : w === 'you' ? '<span class="chip you">Your habit</span>' : w === 'info' ? '<span class="chip info">fyi</span>' : ''; }

function findingHTML(f, s, clickable) {
  const tag = clickable ? 'button' : 'div';
  return `<${tag} class="finding${clickable ? '' : ' static'}" ${clickable ? `data-sid="${esc(s.id)}" type="button"` : ''}>
    <span class="ico${f.who === 'claude' ? ' claude' : ''}">${icon(KIND_ICON[f.kind] || 'other', 24)}</span>
    <span class="main"><span class="k">${esc(f.kind)} ${chipFor(f.who)}</span><span class="d" style="display:block">${esc(f.detail)}</span><span class="f" style="display:block">${esc(f.fix)}</span>${clickable ? `<span class="in" style="display:block">in "${esc(s.title)}"</span>` : ''}</span>
    ${f.units ? `<span class="amt">${fmtU(f.units)}<small>units</small></span>` : ''}</${tag}>`;
}

function sessionHTML(s) {
  const t = s.tok, cw = (t.cw5 || 0) + (t.cw1h || 0);
  const extras = [`${s.prompts} prompt${s.prompts === 1 ? '' : 's'}`, `${s.calls} model calls`];
  if (s.subCalls) extras.push(`${s.subCalls} in subagents (${pct(s.subShare)} of usage)`);
  if (s.compactions) extras.push(`${s.compactions} compactions`);
  if (s.branch) extras.push(`branch ${s.branch}`);
  return `<details class="sess" id="s-${esc(s.id)}" data-sid="${esc(s.id)}"><summary>
    <span class="t">${esc(s.title)}</span><span class="mini">${fmtDate(s.end)}</span><span class="mini">${fmtDur(s.minutes)}</span>
    <span class="mini">${fmtU(s.cost)} units</span><span class="mini${s.hit < 0.7 ? ' bad' : ''}">cache ${pct(s.hit)}</span>
    ${s.findings.length ? `<span class="mini bad">${s.findings.length} flag${s.findings.length > 1 ? 's' : ''}</span>` : ''}</summary>
    <div class="sess-body"><div class="tiles">
      <div><span>Uncached in</span><b>${(t.in || 0).toLocaleString()}</b></div><div><span>Cache writes</span><b>${cw.toLocaleString()}</b></div>
      <div><span>Cache reads</span><b>${(t.cr || 0).toLocaleString()}</b></div><div><span>Output</span><b>${(t.out || 0).toLocaleString()}</b></div>
      <div><span>Peak context</span><b>${s.peak.toLocaleString()}</b></div><div><span>Start context</span><b>${s.baseline.toLocaleString()}</b></div></div>
    <div class="note">${esc(extras.join(' · '))}<br>Models: ${esc(s.models.map(([m, u]) => `${prettyModel(m)} ${pct(u)}`).join(', '))}${s.tools.length ? `<br>Tools: ${esc(s.tools.map(([n, c]) => `${n} ${c}`).join(', '))}` : ''}</div>
    ${s.findings.map((f) => findingHTML(f, s, false)).join('')}</div></details>`;
}

function brief(ss, scope) {
  const byP = {};
  ss.forEach((s) => { (byP[s.project] = byP[s.project] || []).push(s); });
  const parts = [];
  Object.entries(byP).forEach(([p, list]) => {
    const items = [];
    const bases = list.map((s) => s.baseline).filter(Boolean).sort((a, b) => a - b);
    const med = bases.length ? bases[Math.floor(bases.length / 2)] : 0;
    if (med >= 30000) items.push(`Sessions here start with about ${kTok(med)} tokens loaded before any work. Review CLAUDE.md and anything it imports, and cut what isn't needed in every session. Then list the MCP servers, plugins and skills this setup loads, and point out any this project doesn't use.`);
    const big = {};
    list.forEach((s) => s.findings.forEach((f) => {
      if (f.kind === 'Big tool result' && f.who === 'claude') {
        const key = `${f.tool}|${f.target}`;
        const e = big[key] = big[key] || { tool: f.tool, target: f.target || '(no target)', toks: 0, n: 0 };
        e.toks = Math.max(e.toks, f.toks); e.n += 1;
      }
    }));
    const groups = { Read: [], Bash: [], other: [] };
    Object.values(big).sort((a, b) => b.toks - a.toks).forEach((e) => groups[e.tool === 'Read' ? 'Read' : e.tool === 'Bash' ? 'Bash' : 'other'].push(e));
    const li = (e) => `   - ${e.tool === 'Read' || e.tool === 'Bash' ? '' : `${e.tool}: `}${e.target} (about ${kTok(e.toks)} tokens${e.n > 1 ? `, ${e.n} times` : ''})`;
    if (groups.Read.length) items.push(`These files were read in full and were large:\n${groups.Read.slice(0, 6).map(li).join('\n')}\n   Add a CLAUDE.md rule to read them by line range, and a few lines outlining what is in each so a full read is rarely needed. If one is this big because it does too much, suggest how to split it.`);
    if (groups.Bash.length) items.push(`These commands printed very long output:\n${groups.Bash.slice(0, 5).map(li).join('\n')}\n   Add a CLAUDE.md note on how to run each one quietly (a quiet flag, or piping through tail or grep), and use that form from now on.`);
    if (groups.other.length) items.push(`These tool calls returned large results:\n${groups.other.slice(0, 5).map(li).join('\n')}\n   Add guidance for narrowing them, like tighter search patterns or result limits.`);
    const rr = {};
    list.forEach((s) => s.findings.forEach((f) => { if (f.kind === 'Re-read file') rr[f.target] = Math.max(rr[f.target] || 0, f.count); }));
    const rre = Object.entries(rr).sort((a, b) => b[1] - a[1]).slice(0, 6);
    if (rre.length) items.push(`These files were re-read many times in one session:\n${rre.map(([t, n]) => `   - ${t} (${n} times)`).join('\n')}\n   Add a short summary of each to CLAUDE.md covering what lives where.`);
    const subs = list.filter((s) => s.findings.some((f) => f.kind === 'Subagent heavy')).length;
    if (subs) items.push(`Subagents used most of the usage in ${subs} session${subs > 1 ? 's' : ''}. Add a CLAUDE.md rule: use subagents for wide searches across many files, and handle quick lookups directly.`);
    if (!items.length) return;
    const d0 = fmtDay(list.map((s) => s.start).sort()[0]), ends = list.map((s) => s.end).sort(), d1 = fmtDay(ends[ends.length - 1]);
    const when = d0 === d1 ? `on ${d0}` : `from ${d0} to ${d1}`;
    parts.push(`## ${base(p)}\nPath: ${p}\nBased on ${list.length} Claude Code session${list.length > 1 ? 's' : ''} ${when}.\n\n${items.map((t, i) => `${i + 1}. ${t}`).join('\n\n')}`);
  });
  if (!parts.length) return `# Claude Code usage review\n\nNothing in ${scope} needs changes from Claude right now.\n`;
  return `# Claude Code usage review\n\nThese are patterns from my recent sessions that waste usage. Please make the changes below. Keep each new CLAUDE.md rule to one line, and show me the diff before committing.\n\n${parts.join('\n\n')}\n`;
}

export class History {
  constructor() {
    this.report = null;
    this.F = { range: '30', project: 'all', sort: 'new', q: '' };
    this.showAll = new Set();          // projects whose full session list is expanded
    this.started = false;
    this.timer = 0;                    // the one progress timer while history is being read
    this.briefText = '';
    this.briefName = '';
    this.searchTimer = 0;
    document.querySelectorAll('#range button').forEach((b) => b.addEventListener('click', () => { this.setRange(b.dataset.v); this.render(); }));
    $('#fProject').addEventListener('change', (e) => { this.F.project = e.target.value; this.render(); });
    $('#fSort').addEventListener('change', (e) => { this.F.sort = e.target.value; this.render(); });
    $('#fQ').addEventListener('input', (e) => {
      clearTimeout(this.searchTimer);
      this.searchTimer = setTimeout(() => { this.F.q = e.target.value.trim().toLowerCase(); this.render(); }, 200);
    });
    $('#sessions').addEventListener('click', (e) => {
      const b = e.target.closest('[data-more]');
      if (b) { this.showAll.add(b.dataset.more); this.render(); }
    });
    $('#report').addEventListener('click', (e) => {
      const ex = e.target.closest('[data-export]');
      if (ex) { this.openExport(ex.dataset.export); return; }
      const fd = e.target.closest('button.finding[data-sid]');
      if (!fd) return;
      const d = document.getElementById(`s-${fd.dataset.sid}`);
      if (d) { d.open = true; d.scrollIntoView({ block: 'start' }); d.classList.remove('flash'); void d.offsetWidth; d.classList.add('flash'); }
    });
    $('#exportAll').addEventListener('click', () => this.openExport(this.F.project === 'all' ? null : this.F.project));
    $('#expCopy').addEventListener('click', async () => {
      try { await navigator.clipboard.writeText(this.briefText); } catch (e) { const t = $('#expText'); t.select(); document.execCommand('copy'); }
      $('#expOk').textContent = 'Copied. Paste it into your project.';
    });
    $('#expDl').addEventListener('click', () => {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([this.briefText], { type: 'text/markdown' }));
      a.download = this.briefName;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
      $('#expOk').textContent = `Saved ${this.briefName}`;
    });
    $('#expClose').addEventListener('click', () => $('#exp').close());
  }

  show() {
    if (this.started) return;
    this.started = true;
    this.load();
    setInterval(() => this.load(), 5 * 60 * 1000);
  }

  async load() {
    clearTimeout(this.timer);
    try {
      this.report = await getReport();
      const report = this.report;
      const projects = [...new Set(report.sessions.map((s) => s.project))].sort((a, b) => base(a).localeCompare(base(b)));
      const sel = $('#fProject'), cur = this.F.project;
      sel.innerHTML = `<option value="all">All projects</option>${projects.map((p) => `<option value="${esc(p)}">${esc(base(p))}</option>`).join('')}`;
      sel.value = projects.includes(cur) ? cur : 'all';
      const now = Date.parse(report.generated);
      if (!report.building && this.F.range === '30' && !report.sessions.some((s) => now - Date.parse(s.end) <= 30 * 864e5)) this.setRange('all');
      this.render();
      if (report.building) {
        const p = report.progress || {};
        if (p.total) $('#repLead').textContent = `Reading your session history: ${p.done.toLocaleString()} of ${p.total.toLocaleString()} files. Mallow saves what he reads, so this is quick next time.`;
        this.timer = setTimeout(() => this.load(), 3000);
      }
    } catch (e) {
      $('#repLead').textContent = 'Session history shows up here when Mallow is opened with its launcher.';
    }
  }

  filtered() {
    const report = this.report, F = this.F;
    if (!report) return [];
    const now = Date.parse(report.generated);
    return report.sessions.filter((s) => {
      if (F.range !== 'all' && now - Date.parse(s.end) > (+F.range) * 864e5) return false;
      if (F.project !== 'all' && s.project !== F.project) return false;
      if (F.q && !`${s.title} ${s.project} ${s.branch}`.toLowerCase().includes(F.q)) return false;
      return true;
    });
  }

  render() {
    const report = this.report, F = this.F;
    if (!report) return;
    const ss = this.filtered();
    let cost = 0, waste = 0, cr = 0, den = 0;
    ss.forEach((s) => { cost += s.cost; waste += s.waste; cr += s.tok.cr || 0; den += s.den; });
    const hit = den ? cr / den : 0, wr = cost ? waste / cost : 0, score = thrift(hit, wr);
    const label = F.range === 'all' ? 'all time' : `the last ${F.range} days`;
    const none = !report.sessions.length;
    $('#repLead').textContent = none ? `No Claude Code sessions yet. Mallow reads them from ${report.root || 'your .claude/projects folder'} as you use Claude Code.`
      : ss.length ? `${ss.length} session${ss.length === 1 ? '' : 's'} from ${label}. Usage is in relative units: cached reads are cheap, cache writes and output cost more, and bigger models multiply it.`
        : `No sessions from ${label}${F.q ? ' match your search' : ''}.`;
    $('#dialV').textContent = ss.length ? score : '-';
    $('#dialArc').setAttribute('stroke-dasharray', `${((ss.length ? score : 0) / 100) * 276.5} 277`);
    $('#fHit').textContent = ss.length ? pct(hit) : '-';
    $('#fUse').textContent = fmtU(cost);
    $('#fWaste').textContent = fmtU(waste);
    $('#fCount').textContent = ss.length;

    const all = [];
    ss.forEach((s) => s.findings.forEach((f) => all.push([f, s])));
    const top = all.filter(([f]) => f.units > 0).sort((x, y) => y[0].units - x[0].units).slice(0, 8);
    const kinds = {};
    all.forEach(([f]) => { kinds[f.kind] = (kinds[f.kind] || 0) + 1; });
    let h = top.length ? '' : `<div class="box-empty">${ss.length ? 'Nothing big to report here. Mallow approves.' : 'Nothing to show yet.'}</div>`;
    top.forEach(([f, s]) => { h += findingHTML(f, s, true); });
    const rest = Object.entries(kinds).filter(([k]) => !top.some(([f]) => f.kind === k));
    if (rest.length) h += `<p class="also">Also seen: ${rest.map(([k, n]) => `${esc(k.toLowerCase())} (${n})`).join(', ')}. Open a session for details.</p>`;
    $('#findings').innerHTML = h;

    const byP = {};
    ss.forEach((s) => { (byP[s.project] = byP[s.project] || []).push(s); });
    const order = Object.entries(byP).sort((x, y) => y[1].reduce((t, s) => t + s.cost, 0) - x[1].reduce((t, s) => t + s.cost, 0));
    const sorter = { new: (x, y) => Date.parse(y.end) - Date.parse(x.end), cost: (x, y) => y.cost - x.cost, waste: (x, y) => y.waste - x.waste }[F.sort];
    const narrowed = F.range !== 'all' || F.q || F.project !== 'all';
    h = order.length ? '' : `<div class="box-empty">${none ? 'Your sessions will be listed here.' : narrowed ? 'No sessions match. Try a wider range or clear the search.' : 'No sessions to show.'}</div>`;
    order.forEach(([p, list]) => {
      h += `<div class="proj"><div class="proj-head"><h3 title="${esc(p)}">${esc(base(p))}</h3><span class="mini">${fmtU(list.reduce((t, s) => t + s.cost, 0))} units</span><button type="button" class="btn small ghost" data-export="${esc(p)}">Export for Claude</button></div>`;
      const sorted = list.sort(sorter), shown = this.showAll.has(p) ? sorted : sorted.slice(0, PAGE);
      shown.forEach((s) => { h += sessionHTML(s); });
      if (shown.length < sorted.length) h += `<button type="button" class="btn small ghost more" data-more="${esc(p)}">Show all ${sorted.length} sessions</button>`;
      h += '</div>';
    });
    const open = new Set([...document.querySelectorAll('details.sess[open]')].map((d) => d.dataset.sid));   // keep open ones open
    $('#sessions').innerHTML = h;
    document.querySelectorAll('details.sess').forEach((d) => { if (open.has(d.dataset.sid)) d.open = true; });
  }

  setRange(v) {
    this.F.range = v;
    document.querySelectorAll('#range button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.v === v)));
  }

  openExport(project) {
    const F = this.F;
    const ss = project ? this.filtered().filter((s) => s.project === project) : this.filtered();
    const scope = project ? base(project) : (F.project === 'all' ? 'all projects' : base(F.project));
    this.briefText = brief(ss, scope);
    this.briefName = `claude-usage-brief-${(project ? base(project) : F.project === 'all' ? 'all' : base(F.project)).replace(/[^a-z0-9]+/gi, '-').toLowerCase()}.md`;
    $('#expScope').textContent = `${scope} · ${ss.length} session${ss.length === 1 ? '' : 's'} · only fixes Claude can make`;
    $('#expText').value = this.briefText;
    $('#expOk').textContent = '';
    $('#exp').showModal();
  }
}
```

(The middle dots in History's text are 1.0's and stay until phase 4 redesigns the tab.)

Create `mallow/web/js/main.js` (first version; Tasks 7 and 8 replace it):

```js
/* Mallow's window: tabs, the poll loop, the one-time notice, the theme, and what the page tells the app about
   itself. Task 7 adds the rows and the detail; Task 8 the room's hamsters. */
import * as api from './api.js';
import { prefs, setPref } from './prefs.js';
import { effectiveTheme, plural } from './logic.js';
import { loadSprites } from './art.js';
import { roomMarkup, wheelMarkup } from './rooms.js';
import { History } from './history.js';
import { Settings } from './settings.js';

const $ = (s) => document.querySelector(s);
const html = document.documentElement;
const app = { seq: null, offset: 0, records: [], selected: null, acked: new Set(), theme: null };

/* keyboard use turns transitions off (design-craft motion rule) */
addEventListener('keydown', () => { html.dataset.input = 'keyboard'; });
addEventListener('pointerdown', () => { delete html.dataset.input; });

function applyTheme() {
  const t = effectiveTheme(prefs.theme);
  html.dataset.theme = t;
  if (t === app.theme) return;
  app.theme = t;
  $('#roomArt').innerHTML = roomMarkup(t);
  $('#wheelLayer').innerHTML = wheelMarkup(t);
}

/* the one-time notice (spec 8.1); "Got it" hides it even if a poll in flight still lists it */
function renderNotice(list) {
  const n = list.find((x) => !app.acked.has(x.id));
  const box = $('#notice');
  box.hidden = !n;
  if (n && box.dataset.id !== n.id) { box.dataset.id = n.id; $('#noticeText').textContent = n.text; }
}
$('#noticeOk').addEventListener('click', () => {
  const id = $('#notice').dataset.id;
  if (!id) return;
  app.acked.add(id);
  $('#notice').hidden = true;
  api.ackNotice(id).catch(() => {});
});

function onLive(data) {
  app.offset = data.now - Date.now() / 1000;
  app.seq = data.seq;
  app.records = data.records || [];
  $('#summary').dataset.tone = 'idle';
  $('#summaryText').textContent = app.records.length ? plural(app.records.length, 'live session') : 'No sessions right now';
  renderNotice(data.notices || []);
}

function offline() {
  $('#summary').dataset.tone = 'offline';
  $('#summaryText').textContent = location.protocol === 'file:' ? 'Open Mallow with its launcher' : 'Not connected to Mallow';
}

async function poll() {
  try {
    onLive(await api.getLive(app.seq ?? 0));
    html.dataset.ready = '1';
  } catch (e) {
    console.error(e);
    offline();
  }
}
async function loop() { await poll(); setTimeout(loop, 1000); }        // one request at a time

/* the app decides notifications (spec 6.4), so it needs to know what the window shows */
let viewKey = '';
const inFront = () => document.visibilityState === 'visible' && document.hasFocus();
function sendView(force = false) {
  const key = `${app.selected}|${inFront()}`;
  if (!force && key === viewKey) return;
  viewKey = key;
  api.sendView(app.selected, inFront()).catch(() => { viewKey = ''; });
}
addEventListener('focus', () => sendView());
addEventListener('blur', () => sendView());
document.addEventListener('visibilitychange', () => sendView());
setInterval(() => { if (inFront()) sendView(true); }, 10000);

/* tabs: Left and Right move between them, Home and End jump (ARIA tabs pattern, automatic activation) */
function initTabs(history, settings) {
  const tabs = [...document.querySelectorAll('[role="tab"]')];
  const show = (tab, focus) => {
    for (const t of tabs) {
      const on = t === tab;
      t.setAttribute('aria-selected', String(on));
      t.tabIndex = on ? 0 : -1;
      document.getElementById(t.getAttribute('aria-controls')).hidden = !on;
    }
    if (focus) tab.focus();
    if (tab.id === 'tab-history') history.show();
    if (tab.id === 'tab-settings') settings.show();
  };
  tabs.forEach((t, i) => {
    t.addEventListener('click', () => show(t, false));
    t.addEventListener('keydown', (e) => {
      const j = { ArrowRight: (i + 1) % tabs.length, ArrowLeft: (i - 1 + tabs.length) % tabs.length, Home: 0, End: tabs.length - 1 }[e.key];
      if (j === undefined) return;
      e.preventDefault();
      show(tabs[j], true);
    });
  });
}

async function start() {
  const history = new History();
  const settings = new Settings({
    onTheme: (v) => { setPref('theme', v); applyTheme(); },
    onHat: (v) => setPref('hat', v),
    onSound: (v) => setPref('sound', v),
  });
  initTabs(history, settings);
  try {
    await loadSprites();
  } catch (e) {
    $('#summaryText').textContent = "Mallow couldn't load his pictures. Open him with the launcher.";
    return;
  }
  applyTheme();
  setInterval(applyTheme, 20000);
  html.dataset.settled = '1';
  sendView(true);
  loop();
}
start();
```

Delete the 1.0 page scripts: `git rm mallow/web/app.js mallow/web/art.js mallow/web/rooms.js`.

- [ ] **Step 6: Run the tests to see them pass**

Run: `python -m unittest discover -s tests -p test_server.py -v`, `python -m unittest discover -s tests -p test_page_logic.py -v`, `node --test "tests/js/*.test.mjs"`, then `python -m unittest discover -s tests`.
Expected: all `OK` (`OK (skipped=2)` for the whole suite).

- [ ] **Step 7: Look at it**

Run: `python tools/demo.py --check --out .superpowers/shots-phase3`
Expected: screenshots in `.superpowers/shots-phase3` (git-ignored); the only `FAIL` lines are about rows, hamsters and "Show 2 more" (Tasks 7 and 8 add them). No `page scrolls`, `runs past the window`, `room is` or `height changes` lines.

Open `.superpowers/shots-phase3/three-day-1240x900.png`, `three-night-1240x900.png` and `three-day-420x560.png` (Read tool) and confirm: the top bar on one line at 1240 (wordmark, "3 live sessions" and the tabs; the plan-limit meters come in Task 7) and on two lines at 420; the room art inside a rounded ink frame no taller than about 42% of the window; an empty Sessions panel below. Then start `python tools/demo.py three --seconds 120` in the background and run `node tools/page_check.mjs --url <its address> --out .superpowers/shots-phase3 --name tab-history --tab history --sizes 1240x900` and the same with `--tab settings`; confirm History shows 1.0's report ("No Claude Code sessions yet...") and Settings shows Look and sound, Notifications and Claude Code settings.

- [ ] **Step 8: Commit**

```bash
git add mallow/web/index.html mallow/web/style.css mallow/web/js/api.js mallow/web/js/prefs.js mallow/web/js/main.js mallow/web/js/history.js mallow/web/js/settings.js tests/test_server.py tests/test_page_logic.py
git commit -m "Window shell: top bar, tabs, fixed-height Live tab, History and Settings moved

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(`git rm` already staged the three deleted files.)

---
### Task 7: Rows, detail and the top bar's summary and meters

**Files:**
- Create: `mallow/web/js/sessions.js`
- Replace: `mallow/web/js/main.js` (second version)

**Interfaces:**
- Consumes: `logic.js` (Task 3), `furs.js` and `layout.js` (Task 4), `art.js` `ICONS`, `api.js` (Task 6); the DOM from Task 6.
- Produces:
  - `sessions.js`: `PLUGIN_LINE`, `stateChip(state) -> string`, `class Sessions({onSelect(id), onDismiss(alertId)})` with `render(view)` (view: any of `{records, limits, roomIds, furs, selected, now, connected}`; `now` in Unix seconds, server-corrected) and `announce(text)`.
  - `main.js` (second version): computes `roomIds` (`pickRoom`), `furs` (`assignFurs`), `selected` (`defaultSelection`), fills `#furDefs`, ticks the timers every second, announces `state`/`ended` events, dismisses notes optimistically and keeps dismissed ones hidden until the app drops them.

- [ ] **Step 1: Write `sessions.js`**

There is no DOM test runner here; the rules this module uses are tested in `logic.js`. This module is checked by the screenshot check in Step 4 (rows and notes counts, "Show 2 more") and by looking.

Create `mallow/web/js/sessions.js`:

```js
/* The Live tab's words (spec 6.1): the top bar's one-line summary and plan-limit meters, one row per session (the
   room's cast; the rest behind "Show N more") and the selected session's detail. The rows are a listbox: Up, Down,
   Home and End move the selection, which the room follows. The rules behind the words are in logic.js. */
import { esc, baseName, cap, kTok, plural, STATE_LABEL, NOTES_MAX, rowsView, summaryText, summaryTone, limitMeters,
  rowCacheTimer, ctxInfo, cacheInfo, activityText, rowLabel } from './logic.js';
import { portraitMarkup, filterId } from './furs.js';
import { ICONS } from './art.js';
import { BABIES_SHOWN } from './layout.js';

const $ = (s) => document.querySelector(s);
export const PLUGIN_LINE = '/plugin install mallow --marketplace MeekTheSneak/Mallow-Claude-Helper';
const ROLE_NAMES = { explore: 'Explorer', plan: 'Planner', test: 'Tester', review: 'Reviewer', docs: 'Librarian', dev: 'Coder', security: 'Guard', worker: 'Helper' };
const STATE_ICONS = {
  working: '<path d="M19.5 12a7.5 7.5 0 0 1-13.3 4.8M4.5 12a7.5 7.5 0 0 1 13.3-4.8"/><path d="M18 3.5v3.7h-3.7M6 20.5v-3.7h3.7"/>',
  needs_ok: '<path d="M12 4.5v9.5"/><path d="M12 19v.01"/>',
  your_turn: '<path d="M4.5 5.5h15v10h-9l-4.5 3.5v-3.5h-1.5z"/>',
  idle: '<path d="M7.5 7h9l-9 10h9"/>',
};

function svgIcon(paths, size = 14) {
  return `<svg class="ic" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${paths}</svg>`;
}

/** A state chip: icon and words, never colour alone. */
export function stateChip(state) {
  const s = STATE_LABEL[state] ? state : 'idle';
  return `<span class="state" data-state="${s}">${svgIcon(STATE_ICONS[s])}<span>${STATE_LABEL[s]}</span></span>`;
}

function activityIcon(r) {
  if (r.state === 'working') return svgIcon(ICONS[(r.activity && r.activity.kind) || 'think'] || ICONS.think, 18);
  return svgIcon(r.state === 'idle' ? ICONS.other : STATE_ICONS[r.state], 18);
}

function babyThumb(fur) {
  const f = filterId(fur);
  return `<span class="thumb" aria-hidden="true"><svg viewBox="10 4 214 214" focusable="false"><image href="sprites/b-ginger-idle.png" width="234" height="242"${f ? ` filter="url(#${f})"` : ''}/></svg></span>`;
}

export class Sessions {
  constructor({ onSelect, onDismiss }) {
    this.onSelect = onSelect;
    this.onDismiss = onDismiss;
    this.el = { summary: $('#summary'), summaryText: $('#summaryText'), limits: $('#limits'), rows: $('#rows'),
      count: $('#rowsCount'), more: $('#rowsMore'), empty: $('#rowsEmpty'), deck: $('.deck'), detail: $('#detail'),
      announcer: $('#announcer') };
    this.v = { records: [], limits: [], roomIds: [], furs: new Map(), selected: null, now: Date.now() / 1000, connected: false };
    this.expanded = false;
    this.copied = false;
    this.keys = { limits: '', rows: '', detail: '' };
    this.said = [];
    this.sayTimer = 0;
    this.el.rows.addEventListener('click', (e) => { const li = e.target.closest('[role="option"]'); if (li) this.onSelect(li.dataset.id); });
    this.el.rows.addEventListener('keydown', (e) => this.onRowsKey(e));
    this.el.more.addEventListener('click', () => { this.expanded = !this.expanded; this.draw(); });
    this.el.detail.addEventListener('click', (e) => {
      const ack = e.target.closest('[data-ack]');
      if (ack) { this.onDismiss(ack.dataset.ack); return; }
      if (e.target.closest('#copyPlugin')) this.copy();
    });
  }

  /** view: any of {records, limits, roomIds, furs, selected, now, connected}. */
  render(view) {
    Object.assign(this.v, view);
    this.draw();
  }

  draw() {
    this.drawSummary();
    this.drawLimits();
    this.drawRows();
    this.drawDetail();
  }

  drawSummary() {
    const { connected, records } = this.v, el = this.el;
    if (!connected) {
      el.summary.dataset.tone = 'offline';
      el.summaryText.textContent = location.protocol === 'file:' ? 'Open Mallow with its launcher' : 'Not connected to Mallow';
      return;
    }
    el.summary.dataset.tone = summaryTone(records);
    el.summaryText.textContent = summaryText(records);
  }

  drawLimits() {
    const ms = limitMeters(this.v.limits, this.v.now * 1000);
    this.el.limits.hidden = !ms.length;
    const key = JSON.stringify(ms);
    if (key === this.keys.limits) return;
    this.keys.limits = key;
    this.el.limits.innerHTML = ms.map((m) => `<div class="limit" data-level="${m.level}" role="group" aria-label="${esc(`${m.name} limit ${m.pct}%${m.reset ? `, resets ${m.reset}` : ''}`)}">`
      + `<span class="limit-name">${esc(m.name)}</span><span class="limit-pct">${m.pct}%</span>`
      + `<span class="limit-bar" aria-hidden="true"><i style="--p:${(m.pct / 100).toFixed(3)}"></i></span>`
      + `<span class="limit-reset">${m.reset ? `resets ${esc(m.reset)}` : ''}</span></div>`).join('');
  }

  rowSig(r, now) {
    return [r.id, r.state, r.title, r.project, activityText(r, now), ctxInfo(r).short, !!rowCacheTimer(r, now),
      r.alertCount || 0, (r.subagents || []).length, !!r.estimated, this.v.furs.get(r.id) ?? -1];
  }

  drawRows() {
    const { records, roomIds, now, selected, connected } = this.v, el = this.el;
    const { shown, rest } = rowsView(records, roomIds);
    if (!rest.length) this.expanded = false;
    const list = this.expanded ? [...shown, ...rest] : shown;
    el.count.textContent = records.length ? String(records.length) : '';
    el.more.hidden = !rest.length;
    el.more.textContent = this.expanded ? 'Show fewer' : `Show ${rest.length} more`;
    el.more.setAttribute('aria-expanded', String(this.expanded));
    el.empty.hidden = records.length > 0 || !connected;
    el.deck.toggleAttribute('data-empty', !records.length);
    const tabStop = list.some((r) => r.id === selected) ? selected : (list[0] && list[0].id);
    const key = JSON.stringify([list.map((r) => this.rowSig(r, now)), selected, tabStop, shown.length]);
    if (key === this.keys.rows) { this.tickRows(now); return; }
    this.keys.rows = key;
    const active = document.activeElement;
    const focusId = active && el.rows.contains(active) ? active.dataset.id : null;
    el.rows.innerHTML = list.map((r, i) => this.rowHTML(r, now, r.id === tabStop, this.expanded && i === shown.length)).join('');
    if (focusId) {
      const li = el.rows.querySelector(`[data-id="${CSS.escape(focusId)}"]`);
      if (li) li.focus();
    }
  }

  /* the cache timers count down in place, so a click is never lost to a re-render */
  tickRows(now) {
    for (const t of this.el.rows.querySelectorAll('[data-timer]')) {
      const r = this.v.records.find((x) => x.id === t.dataset.timer);
      const left = r && rowCacheTimer(r, now);
      if (left) t.lastElementChild.textContent = left;
    }
  }

  rowHTML(r, now, tabbable, restFirst) {
    const sel = r.id === this.v.selected, ctx = ctxInfo(r).short, timer = rowCacheTimer(r, now);
    const subs = (r.subagents || []).length;
    const m1 = (ctx ? `<span title="Context">${esc(ctx)}</span>` : '')
      + (r.alertCount ? `<span class="r-notes">${svgIcon(ICONS.note, 13)}${plural(r.alertCount, 'note')}</span>` : '');
    const m2 = (timer ? `<span class="r-timer" data-timer="${esc(r.id)}" title="The cache cools in">${svgIcon(ICONS.timer, 13)}<span>${timer}</span></span>` : '')
      + (subs ? `<span>${plural(subs, 'subagent')}</span>` : '')
      + (r.estimated ? '<span class="r-est" title="From the transcript. Install the Mallow plugin for exact status.">estimated</span>' : '');
    return `<li role="option" class="row" data-id="${esc(r.id)}" data-state="${esc(r.state)}" aria-selected="${sel}" tabindex="${tabbable ? 0 : -1}" aria-label="${esc(rowLabel(r, now))}"${restFirst ? ' data-rest-first' : ''}>`
      + `${portraitMarkup(this.v.furs.get(r.id))}${stateChip(r.state)}`
      + `<span class="r-l1"><span class="r-proj">${esc(baseName(r.project) || 'Session')}</span><span class="r-title">${esc(r.title)}</span></span>`
      + `<span class="r-l2">${esc(cap(activityText(r, now)))}</span>`
      + `<span class="r-m1">${m1}</span><span class="r-m2">${m2}</span></li>`;
  }

  onRowsKey(e) {
    const opts = [...this.el.rows.querySelectorAll('[role="option"]')];
    const i = opts.indexOf(document.activeElement);
    if (i < 0) return;
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); this.onSelect(opts[i].dataset.id); return; }
    const j = { ArrowDown: Math.min(opts.length - 1, i + 1), ArrowUp: Math.max(0, i - 1), Home: 0, End: opts.length - 1 }[e.key];
    if (j === undefined) return;
    e.preventDefault();
    opts[j].focus();
    this.onSelect(opts[j].dataset.id);           // selection follows focus
  }

  drawDetail() {
    const { records, selected, now, furs } = this.v, d = this.el.detail;
    const r = records.find((x) => x.id === selected);
    if (!r) { d.hidden = true; this.keys.detail = ''; return; }
    d.hidden = false;
    const fur = furs.get(r.id), ctx = ctxInfo(r), cache = cacheInfo(r, now);
    const notes = (r.alerts || []).slice(0, NOTES_MAX), subs = r.subagents || [];
    const key = JSON.stringify([r.id, r.state, r.title, r.project, r.branch, r.model, r.estimated, activityText(r, now),
      ctx, cache.cold, cache.value === '-', r.ctxKnown, r.ctxWindow, subs.map((s) => [s.id, s.role, s.label]),
      notes.map((n) => n.id), r.alertCount, fur ?? -1, this.copied]);
    if (key === this.keys.detail) { this.tickDetail(cache); return; }
    this.keys.detail = key;
    const active = document.activeElement;
    const had = active && d.contains(active) ? (active.dataset.ack || active.id || 'detailTitle') : null;
    d.innerHTML = this.detailHTML(r, fur, ctx, cache, notes, subs, now);
    if (had) {                                    // keep the keyboard where it was, or on the next note
      const back = d.querySelector(`[data-ack="${CSS.escape(had)}"]`) || d.querySelector(`[id="${CSS.escape(had)}"]`)
        || d.querySelector('[data-ack]') || d.querySelector('#notesTitle') || d.querySelector('#detailTitle');
      if (back) back.focus();
    }
  }

  tickDetail(cache) {
    const d = this.el.detail;
    const v = d.querySelector('[data-cache-v]'), bar = d.querySelector('[data-cache-bar]'), n = d.querySelector('[data-cache-n]');
    if (v) v.textContent = cache.value;
    if (bar) bar.style.setProperty('--p', cache.share.toFixed(3));
    if (n) n.textContent = cache.note;
  }

  detailHTML(r, fur, ctx, cache, notes, subs, now) {
    const name = baseName(r.project) || 'Session';
    const meta = (r.branch ? `<span>Branch ${esc(r.branch)}</span>` : '')
      + `<span>${r.estimated ? 'Estimated from the transcript' : 'Exact, from the plugin'}</span>`;
    const win = r.ctxKnown && r.ctxWindow ? `${kTok(r.ctxWindow)} token window` : 'Window not known yet';
    let h = `<header class="d-head">${portraitMarkup(fur, 'lg')}<div class="d-id"><h2 class="d-name" id="detailTitle" tabindex="-1">${esc(name)}</h2>`
      + `<p class="d-title">${esc(r.title)}</p><p class="d-meta">${meta}</p></div>${stateChip(r.state)}</header>`;
    h += `<p class="d-activity" data-state="${esc(r.state)}">${activityIcon(r)}<span>${esc(cap(activityText(r, now)))}</span></p>`;
    h += '<div class="d-meters">'
      + `<div class="m${ctx.hot ? ' hot' : ''}"><div class="m-l"><span>Context</span><span class="m-v">${esc(ctx.value)}</span></div>`
      + `<div class="m-bar" aria-hidden="true"><i style="--p:${ctx.share.toFixed(3)}"></i></div><div class="m-n">${esc(ctx.note)}</div></div>`
      + `<div class="m${cache.cold ? ' cold' : ''}"><div class="m-l"><span>Cache</span><span class="m-v" data-cache-v>${esc(cache.value)}</span></div>`
      + `<div class="m-bar" aria-hidden="true"><i data-cache-bar style="--p:${cache.share.toFixed(3)}"></i></div><div class="m-n" data-cache-n>${esc(cache.note)}</div></div>`
      + `<div class="m"><div class="m-l"><span>Model</span></div><span class="m-v m-model">${esc(r.model || 'Not known yet')}</span><div class="m-n">${esc(win)}</div></div>`
      + '</div>';
    if (subs.length) {
      h += `<section class="d-sec"><h3>Subagents <span class="count">${subs.length}</span></h3><ul class="helpers">`
        + subs.slice(0, BABIES_SHOWN).map((s) => `<li>${babyThumb(fur)}<span class="h-role">${esc(ROLE_NAMES[s.role] || s.type || 'Helper')}</span><span class="h-label">${esc(s.label)}</span></li>`).join('')
        + `</ul>${subs.length > BABIES_SHOWN ? `<p class="d-more">and ${subs.length - BABIES_SHOWN} more</p>` : ''}</section>`;
    }
    if (r.alertCount) {
      const count = r.alertCount > notes.length ? `newest ${notes.length} of ${r.alertCount}` : String(r.alertCount);
      h += `<section class="d-sec"><h3 id="notesTitle" tabindex="-1">Notes <span class="count">${count}</span></h3><ul class="d-notes">`
        + notes.map((n) => `<li class="d-note"><span class="d-note-t">${esc(n.title)}</span><p>${esc(n.detail)}</p><button type="button" class="btn-s" data-ack="${esc(n.id)}" aria-label="Dismiss: ${esc(n.title)}">Dismiss</button></li>`).join('')
        + '</ul></section>';
    }
    if (r.estimated) {
      h += `<p class="d-est">Estimated from the transcript, so Mallow can't see permission prompts here. Install the Mallow plugin in Claude Code for exact status: <code>${esc(PLUGIN_LINE)}</code> <button type="button" class="btn-s" id="copyPlugin">${this.copied ? 'Copied' : 'Copy'}</button></p>`;
    }
    return h;
  }

  async copy() {
    try {
      await navigator.clipboard.writeText(PLUGIN_LINE);
    } catch (e) {
      this.announce("Couldn't copy. Select the line and copy it by hand");
      return;
    }
    this.copied = true;
    this.draw();
    this.announce('Copied the install line');
    setTimeout(() => { this.copied = false; this.draw(); }, 2000);
  }

  /** Say something through the polite live region; messages within 0.8 s are read together. */
  announce(text) {
    this.said.push(text);
    clearTimeout(this.sayTimer);
    this.sayTimer = setTimeout(() => {
      const msg = `${this.said.join('. ')}.`;
      this.said = [];
      this.el.announcer.textContent = '';
      setTimeout(() => { this.el.announcer.textContent = msg; }, 50);   // cleared first, so a repeat is read again
    }, 800);
  }
}
```

- [ ] **Step 2: Replace `main.js` (second version)**

Replace `mallow/web/js/main.js` with:

```js
/* Mallow's window: polls the app every second and hands the live records to the rows and the detail; tabs, the
   one-time notice, the theme, and what the page tells the app about itself. Task 8 adds the room's hamsters. */
import * as api from './api.js';
import { prefs, setPref } from './prefs.js';
import { effectiveTheme, pickRoom, assignFurs, defaultSelection } from './logic.js';
import { loadSprites } from './art.js';
import { roomMarkup, wheelMarkup } from './rooms.js';
import { furFilterDefs } from './furs.js';
import { Sessions } from './sessions.js';
import { History } from './history.js';
import { Settings } from './settings.js';

const $ = (s) => document.querySelector(s);
const html = document.documentElement;
const app = { seq: null, offset: 0, connected: false, records: [], limits: [], roomIds: [], furs: new Map(),
  selected: null, acked: new Set(), dismissed: new Set(), theme: null };
let sessions = null;

/* keyboard use turns transitions off (design-craft motion rule) */
addEventListener('keydown', () => { html.dataset.input = 'keyboard'; });
addEventListener('pointerdown', () => { delete html.dataset.input; });

const nowSec = () => Date.now() / 1000 + app.offset;
const view = () => ({ records: app.records, limits: app.limits, roomIds: app.roomIds, furs: app.furs,
  selected: app.selected, now: nowSec(), connected: app.connected });

function applyTheme() {
  const t = effectiveTheme(prefs.theme);
  html.dataset.theme = t;
  if (t === app.theme) return;
  app.theme = t;
  $('#roomArt').innerHTML = roomMarkup(t);
  $('#wheelLayer').innerHTML = wheelMarkup(t);
}

function select(id) {
  if (!id || id === app.selected) return;
  app.selected = id;
  sessions.render(view());
  sendView();
}

/* a dismissed note goes at once; it stays hidden if a poll in flight still lists it */
function dismiss(id) {
  app.dismissed.add(id);
  app.records = app.records.map((r) => hideDismissed(r));
  sessions.render(view());
  api.ack(id).catch(() => {});
}
function hideDismissed(r) {
  const all = r.alerts || [];
  const alerts = all.filter((a) => !app.dismissed.has(a.id));
  return alerts.length === all.length ? r : { ...r, alerts, alertCount: Math.max(0, (r.alertCount || 0) - (all.length - alerts.length)) };
}

function handleEvent(ev) {
  const who = ev.project || 'A session';
  if (ev.type === 'state' && ev.from) {
    if (ev.to === 'needs_ok') sessions.announce(`${who} needs your OK`);
    else if (ev.to === 'your_turn' && (ev.from === 'working' || ev.from === 'needs_ok')) sessions.announce(`Your turn in ${who}`);
  } else if (ev.type === 'ended') {
    sessions.announce(`${who} ended`);
  }
}

/* the one-time notice (spec 8.1); "Got it" hides it even if a poll in flight still lists it */
function renderNotice(list) {
  const n = list.find((x) => !app.acked.has(x.id));
  const box = $('#notice');
  box.hidden = !n;
  if (n && box.dataset.id !== n.id) { box.dataset.id = n.id; $('#noticeText').textContent = n.text; }
}
$('#noticeOk').addEventListener('click', () => {
  const id = $('#notice').dataset.id;
  if (!id) return;
  app.acked.add(id);
  $('#notice').hidden = true;
  api.ackNotice(id).catch(() => {});
});

function onLive(data) {
  app.offset = data.now - Date.now() / 1000;
  const first = app.seq === null || data.seq < app.seq;     // a restarted app counts events from zero again
  app.seq = data.seq;
  app.connected = true;
  app.records = (data.records || []).map(hideDismissed);
  app.limits = data.limits || [];
  app.roomIds = pickRoom(app.records);
  app.furs = assignFurs(app.furs, app.records.filter((r) => app.roomIds.includes(r.id)));
  const was = app.selected;
  app.selected = defaultSelection(app.records, app.selected);
  sessions.render(view());
  if (!first) for (const ev of data.events || []) handleEvent(ev);
  renderNotice(data.notices || []);
  if (app.selected !== was) sendView();
}

async function poll() {
  try {
    onLive(await api.getLive(app.seq ?? 0));
    html.dataset.ready = '1';
  } catch (e) {
    console.error(e);
    app.connected = false;
    sessions.render(view());
  }
}
async function loop() { await poll(); setTimeout(loop, 1000); }        // one request at a time

/* the app decides notifications (spec 6.4), so it needs to know what the window shows */
let viewKey = '';
const inFront = () => document.visibilityState === 'visible' && document.hasFocus();
function sendView(force = false) {
  const key = `${app.selected}|${inFront()}`;
  if (!force && key === viewKey) return;
  viewKey = key;
  api.sendView(app.selected, inFront()).catch(() => { viewKey = ''; });
}
addEventListener('focus', () => sendView());
addEventListener('blur', () => sendView());
document.addEventListener('visibilitychange', () => sendView());
setInterval(() => { if (inFront()) sendView(true); }, 10000);

/* tabs: Left and Right move between them, Home and End jump (ARIA tabs pattern, automatic activation) */
function initTabs(history, settings) {
  const tabs = [...document.querySelectorAll('[role="tab"]')];
  const show = (tab, focus) => {
    for (const t of tabs) {
      const on = t === tab;
      t.setAttribute('aria-selected', String(on));
      t.tabIndex = on ? 0 : -1;
      document.getElementById(t.getAttribute('aria-controls')).hidden = !on;
    }
    if (focus) tab.focus();
    if (tab.id === 'tab-history') history.show();
    if (tab.id === 'tab-settings') settings.show();
  };
  tabs.forEach((t, i) => {
    t.addEventListener('click', () => show(t, false));
    t.addEventListener('keydown', (e) => {
      const j = { ArrowRight: (i + 1) % tabs.length, ArrowLeft: (i - 1 + tabs.length) % tabs.length, Home: 0, End: tabs.length - 1 }[e.key];
      if (j === undefined) return;
      e.preventDefault();
      show(tabs[j], true);
    });
  });
}

async function start() {
  $('#furDefs').innerHTML = furFilterDefs();
  sessions = new Sessions({ onSelect: select, onDismiss: dismiss });
  const history = new History();
  const settings = new Settings({
    onTheme: (v) => { setPref('theme', v); applyTheme(); },
    onHat: (v) => setPref('hat', v),
    onSound: (v) => setPref('sound', v),
  });
  initTabs(history, settings);
  try {
    await loadSprites();
  } catch (e) {
    $('#summaryText').textContent = "Mallow couldn't load his pictures. Open him with the launcher.";
    return;
  }
  applyTheme();
  setInterval(applyTheme, 20000);
  setInterval(() => sessions.render({ now: nowSec() }), 1000);         // cache timers
  html.dataset.settled = '1';
  sendView(true);
  loop();
}
start();
```

- [ ] **Step 3: Run the unit tests**

Run: `node --test "tests/js/*.test.mjs"` and `python -m unittest discover -s tests -p test_page_logic.py -v`
Expected: Node `ℹ fail 0`; Python `OK` (the import check covers `sessions.js`).

- [ ] **Step 4: Check and look**

Run: `python tools/demo.py --check --out .superpowers/shots-phase3`
Expected: the only `FAIL` lines are `N hamsters for M rows` (the room comes in Task 8). Rows: one 1, three 3, eight 6, needs-ok 3, alerts 6; `eight` and `alerts` show `Show 2 more`; notes at most 3; `height changes` absent.

Open `eight-day-1240x900.png`, `alerts-day-1240x900.png`, `three-day-1240x900.png`, `three-night-1240x900.png` and `eight-day-420x560.png` (Read tool) and check against the Design direction: summary "1 needs your OK, 2 ready for you, 3 working, 2 idle" (eight); the 5-hour meter red at 92% and Week gold at 71% (eight); six rows in first-seen order, each with a portrait in a different fur, a state chip with icon and words, the project name, title and activity; the timer pill (under a minute, a 5-minute cache) on the your-turn row of `three`; the detail with its Context, Cache and Model tiles and, in `alerts`, the selected needs-your-OK session showing "Notes newest 3 of 12" with three Dismiss buttons. At 420 x 560 the deck scrolls inside and nothing spills sideways. The estimated session in `eight` is idle, so it waits behind "Show 2 more". To see its `estimated` pill and the install hint: write a scratch file `show-more.js` containing `document.getElementById('rowsMore').click(); document.querySelector('[data-id="s8-demo"]').click(); true`, start `python tools/demo.py eight --seconds 120` in the background, and run `node tools/page_check.mjs --url <its address> --out .superpowers/shots-phase3 --name eight-more --sizes 1240x900 --eval <path to show-more.js>`; the screenshot shows "Not in the room", the two idle rows and the dotfiles detail with the install line and Copy button.

- [ ] **Step 5: Commit**

```bash
git add mallow/web/js/sessions.js mallow/web/js/main.js
git commit -m "Session rows, the selected session's detail, and the top bar's summary and meters

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 8: The room: a hamster per session

**Files:**
- Create: `mallow/web/js/room.js`
- Replace: `mallow/web/js/main.js` (final version)

**Interfaces:**
- Consumes: `art.js`, `rooms.js`, `layout.js` (`roomLayout`, `babySpots`, `visibleTags`, `BABIES_SHOWN`), `furs.js` (`filterId`), `logic.js` (`esc`, `baseName`); the scene DOM from Task 6; `main.js` from Task 7.
- Produces:
  - `room.js`: `class Room({svg, roomEl, tagsEl, bubbleEl, onSelect(id)})` with `setTheme(theme)` (call after `loadSprites()`), `setHat(hat)`, `setSound(on)`, `setSelected(id)`, `update(list, furs)` (list: the records in the room, at most 6; furs: Map id -> fur index), `say(id, text, ms)`, `sfx(name)` (`ding`, `tada`, `pop`, `chirp`), `isSettled() -> boolean`. Each hamster's `<g>` in `#actors` has classes `actor mallow hamster`, plus `leaving` while it walks out.
  - `main.js` (final): the room follows the records and the selection; a hamster click selects its session; a needs-your-OK event dings, a your-turn event chimes and the hamster says "Your turn!"; `data-settled` follows `room.isSettled()`.

- [ ] **Step 1: Write `room.js`**

The room's rules (who stands where, which tags show, furs) are already tested in Tasks 3 and 4; this module walks hamsters to those places and draws them. It is checked by the hamster count in the screenshot check (Step 3) and by looking.

Create `mallow/web/js/room.js`:

```js
/* The room (spec 6.2): every live session is a hamster. What it does is what its session is doing: on the wheel =
   working (2 runners; more run on the floor beside it), holding the sign = needs your OK, waving at the door =
   your turn, asleep = idle, walking out of the door = ended. In Knight, working means fighting the dragon.
   layout.js says where each one stands and furs.js what it wears. With prefers-reduced-motion nobody walks or
   runs: hamsters appear in their places and poses still change. */
import { SPR, WORLD, INK, kFor, characterMarkup, propMarkup, mallowPose, babyPose, hasOwnHelmet, HAT_SPRITE,
  GEAR_SPRITE } from './art.js';
import { layoutFor, roomMarkup, wheelMarkup } from './rooms.js';
import { roomLayout, babySpots, visibleTags, BABIES_SHOWN } from './layout.js';
import { filterId } from './furs.js';
import { esc, baseName } from './logic.js';

const SVGNS = 'http://www.w3.org/2000/svg';
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const rand = (a, b) => a + Math.random() * (b - a);
const pick = (xs) => xs[Math.floor(Math.random() * xs.length)];
const FRAME_TIMES = { run: [95, 95, 95, 95], walk: [150, 150, 150, 150], fight: [520, 150, 130, 300] };
const DRAGON_TIMES = [700, 420, 260, 520];         // ready, breathe in, small flame, big flame
const WALK = 150, BABY_WALK = 190;                 // scene units per second
const FADE_MS = 300;
const SEED_LINES = ['Crunchy, thanks!', 'Mm, sunflower.', 'Saving half for later.', 'Best seed yet.'];

/* Each pose is built once and kept; switching poses only shows one and hides the last
   (rebuilding the picture every frame made characters blink out while it reloaded). */
class PoseStack {
  constructor(el) { this.el = el; this.map = new Map(); this.cur = null; this.curKey = null; }
  show(key, build) {
    if (key === this.curKey) return;
    let g = this.map.get(key);
    if (!g) {
      g = document.createElementNS(SVGNS, 'g');
      g.innerHTML = build();
      this.el.appendChild(g);
      this.map.set(key, g);
    }
    if (this.cur) this.cur.setAttribute('display', 'none');
    g.removeAttribute('display');
    this.cur = g;
    this.curKey = key;
  }
}

class Actor {
  constructor(layer, kind, id, behind = false) {
    this.kind = kind;
    this.look = { face: 'normal', item: null, hat: null, gear: null, fur: 'ginger' };
    this.filter = null;
    this.size = 1; this.x = 0; this.y = 0; this.rot = 0; this.flip = -1; this.shadow = true;
    this.cls = 'idle'; this.frame = 0; this.frameAt = 0;
    this.blinkUntil = 0; this.nextBlink = performance.now() + rand(2500, 5000);
    this.hop = null;
    this.el = document.createElementNS(SVGNS, 'g');
    this.el.dataset.id = id;
    this.el.setAttribute('class', `actor ${kind} idle`);
    this.poses = new PoseStack(this.el);
    if (behind && layer.firstChild) layer.insertBefore(this.el, layer.firstChild); else layer.appendChild(this.el);
  }

  setCls(c) {
    if (c === this.cls) return;
    this.el.classList.remove(this.cls);
    this.el.classList.add(c);
    this.cls = c;
    this.frame = 0;
  }

  pose(now, knight) {
    if (this.kind === 'mallow') return mallowPose(this.look, this.cls, this.frame, now < this.blinkUntil, knight);
    return babyPose(this.look, this.cls, this.frame);
  }

  wear(pose) {
    if (hasOwnHelmet(pose)) return [];
    if (this.kind === 'mallow') return pose !== 'm-sleep' && this.look.hat && HAT_SPRITE[this.look.hat] ? [HAT_SPRITE[this.look.hat]] : [];
    return this.look.gear && GEAR_SPRITE[this.look.gear] ? [GEAR_SPRITE[this.look.gear]] : [];
  }

  tick(now, env) {
    const times = FRAME_TIMES[this.cls];
    if (times && !env.reduced && now - this.frameAt > times[this.frame % times.length]) { this.frame = (this.frame + 1) % 4; this.frameAt = now; }
    if (this.cls === 'idle' && !env.reduced && now > this.nextBlink) { this.blinkUntil = now + 150; this.nextBlink = now + rand(2800, 5600); }
    const pose = this.pose(now, env.knight), wear = this.wear(pose);
    const key = [pose, this.flip, this.size.toFixed(3), wear.join(','), this.shadow, this.filter || ''].join('|');
    this.poses.show(key, () => characterMarkup(pose, { k: kFor(this.kind) * this.size, faceRight: this.flip === 1, wear,
      shadow: this.shadow, ref: this.kind === 'mallow' ? 'm-idle' : 'b-ginger-idle', filter: this.filter }));
    this.el.setAttribute('transform', `translate(${this.x.toFixed(1)} ${this.y.toFixed(1)}) rotate(${this.rot.toFixed(1)})`);
  }

  height() { return WORLD[this.kind] * this.size; }

  /* the top of the sprite shown, so tags and bubbles sit above hats and raised paws */
  headY() {
    const spr = SPR[this.poses.curKey ? this.poses.curKey.split('|')[0] : ''];
    const h = spr ? spr.h * kFor(this.kind) * this.size : this.height();
    const hat = this.look.hat || this.look.gear === 'knight' ? 0.22 : 0;
    return this.y - h * (1 + hat);
  }

  remove() { this.el.remove(); }
}

/* walking: true on arrival */
function stepTo(a, tx, dt, speed) {
  const d = tx - a.x;
  if (Math.abs(d) < 2) { a.x = tx; return true; }
  a.flip = d > 0 ? 1 : -1;
  a.x += Math.sign(d) * Math.min(Math.abs(d), speed * dt);
  return Math.abs(tx - a.x) < 2;
}
function hop(a, x1, y1, ms, then) { a.hop = { x0: a.x, y0: a.y, x1, y1, t0: performance.now(), ms, then }; }
function runHop(a, now) {
  if (!a.hop) return false;
  const h = a.hop, t = clamp((now - h.t0) / h.ms, 0, 1);
  a.x = h.x0 + (h.x1 - h.x0) * t;
  a.y = h.y0 + (h.y1 - h.y0) * t - Math.sin(Math.PI * t) * a.height() * 0.4;
  if (t >= 1) { const cb = h.then; a.hop = null; if (cb) cb(); }
  return true;
}

/* One session's hamster, its babies and its name tag. */
class Hamster {
  constructor(room, id) {
    this.room = room;
    this.id = id;
    this.actor = new Actor(room.layer, 'mallow', id);
    this.actor.el.classList.add('hamster');
    const select = (e) => { e.stopPropagation(); room.onSelect(id); };
    this.actor.el.addEventListener('click', select);
    this.actor.el.addEventListener('mouseenter', () => { room.hovered = id; });
    this.actor.el.addEventListener('mouseleave', () => { if (room.hovered === id) room.hovered = null; });
    this.tag = document.createElement('div');
    this.tag.className = 'tag off';
    this.tag.addEventListener('click', select);
    room.tagsEl.appendChild(this.tag);
    this.place = null;
    this.inWheel = false;
    this.leaving = false;
    this.gone = false;
    this.removeAt = 0;
    this.task = null;
    this.seed = null;
    this.lastPow = 0;
    this.fur = 0;
    this.tagKey = '';
    this.subagents = [];
    this.babies = new Map();
    const L = room.L();
    this.actor.x = L.door;
    this.actor.y = L.floor;
  }

  setInfo(info, fur) {
    this.subagents = info.subagents || [];
    this.fur = fur;
    this.actor.filter = filterId(fur);
    this.dress();
    const name = baseName(info.project) || 'Session';
    const key = `${name}|${info.state}`;
    if (key !== this.tagKey) {
      this.tagKey = key;
      this.tag.innerHTML = `${info.state === 'needs_ok' ? '<span class="bang">!</span>' : ''}<span>${esc(name)}</span>`;
      this.tag.title = name;
    }
  }

  /* outfits are worn by whoever has Mallow's own fur; in Knight everyone wears a helmet */
  dress() {
    const room = this.room;
    this.actor.look.hat = room.theme === 'knight' ? 'helmet' : this.fur === 0 && room.hat !== 'none' ? room.hat : null;
  }

  free() {
    return !this.leaving && !this.task && !this.actor.hop && !!this.place && (this.place.pose === 'wave' || this.place.pose === 'sleep');
  }

  fighting() {
    return !this.leaving && !!this.place && this.place.pose === 'fight' && Math.abs(this.actor.x - this.place.x) <= 2;
  }

  settled() {
    if (this.leaving || this.task || this.actor.hop || !this.place) return false;
    const there = this.place.inWheel ? this.inWheel : !this.inWheel && Math.abs(this.actor.x - this.place.x) <= 2;
    return there && [...this.babies.values()].every((b) => !b.leaving && b.atSpot);
  }

  leave() {
    this.leaving = true;
    this.cancelTask();
    this.actor.el.classList.add('leaving');
    this.syncBabies();
  }

  stay() {
    this.leaving = false;
    this.gone = false;
    this.actor.el.classList.remove('leaving', 'fade');
  }

  cancelTask() {
    this.task = null;
    if (this.seed) { this.seed.claimed = false; this.seed = null; }
  }

  destroy() {
    this.cancelTask();
    this.actor.remove();
    this.tag.remove();
    for (const b of this.babies.values()) b.actor.remove();
    this.babies.clear();
  }

  /* straight to its place: the first paint, a theme change */
  snap() {
    const a = this.actor, p = this.place;
    a.hop = null;
    this.cancelTask();
    this.dress();
    if (!p) return;
    this.inWheel = !!p.inWheel;
    a.x = p.x; a.y = p.y; a.rot = p.inWheel ? p.rot : 0; a.size = p.size; a.shadow = !p.inWheel;
    if (p.inWheel) { a.flip = -1; a.setCls('run'); }
    for (const b of this.babies.values()) { b.actor.x = a.x; b.actor.y = this.room.L().floor + 10; }
  }

  step(now, dt, env) {
    const a = this.actor, L = this.room.L();
    if (this.gone || runHop(a, now)) return;
    if (this.leaving) {
      if (this.inWheel) {
        this.inWheel = false; a.rot = 0; a.shadow = true; a.size = 1;
        if (!env.reduced) { hop(a, L.work, L.floor, 380); return; }
      }
      a.y = L.floor; a.size = 1;
      if (env.reduced || stepTo(a, L.door, dt, WALK)) {
        this.gone = true;
        this.removeAt = now + (env.reduced ? 0 : FADE_MS);
        a.el.classList.add('fade');
        a.setCls('idle');
        return;
      }
      a.setCls('walk');
      return;
    }
    const p = this.place;
    if (!p) return;
    if (this.task && p.pose !== 'wave' && p.pose !== 'sleep') this.cancelTask();     // called back to work
    if (this.task) { this.task(now, dt, env); return; }
    if (p.inWheel) {
      if (this.inWheel || env.reduced) {
        this.inWheel = true;
        a.x = p.x; a.y = p.y; a.rot = p.rot; a.size = p.size; a.flip = -1; a.shadow = false;
        a.setCls('run');
        return;
      }
      a.rot = 0; a.shadow = true; a.size = 1;
      if (Math.abs(a.x - L.work) > 2 || Math.abs(a.y - L.floor) > 2) { a.y = L.floor; a.setCls('walk'); stepTo(a, L.work, dt, WALK); return; }
      a.flip = -1; a.setCls('idle'); a.shadow = false; a.size = p.size;
      hop(a, p.x, p.y, 450, () => { this.inWheel = true; a.rot = p.rot; });
      return;
    }
    if (this.inWheel) {                              // out of the wheel first
      this.inWheel = false; a.rot = 0; a.shadow = true; a.size = p.size;
      if (!env.reduced) { hop(a, L.work, L.floor, 420); return; }
    }
    a.rot = 0; a.shadow = true; a.size = p.size;
    if (env.reduced) { a.x = p.x; a.y = p.y; }
    if (Math.abs(a.x - p.x) > 2) { a.y = p.y; a.setCls('walk'); stepTo(a, p.x, dt, WALK); return; }
    a.x = p.x; a.y = p.y;
    this.strike(p.pose, now, env);
  }

  /* hold the pose of its state */
  strike(pose, now, env) {
    const a = this.actor;
    if (pose === 'run') { a.flip = -1; a.setCls('run'); }
    else if (pose === 'fight') {
      a.flip = 1;
      a.setCls('fight');
      if (!env.reduced && now - this.lastPow > 1400) { this.lastPow = now; this.room.fxPow(a.x + 70 * a.size, a.y - 70 * a.size); }
    } else if (pose === 'sign') a.setCls('alertpose');
    else if (pose === 'wave') { a.flip = 1; a.setCls(env.knight ? 'cheer' : 'wave'); }
    else a.setCls('sleep');
  }

  /* a free hamster fetches a seed, eats it, and goes back to its place */
  fetch(seed) {
    const a = this.actor;
    let eatUntil = 0;
    this.seed = seed;
    seed.claimed = true;
    this.task = (now, dt, env) => {
      const L = this.room.L();
      if (!eatUntil) {
        const tx = clamp(seed.x - 38 * (Math.sign(seed.x - a.x) || 1), 40, 960);
        a.y = L.floor; a.size = Math.max(a.size, 0.84); a.rot = 0; a.shadow = true;
        if (!env.reduced && Math.abs(a.x - tx) > 2) { a.setCls('walk'); stepTo(a, tx, dt, WALK); return; }
        a.x = tx;
        a.flip = seed.x > a.x ? 1 : -1;
        this.room.eatSeed(seed);
        this.seed = null;
        eatUntil = now + 2200;
        a.setCls('chew');
        return;
      }
      if (now < eatUntil) return;
      this.task = null;
      this.room.hearts(a.x, a.headY());
      this.room.sfx('chirp');
      this.room.say(this.id, pick(SEED_LINES), 2200);
    };
  }

  /* babies: the session's subagents, at most 3 drawn, in their parent's fur */
  syncBabies() {
    const want = this.leaving ? [] : this.subagents.slice(0, BABIES_SHOWN);
    const ids = new Set(want.map((s) => s.id));
    want.forEach((s, i) => {
      let b = this.babies.get(s.id);
      if (!b) {
        b = { id: s.id, actor: new Actor(this.room.layer, 'baby', `${this.id}:${s.id}`, true), leaving: false, removeAt: 0, atSpot: false };
        b.actor.x = this.actor.x;
        b.actor.y = this.room.L().floor + 10;
        b.actor.el.addEventListener('click', (e) => { e.stopPropagation(); this.room.onSelect(this.id); });
        this.babies.set(s.id, b);
      } else if (b.leaving) {
        b.leaving = false;
        b.actor.el.classList.remove('fade');
      }
      b.order = i;
      b.role = s.role;
    });
    for (const b of this.babies.values()) {
      if (ids.has(b.id) || b.leaving) continue;
      b.leaving = true;
      b.removeAt = performance.now() + (this.room.reduced ? 0 : FADE_MS);
      b.actor.el.classList.add('fade');
    }
  }

  babiesStep(now, dt, env) {
    const live = [...this.babies.values()].filter((b) => !b.leaving).sort((x, y) => x.order - y.order);
    const floor = this.room.L().floor;
    const where = { inWheel: this.inWheel, slot: this.place ? this.place.slot : 0, size: this.actor.size, y: this.inWheel ? floor : this.actor.y };
    const spots = babySpots(where, live.length, this.actor.x, this.room.theme);
    const pose = this.place ? this.place.pose : 'sleep';
    live.forEach((b, i) => {
      const a = b.actor, s = spots[i];
      a.filter = this.actor.filter;
      a.look.gear = env.knight ? 'knight' : b.role;
      if (env.reduced) { a.x = s.x; a.y = s.y; }
      b.atSpot = Math.abs(a.x - s.x) <= 2;
      if (!b.atSpot) {
        a.y = s.y;
        a.setCls('walk');
        stepTo(a, s.x, dt, BABY_WALK);
      } else {
        a.x = s.x; a.y = s.y;
        a.flip = pose === 'fight' ? 1 : -1;
        a.setCls(this.inWheel || pose === 'run' ? 'run' : pose === 'fight' ? 'fight' : pose === 'wave' ? 'wave' : 'idle');
      }
      a.tick(now, env);
    });
    for (const b of [...this.babies.values()]) {
      if (!b.leaving) continue;
      b.actor.tick(now, env);
      if (now >= b.removeAt) { b.actor.remove(); this.babies.delete(b.id); }
    }
  }
}

export class Room {
  constructor({ svg, roomEl, tagsEl, bubbleEl, onSelect }) {
    this.svg = svg;
    this.roomEl = roomEl;
    this.tagsEl = tagsEl;
    this.bubbleEl = bubbleEl;
    this.onSelect = onSelect;
    this.layer = svg.querySelector('#actors');
    this.floorLayer = svg.querySelector('#floorLayer');
    this.fxLayer = svg.querySelector('#fx');
    this.theme = null;
    this.hat = 'none';
    this.sound = false;
    this.selected = null;
    this.hovered = null;
    this.primed = false;
    this.list = [];
    this.hamsters = new Map();
    this.seeds = [];
    this.dragon = null;
    this.dragonPoses = null;
    this.dragonCur = '';
    this.dragonFrame = 0;
    this.dragonAt = 0;
    this.dizzyUntil = 0;
    this.bubble = { id: null, until: 0 };
    this.actx = null;
    this.last = 0;
    const mq = matchMedia('(prefers-reduced-motion: reduce)');
    this.reduced = mq.matches;
    mq.addEventListener('change', (e) => { this.reduced = e.matches; });
    this.ring = document.createElementNS(SVGNS, 'ellipse');
    this.ring.setAttribute('class', 'sel-ring');
    this.ring.setAttribute('display', 'none');
    this.floorLayer.appendChild(this.ring);
    svg.addEventListener('click', (e) => this.floorClick(e));
    setInterval(() => this.updateClock(), 20000);
    requestAnimationFrame((t) => this.frame(t));
  }

  env() { return { knight: this.theme === 'knight', reduced: this.reduced }; }
  L() { return layoutFor(this.theme); }

  /** Draw the room for a theme ('day', 'night' or 'knight'); call after loadSprites(). */
  setTheme(t) {
    if (t === this.theme) return;
    this.theme = t;
    this.svg.querySelector('#roomArt').innerHTML = roomMarkup(t);
    this.svg.querySelector('#wheelLayer').innerHTML = wheelMarkup(t);
    this.updateClock();
    this.buildDragon();
    this.seeds.splice(0).forEach((s) => s.el.remove());
    const places = roomLayout(this.list, t);
    for (const h of [...this.hamsters.values()]) {
      if (h.leaving) { h.destroy(); this.hamsters.delete(h.id); continue; }
      h.place = places.get(h.id) || h.place;
      h.snap();
    }
    this.order();
  }

  setHat(hat) {
    this.hat = hat;
    for (const h of this.hamsters.values()) h.dress();
  }

  setSound(on) { this.sound = !!on; }
  setSelected(id) { this.selected = id; }

  /** list: the records that have a hamster (at most 6); furs: Map id -> fur index. */
  update(list, furs) {
    this.list = list;
    const places = roomLayout(list, this.theme);
    const keep = new Set();
    for (const info of list) {
      keep.add(info.id);
      let h = this.hamsters.get(info.id);
      if (!h) {
        h = new Hamster(this, info.id);
        this.hamsters.set(info.id, h);
      } else if (h.leaving) {
        h.stay();
      }
      h.setInfo(info, furs.get(info.id) ?? 0);
      h.place = places.get(info.id);
      h.syncBabies();
      if (!this.primed) h.snap();                    // the first paint: everyone already in place
    }
    for (const h of this.hamsters.values()) if (!keep.has(h.id) && !h.leaving) h.leave();
    this.primed = true;
    this.order();
  }

  /* back row first, so nearer hamsters overlap farther ones; babies stay behind all of them */
  order() {
    const hs = [...this.hamsters.values()].sort((a, b) => (a.actor.y - b.actor.y) || (a.actor.x - b.actor.x));
    for (const h of hs) this.layer.appendChild(h.actor.el);
  }

  isSettled() {
    return [...this.hamsters.values()].every((h) => h.settled()) && !this.seeds.some((s) => s.claimed);
  }

  updateClock() {
    const d = new Date(), h = d.getHours() % 12, m = d.getMinutes();
    const hh = this.svg.querySelector('.clock-h'), mm = this.svg.querySelector('.clock-m');
    if (hh) hh.setAttribute('transform', `rotate(${h * 30 + m / 2})`);
    if (mm) mm.setAttribute('transform', `rotate(${m * 6})`);
  }

  /* -------- seeds: click the floor, a free hamster (your turn or idle) eats it */
  floorClick(e) {
    if (!this.theme) return;
    const ctm = this.svg.getScreenCTM();
    if (!ctm) return;
    const pt = this.svg.createSVGPoint();
    pt.x = e.clientX;
    pt.y = e.clientY;
    const p = pt.matrixTransform(ctm.inverse());
    if (p.y > this.L().back - 10) this.dropSeed(clamp(p.x, 40, 960));
  }

  dropSeed(x) {
    if (this.seeds.length >= 5) return;
    const el = document.createElementNS(SVGNS, 'g');
    el.innerHTML = `<g class="seed-drop">${propMarkup('p-seed', 20)}</g>`;
    el.setAttribute('transform', `translate(${x.toFixed(0)} ${this.L().floor + 4})`);
    this.floorLayer.appendChild(el);
    this.seeds.push({ x, el, claimed: false });
    this.sfx('pop');
  }

  seedTick() {
    const seed = this.seeds.find((s) => !s.claimed);
    if (!seed) return;
    const free = [...this.hamsters.values()].filter((h) => h.free());
    if (!free.length) return;
    const h = free.reduce((a, b) => (Math.abs(a.actor.x - seed.x) <= Math.abs(b.actor.x - seed.x) ? a : b));
    h.fetch(seed);
  }

  eatSeed(seed) {
    seed.el.remove();
    this.seeds = this.seeds.filter((s) => s !== seed);
  }

  /* -------- the dragon (Knight): fights while anyone fights, then is dizzy for a while, then sleeps */
  buildDragon() {
    if (this.dragon) { this.dragon.remove(); this.dragon = null; this.dragonCur = ''; }
    if (this.theme !== 'knight') return;
    const d = this.L().dragon;
    this.dragon = document.createElementNS(SVGNS, 'g');
    this.dragon.setAttribute('transform', `translate(${d.x} ${d.y})`);
    this.floorLayer.appendChild(this.dragon);
    this.dragonPoses = new PoseStack(this.dragon);
    this.setDragon('sleep');
  }

  dragonPose() {
    if (this.dragonCur === 'fight') return SPR['d-battle1'] ? `d-battle${this.dragonFrame + 1}` : (this.dragonFrame % 2 ? 'd-fire' : 'd-awake');
    return { sleep: 'd-sleep', dizzy: 'd-dizzy', awake: 'd-awake' }[this.dragonCur] || 'd-sleep';
  }

  renderDragon() {
    const pose = this.dragonPose();
    this.dragon.setAttribute('class', `actor dragon ${this.dragonCur}`);
    this.dragonPoses.show(pose, () => characterMarkup(pose, { k: kFor('dragon'), faceRight: false }));
  }

  setDragon(s) {
    if (!this.dragon || s === this.dragonCur) return;
    this.dragonCur = s;
    this.renderDragon();
  }

  dragonTick(now, env) {
    if (!this.dragon) return;
    const fighting = [...this.hamsters.values()].some((h) => h.fighting());
    if (fighting) this.setDragon('fight');
    else if (this.dragonCur === 'fight') { this.setDragon('dizzy'); this.dizzyUntil = now + 7000; }
    else if (this.dragonCur === 'dizzy' && now > this.dizzyUntil) this.setDragon('sleep');
    if (this.dragonCur === 'fight' && !env.reduced && now - this.dragonAt > DRAGON_TIMES[this.dragonFrame]) {
      this.dragonFrame = (this.dragonFrame + 1) % 4;
      this.dragonAt = now;
      this.renderDragon();
    }
  }

  /* -------- overlays: name tags, the selection ring, the speech bubble */
  overlay(el, x, y, pad) {          // an HTML element over a scene point, kept inside the room
    const ctm = this.svg.getScreenCTM();
    if (!ctm) return;
    const pt = this.svg.createSVGPoint();
    pt.x = x;
    pt.y = y;
    const p = pt.matrixTransform(ctm), r = this.roomEl.getBoundingClientRect();
    const w = el.offsetWidth, h = el.offsetHeight;
    const left = p.x - r.left - this.roomEl.clientLeft, top = p.y - r.top - this.roomEl.clientTop;
    el.style.left = `${clamp(left, w / 2 + pad, this.roomEl.clientWidth - w / 2 - pad)}px`;
    el.style.top = `${clamp(top, h + pad, this.roomEl.clientHeight - pad)}px`;
  }

  tagsTick() {
    const show = visibleTags(this.list, this.selected, this.roomEl.clientWidth, this.hovered);
    for (const h of this.hamsters.values()) {
      const on = !h.leaving && show.has(h.id);
      h.tag.classList.toggle('off', !on);
      h.tag.toggleAttribute('data-selected', h.id === this.selected);
      const lift = h.inWheel && h.place && h.place.slot === 1 ? 30 : 0;     // the two runners' tags, one above the other
      if (on) this.overlay(h.tag, h.actor.x, h.actor.headY() - 4 - lift, 4);
    }
  }

  ringTick() {
    const h = this.hamsters.get(this.selected);
    if (!h || h.leaving || h.inWheel || h.actor.hop) { this.ring.setAttribute('display', 'none'); return; }
    const a = h.actor, rx = 46 * a.size;
    this.ring.removeAttribute('display');
    this.ring.setAttribute('cx', a.x.toFixed(1));
    this.ring.setAttribute('cy', (a.y - 1).toFixed(1));
    this.ring.setAttribute('rx', rx.toFixed(1));
    this.ring.setAttribute('ry', (rx * 0.22).toFixed(1));
  }

  /** A short line in a speech bubble over a session's hamster. */
  say(id, text, ms = 3000) {
    if (!this.hamsters.has(id)) return;
    this.bubbleEl.textContent = text;
    this.bubble = { id, until: performance.now() + ms };
    this.bubbleEl.classList.add('show');
  }

  bubbleTick(now) {
    const b = this.bubble, h = b.id && this.hamsters.get(b.id);
    if (!h || h.leaving || now > b.until) {
      if (b.id) { this.bubbleEl.classList.remove('show'); this.bubble = { id: null, until: 0 }; }
      return;
    }
    this.overlay(this.bubbleEl, h.actor.x, h.actor.headY() - 30, 6);
  }

  /* -------- little effects (none with reduced motion) */
  fxAdd(markup, x, y, cls, vars, life = 1400) {
    if (this.reduced) return;
    const g = document.createElementNS(SVGNS, 'g');
    g.setAttribute('transform', `translate(${x.toFixed(1)} ${y.toFixed(1)})`);
    const inner = document.createElementNS(SVGNS, 'g');
    inner.setAttribute('class', cls);
    if (vars) inner.setAttribute('style', vars);
    inner.innerHTML = markup;
    g.appendChild(inner);
    this.fxLayer.appendChild(g);
    setTimeout(() => g.remove(), life);
  }

  hearts(x, y) {
    for (let i = 0; i < 3; i++) {
      setTimeout(() => this.fxAdd(`<path d="M0 -6 C-6 -14 -16 -6 -10 2 L0 12 L10 2 C16 -6 6 -14 0 -6Z" fill="#FF8FA3" stroke="${INK}" stroke-width="2.5" stroke-linejoin="round"/>`,
        x + rand(-22, 22), y, 'fx-float', `--dx:${rand(-16, 16).toFixed(0)}px`), i * 130);
    }
  }

  fxPow(x, y) {
    this.fxAdd(`<path d="M0 -22 L6 -8 L22 -10 L10 2 L18 16 L2 8 L-8 20 L-8 4 L-22 0 L-8 -8 Z" fill="#FFD45E" stroke="${INK}" stroke-width="3" stroke-linejoin="round"/>`,
      x + rand(-8, 8), y + rand(-10, 10), 'fx-pop', '', 600);
  }

  /* -------- sound (off unless switched on in Settings) */
  tone(f, t0, dur, type = 'sine', vol = 0.07) {
    const c = this.actx, o = c.createOscillator(), g = c.createGain();
    o.type = type;
    o.frequency.setValueAtTime(f, c.currentTime + t0);
    g.gain.setValueAtTime(0, c.currentTime + t0);
    g.gain.linearRampToValueAtTime(vol, c.currentTime + t0 + 0.01);
    g.gain.exponentialRampToValueAtTime(0.0001, c.currentTime + t0 + dur);
    o.connect(g).connect(c.destination);
    o.start(c.currentTime + t0);
    o.stop(c.currentTime + t0 + dur + 0.02);
  }

  sfx(name) {
    if (!this.sound) return;
    try { this.actx = this.actx || new AudioContext(); } catch (e) { return; }
    if (name === 'chirp') { this.tone(880, 0, 0.08); this.tone(1320, 0.08, 0.1); }
    else if (name === 'pop') { this.tone(620, 0, 0.06, 'triangle'); this.tone(310, 0.05, 0.08, 'triangle'); }
    else if (name === 'ding') { this.tone(1046, 0, 0.25, 'triangle', 0.08); this.tone(784, 0.18, 0.35, 'triangle', 0.08); }
    else if (name === 'tada') [523, 659, 784, 1046].forEach((f, i) => this.tone(f, i * 0.08, 0.14, 'square', 0.035));
  }

  /* -------- the frame loop */
  frame(now) {
    const dt = Math.min(0.05, (now - (this.last || now)) / 1000);
    this.last = now;
    if (this.theme) {
      const env = this.env();
      for (const h of [...this.hamsters.values()]) {
        h.step(now, dt, env);
        if (h.gone && now >= h.removeAt) { h.destroy(); this.hamsters.delete(h.id); continue; }
        h.actor.tick(now, env);
        h.babiesStep(now, dt, env);
      }
      this.seedTick();
      this.dragonTick(now, env);
      const spin = this.svg.querySelector('.wheel-spin');
      if (spin) {
        const runners = [...this.hamsters.values()].filter((h) => h.inWheel && !h.leaving).length;
        spin.classList.toggle('on', runners > 0 && !env.reduced);
        spin.classList.toggle('fast', runners >= 2);
      }
      this.tagsTick();
      this.ringTick();
      this.bubbleTick(now);
    }
    requestAnimationFrame((t) => this.frame(t));
  }
}
```

- [ ] **Step 2: Replace `main.js` (final version)**

Replace `mallow/web/js/main.js` with:

```js
/* Mallow's window: polls the app every second and hands the live records to the room and the rows; tabs, the
   one-time notice, the theme, and what the page tells the app about itself (spec 6). */
import * as api from './api.js';
import { prefs, setPref } from './prefs.js';
import { effectiveTheme, pickRoom, assignFurs, defaultSelection } from './logic.js';
import { loadSprites } from './art.js';
import { furFilterDefs } from './furs.js';
import { Room } from './room.js';
import { Sessions } from './sessions.js';
import { History } from './history.js';
import { Settings } from './settings.js';

const $ = (s) => document.querySelector(s);
const html = document.documentElement;
const app = { seq: null, offset: 0, connected: false, records: [], limits: [], roomIds: [], furs: new Map(),
  selected: null, acked: new Set(), dismissed: new Set() };
let sessions = null;
let room = null;

/* keyboard use turns transitions off (design-craft motion rule) */
addEventListener('keydown', () => { html.dataset.input = 'keyboard'; });
addEventListener('pointerdown', () => { delete html.dataset.input; });

const nowSec = () => Date.now() / 1000 + app.offset;
const view = () => ({ records: app.records, limits: app.limits, roomIds: app.roomIds, furs: app.furs,
  selected: app.selected, now: nowSec(), connected: app.connected });

function applyTheme() {
  const t = effectiveTheme(prefs.theme);
  html.dataset.theme = t;
  room.setTheme(t);
}

function select(id) {
  if (!id || id === app.selected) return;
  app.selected = id;
  room.setSelected(id);
  sessions.render(view());
  sendView();
}

/* a dismissed note goes at once; it stays hidden if a poll in flight still lists it */
function dismiss(id) {
  app.dismissed.add(id);
  app.records = app.records.map((r) => hideDismissed(r));
  sessions.render(view());
  api.ack(id).catch(() => {});
}
function hideDismissed(r) {
  const all = r.alerts || [];
  const alerts = all.filter((a) => !app.dismissed.has(a.id));
  return alerts.length === all.length ? r : { ...r, alerts, alertCount: Math.max(0, (r.alertCount || 0) - (all.length - alerts.length)) };
}

function handleEvent(ev) {
  const who = ev.project || 'A session';
  if (ev.type === 'state' && ev.from) {
    if (ev.to === 'needs_ok') {
      sessions.announce(`${who} needs your OK`);
      room.sfx('ding');
    } else if (ev.to === 'your_turn' && (ev.from === 'working' || ev.from === 'needs_ok')) {
      sessions.announce(`Your turn in ${who}`);
      room.say(ev.session, 'Your turn!', 4000);
      room.sfx('tada');
    }
  } else if (ev.type === 'ended') {
    sessions.announce(`${who} ended`);
  }
}

/* the one-time notice (spec 8.1); "Got it" hides it even if a poll in flight still lists it */
function renderNotice(list) {
  const n = list.find((x) => !app.acked.has(x.id));
  const box = $('#notice');
  box.hidden = !n;
  if (n && box.dataset.id !== n.id) { box.dataset.id = n.id; $('#noticeText').textContent = n.text; }
}
$('#noticeOk').addEventListener('click', () => {
  const id = $('#notice').dataset.id;
  if (!id) return;
  app.acked.add(id);
  $('#notice').hidden = true;
  api.ackNotice(id).catch(() => {});
});

function onLive(data) {
  app.offset = data.now - Date.now() / 1000;
  const first = app.seq === null || data.seq < app.seq;     // a restarted app counts events from zero again
  app.seq = data.seq;
  app.connected = true;
  app.records = (data.records || []).map(hideDismissed);
  app.limits = data.limits || [];
  app.roomIds = pickRoom(app.records);
  const inRoom = app.roomIds.map((id) => app.records.find((r) => r.id === id));
  app.furs = assignFurs(app.furs, inRoom);
  const was = app.selected;
  app.selected = defaultSelection(app.records, app.selected);
  room.update(inRoom, app.furs);
  room.setSelected(app.selected);
  sessions.render(view());
  if (!first) for (const ev of data.events || []) handleEvent(ev);
  renderNotice(data.notices || []);
  if (app.selected !== was) sendView();
}

async function poll() {
  try {
    onLive(await api.getLive(app.seq ?? 0));
    html.dataset.ready = '1';
  } catch (e) {
    console.error(e);
    app.connected = false;
    sessions.render(view());
  }
}
async function loop() { await poll(); setTimeout(loop, 1000); }        // one request at a time

/* the app decides notifications (spec 6.4), so it needs to know what the window shows */
let viewKey = '';
const inFront = () => document.visibilityState === 'visible' && document.hasFocus();
function sendView(force = false) {
  const key = `${app.selected}|${inFront()}`;
  if (!force && key === viewKey) return;
  viewKey = key;
  api.sendView(app.selected, inFront()).catch(() => { viewKey = ''; });
}
addEventListener('focus', () => sendView());
addEventListener('blur', () => sendView());
document.addEventListener('visibilitychange', () => sendView());
setInterval(() => { if (inFront()) sendView(true); }, 10000);

/* tabs: Left and Right move between them, Home and End jump (ARIA tabs pattern, automatic activation) */
function initTabs(history, settings) {
  const tabs = [...document.querySelectorAll('[role="tab"]')];
  const show = (tab, focus) => {
    for (const t of tabs) {
      const on = t === tab;
      t.setAttribute('aria-selected', String(on));
      t.tabIndex = on ? 0 : -1;
      document.getElementById(t.getAttribute('aria-controls')).hidden = !on;
    }
    if (focus) tab.focus();
    if (tab.id === 'tab-history') history.show();
    if (tab.id === 'tab-settings') settings.show();
  };
  tabs.forEach((t, i) => {
    t.addEventListener('click', () => show(t, false));
    t.addEventListener('keydown', (e) => {
      const j = { ArrowRight: (i + 1) % tabs.length, ArrowLeft: (i - 1 + tabs.length) % tabs.length, Home: 0, End: tabs.length - 1 }[e.key];
      if (j === undefined) return;
      e.preventDefault();
      show(tabs[j], true);
    });
  });
}

async function start() {
  $('#furDefs').innerHTML = furFilterDefs();
  sessions = new Sessions({ onSelect: select, onDismiss: dismiss });
  room = new Room({ svg: $('#scene'), roomEl: $('#room'), tagsEl: $('#tags'), bubbleEl: $('#bubble'), onSelect: select });
  const history = new History();
  const settings = new Settings({
    onTheme: (v) => { setPref('theme', v); applyTheme(); },
    onHat: (v) => { setPref('hat', v); room.setHat(v); },
    onSound: (v) => { setPref('sound', v); room.setSound(v); },
  });
  initTabs(history, settings);
  try {
    await loadSprites();
  } catch (e) {
    $('#summaryText').textContent = "Mallow couldn't load his pictures. Open him with the launcher.";
    return;
  }
  room.setHat(prefs.hat);
  room.setSound(prefs.sound);
  applyTheme();
  setInterval(applyTheme, 20000);
  setInterval(() => sessions.render({ now: nowSec() }), 1000);         // cache timers
  setInterval(() => { html.dataset.settled = room.isSettled() ? '1' : '0'; }, 250);
  sendView(true);
  loop();
}
start();
```

- [ ] **Step 3: Run the tests and the full check**

Run: `node --test "tests/js/*.test.mjs"`, `python -m unittest discover -s tests`, then `python tools/demo.py --check --out .superpowers/shots-phase3`
Expected: Node `ℹ fail 0`; Python `OK (skipped=2)`; the check prints one line per screenshot with `hamsters` equal to `rows` (1, 3, 6, 3, 6) and ends with `height check: passed`.

- [ ] **Step 4: Look at it**

Open `three-day-1240x900.png`, `eight-day-1240x900.png`, `three-knight-1240x900.png`, `three-night-1240x900.png`, `eight-day-420x560.png` and `needs-ok-day-1240x900.png` and confirm, against the Design direction's room table: in `eight`, two hamsters on the wheel, one running on the floor beside it, one holding the sign mid-room, two waving by the house, each in a different fur with its project tag above its head and babies beside the working ones (at most 3 by the five-subagent session); the selected hamster's tag inverted and a dashed ring at its feet when it stands on the floor; in Knight, the working hamster in a helmet swinging at the dragon on the right; in Night the room dimmed but the hamsters bright; at 420 x 560 only the selected and needs-your-OK tags show. If a hamster stands outside its spot or two overlap badly, note it for Task 10 rather than changing `layout.js` here (its tests pin the invariants).

Then check reduced motion: start `python tools/demo.py eight --seconds 120` in the background and run `node tools/page_check.mjs --url <its address> --out .superpowers/shots-phase3 --name eight-reduced --sizes 1240x900 --reduced 1`. Expected JSON: `"settled":true`, `"hamsters":6`, `"wheelOn":false`; the screenshot shows the same poses as `eight-day-1240x900.png` (two in the wheel, one on the floor running frame, sign, waves), standing still.

- [ ] **Step 5: Commit**

```bash
git add mallow/web/js/room.js mallow/web/js/main.js
git commit -m "The room: a hamster per session, in its own fur, posed by its state

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 9: The height check in the test suite, and the README's room section

**Files:**
- Create: `tests/test_window_layout.py`
- Modify: `README.md` ("The room" section)

**Interfaces:**
- Consumes: `tools/demo.py --check` (Task 5) on the finished page (Tasks 6 to 8).
- Produces: the spec 6.1 invariant as a test that runs with the rest (`python -m unittest discover -s tests`), skipped without Node or a browser, or with `MALLOW_SKIP_BROWSER=1`.

- [ ] **Step 1: Write the test**

Create `tests/test_window_layout.py`:

```python
"""Spec 6.1 and 13: with 1, 3 and 8 sessions, several needing an OK, and 50 alerts, the Live tab keeps its height,
the room stays under 45% of the window, and rows and notes keep their caps. Runs tools/demo.py --check, which drives
headless Edge or Chrome; skipped without Node.js or a browser, or when MALLOW_SKIP_BROWSER is set."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT


class WindowLayout(unittest.TestCase):
    def test_the_live_tab_keeps_its_shape(self):
        if os.environ.get("MALLOW_SKIP_BROWSER"):
            self.skipTest("MALLOW_SKIP_BROWSER is set")
        if not shutil.which("node"):
            self.skipTest("Node.js is not installed")
        out = Path(tempfile.mkdtemp(prefix="mallow-shots-"))
        try:
            r = subprocess.run([sys.executable, str(ROOT / "tools" / "demo.py"), "--check", "--out", str(out)],
                               cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        finally:
            shutil.rmtree(out, ignore_errors=True)
        if r.returncode == 3:
            self.skipTest("no Edge or Chrome found")
        self.assertEqual(r.returncode, 0, r.stdout[-6000:] + r.stderr[-3000:])
        self.assertIn("height check: passed", r.stdout)
```

- [ ] **Step 2: Run it**

Run: `python -m unittest discover -s tests -p test_window_layout.py -v`
Expected: `ok` in about 40 s. If it fails, its message is the check's output: fix the page, not the test.

Run: `python -m unittest discover -s tests`
Expected: `OK (skipped=2)` (about 55 s now).

- [ ] **Step 3: Update the README's room section**

In `README.md`, replace from the line `## The room` through the paragraph that starts `If you have several sessions open, use the picker` (lines 50 to 65 today: the table, the themes line, the keys line and the picker line) with:

```markdown
## The room

Every Claude Code session you have open is a hamster in Mallow's room, with its project's name on a tag. What a hamster is doing is what its session is doing:

| You see | It means |
| --- | --- |
| A hamster on the wheel | That session is working. The wheel holds two; more working sessions run on the floor beside it |
| A hamster holding a sign | That session needs your OK (a permission prompt) |
| A hamster waving by the door | Claude finished: it's your turn |
| A hamster asleep | That session is idle |
| A hamster walking out of the door | That session ended |
| Baby hamsters next to a hamster | Its subagents (up to 3 drawn; its row counts them all) |

The oldest session gets Mallow's own golden fur and wears his outfit; the next ones get sky, rose, mint, lavender and cocoa fur, and each keeps its colour while it's in the room. Up to 6 hamsters fit; when more sessions are open, the ones that need you get the places.

Under the room, each session has a row: its state, project, what it's doing, how full its context is, its notes, and a cache timer when it's your turn and the cache is about to cool. Click a row or a hamster to see that session's meters, subagents and notes.

Four themes: **Day**, **Night**, **Knight** (working means fighting the dragon) and **Auto**, which follows your clock. Theme, outfit, sound and notifications are on the Settings tab. Click the floor to drop a seed for a hamster that isn't busy.
```

Leave the rest of the README to phase 5.

- [ ] **Step 4: Commit**

```bash
git add tests/test_window_layout.py README.md
git commit -m "The window's height check runs with the tests; README's room section for 2.0

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Visual polish against the design direction

This task is design-craft steps 7, 8 and 9 on the built window. The implementer invokes the `design-craft` skill (Skill tool) first and follows its Operate-mode rules; the Design direction section of this plan is the system to check against (do not invent a new one).

**Files:**
- Modify as needed: `mallow/web/style.css`, `mallow/web/js/layout.js` (only the numbers in `SPOTS`, `WHEEL_ANGLES`, `WHEEL_SIZE`), `mallow/web/js/furs.js` (only tint hex values), `mallow/web/js/sessions.js`, `mallow/web/js/room.js` (markup and placement only; behaviour stays)
- Every change keeps `node --test "tests/js/*.test.mjs"` and `python -m unittest discover -s tests` green.

**Interfaces:**
- Consumes: everything above. Produces: no new names.

- [ ] **Step 1: Shoot the full set, light and dark**

Run: `python tools/demo.py --check --out .superpowers/shots-phase3 --sizes 1240x900,880x700,420x560 --themes day,night --eval C:/Users/Chris/.claude/skills/design-craft/scripts/checks.js`
Expected: `height check: passed`; per screenshot a `design checks:` line with `designChecks.runAll()` counts.

Then the tabs and the expanded rows, from a running demo (`python tools/demo.py eight --seconds 300` in the background): `node tools/page_check.mjs --url <address> --out .superpowers/shots-phase3 --name eight-history --tab history --sizes 1240x900`, the same with `--tab settings`, and the `show-more.js` run from Task 7 Step 4.

- [ ] **Step 2: Walk the polish checklist and the design direction**

Open every screenshot (Read tool). For each of the 20 polish items (design-craft `references/polish-checklist.md`, in its subtract-first order) and each component spec in the Design direction, write pass or fail with the offending element into `.superpowers/phase3-polish.md` (git-ignored notes). Check at least:
- Contrast: run `python C:/Users/Chris/.claude/skills/design-craft/scripts/oklch.py contrast FG BG` for any pair you changed; every text pair at least 4.5:1, chip rings, bar borders and focus rings at least 3:1.
- Every `designChecks` finding (hitAreas at 24 px; at 420 px also `hitAreas(44)` via a small eval file) fixed or named with a reason (the room's name tags and hamsters are pointer conveniences with keyboard equivalents in the rows: name that once).
- The room: no hamster overlapping another badly, no tag over another tag at 1240 px, babies next to their own hamster, nobody cut off by the room frame's crop, the sign readable on every fur, the selected ring visible on Day, Night and Knight.
- Rows: chip icons centred on the label's cap height (zoom a screenshot), numbers aligned and tabular, the timer pill on the your-turn row, nothing wrapping at 880 px, the 460 px container layout at 420 px.
- Detail: tiles equal height, the model name not clipped, notes' Dismiss buttons aligned, the estimated hint readable.
- Browser surfaces models skip: text selection colour, focus rings on rows, tabs, buttons and switches (Tab through the page in a `page_check` eval that focuses each and screenshot), scrollbars in the deck at 420 px.

- [ ] **Step 3: Subtract, fix, count**

Remove one element that isn't earning its place (design-craft step 8) and say which in the notes. Batch every fix into one pass, re-run Step 1, look again. Count tells with design-craft `references/tells.md` (mandated patterns from the Design direction struck); the band must be 0 to 1. If `no-ai-tells` is installed, run it last with the mandated list.

- [ ] **Step 4: Record the move**

Run: `python C:/Users/Chris/.claude/skills/design-craft/scripts/moves.py add "multi-agent monitor: the session list doubles as the illustrated scene's cast; each row opens with that agent's character portrait in its own tint, same set as the scene"`
(No project `DESIGN.md` exists and design-craft step 2 did not run, so none is written.)

- [ ] **Step 5: Run everything and commit**

Run: `node --test "tests/js/*.test.mjs"` and `python -m unittest discover -s tests`
Expected: `ℹ fail 0`; `OK (skipped=2)` including the height check.

```bash
git add mallow/web
git commit -m "Window polish from the design-craft pass

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

Write one line per fix into the message body, between the subject and the `Co-Authored-By` line. Then copy the final 1240 x 900 screenshots of `three` (Day, Night, Knight) and `eight` (Day) somewhere the owner can open them and list their paths in the pull request.

---

### Task 11: Pull request

**Files:** none.

- [ ] **Step 1: Final full run**

Run: `node --test "tests/js/*.test.mjs"` and `python -m unittest discover -s tests` and `python tools/demo.py --check --out .superpowers/shots-phase3`
Expected: `ℹ fail 0`; `OK (skipped=2)`; `height check: passed`. Paste the three summary lines into the pull request.

- [ ] **Step 2: Push and open the pull request**

Write the body to a file outside the repo (for example in your scratchpad). It covers: what changed (the window: fixed-height Live tab, multi-hamster room with furs and poses, rows and detail, History and Settings moved, notifications decided by the app; backend `firstSeen`, state events, `/api/view`, the notifications switch, notices cached, `notify-send --`), the phase 1 follow-ups closed (first seen and state events, notices cached, `notify-send --`, the 1.0 page's minors), the test summary lines, the check's table, the screenshot paths from Task 10, the open risks below, and the note that phases 1 and 2 are not merged yet, so the diff against `main` also shows their commits until they merge. The body's last line is:

```
🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

```bash
git push -u origin phase3-window
gh pr create --base main --head phase3-window --title "Mallow 2.0, phase 3: the new desktop window" --body-file <that file>
```

The pull request is for the owner to review and merge; never merge it.

---

## Risks and open points

- **Throttled or frozen page.** WebView2 throttles a minimised page, so the page's view reports stop; after 30 s the app treats the window as in the background and notifies for every session, which matches spec 6.4's "any session while the window is in the background".
- **Room churn above 6 sessions.** Places go by priority on every poll (spec 6.2), so with 7 or more sessions a state change can send one hamster out of the door and bring another in. No hysteresis was added; revisit if the owner finds it busy.
- **Activity labels.** Transcript labels read "run npm test"; the plugin's own labels may differ in style. The page only capitalises the first letter.
- **Tints on baked-in props.** The fur filter also recolours what a pose holds (the sign, the nightcap, the knight's plume). Checked on every tint: the sign still reads as a sign with "!". Task 10 may adjust tint values, not the method.
- **Headless Edge is not WebView2.** The check runs Chromium Edge headless at device scale 1; the owner's native window may round differently by a pixel. The invariant has a 1 px tolerance.
- **Test time.** The height check adds about 40 s to the Python suite; `MALLOW_SKIP_BROWSER=1` skips it. CI (phase 5) needs Node and Chrome on its runners to run it; it skips cleanly otherwise.
- **Moved History and Settings.** They keep 1.0's look (and its middle-dot meta strings and Thrift score) until phase 4 redesigns them.
- **Phases 1 and 2 not merged.** PR #1 (`overhaul`) is open and `phase2-plugin` is not pushed yet; this branch builds on both.

## Spec coverage (self-review)

| Spec | Where |
| --- | --- |
| 6.1 top bar: logo, one-line summary, 5-hour and weekly meters with reset times, hidden without plugin reports, tabs | Task 6 (markup, styles, tabs), Task 7 (`summaryText`, `limitMeters`, `drawSummary`, `drawLimits`) |
| 6.1 room at most about 45% of the height | Task 6 (`.room` 42dvh, width cap), checked by `check_measures` |
| 6.1 rows: chip, project, title, activity or wait reason, context %, cache timer on the person's turn, alert count, estimated; at most 6, "Show N more" | Task 3 (`rowsView`, `rowCacheTimer`, `ctxInfo`, `rowLabel`), Task 7 (`rowHTML`), Task 9 (count checks) |
| 6.1 detail: context, cache, model meters, activity, subagents, at most 3 notes | Task 7 (`detailHTML`), notes dismissed through `/api/ack` |
| 6.1 invariant with a test; minimum 420 x 560; narrow windows stack | Task 5 (`check_measures`), Task 9 (`test_window_layout.py`), Task 6 (media and container queries) |
| 6.2 hamster per session with a project tag; click hamster or row selects | Task 8 (`Hamster`, tags, `onSelect`), Task 7 (row clicks and keys) |
| 6.2 poses: wheel with 2 runners and floor runners, sign, wave at the door, asleep, walks out | Task 4 (`roomLayout`), Task 8 (`step`, `strike`, `leave`) |
| 6.2 furs: Mallow's own then 5 SVG tints, first free on arrival, kept; outfits on Mallow's fur | Task 4 (`furs.js`), Task 3 (`assignFurs`), Task 8 (`dress`), decision 1 |
| 6.2 babies, at most 3 drawn, row shows the full count | Task 4 (`babySpots`), Task 8 (`syncBabies`), Task 7 (`N subagents`) |
| 6.2 at most 6 hamsters, priority, ties by first seen | Task 3 (`pickRoom`), Task 1 (`firstSeen`) |
| 6.2 Day, Night, Knight, Auto; Knight fights the dragon; seeds; reduced motion | Task 3 (`effectiveTheme`), Task 8 (dragon, seeds, `env.reduced`), Task 6 (reduced-motion CSS) |
| 6.2 cuts | Global Constraints; Task 6 test (`bPet`, `journal` gone); decisions 7 and 15 |
| 6.3 alerts on rows (count) and detail (newest 3); cache timer on the row | Task 7; decision 16 |
| 6.4 notifications: off by default, one switch, not for the selected session unless in the background, Windows/macOS/Linux | Task 2 (`Notifier`, `/api/view`, settings), Task 6 (switch), decision 4 |
| Accessibility: keyboard rows and tabs, focus rings, aria-live, not colour alone | Tasks 6 and 7 (listbox, tablist, `:focus-visible`, `#announcer`, chip icons and words) |
| 10 code layout: `web/js/` api, room, sessions, history, settings | Tasks 3 to 8 |
| 13 end to end: 1, 3, 8 sessions, needs OK, 50 alerts, screenshots, height check | Task 5, Task 9 |
| Phase 1 follow-ups (phase 3): first seen and state events, notices cached, `notify-send --`, the 1.0 page's minors | Tasks 1, 2, 6 (History timer and range fixes, notice-ack race in `main.js`, unused 1.0 CSS dropped) |

## How this plan was checked

While writing it, the plan's code was built into a scratch copy of the repo outside the working tree (whole files extracted from the blocks above, the snippet edits applied as written) and run against a temporary home folder only: `node --test` 29 of 29 passing; `python -m unittest discover -s tests` 176 tests, `OK (skipped=2)`; `python tools/demo.py --check` with design-craft's `checks.js`: `height check: passed` on two consecutive runs, every screenshot `"total": 0` design-check findings; the Task 6 state alone gave only the expected rows failures; keyboard (rows Up/Down/Home, tabs Left/Right), the notifications switch, note dismissal, the "Show 2 more" expansion and reduced motion (`settled: true`, `wheelOn: false`) all behaved as described. One early run timed out waiting for the page after the theme reload; `page_check.mjs` now retries a load once and prints the page's errors. Screens were looked at in Day, Night and Knight at 1240 x 900 and 420 x 560; the numbers in the room table above are the ones that looked right there. Implementers still run every step: this check does not replace theirs.
