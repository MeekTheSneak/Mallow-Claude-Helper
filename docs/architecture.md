# Architecture

How the pieces fit together. The same diagram is in the README.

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

Claude Code writes each session to a transcript file. `transcripts.py` parses them, `live.py` turns the recent ones into the live state, and `history.py` keeps an index of all of them in `~/.mallow` so the History tab does not re-read 13 GB at every start. The plugin sends exact state to `/api/plugin/state`, which beats the transcript's estimate. `server.py` listens on 127.0.0.1 only and serves the page and the JSON API; `window.py` shows the page in a native window, an app window or a browser tab. `claude_settings.py` edits `~/.claude/settings.json` after saving a backup, and only when a switch on the Settings tab is flipped or, once on first start, to remove the old 1.0 trims hook.
