"""Starting Mallow: python -m mallow."""
from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from . import APP_VERSION, __version__, migrate, paths, shortcuts, window
from .alerts import AlertBook
from .history import HistoryIndex
from .live import Watcher
from .notify import Notifier
from .limits import LimitLog
from .plugin_state import PluginReports, PluginSeen
from .server import App, make_handler

DEFAULT_PORT = 47321
IDLE_EXIT_SECONDS = 180          # browser windows only: quit when no page has asked for anything for this long


def running_version(port):
    """The version of the Mallow already on this port (0 for builds before versions), or None if it isn't Mallow."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1) as r:
            info = json.loads(r.read())
            return int(info.get("version") or 0) if info.get("app") == "mallow" else None
    except Exception:
        return None


def ask_to_quit(port) -> bool:
    """Ask an older Mallow to close so this one can take over. True once its port is free."""
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/quit", data=b"{}", method="POST",
                                     headers={"X-Mallow": "1", "Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=2).read()
    except Exception:
        pass
    for _ in range(30):
        time.sleep(0.1)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if not sys.platform.startswith("win"):
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return True
            except OSError:
                continue
    return False


def free_port(preferred) -> int:
    """A port to serve on. Negative means the same or a newer Mallow already runs there: just show it."""
    for p in [preferred] + list(range(preferred + 1, preferred + 20)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if not sys.platform.startswith("win"):     # a just-closed Mallow may leave the port briefly waiting
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                pass
        ver = running_version(p)
        if ver is None:
            continue                                   # something else uses this port
        if ver >= APP_VERSION:
            return -p
        if ask_to_quit(p):                             # an older Mallow: replace it
            return p
    return 0


def write_app_file(port) -> None:
    """Tells the plugin where to send its reports."""
    try:
        paths.write_json_atomic(paths.state_dir() / "app.json",
                                {"port": port, "pid": os.getpid(), "version": APP_VERSION, "release": __version__})
    except OSError:
        pass


def build_app(root, port):
    """The live parts wired together: alerts, plugin reports, the watcher (whose state changes reach the
    notifier), history and the notifier."""
    alerts, reports, notifier = AlertBook(), PluginReports(), Notifier()
    watcher = Watcher(root, alerts, reports)
    watcher.listeners.append(notifier.handle)
    limits, seen = LimitLog(), PluginSeen()
    reports.listeners.append(seen.touch)
    reports.listeners.append(lambda rep, now: limits.record(rep["limits"], now))
    return App(watcher, HistoryIndex(root), reports, alerts, port, notifier, limits, seen)


def parse_args(argv=None):
    ap = argparse.ArgumentParser(prog="mallow", description="Mallow: mission control for Claude Code sessions.")
    ap.add_argument("--root", type=Path, default=None, help="transcripts folder (default ~/.claude/projects)")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--no-open", action="store_true", help="start without opening a window")
    ap.add_argument("--browser", action="store_true", help="open in a normal browser tab instead of an app window")
    ap.add_argument("--stay", action="store_true", help="keep running even when no window is open")
    ap.add_argument("--log", type=Path, help="append output and errors to this file")
    ap.add_argument("--add-to-desktop", action="store_true", help="Windows: put a Mallow icon on the desktop and exit")
    ap.add_argument("--version", action="version", version=f"Mallow {__version__}")
    return ap.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.add_to_desktop:
        shortcuts.add_to_desktop()
        return
    if args.log:
        try:
            args.log.parent.mkdir(parents=True, exist_ok=True)
            big = args.log.exists() and args.log.stat().st_size > 512_000
            fh = open(args.log, "w" if big else "a", encoding="utf-8", buffering=1)
            sys.stdout = sys.stderr = fh
        except OSError:
            pass

    port = free_port(args.port)
    if port < 0:                                       # Mallow is already running: just show it
        url = f"http://127.0.0.1:{-port}/"
        print(f"Mallow is already running at {url}")
        window.show(url, args)
        return
    if port == 0:
        sys.exit("Couldn't find a free local port.")

    migrate.run()
    root = (args.root or paths.projects_root()).expanduser().resolve()
    app = build_app(root, port)
    watcher, history = app.watcher, app.history
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    write_app_file(port)
    history.refresh_async(0)
    url = f"http://127.0.0.1:{port}/"

    def loop():
        last, last_error = time.time(), None
        while True:
            try:
                watcher.scan()
                last_error = None
            except Exception as e:                     # say it once, keep going
                if repr(e) != last_error:
                    last_error = repr(e)
                    print(f"Live scan failed: {last_error}")
            now = time.time()
            if now - last > 10:                        # the computer slept: give the page a moment to wake
                app.last_request = now
            last = now
            if not args.stay and not window.NATIVE["on"] and now - app.last_request > IDLE_EXIT_SECONDS:
                os._exit(0)
            time.sleep(1.0)

    threading.Thread(target=loop, daemon=True).start()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Mallow {__version__} is running at {url}  (it closes itself a few minutes after its window is closed)")
    if window.show(url, args):
        os._exit(0)                                    # the native window was closed: quit
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
