"""Run Mallow on a temporary home folder with fake plugin reports: to look at the window, or to check it.

  python tools/demo.py three              Mallow with 3 fake sessions until Ctrl+C; open the address it prints
  python tools/demo.py eight --open       the same with 8 sessions, opened in your browser
  python tools/demo.py three --seconds 60 stop by itself after a minute
  python tools/demo.py --check            every scenario at 1240x900 and 420x560 in headless Edge or Chrome:
                                          screenshots, then the height check (spec 6.1); exit 1 on a problem
  python tools/demo.py --check --tabs     also the History and Settings tabs on the "history" and "empty" scenarios
  python tools/demo.py history --open     15 past sessions over 3 projects, plan-limit samples, a plugin heard 3 hours ago
  python tools/demo.py empty              nothing at all: the empty History and Settings tabs
  python tools/demo.py real --root PATH   your own transcripts folder, read only, on a temporary home (no sessions
                                          are faked; the plan-limit samples and plugin state match "history")

Scenarios (spec 13): one, three, eight (one of them known only from its transcript, so "estimated"), needs-ok,
alerts (eight sessions holding 50 alerts). Mallow runs with HOME and USERPROFILE on a new temporary folder, never
the real one. The check needs Node.js 22+ (for the global WebSocket) and Edge or Chrome; it exits 3 when either is missing."""
from __future__ import annotations

import argparse
import hashlib
import itertools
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
TAB_SCENARIOS = ["history", "empty"]       # the History and Settings tabs; kept apart from SCENARIOS (the Live tab)
TABS = ["history", "settings"]
UNPRICED_MODEL = "claude-3-5-haiku-20241022"
FORBIDDEN_WORDS = ["units", "Thrift", "Wasted", "you paid", "—"]
INSTALL_LINE = "/plugin install mallow --marketplace MeekTheSneak/Mallow-Claude-Helper"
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


_UIDS = itertools.count(1)


class _Tx:
    """Transcript lines for one session, built the way Claude Code writes them. Times are seconds from the start;
    lines() puts the last record at end_ts."""

    def __init__(self, sid, cwd, model, sidechain=False):
        self.sid, self.cwd, self.model, self.sidechain = sid, cwd, model, sidechain
        self.t = 0.0
        self.recs = []
        self.n = 0
        self.uid = next(_UIDS)               # ids stay unique across a session's main file and its subagent files

    def _add(self, typ, **kw):
        rec = {"type": typ, "sessionId": self.sid, "cwd": self.cwd, "_t": self.t}
        if self.sidechain:
            rec["isSidechain"] = True
        rec.update(kw)
        self.recs.append(rec)

    def wait(self, seconds):
        self.t += seconds

    def prompt(self, text):
        self.t += 5
        self._add("user", message={"role": "user", "content": text})

    def compact(self):
        self.t += 5
        self._add("system", subtype="compact_boundary")

    def call(self, inp=5, cw=800, cr=20000, out=200, cw1h=0, model=None, tool=None, result_tokens=0, text="ok"):
        """One model call; with tool = (name, input) it also writes the tool result, result_tokens tokens long."""
        self.n += 1
        self.t += 5
        usage = {"input_tokens": inp, "cache_creation_input_tokens": cw + cw1h, "cache_read_input_tokens": cr,
                 "output_tokens": out,
                 "cache_creation": {"ephemeral_5m_input_tokens": cw, "ephemeral_1h_input_tokens": cw1h}}
        tid = f"toolu_{self.sid}_{self.uid}_{self.n}"
        block = ({"type": "tool_use", "id": tid, "name": tool[0], "input": tool[1]} if tool
                 else {"type": "text", "text": text})
        self._add("assistant", requestId=f"r-{self.sid}-{self.uid}-{self.n}", message={
            "id": f"m-{self.sid}-{self.uid}-{self.n}", "model": model or self.model,
            "stop_reason": "tool_use" if tool else "end_turn", "usage": usage, "content": [block]})
        if tool:
            self.t += 3
            body = "x" * (result_tokens * 4) if result_tokens else "done"
            self._add("user", message={"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": tid, "content": body, "is_error": False}]})

    def lines(self, end_ts):
        base = end_ts - self.t
        out = []
        for rec in self.recs:
            rec = dict(rec)
            rec["timestamp"] = _iso(base + rec.pop("_t"))
            out.append(json.dumps(rec) + "\n")
        return "".join(out)


