import contextlib
import http.client
import io
import json
import socket
import threading
import time
from pathlib import Path
from http.server import ThreadingHTTPServer
from unittest import mock

from helpers import Sandbox

from mallow import server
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
        code, js, _ = self.req("GET", "/api/report")
        self.assertEqual(code, 200)
        self.assertIn("building", js)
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
        with contextlib.redirect_stderr(io.StringIO()):
            code, js, _ = self.req("POST", "/api/plugin/state", {"v": 1})
        self.assertEqual((code, js), (500, {"ok": False, "error": "internal error"}))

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
