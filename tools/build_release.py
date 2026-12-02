#!/usr/bin/env python3
"""Builds dist/Mallow-<version>-windows.zip: Mallow, an embedded Python 3.12 and pywebview, so a Windows user
needs nothing installed. Standard library only.

    python tools/build_release.py --out dist [--embed-zip FILE] [--site-packages DIR] [--smoke]

--embed-zip and --site-packages skip the two downloads (the tests use small fakes). Without them the script
downloads PY_EMBED_URL (checked against PY_EMBED_SHA256) and runs pip for pywebview, which must then be Python
3.12 on win_amd64; the release workflow guarantees that. --smoke unpacks the zip into a temporary folder, runs it
on a temporary home and checks it answers /api/ping.
"""
import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PY_VERSION = "3.12.10"
PY_EMBED_URL = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"
# None until the first workflow_dispatch dry run of release.yml: _fetch then prints the SHA-256 of what it
# downloaded and exits 1. Check that hash against the python.org release page, paste it here, and commit.
PY_EMBED_SHA256 = None
PYWEBVIEW = "6.2.1"

PTH_LINES = ["python312.zip", ".", "Lib\\site-packages", "..",
             "# site is left off on purpose so nothing outside this folder is picked up."]
LAUNCHERS = ["Open Mallow (Windows).bat", "Add Mallow to Desktop (Windows).bat", "Open Mallow (Mac).command"]
TOP_FILES = ["README.md", "LICENSE", "mallow.png"]

THIRD_PARTY = """Mallow bundles the following software in the python folder.

Python 3.12.10 - Python Software Foundation License (python\\LICENSE.txt)
pywebview 6.2.1 - BSD 3-Clause
pythonnet - MIT
clr_loader - MIT
cffi - MIT
pycparser - BSD 3-Clause
bottle - MIT
proxy_tools - MIT (no license file shipped)
typing_extensions - Python Software Foundation License

The licenses of the packages are in python\\Lib\\site-packages\\*.dist-info.

Fonts: Fredoka and Nunito - SIL Open Font License 1.1 (the files are in mallow\\web\\fonts).
"""


def _fail(msg):
    raise SystemExit(f"build_release: {msg}")


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _fetch(url, sha256, dest):
    """Download url to dest and check its SHA-256. With sha256 None, print the hash found and exit 1."""
    dest = Path(dest)
    with urllib.request.urlopen(url, timeout=60) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)
    got = _sha256(dest)
    if sha256 is None:
        dest.unlink()
        print(f"PY_EMBED_SHA256 is not set. {url} has SHA-256 {got}. Compare it with the python.org "
              f"release page, then set PY_EMBED_SHA256 in tools/build_release.py.")
        raise SystemExit(1)
    if got != sha256:
        dest.unlink()
        _fail(f"SHA-256 of {url} is {got}, expected {sha256}")
    return dest


def _ignore_cache(_dir, names):
    return [n for n in names if n == "__pycache__" or n.endswith((".pyc", ".pyo"))]


def assemble(stage, embed_zip, site_dir, version):
    """Build the tree under stage/Mallow and return that folder."""
    stage = Path(stage)
    root = stage / "Mallow"
    if root.exists():
        shutil.rmtree(root)
    py = root / "python"
    py.mkdir(parents=True)
    with zipfile.ZipFile(embed_zip) as z:
        z.extractall(py)
    (py / "python312._pth").write_bytes(("\r\n".join(PTH_LINES) + "\r\n").encode("utf-8"))
    shutil.copytree(site_dir, py / "Lib" / "site-packages", ignore=_ignore_cache)
    shutil.copytree(ROOT / "mallow", root / "mallow", ignore=_ignore_cache)
    for name in LAUNCHERS + TOP_FILES:
        src = ROOT / name
        if not src.is_file():
            _fail(f"{name} is missing from the repository")
        shutil.copyfile(src, root / name)
    (root / "THIRD-PARTY.txt").write_bytes(THIRD_PARTY.replace("\n", "\r\n").encode("utf-8"))
    return root


