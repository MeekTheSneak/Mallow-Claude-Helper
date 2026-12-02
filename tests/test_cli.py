import json
import subprocess
import sys
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from helpers import ROOT, Sandbox, free_tcp_port

from mallow import cli


class Ports(unittest.TestCase):
    def test_free_port_returns_the_preferred_one_when_free(self):
        port = free_tcp_port()
        self.assertEqual(cli.free_port(port), port)

    def test_same_version_already_running_is_reused(self):
        class Ping(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                body = json.dumps({"app": "mallow", "version": 6}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Ping)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            port = srv.server_address[1]
            self.assertEqual(cli.free_port(port), -port)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_arguments(self):
        a = cli.parse_args(["--no-open", "--port", "5000"])
        self.assertTrue(a.no_open)
        self.assertEqual(a.port, 5000)
        self.assertIsNone(a.root)


class Wiring(Sandbox):
    def test_the_notifier_hears_the_watcher(self):
        app = cli.build_app(self.projects, 0)
        self.assertIn(app.notifier.handle, app.watcher.listeners)
        self.assertIs(app.watcher.reports, app.reports)


    def test_build_app_wires_limits_and_seen(self):
        app = cli.build_app(self.projects, 0)
        self.assertEqual(len(app.reports.listeners), 2)
        self.assertEqual(app.reports.listeners[0], app.seen.touch)
        self.assertTrue(app.limits.path.name == "limits.jsonl")

    def test_cli_uses_the_keyed_index_path(self):
        app = cli.build_app(self.home / "other-root", 0)
        self.assertTrue(app.history.index_path.name.startswith("index-"))
        self.assertEqual(cli.build_app(self.projects, 0).history.index_path.name, "index.json")


class EndToEnd(Sandbox):
    def test_starts_serves_cleans_up_and_quits(self):
        port = free_tcp_port()
        p = subprocess.Popen([sys.executable, "-m", "mallow", "--no-open", "--stay", "--port", str(port)],
                             cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        try:
            info = None
            for _ in range(100):
                if p.poll() is not None:
                    break
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1) as r:
                        info = json.loads(r.read())
                        break
                except OSError:
                    time.sleep(0.1)
            if info is None:
                p.kill()
                self.fail("Mallow didn't start: " + p.stdout.read().decode(errors="replace"))
            self.assertEqual(info["version"], 6)
            app_file = json.loads((self.home / ".mallow" / "app.json").read_text(encoding="utf-8"))
            self.assertEqual(app_file["port"], port)
            self.assertTrue((self.home / ".mallow" / "migrations.json").exists())
            req = urllib.request.Request(f"http://127.0.0.1:{port}/api/quit", data=b"{}", method="POST",
                                         headers={"X-Mallow": "1", "Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=2).read()
            p.wait(timeout=10)
        finally:
            if p.poll() is None:
                p.kill()
            p.stdout.close()

    def test_old_files_are_gone(self):
        self.assertFalse((ROOT / "mallow.py").exists())
        self.assertFalse((ROOT / "harness.py").exists())
        bat = (ROOT / "Open Mallow (Windows).bat").read_text(encoding="utf-8")
        self.assertIn("-m mallow", bat)
