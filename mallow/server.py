"""The local web server: the page and a small JSON API, on 127.0.0.1 only."""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import APP_VERSION, __version__, claude_settings, history_query, migrate, paths, shortcuts
from .brief import brief_name, build_brief
from .limits import KINDS, LimitLog
from .notify import Notifier
from .plugin_state import MAX_BODY, PluginSeen
from .pricing import PRICING_CHECKED, PRICING_URL

WEB = Path(__file__).resolve().parent / "web"
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml",
                 ".png": "image/png", ".jpg": "image/jpeg", ".ico": "image/x-icon", ".json": "application/json"}
REQUEST_TIMEOUT = 15            # seconds a client may take over its request; a stalled one stops holding a thread
NOT_PAGE = ("/api/ping", "/api/plugin/state")   # the plugin's and the launcher's calls: no window is in use
INSTALL_LINE = "/plugin install mallow --marketplace MeekTheSneak/Mallow-Claude-Helper"
SHELL_INSTALL_LINE = "claude plugin install mallow --marketplace MeekTheSneak/Mallow-Claude-Helper"
PLUGIN_DAYS = 7
MAX_PROJECTS = 100          # project rows in the summary, so the answer stays small however many projects there are
CSP = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'"


class App:
    """Everything the handler serves from. cli.py builds the real one; tests build one in a temp folder."""

    def __init__(self, watcher, history, reports, alerts, port=0, notifier=None, limits=None, seen=None):
        self.watcher = watcher
        self.history = history
        self.reports = reports
        self.alerts = alerts
        self.port = port
        self.notifier = notifier or Notifier()
        self.limits = limits or LimitLog()
        self.seen = seen or PluginSeen()
        self.last_request = time.time()
        self._notices = None

    def notices(self) -> list:
        """The one-time notices (migrations.json), read once and kept until one is acknowledged."""
        if self._notices is None:
            self._notices = migrate.notices()
        return [dict(n) for n in self._notices]

    def ack_notice(self, nid) -> None:
        migrate.ack(nid)
        self._notices = None

    def retry_trims(self) -> dict:
        status = migrate.retry_trims()
        self._notices = None
        return status

    def quit(self):
        threading.Timer(0.2, lambda: os._exit(0)).start()


def plugin_status(app, now) -> dict:
    """Is the plugin talking to Mallow now (live), has it within a week (installed), or not (missing)."""
    live = sum(1 for r in app.reports.fresh().values() if r.get("state") != "ended")
    state = "live" if live else ("installed" if app.seen.installed(PLUGIN_DAYS) else "missing")
    return {"state": state, "lastSeen": app.seen.last_seen(), "liveSessions": live, "installLine": INSTALL_LINE,
            "shellLine": SHELL_INSTALL_LINE, "days": PLUGIN_DAYS}


def settings_state(app) -> dict:
    return {"switches": claude_settings.Switches().state(), "startup": shortcuts.startup_enabled(),
            "notify": app.notifier.enabled, "platform": sys.platform, "settingsPath": str(paths.claude_settings_path()),
            "plugin": plugin_status(app, time.time()), "trims": migrate.trims_status(),
            "about": {"version": __version__, "dataDir": str(paths.state_dir()),
                      "pricingChecked": PRICING_CHECKED, "pricingUrl": PRICING_URL}}


def _arg(q, name, cap, default=""):
    return (q.get(name) or [default])[0][:cap]


def _range(q):
    r = _arg(q, "range", 10, "30")
    return r if r in history_query.RANGE_DAYS else "30"


def _int(q, name, default):
    try:
        return int(_arg(q, name, 12, str(default)))
    except ValueError:
        return default


def history_summary(app, q) -> dict:
    app.history.refresh_async()
    rng, project, text = _range(q), _arg(q, "project", 500, "all") or "all", _arg(q, "q", 80)
    every = app.history.analyses()
    sel = history_query.select(every, rng, project, text)
    pickable = history_query.select(every, rng, "all", text)       # the project picker keeps every project in range
    status = app.history.status()
    return {"generated": status["generated"], "building": status["building"], "progress": status["progress"],
            "root": status["root"], "range": rng, "project": project, "empty": not every,
            "pricing": {"checked": PRICING_CHECKED, "url": PRICING_URL},
            "totals": history_query.totals(sel), "findings": history_query.top_findings(sel),
            "projects": history_query.project_rows(pickable)[:MAX_PROJECTS]}


def history_sessions(app, q) -> dict:
    sel = history_query.select(app.history.analyses(), _range(q), _arg(q, "project", 500, "all") or "all", _arg(q, "q", 80))
    sort = _arg(q, "sort", 10, "new")
    total, items = history_query.session_rows(sel, sort if sort in history_query.SORTS else "new",
                                              _int(q, "offset", 0), _int(q, "limit", 25))
    return {"total": total, "items": items}


