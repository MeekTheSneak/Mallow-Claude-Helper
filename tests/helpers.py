"""Shared test helpers: a temporary home folder per test, and a builder for transcript files."""
import itertools
import json
import os
import shutil
import socket
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

T0 = datetime(2026, 10, 1, 10, 0, 0, tzinfo=timezone.utc)
_ids = itertools.count(1)


def iso(t):
    return t.isoformat().replace("+00:00", "Z")


def free_tcp_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Sandbox(unittest.TestCase):
    """Each test gets its own home folder, so ~/.mallow and ~/.claude are temporary."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="mallow-test-")).resolve()
        self._env = {k: os.environ.get(k) for k in ("HOME", "USERPROFILE", "CLAUDE_CONFIG_DIR")}
        os.environ["HOME"] = os.environ["USERPROFILE"] = str(self.home)
        os.environ.pop("CLAUDE_CONFIG_DIR", None)
        self.projects = self.home / ".claude" / "projects"
        self.projects.mkdir(parents=True)

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.home, ignore_errors=True)


class Transcript:
    """Builds transcript lines the way Claude Code writes them. Each record is 5 s after the last
    (pass after=<seconds> to change that). write() appends to a file and clears the buffer."""

    def __init__(self, sid="s1", cwd="/work/app", start=T0, model="claude-opus-5-5"):
        self.sid, self.cwd, self.t, self.model = sid, cwd, start, model
        self.lines = []

    def _base(self, typ, **kw):
        self.t += timedelta(seconds=kw.pop("after", 5))
        rec = {"type": typ, "sessionId": self.sid, "cwd": self.cwd, "timestamp": iso(self.t)}
        rec.update(kw)
        self.lines.append(rec)
        return rec

    @staticmethod
    def usage(inp=5, cw=1000, cr=20000, out=100, cw1h=0):
        return {"input_tokens": inp, "cache_creation_input_tokens": cw + cw1h, "cache_read_input_tokens": cr,
                "output_tokens": out, "cache_creation": {"ephemeral_5m_input_tokens": cw, "ephemeral_1h_input_tokens": cw1h}}

    def prompt(self, text, **kw):
        return self._base("user", message={"role": "user", "content": text}, **kw)

    def reply(self, text="ok", usage=None, stop="end_turn", **kw):
        n = next(_ids)
        return self._base("assistant", requestId=f"r{n}", message={
            "id": f"m{n}", "model": self.model, "stop_reason": stop, "usage": usage or self.usage(),
            "content": [{"type": "text", "text": text}]}, **kw)

    def tool(self, name, inp, tid=None, usage=None, **kw):
        n = next(_ids)
        tid = tid or f"toolu_{n}"
        self._base("assistant", requestId=f"r{n}", message={
            "id": f"m{n}", "model": self.model, "stop_reason": "tool_use", "usage": usage or self.usage(),
            "content": [{"type": "tool_use", "id": tid, "name": name, "input": inp}]}, **kw)
        return tid

    def result(self, tid, content="done", is_error=False, **kw):
        return self._base("user", message={"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": tid, "content": content, "is_error": is_error}]}, **kw)

    def compact(self, **kw):
        return self._base("system", subtype="compact_boundary", **kw)

    def write(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            for rec in self.lines:
                fh.write(json.dumps(rec) + "\n")
        self.lines = []
        return path
