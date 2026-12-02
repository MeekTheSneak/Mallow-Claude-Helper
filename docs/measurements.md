# Measurements

Numbers for the case study (`docs/case-study.md`, phase 5). Machine: the owner's Windows 11 PC,
about 1,450 transcript files (13 GB) and 96 sessions, measured 2026-12-01.

| What | 1.0 | 2.0 phase 1 | 2.0 phase 4 |
| --- | --- | --- | --- |
| History, first load | 39 s, page waits | 32.9 s, once, with "Reading N of M files" shown | 66.4 s cold build of 1,488 files (98 sessions, 1,978 parses counting siblings), index saved as it goes |
| History, next start | 39 s again (nothing saved between runs) | 1.0 s from launch (saved index; 0.13 s for the index itself) | 0.1 s library-level warm refresh with nothing changed (final fix round); an earlier run took 14.5 s because Claude Code was writing to the live session. Through the app: not run on the real folder (see notes) |
| Usage helpers request | 32 s, repeated about every minute while Claude works | gone (no replay) | gone |
| Alerts on screen | 50 stacked (card 9,463 px tall) | 0 today; at most 3 per live session, cleared after 12 h | 0 (no alert stack) |
| Alerts the new rules would raise | (37 of 50 were "same file read 3 times") | 7 across all 98 real sessions (replay of the stuck and huge-result rules) | same rules |
| Page height at 1240 x 900 | 14,721 px | 5,626 px, of which 1,702 px above the History list (phase 3 moves History to its own tab) | History is its own tab and scrolls inside the window; the page stays 900 px tall at 1240 x 900 and 560 px at 420 x 560 (fixture data) |
| Report size | 2.0 MB | 1.9 MB (phase 4) | `/api/report` is gone; fixture (15 sessions) summary 2.7 KB, first 25 session rows 3.0 KB, one session's detail 0.8 KB. Not measured on the real folder (see notes) |
| Automated tests | 10 Python, 6 plugin | 124 Python (2 skipped where Windows blocks symlinks), 6 plugin | 277 Python (2 skipped), 44 JS, plus the browser tab check |
| Cold-build memory | not measured | 451 MB peak (phase 4 item) | 117 MB peak after the cache fix (451 MB in phase 1); 100 MB before the parse cache existed. The cache now holds at most 30,000 calls from files written in the last 6 hours (10,749 calls held after the real cold build) |

Notes:
- The trims hook was removed from the owner's settings on 2026-12-01 (backup in `~/.mallow/backups`).
  The 2.0 one-time cleanup then found it gone ("absent") and moved the old trim records to backups.
- The live view showed finished background subagents as still working for 10 minutes; fixed in phase 1
  by reading Claude Code's `subagents/agent-<id>.meta.json` files.
- Phase 4 cold build, warm refresh and peak memory come from `tools/measure_history.py` on the owner's real
  transcripts folder (read only, HOME on a temporary folder, index file in a temporary folder). The warm refresh
  of 14.5 s is not the "next start" time: Claude Code was writing to the live session while it ran, and the
  library call re-reads changed files. The next-start time through the app, the real summary and page sizes, and
  the owner's last-30-day API-equivalent dollar total with its unpriced-session count were not measured: the
  real-data run of `demo.py real` was not permitted in this session. Run it once by hand, then fill those cells.