def _turns(tx, n, **kw):
    for k in range(n):
        tx.prompt(f"Next step {k + 1}")
        tx.call(**kw)


def _write_session(home, project, tx, end_days, now, subs=()):
    """Write a session that ended end_days days before now; subs are subagent _Tx objects."""
    end_ts = now - end_days * 86400
    folder = home / ".claude" / "projects" / f"C--work-{project}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{tx.sid}.jsonl").write_text(tx.lines(end_ts), encoding="utf-8")
    for i, sub in enumerate(subs):
        d = folder / tx.sid / "subagents"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"agent-{i + 1}.jsonl").write_text(sub.lines(end_ts - 30), encoding="utf-8")


OPUS, FABLE, SONNET, SONNET5, HAIKU5, HAIKU35 = ("claude-opus-5-5", "claude-fable-5-2", "claude-sonnet-4-6",
                                                  "claude-sonnet-5-5", "claude-haiku-5-5", UNPRICED_MODEL)


def history_fixture(home, now):
    """15 past sessions over 3 projects, ending 1 to 85 days before now, written under home/.claude/projects.
    Each project has a session in the last 30 days, so the default range shows all 3 projects, 5 findings and the
    model that has no price."""
    def tx(project, n, model):
        return _Tx(f"h{n:02d}-{project}", f"C:/work/{project}", model)

    W = _write_session
    # clip-hunter: 6 sessions
    t = tx("clip-hunter", 1, OPUS)                    # heavy start: 45,000 tokens before the first reply
    t.prompt("Retry the VOD download when Twitch drops it")
    t.call(cw=45000, cr=0)
    _turns(t, 5, cr=45000, cw=600)
    W(home, "clip-hunter", t, 1, now)
    t = tx("clip-hunter", 2, SONNET)                  # a 12 minute break, then 40,000 tokens cached again
    t.prompt("Cut the highlight reel")
    _turns(t, 3)
    t.wait(12 * 60)
    t.prompt("Back again")
    t.call(cw=40000, cr=0)
    _turns(t, 2)
    W(home, "clip-hunter", t, 3, now)
    t = tx("clip-hunter", 3, OPUS)                    # a 30,000-token Bash result carried forward
    t.prompt("Why does the build fail?")
    t.call(tool=("Bash", {"command": "npm run build 2>&1"}), result_tokens=30000)
    _turns(t, 6)
    W(home, "clip-hunter", t, 6, now)
    t = tx("clip-hunter", 4, OPUS)                    # one file read 4 times, never edited
    t.prompt("Check the config loader")
    for _ in range(4):
        t.call(tool=("Read", {"file_path": "C:/work/clip-hunter/src/config.py"}))
    _turns(t, 2)
    W(home, "clip-hunter", t, 12, now)
    t = tx("clip-hunter", 5, SONNET5)                 # a Sonnet 5.5 session
    t.prompt("Add a --dry-run flag")
    _turns(t, 5, cr=25000)
    W(home, "clip-hunter", t, 40, now)
    t = tx("clip-hunter", 6, HAIKU5)                  # Haiku 5.5 with prompts over 100,000 tokens
    t.prompt("Summarise the chat log")
    _turns(t, 4, cw=500, cr=120000, out=400)
    W(home, "clip-hunter", t, 70, now)

    # portfolio-site: 5 sessions on Opus 5.5 and Fable 5.2
    t = tx("portfolio-site", 1, FABLE)                # 2 compactions, and a big result
    t.prompt("Swap the hero for the 3D banner")
    _turns(t, 3)
    t.compact()
    t.call(tool=("Bash", {"command": "npm run lint"}), result_tokens=12000)
    _turns(t, 3)
    t.compact()
    _turns(t, 3)
    W(home, "portfolio-site", t, 2, now)
    t = tx("portfolio-site", 2, OPUS)                 # mostly subagents
    t.prompt("Audit every page for accessibility")
    _turns(t, 2)
    subs = []
    for k in range(2):
        sub = _Tx(t.sid, t.cwd, OPUS, sidechain=True)
        for j in range(8):
            sub.call(cw=2000, cr=60000, out=900, tool=("Grep", {"pattern": f"alt-{k}-{j}"}))
        subs.append(sub)
    W(home, "portfolio-site", t, 9, now, subs)
    t = tx("portfolio-site", 3, OPUS)                 # heavy start
    t.prompt("Fix the nav on mobile")
    t.call(cw=32000, cr=0)
    _turns(t, 4, cr=32000)
    W(home, "portfolio-site", t, 20, now)
    t = tx("portfolio-site", 4, FABLE)
    t.prompt("Write the case study intro")
    _turns(t, 4, cr=25000)
    W(home, "portfolio-site", t, 55, now)
    t = tx("portfolio-site", 5, OPUS)
    t.prompt("Pick the fonts")
    _turns(t, 3)
    W(home, "portfolio-site", t, 85, now)

    # old-experiments: 3 sessions on a model with no price, and one mixed
    t = tx("old-experiments", 1, HAIKU35)
    t.prompt("Try the tokenizer idea")
    _turns(t, 4)
    W(home, "old-experiments", t, 5, now)
    t = tx("old-experiments", 2, HAIKU35)
    t.prompt("Port the notebook")
    for _ in range(3):
        t.call(tool=("Read", {"file_path": "C:/work/old-experiments/notes.md"}))
    _turns(t, 2)
    W(home, "old-experiments", t, 18, now)
    t = tx("old-experiments", 3, OPUS)                # a priced start, then the unpriced model
    t.prompt("Compare the two approaches")
    t.call(cw=31000, cr=0)
    _turns(t, 4, model=HAIKU35)
    W(home, "old-experiments", t, 28, now)
    t = tx("old-experiments", 4, HAIKU35)
    t.prompt("Scratch the old idea")
    _turns(t, 3)
    W(home, "old-experiments", t, 62, now)


