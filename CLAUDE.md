# Mallow

A hamster companion for Claude Code. Two parts share this repo:

- **The desktop app** (`mallow.py`, `web/`): a stdlib-only Python server on 127.0.0.1:47321 that tails `~/.claude/projects/**/*.jsonl`, draws Mallow's room, reports past sessions, and hosts the Usage helpers panel. Opens in a pywebview window (bundled in `runtime/python` for Windows), falling back to an Edge/Chrome `--app` window, then a browser tab.
- **The side-pane plugin** (`plugin/`): a Claude Code hooks module (`plugin/hooks/register.tsx`) that draws the room as one SVG in the side pane, with context, cache and plan-limit meters, alerts and changed files. Installed with `/plugin install mallow --marketplace MeekTheSneak/Mallow-Claude-Helper`.

## Ground rules

- Mallow never calls a model and never sends data anywhere. Keep it that way.
- Hooks only watch. The plugin passes every tool call, prompt and turn through unchanged. The app's trim hook (`harness.py`) may rewrite input but must never approve anything (`permissionDecision` is never set) and must exit quietly on any error.
- Anything that edits `~/.claude/settings.json` goes through `Harness._edit_settings` (backup first, refuse unreadable JSON, atomic write) and must restore the exact previous value when switched off.
- User-facing text: plain, human voice, no em dashes, no meta talk about tokens or AI.
- Say what is verified and what isn't. Trims were tested on real use and cost more than they saved, so they ship paused and off by default.

## Layout

```
mallow.py            app server: history (ReportCache), live watcher, alerts, Harness, Tuneups, window
harness.py           PreToolUse trim hook (large Reads, long build/test logs only)
web/                 app page: app.js (engine), art.js (sprites, hats), rooms.js (layout), style.css
web/sprites/         cut sprites + sprites.json, built by tools/build_sprites.py from the art packs
plugin/              Claude Code plugin: hooks/register.tsx, scene.ts (SVG), logic.ts, assets.ts (generated)
tools/               build_sprites.py, build_plugin_assets.py
tests/               app tests (stdlib unittest)
runtime/python/      embeddable Python 3.12 for Windows + pywebview; do not edit by hand
```

## Commands

- App tests: `python -m unittest discover tests`
- Plugin: `claude plugin validate plugin` and `claude plugin test plugin`
- Rebuild sprites after new art: `python tools/build_sprites.py <round1-folder> <round2-folder>`, then `python tools/build_plugin_assets.py`
- Run the app: `python mallow.py` (or the Windows .bat). `--root` points at another transcripts folder, `--port`, `--no-open`, `--stay`, `--browser`, `--log`.

## Things that bite

- Bump `VERSION` in `mallow.py` on every release: a newer app asks an older running copy to quit through `/api/quit`.
- pywebview checks for all three WebView2 loader folders under `webview/lib/runtimes`; deleting any breaks the native window.
- A plugin pane SVG is capped at 131,072 characters. `sceneSvg` falls back to lighter drawings; keep the scene test passing.
- Plugin functions that take `$` must be top-level declarations (the engine refuses closures that capture `$`).
- On desktop the plugin can't use `file://` or `http://localhost` links, so files and the app open through `$.process.run` (VS Code, then the default app). Never pass a path to `cmd` if it has shell characters.
- The app's history cache re-parses only changed files; old sessions keep summaries only (30 days of detail).

See `docs/STATUS.md` for what's done, what's unverified and what's next.
