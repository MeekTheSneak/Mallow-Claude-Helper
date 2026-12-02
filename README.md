# Mallow

<img src="mallow.png" width="120" align="right" alt="Mallow the hamster">

Mallow is a hamster who lives next to your Claude Code sessions. He runs his wheel while Claude works, and a baby hamster joins him for every subagent or parallel thread. When it's your turn, he waves. When something wastes your usage, like a cache going cold or a huge tool result, he holds up a sign until you click him and say "Got it".

Under the room you get a report of your past sessions, an **Export for Claude** button that writes a short list of fixes you can paste into a project, and **Usage helpers**: reminders at the moments that matter, and a few Claude Code settings that cut background requests.

Everything runs on your computer. Mallow reads the session files Claude Code already saves in `~/.claude/projects`. It never sends anything anywhere, and it never makes a model call, so it doesn't use any of your Claude usage.

## Run it

**Windows**

1. Click the green **Code** button on this page, then **Download ZIP**.
2. Extract the zip somewhere you'll keep it, like your Documents folder.
3. Double-click **Open Mallow (Windows).bat**.

That's all. Python and the window library are already inside the `runtime` folder, so there is nothing to install. If you want a desktop icon, double-click **Add Mallow to Desktop (Windows).bat** once.

Windows may ask "Do you want to run this file?" the first time, because it came from the internet. Click Run.

**Mac and Linux**

Double-click **Open Mallow (Mac).command**, or run `python3 -m mallow` in this folder. It needs Python 3.9 or newer, with no extra packages. On a Mac, the first time, right-click the file and choose Open, since macOS blocks downloaded scripts. Mallow opens in a Chrome or Edge app window if you have one, otherwise in your browser.

Mallow quits by itself a few minutes after you close its window.

## Mallow in Claude Code

Mallow also comes as a Claude Code plugin: a quiet status line under the prompt, and a pane beside your session when you type `/mallow`. It needs Claude Code 2.1.322 or newer. Install it once, at the prompt of a terminal session:

```
/plugin install mallow --marketplace MeekTheSneak/Mallow-Claude-Helper
```

Answer `y` to add the marketplace, then pick the user scope so he shows up in every session. From a shell it's `claude plugin install mallow --marketplace MeekTheSneak/Mallow-Claude-Helper`. In the desktop app, where `/plugin` doesn't run: click **+** next to the prompt box, then **Plugins**, **Add marketplace** with `MeekTheSneak/Mallow-Claude-Helper`, then **Add plugin**.

What it adds to Claude Code:

- **A quiet status line** under the prompt: `Mallow: working · ctx 34% · cache 52m · 5h 23%`, `Mallow: needs your OK`, or `Mallow: your turn · cache 4m left`.
- **`/mallow`** opens the pane: a pixel-art Mallow in the terminal (his room in the desktop app and VS Code), what the session is doing, its context, cache and plan-limit meters, and its helpers. He never opens it by himself.
- **One heads-up:** a toast when a plan limit passes 90%, once per limit window. Nothing else pops up, and there are no sounds.
- **Exact live status for the Mallow app.** Each session tells the desktop app what it is doing (working, needs your OK, your turn), so the app's room and session list are exact instead of estimated.

`/mallow meter` prints the meters, `/mallow theme knight` and `/mallow outfit crown` change his look, and `/mallow app` opens the desktop app when it is running.

The plugin only watches: every tool call, prompt and turn passes through unchanged, it never calls a model, and it adds nothing to what Claude reads. It talks only to the Mallow app on your own computer (127.0.0.1), and quietly skips that when the app isn't running.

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

## What a cold cache is

Claude Code keeps your conversation in a prompt cache so each new message only pays a small "cache read" price for everything that came before. On a Claude subscription the cache lasts an hour without activity (5 minutes on the API, or once you're drawing on usage credits). The next message after that has to write the whole conversation into the cache again, which costs roughly 12 to 20 times more than reading it. In a long session that one message can cost as much as dozens of normal ones.

You can't stop the cache from expiring, but you can stop paying for it by accident:

- Mallow warns you shortly before the cache expires (a bubble, plus a Windows notification if his window isn't in front), so you can reply while it's still warm.
- Once it has expired on a big session, Mallow shows a tip: if you're starting something new, /clear or a new session costs nothing. If you're picking the work back up, Claude Code may offer to continue from a summary instead of the full history.

## Usage helpers

The **Usage helpers** panel collects everything Mallow can do to stretch your limit. None of it makes model calls, and none of it changes how Claude thinks.

### Reminders

Some of the biggest savings depend on a choice only you can make, so Mallow points them out at the right moment instead of guessing:

- **Cache about to go cold.** A bubble, plus a Windows notification if Mallow's window is in the background.
- **Good time to /clear.** When Claude finishes a turn and the session is carrying 100k tokens or more, Mallow suggests /clear if your next task is unrelated. Every message re-sends the whole conversation, so old context from a finished task costs on every turn and doesn't help the next one.
- **Claude going in circles.** When the same step fails 3 times in a row, or 5 of the last 6 tool calls fail, Mallow holds up his sign. Stopping and redirecting early is cheaper than letting Claude keep retrying.
- **Same file read again and again, and huge tool results.** These show up as signs too, with the fix to paste into the project.

### Claude Code settings

Switches that cut requests Claude Code makes in the background. Each one edits `~/.claude/settings.json` (backed up to `~/.mallow/backups` first), remembers what was there, and puts it back exactly when you switch it off.

- **No prompt suggestions** (recommended): turns off the grey "next message" guess, which is a small extra request after every reply.
- **No idle goal check-ins**: only matters if you use /goal. Claude checks on background work when you next type instead of on its own.
- **Hold messages from other sessions**: only matters if your sessions message each other. Leave it off if they coordinate on their own.

## Privacy

- Mallow only listens on `127.0.0.1`, so other computers can't reach it.
- It reads `~/.claude/projects`. It writes to `~/.mallow` (its settings, history index, logs and backups), to `~/.claude/settings.json` only when you switch a helper on, and to a desktop or Startup shortcut only when you ask for one.
- The Export for Claude button copies text to your clipboard or saves it as a file. Nothing is uploaded.

## Folder layout

```
mallow/          the app (python -m mallow): reads sessions, serves the page
mallow/web/      the page, artwork and fonts
runtime/python/  Python 3.12 for Windows, with pywebview for the app window
tools/           build_sprites.py and build_plugin_assets.py, which pack new art
tests/           quick checks: python -m unittest discover -s tests
plugin/          the Claude Code side-pane plugin (claude plugin test plugin)
docs/            design spec, plans and measurements
```

To swap in new art, put the PNG sheets and `asset-manifest.json` in a folder and run `python tools/build_sprites.py path/to/folder`.

## Credits

- `runtime/python` is the official Windows embeddable Python 3.12.10 from python.org (PSF License, see `runtime/python/LICENSE.txt`).
- The app window uses [pywebview](https://github.com/r0x0r/pywebview) (BSD) with pythonnet (MIT), clr_loader (MIT), cffi (MIT), pycparser (BSD), bottle (MIT), proxy_tools (BSD) and typing_extensions (PSF). Their licenses are in `runtime/python/Lib/site-packages`.
- Fonts: Fredoka and Nunito (SIL Open Font License).
- Inspired by [mochi-crew](https://github.com/joeVenner/mochi-crew).

Mallow's own code is under the MIT License (see `LICENSE`).