def make_zip(root, out_dir, version):
    root = Path(root)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"Mallow-{version}-windows.zip"
    if out.exists():
        out.unlink()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(root.rglob("*")):
            if p.is_file():
                z.write(p, (Path(root.name) / p.relative_to(root)).as_posix())
    return out


def _version():
    sys.path.insert(0, str(ROOT))
    import mallow
    return mallow.__version__


def pip_install_args(site_dir):
    """pip command for the bundled packages. Wheels only, except proxy_tools, which is published as an sdist."""
    return [sys.executable, "-m", "pip", "install", "--target", str(site_dir),
            "--only-binary=:all:", "--no-binary=proxy_tools", "--no-compile", f"pywebview=={PYWEBVIEW}"]


def build(out_dir, version=None, embed_zip=None, site_dir=None):
    version = version or _version()
    with tempfile.TemporaryDirectory(prefix="mallow-build-") as tmp:
        tmp = Path(tmp)
        if embed_zip is None:
            embed_zip = _fetch(PY_EMBED_URL, PY_EMBED_SHA256, tmp / "python-embed.zip")
        if site_dir is None:
            site_dir = tmp / "site"
            r = subprocess.run(pip_install_args(site_dir))
            if r.returncode:
                _fail("pip could not install pywebview")
        root = assemble(tmp / "stage", embed_zip, site_dir, version)
        return make_zip(root, out_dir, version)


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def smoke(zip_path):
    """Unpack the zip, run it on a temporary home, check version, webview import and /api/ping."""
    version = _version()
    with tempfile.TemporaryDirectory(prefix="mallow-smoke-") as tmp:
        tmp = Path(tmp)
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(tmp / "unzipped")
        home = tmp / "home"
        home.mkdir()
        env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home),
               "APPDATA": str(home / "AppData" / "Roaming"), "LOCALAPPDATA": str(home / "AppData" / "Local")}
        env.pop("CLAUDE_CONFIG_DIR", None)
        env.pop("PYTHONPATH", None)
        app = tmp / "unzipped" / "Mallow"
        py = str(app / "python" / "python.exe")
        r = subprocess.run([py, "-m", "mallow", "--version"], cwd=app, env=env, capture_output=True, text=True, timeout=60)
        if r.returncode or r.stdout.strip() != f"Mallow {version}":
            _fail(f"--version gave {r.stdout.strip()!r} {r.stderr.strip()!r}")
        r = subprocess.run([py, "-c", "import webview"], cwd=app, env=env, capture_output=True, text=True, timeout=60)
        if r.returncode:
            _fail(f"import webview failed: {r.stderr.strip()}")
        port = _free_port()
        proc = subprocess.Popen([py, "-m", "mallow", "--no-open", "--stay", "--port", str(port)], cwd=app, env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            end = time.time() + 15
            while time.time() < end:
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1) as resp:
                        if json.loads(resp.read()).get("app") == "mallow":
                            print(f"smoke: ok ({Path(zip_path).name}, ping answered on port {port})")
                            return
                except (OSError, ValueError):
                    time.sleep(0.25)
            _fail("Mallow did not answer /api/ping within 15 s")
        finally:
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build the Windows release zip.")
    ap.add_argument("--out", default="dist", type=Path)
    ap.add_argument("--embed-zip", type=Path, default=None, help="use this Python embeddable zip instead of downloading")
    ap.add_argument("--site-packages", type=Path, default=None, help="use this folder instead of pip installing pywebview")
    ap.add_argument("--smoke", action="store_true", help="unpack the zip and run it on a temporary home")
    a = ap.parse_args(argv)
    zip_path = build(a.out, embed_zip=a.embed_zip, site_dir=a.site_packages)
    print(f"built {zip_path} ({zip_path.stat().st_size / 1e6:.1f} MB)")
    if a.smoke:
        smoke(zip_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