def history_extras(home, now):
    """The plan-limit samples (every 30 minutes for 45 days, a 6 day gap in the middle) and a plugin heard 3 hours ago."""
    state = home / ".mallow"
    state.mkdir(parents=True, exist_ok=True)
    lines = []
    for t in range(int(now) - 45 * 86400, int(now), 1800):
        if 20 <= (now - t) / 86400 < 26:
            continue
        day, hour = int(t // 86400), (t % 86400) / 3600
        five = max(0.0, 1 - abs(hour - 14) / 8) * (35 + (day * 17) % 60)
        week = 10 + ((day % 7) + 1) * 12 + (hour / 24) * 6
        for kind, pct in (("five_hour", five), ("seven_day", week)):
            lines.append(json.dumps({"t": t, "kind": kind, "pct": round(min(100.0, pct), 1),
                                     "resets": _iso(t + (5 * 3600 if kind == "five_hour" else 3 * 86400))}))
    (state / "limits.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (state / "plugin.json").write_text(json.dumps({"firstSeen": now - 10 * 86400, "lastSeen": now - 3 * 3600}),
                                       encoding="utf-8")


def check_tab_measures(rows):
    """Problems (strings) in page_check's tab measurements. A row has name (the scenario), tab, theme, vw, vh, docW,
    tabReady, tabText and counts {findings, projects, sessionRows, chartPoints, chartEmpty, pluginState, trimsRetry}."""
    bad = []
    for m in rows:
        where = f"{m['name']} {m['tab']} {m['theme']} {m['vw']}x{m['vh']}"
        c, text = m.get("counts") or {}, m.get("tabText") or ""
        if not m.get("tabReady"):
            bad.append(f"{where}: tabReady is false (the {m['tab']} tab never got ready)")
        if m["docW"] > m["vw"] + 1:
            bad.append(f"{where}: docW {m['docW']} is wider than the window (sideways scroll)")
        if m["tab"] == "history" and m["name"] == "history":
            if c.get("findings") != 5:
                bad.append(f"{where}: findings is {c.get('findings')}, expected 5")
            if c.get("projects") != 3:
                bad.append(f"{where}: projects is {c.get('projects')}, expected 3")
            if not (c.get("sessionRows") or 0) >= 1:
                bad.append(f"{where}: sessionRows is {c.get('sessionRows')}, expected at least 1")
            if not (c.get("chartPoints") or 0) > 0:
                bad.append(f"{where}: chartPoints is {c.get('chartPoints')}, expected more than 0")
            for need in ("API-equivalent cost", "$", UNPRICED_MODEL):
                if need not in text:
                    bad.append(f"{where}: the text lacks {need!r}")
            for word in FORBIDDEN_WORDS:
                if word in text:
                    bad.append(f"{where}: the text contains the forbidden {word!r}")
        elif m["tab"] == "history" and m["name"] == "empty":
            if "No Claude Code sessions yet" not in text:
                bad.append(f"{where}: the text lacks 'No Claude Code sessions yet'")
            if not c.get("chartEmpty"):
                bad.append(f"{where}: chartEmpty is false, expected the empty chart note")
            if c.get("findings") != 0:
                bad.append(f"{where}: findings is {c.get('findings')}, expected 0")
        elif m["tab"] == "settings" and m["name"] == "history":
            if c.get("pluginState") != "installed":
                bad.append(f"{where}: pluginState is {c.get('pluginState')!r}, expected 'installed'")
            if "Last heard" not in text:
                bad.append(f"{where}: the text lacks 'Last heard'")
            if c.get("trimsRetry"):
                bad.append(f"{where}: trimsRetry is shown, expected it hidden")
        elif m["tab"] == "settings" and m["name"] == "empty":
            if c.get("pluginState") != "missing":
                bad.append(f"{where}: pluginState is {c.get('pluginState')!r}, expected 'missing'")
            if INSTALL_LINE not in text:
                bad.append(f"{where}: the text lacks the install line")
    return bad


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


def prepare_home(home, scenario, now, bad_settings=False):
    """Everything a scenario puts in the temporary home before Mallow starts ("empty" and "real" fake no sessions).
    bad_settings writes an unreadable Claude Code settings file, so Settings shows the trims retry."""
    (home / ".claude" / "projects").mkdir(parents=True, exist_ok=True)
    if bad_settings:
        (home / ".claude" / "settings.json").write_text("{bad", encoding="utf-8")
    alerts = scenario_alerts(scenario, now)
    if alerts:
        (home / ".mallow").mkdir(exist_ok=True)
        (home / ".mallow" / "state.json").write_text(json.dumps({"alerts": alerts}), encoding="utf-8")
    if scenario == "history":
        history_fixture(home, now)
    if scenario in ("history", "real"):
        history_extras(home, now)
    if scenario in SCENARIOS:
        write_transcripts(home, scenario, now)


class Demo:
    """One scenario: a temporary home, Mallow on a free port, and the plugin reports repeated every 10 s."""

    def __init__(self, scenario, root=None, bad_settings=False):
        self.scenario = scenario
        self.bad_settings = bad_settings
        self.root = Path(root).resolve() if root else None      # "real": the owner's transcripts folder, read only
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
        prepare_home(self.home, self.scenario, now, self.bad_settings)
        env = {**os.environ, "HOME": str(self.home), "USERPROFILE": str(self.home)}
        env.pop("CLAUDE_CONFIG_DIR", None)
        self.log = open(self.home / "demo.log", "w", encoding="utf-8")
        cmd = [sys.executable, "-m", "mallow", "--no-open", "--stay", "--port", str(self.port)]
        if self.root:
            cmd += ["--root", str(self.root)]
        self.proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=self.log, stderr=subprocess.STDOUT)
        try:
            wait_for_ping(self.port, 20)
            self.post_all()
        except Exception:
            self.__exit__(None, None, None)
            raise
        if self.scenario in SCENARIOS:       # the tab scenarios post nothing: the plugin was last heard 3 hours ago
            threading.Thread(target=self._beat, daemon=True).start()
        time.sleep(2.0)                    # two watcher scans: transcripts read, states recorded
        return self

    def post_all(self):
        if self.scenario not in SCENARIOS:
            return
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
        print("The check needs Node.js 22 or newer on PATH (it uses the global WebSocket).")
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
    if args.tabs:
        code, tab_bad = run_tab_check(args, node, out)
        if code:
            return code
        bad += tab_bad
    return 1 if bad else 0


