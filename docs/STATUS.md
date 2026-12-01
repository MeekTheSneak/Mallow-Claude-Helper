# Status

Last updated 2026-12-01.

## Working and tested

- App: live room (Day, Night, Knight), wheel and dragon fight, baby hamsters per subagent or parallel thread, alerts that stay until acknowledged, session picker, history report, Export for Claude.
- App Usage helpers: reminders (cache about to go cold, /clear tip on big sessions, Claude stuck on the same failure), Claude Code settings switches (prompt suggestions, goal check-ins, cross-session messages) that restore the old value exactly, trims (paused, off by default).
- Plugin: side pane with the room, context, cache and plan-limit meters, toasts at 80/90%, cold-cache warning, /clear tip, stuck, re-read, huge-result and no-cache alerts, changed files with git status, pet/feed/dance/outfit/theme/sound, mood, energy, streak, `/mallow` command. 6 tests pass on the desktop and terminal surfaces.
- App: 10 unit tests pass; full scene walkthrough in all three themes runs with no console errors.

## Not verified yet

- The plugin has not been seen running on a real Windows desktop install. It validated and passed the engine's tests, and it loaded in a cloud session.
- pywebview native window on Windows: the last launch log showed no fallback, which suggests it works, but nobody has confirmed it by eye.
- Whether trims save usage on any real workload. On the one real history tested, they cost more (the old rules trimmed reading commands; that is fixed, but the new rules are unproven). Trimmed commands may also no longer match `Bash(...)` allow rules and trigger permission prompts.
- Sound in the plugin: Claude Code only plays clips on macOS.

## Decisions

- No XP, levels, badges or missions (the owner asked for no badges).
- Screenshots are not downscaled: newer models read images at higher resolution, so shrinking them is a quality trade, not a free saving.
- Model choice, effort and /clear are never automated, because they can lower the quality of the work. Mallow only points out the moment.

## Ideas not started

- Plan-limit bars in the desktop app (the plugin already has them via `$.session.usage()`).
- Model-mix report: how much usage went to Opus, and what the same work would cost with Opus for planning and Sonnet for doing it.
- A GitHub release with a ready-to-run Windows zip.
