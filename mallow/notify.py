"""Desktop notifications. The text never becomes part of a script: it travels as arguments or environment."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

WIN_PS = (
    "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
    "$x = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
    "$n = $x.GetElementsByTagName('text'); $n.Item(0).AppendChild($x.CreateTextNode($env:MALLOW_T)) > $null; $n.Item(1).AppendChild($x.CreateTextNode($env:MALLOW_B)) > $null;"
    "$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
    "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($x))"
)


def command(title, body, platform=None):
    """(argv, extra environment) that shows a notification on this system, or None when there's no way to."""
    plat = platform or sys.platform
    title, body = str(title)[:200], str(body)[:300]
    if plat.startswith("win"):
        return ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", WIN_PS], {"MALLOW_T": title, "MALLOW_B": body}
    if plat == "darwin":
        return (["osascript", "-e", "on run argv",
                 "-e", "display notification (item 2 of argv) with title (item 1 of argv)",
                 "-e", "end run", title, body], {})
    exe = shutil.which("notify-send")
    return ([exe, "--app-name=Mallow", title, body], {}) if exe else None


def notify(title, body) -> bool:
    cmd = command(title, body)
    if not cmd:
        return False
    argv, extra = cmd
    kw = {"creationflags": 0x08000000} if sys.platform.startswith("win") else {}   # no console window
    try:
        subprocess.Popen(argv, env={**os.environ, **extra}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
        return True
    except (OSError, ValueError):
        return False