def run_tab_check(args, node, out):
    """History and Settings on the "history" and "empty" scenarios. Returns (exit code, problems)."""
    rows = []
    for name in TAB_SCENARIOS:
        for tab in TABS:
            themes = ["day", "night"] if (tab == "history" and name == "history") else ["day"]
            with Demo(name) as d:
                cmd = [node, str(ROOT / "tools" / "page_check.mjs"), "--url", d.url, "--out", str(out),
                       "--name", f"{name}-{tab}", "--tab", tab, "--sizes", "1240x900,420x560",
                       "--themes", ",".join(themes)]
                if args.browser:
                    cmd += ["--browser", args.browser]
                r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
            if r.returncode == 3:
                print(r.stderr.strip() or "No Edge or Chrome found.")
                return 3, []
            if r.stdout or r.stderr:
                for line in (r.stdout + r.stderr).splitlines():
                    if line.startswith("FAIL"):
                        print(line)
            if r.returncode != 0:
                print(f"page_check failed on '{name} {tab}':\n{r.stdout}\n{r.stderr}")
                return 2, []
            for line in r.stdout.splitlines():
                if line.startswith("{"):
                    m = json.loads(line)
                    m["name"] = name
                    rows.append(m)
    for m in rows:
        c = m.get("counts") or {}
        print(f"{m['name'] + '-' + m['tab'] + '-' + str(m['vw']) + 'x' + str(m['vh']):28} {m['theme']:6} ready {m.get('tabReady')}  {json.dumps(c)}")
    bad = check_tab_measures(rows)
    for b in bad:
        print("FAIL", b)
    print("tab check: " + ("passed" if not bad else f"{len(bad)} problem(s)"))
    return 0, bad


