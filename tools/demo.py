"""Run Mallow on a temporary home folder with fake plugin reports: to look at the window, or to check it.

  python tools/demo.py three              Mallow with 3 fake sessions until Ctrl+C; open the address it prints
  python tools/demo.py eight --open       the same with 8 sessions, opened in your browser
  python tools/demo.py three --seconds 60 stop by itself after a minute
  python tools/demo.py --check            every scenario at 1240x900 and 420x560 in headless Edge or Chrome:
                                          screenshots, then the height check (spec 6.1); exit 1 on a problem

Scenarios (spec 13): one, three, eight (one of them known only from its transcript, so "estimated"), needs-ok,
alerts (eight sessions holding 50 alerts). Mallow runs with HOME and USERPROFILE on a new temporary folder, never
the real one. The check needs Node.js 18+ and Edge or Chrome; it exits 3 when either is missing."""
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
        print("The check needs Node.js 18 or newer on PATH.")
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
