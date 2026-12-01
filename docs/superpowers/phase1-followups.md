# Phase 1 follow-ups

Items the phase 1 reviews found that belong to a later phase. Each later phase's plan starts by
reading its section here.

## Phase 2 (plugin)
- `server.py`: plugin POSTs refresh `app.last_request`, so a browser-window Mallow would never idle-exit once the plugin posts every 15 s. Count only page requests.
- `plugin_state.py`: reports are accepted in arrival order; ignore a report whose `sent` is older than the stored one. Cap the number of sessions kept (about 200).
- `live.py`: baby/subagent ids from `a["id"][:10]` (tool ids start `toolu_01`) can collide; hash them.
- `server.py`: set `Handler.timeout` (about 15 s); also closes the 413-drain slow-client item.
- `app.json`: delete it on every exit path, or have the plugin ping `/api/ping` before posting, so reports never go to an unrelated server on a reused port.
- `live.py`: `_read` and `records` skip a bad line or record silently; log once per error type.
- `live.py`: a plugin report with no context window over a transcript above 200k suppresses the context alert; take the window from the transcript when the report lacks it.
- `live.py`: `_after_scan` sees `ended` only through `fresh()`; a watcher stall over 45 s would miss it.
- `tools/build_plugin_assets.py`: its generated-file header still says `web/sprites`.
- Plugin state mapping: confirm the `notification_type` values for permission prompts and idle input on the installed build, as the spec says.

## Phase 3 (desktop window)
- Records need a first-seen time (fur order, ties by first seen) and state-change / ended events for plugin sessions (today only transcript `turn_end` events exist).
- `server.py`: cache `migrate.notices()` in memory instead of reading `migrations.json` on every poll.
- `notify.py`: add `--` before the title for `notify-send` so a title starting with `-` isn't read as an option.
- The 1.0 page's own minors disappear with the page (timer stacking in `loadReport`, the date range flipping to "All" during a first build, the notice-ack race, leftover `.harness` CSS).

## Phase 4 (History and Settings tabs)
- Re-read rule: edits made by subagents or shell commands (`sed -i`, formatters) don't reset the streak, and paths aren't separator-normalized.
- `transcripts.py`: `tinfo` and `rmeta` (and `text_lines` per result) only fed the removed trims replay; drop them.
- Cold-build memory (451 MB peak, 382 MB held): free parsed pieces per session group and save the index part-way through a build. The `INDEX_VERSION` bump in this phase makes every user cold-build again.
- `--root` writes to the main `index.json`; key the index file by root.
- `/api/report` is 1.9 MB; send summaries and load session detail on demand.
- Plugin status "installed (last 7 days)" needs a saved last-seen time; `PluginReports` forgets after 6 hours.
- `migrate.py`: an "unreadable" or "failed" cleanup is recorded as done and never retried; Settings could offer a retry.
- Progress counts only changed files (sibling re-parses uncounted); `building` is false during a direct `refresh()`.

## Phase 5 (packaging and presentation)
- `claude_settings.py`: carry POSIX permissions to the temp file and backup (`shutil.copymode`); settings `env` can hold secrets.
- README still says a cold cache makes Mallow hold up a sign.

## Polish, any time
- Tests that print expected log lines (`test_malformed.py`, the server 500 test): capture stderr in those tests.
- `test_claude_settings.py`: the symlink test is inherited by `HookMatching` and runs twice.
- `claude_settings.is_trims_hook`: an unquoted Mallow folder name with spaces isn't matched (safe: the hook is left in place); treat each exec-form arg as one token.

## Spec notes
- 6.3 should say how the context window is known without the plugin (now: only above 200k, where it must be 1M).
- 8.1 now reads as: "change nothing" also covers the old trims files when the hook can't be removed.