def history_export(app, q) -> dict:
    project = _arg(q, "project", 500, "all") or "all"
    sel = history_query.select(app.history.analyses(), _range(q), project, _arg(q, "q", 80))
    scope = "all projects" if project == "all" else history_query._name(project)
    return {"name": brief_name("all" if project == "all" else scope), "scope": scope, "sessions": len(sel),
            "text": build_brief(sel, scope)}


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        server_version = "Mallow"
        timeout = REQUEST_TIMEOUT

        def log_message(self, *args):
            pass

        def _host_ok(self):
            return self.headers.get("Host", "") in (f"127.0.0.1:{app.port}", f"localhost:{app.port}")

        def _send(self, code, body, ctype="application/json", extra=None):
            if isinstance(body, (dict, list)):
                body = json.dumps(body).encode()
            elif isinstance(body, str):
                body = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _body(self, limit):
            """(posted JSON object, 200), or (None, 413) when too big, or (None, 400) when not an object."""
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return None, 400
            if length < 0 or length > limit:
                if 0 < length <= 1_000_000:            # read it anyway, so the refusal isn't lost to a reset
                    try:
                        self.rfile.read(length)
                    except OSError:                    # a stalled client: stop waiting, say nothing
                        pass
                return None, 413
            try:
                data = json.loads(self.rfile.read(length) or b"{}")
            except (ValueError, OSError, RecursionError):
                return None, 400
            return (data, 200) if isinstance(data, dict) else (None, 400)

        def do_GET(self):
            try:
                return self._get()
            except Exception as e:
                return self._fail(e)

        def do_POST(self):
            try:
                return self._post()
            except Exception as e:
                return self._fail(e)

        def _fail(self, e):
            print(f"mallow: request failed: {e!r}", file=sys.stderr)
            try:
                return self._send(500, {"ok": False, "error": "internal error"})
            except OSError:
                return None

        def _get(self):
            if not self._host_ok():
                return self._send(403, {"error": "forbidden"})
            url = urlsplit(self.path)
            q = parse_qs(url.query)
            path = url.path
            if path not in NOT_PAGE:
                app.last_request = time.time()
            if path == "/api/ping":
                return self._send(200, {"app": "mallow", "version": APP_VERSION, "release": __version__})
            if path == "/api/live":
                try:
                    since = int((q.get("since") or ["0"])[0])
                except ValueError:
                    since = 0
                snap = app.watcher.snapshot(since)
                snap["notices"] = app.notices()
                return self._send(200, snap)
            if path == "/api/history/summary":
                return self._send(200, history_summary(app, q))
            if path == "/api/history/sessions":
                return self._send(200, history_sessions(app, q))
            if path == "/api/history/session":
                sid = _arg(q, "id", 80)
                found = next((a for a in app.history.analyses() if a["id"] == sid), None)
                return self._send(200, {"session": found}) if found else self._send(404, {"error": "not found"})
            if path == "/api/history/export":
                return self._send(200, history_export(app, q))
            if path == "/api/limits":
                return self._send(200, {**app.limits.daily_peaks(_range(q)), "kinds": list(KINDS)})
            if path == "/api/settings":
                return self._send(200, settings_state(app))
            return self._static(unquote(path))

        def _static(self, path):
            if path == "/":
                path = "/index.html"
            if any(c in path for c in ("\\", ":", "\x00")) or ".." in path.split("/"):
                return self._send(404, {"error": "not found"})
            target = (WEB / path.lstrip("/")).resolve()
            if WEB.resolve() not in target.parents or not target.is_file():
                return self._send(404, {"error": "not found"})
            extra = {"Content-Security-Policy": CSP} if target.suffix == ".html" else None
            return self._send(200, target.read_bytes(), CONTENT_TYPES.get(target.suffix, "application/octet-stream"), extra)

        def _post(self):
            if not self._host_ok() or self.headers.get("X-Mallow") != "1":
                return self._send(403, {"error": "forbidden"})
            path = urlsplit(self.path).path
            if path not in NOT_PAGE:
                app.last_request = time.time()
            if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
                return self._send(415, {"ok": False, "error": "send JSON"})
            body, code = self._body(MAX_BODY)
            if body is None:
                return self._send(code, {"ok": False, "error": "too large" if code == 413 else "not a JSON object"})
            if path == "/api/plugin/state":
                ok, err = app.reports.accept(body)
                return self._send(200, {"ok": True}) if ok else self._send(400, {"ok": False, "error": err})
            if path == "/api/settings":
                act = body.get("action")
                if act == "switch":
                    ok, msg = claude_settings.Switches().set(str(body.get("id")), body.get("enabled") is True)
                elif act == "startup":
                    ok, msg = shortcuts.set_startup(body.get("enabled") is True), ""
                elif act == "notify":
                    ok = app.notifier.set_enabled(body.get("enabled") is True)
                    msg = "" if ok else "Mallow couldn't save this choice, so it lasts only until he closes."
                elif act == "retry-trims":
                    ok = app.retry_trims()["status"] in ("removed", "absent")
                    msg = "" if ok else "Mallow couldn't read your Claude Code settings. Fix the file, then try again."
                else:
                    ok, msg = False, "unknown action"
                return self._send(200, {"ok": ok, "message": msg, **settings_state(app)})
            if path == "/api/view":
                sel = body.get("selected")
                app.notifier.view(sel[:80] if isinstance(sel, str) else None, body.get("foreground") is True)
                return self._send(200, {"ok": True})
            if path == "/api/ack":
                aid = str(body.get("id", ""))[:40]
                if aid:
                    app.alerts.dismiss(aid)
                return self._send(200, {"ok": True})
            if path == "/api/notices/ack":
                app.ack_notice(str(body.get("id", ""))[:60])
                return self._send(200, {"ok": True})
            if path == "/api/quit":                    # a newer Mallow is taking over
                self._send(200, {"ok": True})
                app.quit()
                return None
            return self._send(404, {"error": "not found"})

    return Handler