def main(argv=None):
    ap = argparse.ArgumentParser(description="Mallow with fake sessions on a temporary home folder.")
    ap.add_argument("scenario", nargs="?", default="three", choices=sorted(SCENARIOS) + TAB_SCENARIOS + ["real"])
    ap.add_argument("--root", type=Path, default=None,
                    help="real: the transcripts folder to read (read only; HOME is a temporary folder)")
    ap.add_argument("--bad-settings", action="store_true", help="write an unreadable Claude Code settings file (shows the trims retry)")
    ap.add_argument("--tabs", action="store_true", default=True, help="with --check: also the History and Settings tabs (the default)")
    ap.add_argument("--no-tabs", dest="tabs", action="store_false", help="with --check: skip the History and Settings tabs")
    ap.add_argument("--open", action="store_true", help="open the page in your browser")
    ap.add_argument("--seconds", type=float, default=0, help="stop after this many seconds")
    ap.add_argument("--check", action="store_true", help="screenshots and the height check for every scenario")
    ap.add_argument("--out", type=Path, default=None, help="folder for the screenshots")
    ap.add_argument("--sizes", default="1240x900,420x560")
    ap.add_argument("--themes", default="day")
    ap.add_argument("--browser", default=None, help="path to Edge or Chrome")
    ap.add_argument("--eval", dest="eval_file", default=None, help="a script to run in the page (design checks)")
    args = ap.parse_args(argv)
    if args.scenario == "real" and not args.root:
        ap.error("real needs --root PATH, the transcripts folder to read (for example ~/.claude/projects)")
    if args.scenario == "real" and not args.root.is_dir():
        ap.error(f"--root {args.root} is not a folder")
    if args.check:
        return run_check(args)
    with Demo(args.scenario, args.root if args.scenario == "real" else None, args.bad_settings) as d:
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
