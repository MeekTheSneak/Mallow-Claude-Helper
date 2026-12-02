"""Showing Mallow: a native window (pywebview), else an Edge/Chrome app window, else a browser tab."""
from __future__ import annotations

import os
import sys
import webbrowser
from pathlib import Path

from . import paths

APP_BROWSERS = {
    "win32": [r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe", r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
              r"%ProgramFiles%\Google\Chrome\Application\chrome.exe", r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
              r"%LocalAppData%\Google\Chrome\Application\chrome.exe", r"%ProgramFiles%\BraveSoftware\Brave-Browser\Application\brave.exe"],
    "darwin": ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
               "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser", "/Applications/Chromium.app/Contents/MacOS/Chromium"],
    "linux": ["google-chrome", "chromium", "chromium-browser", "microsoft-edge", "brave-browser"],
}


def open_app_window(url):
    """Open Mallow in a window of its own (no tabs or address bar). Returns True if it worked."""
    import shutil
    import subprocess
    plat = "win32" if sys.platform.startswith("win") else "darwin" if sys.platform == "darwin" else "linux"
    for cand in APP_BROWSERS[plat]:
        exe = os.path.expandvars(cand) if plat == "win32" else (cand if plat == "darwin" else shutil.which(cand))
        if exe and os.path.exists(exe):
            try:
                subprocess.Popen([exe, f"--app={url}", "--window-size=1240,900"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            except OSError:
                continue
    return False


NATIVE = {"on": False}         # set while a native window owns Mallow's lifetime


def native_window(url):
    """Show Mallow in a real desktop window (pywebview, using the Edge engine Windows already has).
    Blocks until the window is closed. Returns False if pywebview isn't available or can't start."""
    try:
        import webview
    except Exception:
        return False
    icon = Path(__file__).resolve().parent / "web" / "mallow.ico"
    if sys.platform.startswith("win"):
        try:                                       # its own taskbar button and icon instead of Python's
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Mallow.Companion")
        except Exception:
            pass
        try:                                       # without Edge WebView2, pywebview drops to old IE: skip it
            from webview.platforms import winforms
            if winforms.renderer != "edgechromium":
                return False
        except Exception as e:
            print(f"Native window unavailable ({e}); using a browser window instead.")
            return False
    try:
        paths.state_dir().mkdir(parents=True, exist_ok=True)
        try:
            webview.settings["ALLOW_DOWNLOADS"] = True      # the Export button's "Save as file"
            webview.settings["SHOW_DEFAULT_MENUS"] = False  # no browser right-click menu in the app
        except Exception:
            pass
        NATIVE["on"] = True
        webview.create_window("Mallow", url, width=1240, height=900, min_size=(420, 560),
                              background_color="#E8F3EA", text_select=True)
        # private_mode off keeps your theme, hats and other choices between launches
        webview.start(private_mode=False, storage_path=str(paths.state_dir() / "window"),
                      icon=str(icon) if icon.exists() else None)
        return True
    except Exception as e:
        NATIVE["on"] = False
        print(f"Native window unavailable ({e}); using a browser window instead.")
        return False


def show(url, args):
    """Open Mallow: native window first, then an Edge/Chrome app window, then a normal browser tab.
    Returns True if this process should quit now (the native window was closed)."""
    if args.no_open:
        return False
    if not args.browser and native_window(url):
        return True
    if args.browser or not open_app_window(url):
        webbrowser.open(url)
    return False
