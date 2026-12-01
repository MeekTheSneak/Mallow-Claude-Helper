"""Windows shortcuts: a desktop icon, and starting Mallow with Windows."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from . import paths

PKG_PARENT = Path(__file__).resolve().parent.parent       # the folder that holds the mallow package
ICON = Path(__file__).resolve().parent / "web" / "mallow.ico"


def shortcut_spec(python_exe: Path) -> dict:
    """What a shortcut runs: the windowless Python when there is one, so no console flashes."""
    pyw = Path(python_exe).with_name("pythonw.exe")
    exe = pyw if pyw.exists() else Path(python_exe)
    return {"target": str(exe), "args": f'-m mallow --log "{paths.state_dir() / "launch.log"}"',
            "workdir": str(PKG_PARENT), "icon": f"{ICON},0", "style": 1 if pyw.exists() else 7}


def startup_link():
    appdata = os.environ.get("APPDATA")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Mallow.lnk" if appdata else None


def startup_enabled() -> bool:
    link = startup_link()
    return bool(link and link.exists())


def make_shortcut(link_expr) -> bool:
    """Create a Windows shortcut. link_expr is 'DESKTOP' or a .lnk path. Paths travel in environment variables,
    so quotes or other odd characters in them can't break the script."""
    spec = shortcut_spec(Path(sys.executable))
    env = {**os.environ, "MALLOW_TARGET": spec["target"], "MALLOW_ARGS": spec["args"], "MALLOW_DIR": spec["workdir"],
           "MALLOW_ICON": spec["icon"], "MALLOW_LINK": str(link_expr)}
    ps = ("$l = if ($env:MALLOW_LINK -eq 'DESKTOP') { Join-Path ([Environment]::GetFolderPath('Desktop')) 'Mallow.lnk' } else { $env:MALLOW_LINK };"
          "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($l);"
          "$s.TargetPath=$env:MALLOW_TARGET;$s.Arguments=$env:MALLOW_ARGS;$s.WorkingDirectory=$env:MALLOW_DIR;"
          f"$s.IconLocation=$env:MALLOW_ICON;$s.WindowStyle={spec['style']};"
          "$s.Description='Mallow: mission control for Claude Code';$s.Save()")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], env=env,
                           capture_output=True, timeout=30, creationflags=0x08000000)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def set_startup(on) -> bool:
    link = startup_link()
    if not link:
        return False
    if not on:
        try:
            link.unlink()
        except OSError:
            pass
        return True
    make_shortcut(str(link))
    return link.exists()


def add_to_desktop() -> None:
    ok = make_shortcut("DESKTOP")
    print("Mallow is on your desktop. Keep this folder where it is, since the icon points here."
          if ok else "Couldn't make the desktop icon. You can still start Mallow with 'Open Mallow (Windows).bat'.")
