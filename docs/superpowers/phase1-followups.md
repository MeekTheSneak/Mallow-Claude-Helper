# Phase 1 follow-ups

Items the phase 1 reviews found that belong to a later phase. Each later phase's plan starts by
reading its section here.

## Phase 2 (plugin): done
- Done (b2375fd): `server.py` plugin POSTs and pings no longer refresh `app.last_request`; `Handler.timeout` is 15 s.
- Done (a63dc5b): `plugin_state.py` ignores a report whose `sent` is older than the stored one, and keeps at most 200 sessions.
- Done (a3c7085): `live.py` hashes helper ids, logs a skipped line or record once per error type, takes the context window from the transcript when a report lacks it, and sees `ended` after a watcher stall.
- Moved to the plugin (ff8fa3e): `app.json` is not deleted on every exit path; the plugin pings `/api/ping` and checks `"app": "mallow"` before every report, and reads the port from `app.json` or 47321.
- Done (00bb5f8): `tools/build_plugin_assets.py` header names `mallow/web/sprites`.
- Done (92c8957): the `notification_type` values are confirmed on 2.1.322 and 2.1.330 (`NEEDS_OK_NOTES`, `ANSWERED_NOTES`, `IDLE_NOTES` in `plugin/hooks/state.ts`).

## Phase 3 (desktop window)
- Records need a first-seen time (fur order, ties by first seen) and state-change / ended events for plugin sessions (today only transcript `turn_end` events exist).
- `server.py`: cache `migrate.notices()` in memory instead of reading `migrations.json` on every poll.
- `notify.py`: add `--` before the title for `notify-send` so a title starting with `-` isn't read as an option.
- The 1.0 page's own minors disappear with the page (timer stacking in `loadReport`, the date range flipping to "All" during a first build, the notice-ack race, leftover `.harness` CSS).

## Phase 4 (History and Settings tabs): done
- Done (f2c6c21): Re-read rule: edits made by subagents or shell commands (`sed -i`, formatters) don't reset the streak, and paths aren't separator-normalized.
- Done (f2c6c21): `transcripts.py`: `tinfo` and `rmeta` (and `text_lines` per result) only fed the removed trims replay; drop them.
- Done (f2ac9c0): Cold-build memory (451 MB peak, 382 MB held): free parsed pieces per session group and save the index part-way through a build. The `INDEX_VERSION` bump in this phase makes every user cold-build again.
- Done (f2ac9c0): `--root` writes to the main `index.json`; key the index file by root.
- Done (e4a84c5): `/api/report` is 1.9 MB; send summaries and load session detail on demand.
- Done (c05f952): Plugin status "installed (last 7 days)" needs a saved last-seen time; `PluginReports` forgets after 6 hours.
- Done (c05f952): `migrate.py`: an "unreadable" or "failed" cleanup is recorded as done and never retried; Settings could offer a retry.
- Done (f2ac9c0): Progress counts only changed files (sibling re-parses uncounted); `building` is false during a direct `refresh()`.

## Phase 5 (packaging and presentation)
- Done (42d34f2): `claude_settings.py`: carry POSIX permissions to the temp file and backup (`shutil.copymode`); settings `env` can hold secrets.
- Done (3d180d6): README no longer says a cold cache makes Mallow hold up a sign; the rewrite drops that text.

## Polish, any time
- Done (42d34f2): Tests that print expected log lines (`test_malformed.py`, the server 500 test): capture stderr in those tests.
- Done (42d34f2): `test_claude_settings.py`: the symlink test is inherited by `HookMatching` and runs twice.
- Done (42d34f2): `claude_settings.is_trims_hook`: an unquoted Mallow folder name with spaces isn't matched (safe: the hook is left in place); treat each exec-form arg as one token.

## Spec notes: done in the phase 4 docs commit
- Done: 6.3 now says how the context window is known without the plugin (now: only above 200k, where it must be 1M).
- Done: 8.1 now reads as: "change nothing" also covers the old trims files when the hook can't be removed.
