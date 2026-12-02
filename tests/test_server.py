import contextlib
import http.client
import io
import json
import socket
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from http.server import ThreadingHTTPServer
from unittest import mock

from helpers import Sandbox, Transcript

from mallow import cli, migrate, server
from mallow.alerts import AlertBook
from mallow.history import HistoryIndex
from mallow.live import Watcher
from mallow.notify import Notifier
from mallow.plugin_state import PluginReports
from mallow.server import App, make_handler


class Server(Sandbox):
    def setUp(self):
        super().setUp()
        alerts, reports = AlertBook(), PluginReports()
        self.app = App(Watcher(self.projects, alerts, reports), HistoryIndex(self.projects), reports, alerts)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.app.port = self.srv.server_address[1]
        self.quit_called = False
        self.app.quit = lambda: setattr(self, "quit_called", True)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def req(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.app.port, timeout=5)
        h = {"Content-Type": "application/json", "X-Mallow": "1"} if method == "POST" else {}
        h.update(headers or {})
        data = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
        conn.request(method, path, body=data, headers=h)
        r = conn.getresponse()
        raw = r.read()
        conn.close()
        try:
            js = json.loads(raw)
        except ValueError:
            js = None
        return r.status, js, r

    def test_page_uses_no_removed_endpoints(self):
        web = Path(__file__).resolve().parent.parent / "mallow" / "web"
        js = "".join(p.read_text(encoding="utf-8") for p in sorted((web / "js").glob("*.js")))
        html = (web / "index.html").read_text(encoding="utf-8")
        for gone in ("/api/harness", "/api/notify", "hInstall", "bPet", "bFeed", "bDance", "journal", "<h3>Trims</h3>"):
            self.assertNotIn(gone, js + html, gone)
        for used in ("/api/notices/ack", "/api/view", "/api/ack"):
            self.assertIn(used, js, used)
        for old in ("app.js", "art.js", "rooms.js"):
            self.assertFalse((web / old).exists(), old)

    def test_ping(self):
        code, js, _ = self.req("GET", "/api/ping")
        self.assertEqual((code, js["app"], js["version"], js["release"]), (200, "mallow", 6, "2.0.0"))

    def test_live_report_and_settings(self):
        code, js, _ = self.req("GET", "/api/live?since=0")
        self.assertEqual(code, 200)
        for key in ("records", "events", "notices", "limits", "now", "seq"):
            self.assertIn(key, js)
        code, js, _ = self.req("GET", "/api/settings")
        self.assertEqual([s["id"] for s in js["switches"]], ["suggestions", "checkins", "inbound"])

    def test_guards(self):
        self.assertEqual(self.req("GET", "/api/ping", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.req("POST", "/api/ack", {"id": "x"}, headers={"X-Mallow": "0"})[0], 403)
        self.assertEqual(self.req("GET", "/api/harness")[0], 404)

    def test_posts_must_be_json(self):
        for ctype in ("text/plain", "application/x-www-form-urlencoded"):
            self.assertEqual(self.req("POST", "/api/view", b'{"selected": "a", "foreground": true}',
                                      headers={"Content-Type": ctype})[0], 415, ctype)
        self.assertEqual(self.req("POST", "/api/view", b"{}", headers={"Content-Type": "application/json; charset=utf-8"})[0], 200)

    def test_plugin_reports(self):
        body = {"v": 1, "session": "s1", "state": "needs_ok", "waitReason": "Bash wants approval", "cwd": "/w"}
        code, js, _ = self.req("POST", "/api/plugin/state", body)
        self.assertEqual((code, js), (200, {"ok": True}))
        recs = self.req("GET", "/api/live")[1]["records"]
        self.assertEqual([(r["id"], r["state"]) for r in recs], [("s1", "needs_ok")])
        self.assertEqual(self.req("POST", "/api/plugin/state", {"v": 1, "session": "s1", "state": "?"})[0], 400)
        self.assertEqual(self.req("POST", "/api/plugin/state", b"[1, 2]")[0], 400)
        big = json.dumps({"v": 1, "session": "s1", "state": "working", "title": "x" * 20_000}).encode()
        self.assertEqual(self.req("POST", "/api/plugin/state", big)[0], 413)

    def test_only_page_requests_keep_the_app_in_use(self):
        self.app.last_request = 0
        self.req("POST", "/api/plugin/state", {"v": 1, "session": "s1", "state": "working"})
        self.req("GET", "/api/ping")
        self.assertEqual(self.app.last_request, 0)
        self.req("GET", "/api/live")
        self.assertGreater(self.app.last_request, 0)
        self.app.last_request = 0
        self.req("POST", "/api/ack", {"id": "x"})
        self.assertGreater(self.app.last_request, 0)

    def test_ack_dismisses_an_alert(self):
        a = self.app.alerts.add("s1", "stuck", "T", "D")
        self.assertEqual(self.req("POST", "/api/ack", {"id": a["id"]})[0], 200)
        self.assertEqual(self.app.alerts.for_session("s1"), [])

    def test_static_files_and_traversal(self):
        code, _, r = self.req("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn("default-src 'self'", r.getheader("Content-Security-Policy"))
        self.assertEqual(self.req("GET", "/../server.py")[0], 404)
        self.assertEqual(self.req("GET", "/%2e%2e/server.py")[0], 404)

    def test_quit(self):
        self.assertEqual(self.req("POST", "/api/quit", {})[0], 200)
        self.assertTrue(self.quit_called)

    def test_bad_static_paths_are_404(self):
        for p in ("/%5C%5Cevil%5Cshare%5Cx", "/%00", "/a/%2e%2e/%2e%2e/x", "/C:/Windows/win.ini"):
            self.assertEqual(self.req("GET", p)[0], 404, p)

    def test_deeply_nested_json_is_400(self):
        self.assertEqual(self.req("POST", "/api/plugin/state", b"[" * 16000)[0], 400)

    def test_handler_exception_is_500_json(self):
        def boom(body):
            raise RuntimeError("x")
        self.app.reports.accept = boom
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code, js, _ = self.req("POST", "/api/plugin/state", {"v": 1})
        self.assertEqual((code, js), (500, {"ok": False, "error": "internal error"}))
        self.assertIn("mallow: request failed", err.getvalue())

    def test_string_false_does_not_turn_a_switch_on(self):
        self.req("POST", "/api/settings", {"action": "switch", "id": "suggestions", "enabled": "false"})
        sw = self.req("GET", "/api/settings")[1]["switches"]
        self.assertFalse(next(s for s in sw if s["id"] == "suggestions")["on"])

    def test_the_page_says_what_it_shows(self):
        self.assertEqual(self.req("POST", "/api/view", {"selected": "s1", "foreground": True})[0], 200)
        self.assertEqual((self.app.notifier.selected, self.app.notifier.foreground), ("s1", True))
        self.req("POST", "/api/view", {"selected": 5, "foreground": "yes"})
        self.assertEqual((self.app.notifier.selected, self.app.notifier.foreground), (None, False))

    def test_the_notifications_switch(self):
        self.assertFalse(self.req("GET", "/api/settings")[1]["notify"])
        code, js, _ = self.req("POST", "/api/settings", {"action": "notify", "enabled": True})
        self.assertEqual((code, js["ok"], js["notify"]), (200, True, True))
        self.assertTrue(Notifier().enabled)

    def test_the_page_can_no_longer_ask_for_a_notification(self):
        self.assertEqual(self.req("POST", "/api/notify", {"title": "x"})[0], 404)

    def test_notices_are_read_once_until_one_is_acknowledged(self):
        calls = []

        def fake():
            calls.append(1)
            return [{"id": "trims-removal-1", "text": "hi"}]

        with mock.patch.object(server.migrate, "notices", side_effect=fake),                 mock.patch.object(server.migrate, "ack") as ack:
            self.assertEqual(self.req("GET", "/api/live")[1]["notices"], [{"id": "trims-removal-1", "text": "hi"}])
            self.req("GET", "/api/live")
            self.assertEqual(len(calls), 1)
            self.assertEqual(self.req("POST", "/api/notices/ack", {"id": "trims-removal-1"})[0], 200)
            ack.assert_called_once_with("trims-removal-1")
            self.req("GET", "/api/live")
            self.assertEqual(len(calls), 2)


    # ---- phase 4: history slices, limits, plugin status, trims retry

    def make_session(self, sid, project="/w/app", days_ago=1, big=False, replies=3):
        t = Transcript(sid, cwd=project, start=datetime.now(timezone.utc) - timedelta(days=days_ago))
        t.prompt(f"work on {sid}")
        if big:
            tid = t.tool("Read", {"file_path": f"{project}/big.py"})
            t.result(tid, "x" * 100_000)
        for _ in range(replies):
            t.reply("ok")
        t.write(self.projects / project.strip("/").replace("/", "-") / f"{sid}.jsonl")

    def fixtures(self):
        self.make_session("a1", "/w/app", big=True)
        self.make_session("a2", "/w/app", days_ago=2)
        self.make_session("b1", "/w/other", days_ago=3)
        self.app.history.refresh()

    def quiet_history(self):
        self.app.history.last_refresh = time.time()          # no background refresh over injected sessions

    def test_history_summary_shape(self):
        self.fixtures()
        code, js, _ = self.req("GET", "/api/history/summary")
        self.assertEqual(code, 200)
        for k in ("generated", "building", "progress", "root", "range", "project", "empty", "pricing", "totals",
                  "findings", "projects"):
            self.assertIn(k, js, k)
        self.assertEqual(js["totals"]["sessions"], 3)
        self.assertLessEqual(len(js["findings"]), 5)
        self.assertEqual(js["pricing"]["checked"], "2026-12-01")
        self.assertFalse(js["empty"])
        self.assertEqual({p["name"] for p in js["projects"]}, {"app", "other"})

    def test_history_summary_when_nothing_is_indexed(self):
        code, js, _ = self.req("GET", "/api/history/summary")
        self.assertEqual(code, 200)
        self.assertTrue(js["empty"])
        self.assertEqual(js["totals"]["sessions"], 0)

    def test_history_summary_filters(self):
        self.make_session("old", "/w/app", days_ago=20)
        self.fixtures()
        get = lambda qs: self.req("GET", "/api/history/summary?" + qs)[1]
        self.assertEqual(get("range=7")["totals"]["sessions"], 3)
        self.assertEqual(get("range=30")["totals"]["sessions"], 4)
        self.assertEqual(get("range=bogus")["range"], "30")
        self.assertEqual(get("project=/w/other")["totals"]["sessions"], 1)
        self.assertEqual(len(get("project=/w/other")["projects"]), 2)      # the picker keeps every project
        self.assertEqual(get("q=zzz")["totals"]["sessions"], 0)             # q matches title, project and branch
        self.assertEqual(get("q=work%20on%20b1")["totals"]["sessions"], 1)

    def test_summary_stays_small(self):
        self.quiet_history()
        for i in range(1000):
            f = [{"kind": "Big tool result", "who": "claude", "usd": 0.01 * (i % 50), "tokens": 9000, "tool": "Read",
                  "target": f"/w/p{i % 40}/file{i}.py", "toks": 9000,
                  "detail": "Read /w/p/file.py returned about 9,000 tokens, re-sent on 30 later turns",
                  "fix": "Read it by line range instead of in full."} for _ in range(3)]
            a = {"id": f"s{i}", "project": f"/w/p{i % 40}", "branch": "main", "title": f"Session {i} " + "t" * 60,
                 "start": datetime.now(timezone.utc).isoformat(), "end": datetime.now(timezone.utc).isoformat(),
                 "minutes": 30, "usd": 1.5, "unpriced": False, "unpricedModels": [], "hit": 0.9,
                 "tok": {"in": 1, "cw5": 2, "cw1h": 0, "cr": 900, "out": 5}, "den": 1000, "peak": 90000, "baseline": 20000,
                 "prompts": 12, "calls": 80, "subCalls": 3, "subShare": 0.1, "compactions": 0,
                 "models": [["claude-opus-5-5", 1.0]], "tools": [["Read", 30]], "findings": f}
            self.app.history.sessions[a["id"]] = {"a": a}
        self.assertLess(len(self.raw("/api/history/summary")), 40_000)
        self.assertLess(len(self.raw("/api/history/sessions?limit=25")), 20_000)

    def raw(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.app.port, timeout=5)
        conn.request("GET", path)
        data = conn.getresponse().read()
        conn.close()
        return data

    def test_history_sessions_paging(self):
        self.quiet_history()
        for i in range(30):
            self.app.history.sessions[f"s{i}"] = {"a": {"id": f"s{i}", "project": "/w/app", "title": f"t{i}", "findings": [],
                                                       "end": (datetime.now(timezone.utc) - timedelta(hours=i)).isoformat()}}
        js = self.req("GET", "/api/history/sessions?limit=25")[1]
        self.assertEqual((js["total"], len(js["items"])), (30, 25))
        self.assertEqual(js["items"][0]["id"], "s0")
        self.assertEqual(len(self.req("GET", "/api/history/sessions?offset=25&limit=25")[1]["items"]), 5)
        self.assertEqual(len(self.req("GET", "/api/history/sessions?limit=abc")[1]["items"]), 25)
        self.assertEqual(self.req("GET", "/api/history/sessions?sort=weird")[1]["total"], 30)

    def test_history_session_detail_and_missing(self):
        self.fixtures()
        code, js, _ = self.req("GET", "/api/history/session?id=a1")
        self.assertEqual(code, 200)
        self.assertEqual(js["session"]["id"], "a1")
        self.assertIn("findings", js["session"])
        code, js, _ = self.req("GET", "/api/history/session?id=nope")
        self.assertEqual((code, js), (404, {"error": "not found"}))

    def test_history_export(self):
        self.fixtures()
        js = self.req("GET", "/api/history/export")[1]
        self.assertTrue(js["text"].startswith("# Claude Code usage review"))
        self.assertEqual((js["name"], js["scope"], js["sessions"]), ("claude-usage-brief-all.md", "all projects", 3))
        self.assertIn("big.py", js["text"])
        js = self.req("GET", "/api/history/export?project=/w/app")[1]
        self.assertEqual((js["name"], js["scope"], js["sessions"]), ("claude-usage-brief-app.md", "app", 2))

    def test_limits_endpoint(self):
        js = self.req("GET", "/api/limits?range=7")[1]
        self.assertEqual((js["samples"], len(js["days"]), js["kinds"]), (0, 7, ["five_hour", "seven_day"]))
        self.app.limits.record([{"kind": "five_hour", "percent": 42, "resetsAt": None}])
        js = self.req("GET", "/api/limits?range=bogus")[1]
        self.assertEqual((js["samples"], len(js["days"])), (1, 30))
        self.assertEqual(js["days"][-1]["fiveHour"], 42)

    def test_report_endpoint_is_gone(self):
        self.assertEqual(self.req("GET", "/api/report")[0], 404)

    def test_page_does_not_use_the_removed_report(self):
        web = Path(__file__).resolve().parent.parent / "mallow" / "web" / "js"
        for p in web.glob("*.js"):
            self.assertNotIn("/api/report", p.read_text(encoding="utf-8"), p.name)

    def seen_file(self, days_ago):
        f = self.home / ".mallow" / "plugin.json"
        f.parent.mkdir(exist_ok=True)
        t = time.time() - days_ago * 86400
        f.write_text(json.dumps({"firstSeen": t, "lastSeen": t}), encoding="utf-8")

    def test_plugin_status_states(self):
        plugin = lambda: self.req("GET", "/api/settings")[1]["plugin"]
        self.assertEqual((plugin()["state"], plugin()["lastSeen"]), ("missing", None))
        self.seen_file(3)
        self.assertEqual((plugin()["state"], plugin()["liveSessions"]), ("installed", 0))
        self.req("POST", "/api/plugin/state", {"v": 1, "session": "s1", "state": "working", "cwd": "/w"})
        p = plugin()
        self.assertEqual((p["state"], p["liveSessions"], p["days"]), ("live", 1, 7))
        self.assertEqual((p["installLine"], p["shellLine"]), (server.INSTALL_LINE, server.SHELL_INSTALL_LINE))
        self.req("POST", "/api/plugin/state", {"v": 1, "session": "s1", "state": "ended", "cwd": "/w"})
        self.assertEqual((plugin()["state"], plugin()["liveSessions"]), ("installed", 0))
        self.app.reports.latest.clear()
        self.seen_file(8)
        self.assertEqual(plugin()["state"], "missing")

    def test_posting_a_report_saves_last_seen_and_limits(self):
        app = cli.build_app(self.projects, 0)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        app.port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        body = {"v": 1, "session": "s1", "state": "working", "cwd": "/w",
                "limits": [{"kind": "five_hour", "percent": 12, "resetsAt": None},
                           {"kind": "seven_day", "percent": 30, "resetsAt": None}]}

        def post():
            conn = http.client.HTTPConnection("127.0.0.1", app.port, timeout=5)
            conn.request("POST", "/api/plugin/state", json.dumps(body).encode(),
                         {"Content-Type": "application/json", "X-Mallow": "1"})
            code = conn.getresponse().status
            conn.close()
            return code
        self.assertEqual(post(), 200)
        self.assertTrue((self.home / ".mallow" / "plugin.json").exists())
        lines = (self.home / ".mallow" / "limits.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(sorted(json.loads(l)["kind"] for l in lines), ["five_hour", "seven_day"])
        self.assertEqual(post(), 200)
        self.assertEqual(len((self.home / ".mallow" / "limits.jsonl").read_text(encoding="utf-8").splitlines()), 2)

    def test_install_lines_match_the_readme(self):
        readme = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
        self.assertIn(server.INSTALL_LINE, readme)
        self.assertIn(server.SHELL_INSTALL_LINE, readme)

    def test_retry_trims_action(self):
        settings = self.home / ".claude" / "settings.json"
        settings.write_text("{bad", encoding="utf-8")
        migrate.run()
        js = self.req("GET", "/api/settings")[1]
        self.assertTrue(js["trims"]["needsRetry"])
        self.assertNotIn("{bad", json.dumps(js))
        self.assertIn("couldn't read", self.req("GET", "/api/live")[1]["notices"][0]["text"])     # now cached
        hook = {"matcher": "Read|Bash", "hooks": [{"type": "command", "command": "C:/Users/X/Documents/Mallow/runtime/python/python.exe C:/Users/X/Documents/Mallow/harness.py"}]}
        settings.write_text(json.dumps({"hooks": {"PreToolUse": [hook]}}), encoding="utf-8")
        code, js, _ = self.req("POST", "/api/settings", {"action": "retry-trims"})
        self.assertEqual(code, 200)
        self.assertTrue(js["ok"])
        self.assertFalse(js["trims"]["needsRetry"])
        notes = self.req("GET", "/api/live")[1]["notices"]
        self.assertEqual(len(notes), 1)
        self.assertIn("removed his old trims hook", notes[0]["text"])

    def test_retry_trims_when_still_unreadable(self):
        (self.home / ".claude" / "settings.json").write_text("{bad", encoding="utf-8")
        migrate.run()
        js = self.req("POST", "/api/settings", {"action": "retry-trims"})[1]
        self.assertFalse(js["ok"])
        self.assertEqual(js["message"], "Mallow couldn't read your Claude Code settings. Fix the file, then try again.")
        self.assertTrue(js["trims"]["needsRetry"])

    def test_settings_state_has_about(self):
        about = self.req("GET", "/api/settings")[1]["about"]
        self.assertEqual(about["version"], "2.0.0")
        self.assertTrue(about["dataDir"].endswith(".mallow"))
        self.assertEqual(about["pricingChecked"], "2026-12-01")
        self.assertTrue(about["pricingUrl"].startswith("https://"))


class SlowClients(Sandbox):
    def test_a_stalled_oversized_client_is_let_go_quietly(self):
        alerts, reports = AlertBook(), PluginReports()
        app = App(Watcher(self.projects, alerts, reports), HistoryIndex(self.projects), reports, alerts)
        with mock.patch.object(server, "REQUEST_TIMEOUT", 0.5):
            srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        app.port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err):
                with socket.create_connection(("127.0.0.1", app.port), timeout=5) as s:
                    s.sendall((f"POST /api/plugin/state HTTP/1.1\r\nHost: 127.0.0.1:{app.port}\r\n"
                               "X-Mallow: 1\r\nContent-Length: 50000\r\n\r\n{").encode())
                    s.recv(4096)
                time.sleep(0.2)
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(err.getvalue(), "")

    def test_the_handler_has_a_request_timeout(self):
        self.assertEqual(make_handler(object()).timeout, 15)

    def test_a_client_that_stops_mid_body_is_let_go(self):
        alerts, reports = AlertBook(), PluginReports()
        app = App(Watcher(self.projects, alerts, reports), HistoryIndex(self.projects), reports, alerts)
        with mock.patch.object(server, "REQUEST_TIMEOUT", 0.5):
            srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        app.port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with socket.create_connection(("127.0.0.1", app.port), timeout=5) as s:
                s.sendall((f"POST /api/plugin/state HTTP/1.1\r\nHost: 127.0.0.1:{app.port}\r\n"
                           "X-Mallow: 1\r\nContent-Type: application/json\r\nContent-Length: 400\r\n\r\n{").encode())
                start = time.time()
                s.recv(4096)                          # an answer or a close, once the server stops waiting
                self.assertLess(time.time() - start, 4)
        finally:
            srv.shutdown()
            srv.server_close()
