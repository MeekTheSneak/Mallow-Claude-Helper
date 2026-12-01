# Measurements

Numbers for the case study (`docs/case-study.md`, phase 5). Machine: the owner's Windows 11 PC,
about 1,450 transcript files (13 GB) and 96 sessions, measured 2026-12-01.

| What | 1.0 | 2.0 phase 1 |
| --- | --- | --- |
| History, first load | 39 s, page waits | 32.9 s, once, with "Reading N of M files" shown |
| History, next start | 39 s again (nothing saved between runs) | 1.0 s from launch (saved index; 0.13 s for the index itself) |
| Usage helpers request | 32 s, repeated about every minute while Claude works | gone (no replay) |
| Alerts on screen | 50 stacked (card 9,463 px tall) | 0 today; at most 3 per live session, cleared after 12 h |
| Alerts the new rules would raise | (37 of 50 were "same file read 3 times") | 7 across all 98 real sessions (replay of the stuck and huge-result rules) |
| Page height at 1240 x 900 | 14,721 px | 5,626 px, of which 1,702 px above the History list (phase 3 moves History to its own tab) |
| Report size | 2.0 MB | 1.9 MB (phase 4) |
| Automated tests | 10 Python, 6 plugin | 124 Python (2 skipped where Windows blocks symlinks), 6 plugin |
| Cold-build memory | not measured | 451 MB peak (phase 4 item) |

Notes:
- The trims hook was removed from the owner's settings on 2026-12-01 (backup in `~/.mallow/backups`).
  The 2.0 one-time cleanup then found it gone ("absent") and moved the old trim records to backups.
- The live view showed finished background subagents as still working for 10 minutes; fixed in phase 1
  by reading Claude Code's `subagents/agent-<id>.meta.json` files.
