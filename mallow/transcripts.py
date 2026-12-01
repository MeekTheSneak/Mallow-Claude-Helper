"""Reading Claude Code transcripts (~/.claude/projects/**/*.jsonl). Pure parsing: no threads, nothing written."""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

CHARS_PER_TOKEN = 4
AGENT_TOOLS = ("Task", "Agent")
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
SCRATCH_PARTS = ("/scratchpad/", "/appdata/local/temp/", "/tmp/", "/tool-results/")


def is_scratch(path: str) -> bool:
    """Claude's own scratch and temp files: reading those again and again is normal."""
    p = "/" + str(path or "").replace("\\", "/").lower().lstrip("/")
    return any(part in p for part in SCRATCH_PARTS)


def _count(v) -> int:
    """A token count from a transcript: a non-negative finite number, else 0."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0:
        return 0
    return int(v)


def usage_parts(usage: dict) -> dict:
    """One API call's token counts, with cache writes split by lifetime (5 minutes or 1 hour)."""
    usage = usage if isinstance(usage, dict) else {}
    cc = usage.get("cache_creation")
    cc = cc if isinstance(cc, dict) else {}
    cw_total = _count(usage.get("cache_creation_input_tokens"))
    cw1h = _count(cc.get("ephemeral_1h_input_tokens"))
    cw5 = _count(cc["ephemeral_5m_input_tokens"]) if "ephemeral_5m_input_tokens" in cc else max(0, cw_total - cw1h)
    return {"in": _count(usage.get("input_tokens")), "cw5": cw5, "cw1h": cw1h,
            "cr": _count(usage.get("cache_read_input_tokens")), "out": _count(usage.get("output_tokens"))}


def _str(v, default=""):
    return v if isinstance(v, str) else default


def note_read_or_edit(s, name: str, inp: dict) -> None:
    """Counts full reads of a file with no edit to it in between; s.reads keeps the longest such run."""
    fp = inp.get("file_path") or inp.get("notebook_path")
    if not fp or not isinstance(fp, str):
        return
    if name in EDIT_TOOLS:
        s.read_streak[fp] = 0
    elif name == "Read" and not (inp.get("offset") or inp.get("limit")) and not is_scratch(fp):
        s.read_streak[fp] = s.read_streak.get(fp, 0) + 1
        s.reads[fp] = max(s.reads[fp], s.read_streak[fp])

def parse_ts(s):
    """An ISO timestamp as an aware datetime (no zone means UTC), or None for anything else."""
    if not s or not isinstance(s, str):
        return None
    try:
        t = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        t.timestamp()                                   # years at the edge of the range fail here
        return t
    except (ValueError, OverflowError, OSError):
        return None


def text_lines(content):
    if isinstance(content, str):
        return content.count("\n") + 1
    n = 0
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                n += block.get("text", "").count("\n") + 1
    return n


def text_len(content):
    if isinstance(content, str):
        return len(content)
    total = 0
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "text":
                    total += len(_str(block.get("text")))
                elif block.get("type") == "image":
                    total += 6_000
    return total


def tool_target(inp):
    if not isinstance(inp, dict):
        return ""
    for key in ("file_path", "notebook_path", "command", "url", "pattern", "query", "path", "description", "prompt"):
        if inp.get(key):
            return str(inp[key]).replace("\n", " ")[:140]
    return ""


def short_path(p):
    p = str(p).replace("\\", "/")
    parts = [x for x in p.split("/") if x]
    return "/".join(parts[-2:]) if len(parts) > 1 else (parts[0] if parts else p)


def activity_for(name, inp):
    """A short label and a category for what a tool call is doing."""
    inp = inp if isinstance(inp, dict) else {}
    if name in EDIT_TOOLS:
        return "edit", f"edit {short_path(inp.get('file_path') or inp.get('notebook_path') or '')}".strip()
    if name in ("Bash", "PowerShell"):
        lines = str(inp.get("command") or "").strip().splitlines()
        cmd = lines[0] if lines else ""
        return "bash", f"run {cmd[:48]}".strip()
    if name in ("Read",):
        return "read", f"read {short_path(inp.get('file_path') or '')}".strip()
    if name in ("Grep", "Glob", "LS"):
        return "read", f"search {str(inp.get('pattern') or inp.get('path') or '')[:40]}".strip()
    if name in ("WebFetch",):
        url = str(inp.get("url") or "")
        host = url.split("//")[-1].split("/")[0]
        return "web", f"fetch {host}".strip()
    if name in ("WebSearch",):
        return "web", f"search the web for {str(inp.get('query') or '')[:36]}".strip()
    if name in AGENT_TOOLS:
        return "agent", f"start {inp.get('subagent_type') or 'a'} agent"
    if name.startswith("mcp__"):
        bits = name.split("__")
        server = bits[1] if len(bits) > 1 else "tool"
        tool = bits[2] if len(bits) > 2 else ""
        return "web", f"call {server} · {tool.replace('_', ' ')}".strip()
    if name in ("TodoWrite", "TaskCreate", "TaskUpdate"):
        return "plan", "update the to-do list"
    return "other", name


def pretty_model(m):
    """claude-opus-5-5 -> Opus 5.5"""
    import re
    m = (m or "").replace("claude-", "")
    m = re.sub(r"(\d+)-(\d+)", r"\1.\2", m)
    return " ".join(w.capitalize() if w.isalpha() else w for w in m.split("-"))


def role_for(agent_type):
    t = (agent_type or "").lower()
    if "secur" in t:
        return "security"
    if any(k in t for k in ("review", "verif", "audit", "lint")):
        return "review"
    if "test" in t:
        return "test"
    if any(k in t for k in ("explore", "search", "research")):
        return "explore"
    if any(k in t for k in ("plan", "architect", "design")):
        return "plan"
    if any(k in t for k in ("guide", "doc")):
        return "docs"
    if any(k in t for k in ("general", "code", "dev", "engineer")):
        return "dev"
    return "worker"


class Session:
    def __init__(self, sid):
        self.sid = sid
        self.cwd = None
        self.branch = None
        self.title = None
        self.summary = None
        self.calls = []
        self.tools = {}
        self.results = []
        self.tinfo = {}            # tool_use_id -> {ranged, cmd}
        self.rmeta = {}            # tool_use_id -> {lines, err}
        self.reads = Counter()
        self.read_streak = {}         # path -> full reads since its last edit
        self.tool_counts = Counter()
        self.compactions = []
        self.prompts = 0
        self.first_ts = None
        self.last_ts = None

    def touch(self, ts):
        if ts is None:
            return
        if self.first_ts is None or ts < self.first_ts:
            self.first_ts = ts
        if self.last_ts is None or ts > self.last_ts:
            self.last_ts = ts


def is_prompt_text(t):
    return bool(t) and not t.startswith("<") and not t.startswith("[Request interrupted")


def parse_file(path):
    """One transcript file into Session pieces keyed by session id. A session can span several files
    (its subagents, or a resumed copy), so pieces are merged later and duplicate calls dropped there."""
    sessions = {}
    seen_msgs = set()
    is_sub_file = "subagents" in path.parts
    try:
        fh = path.open("r", encoding="utf-8", errors="replace")
    except OSError:
        return sessions
    with fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(rec, dict):
                continue
            sid = _str(rec.get("sessionId")) or path.stem
            s = sessions.get(sid)
            if s is None:
                s = sessions[sid] = Session(sid)
            ts = parse_ts(rec.get("timestamp"))
            s.touch(ts)
            if rec.get("cwd") and not s.cwd and isinstance(rec["cwd"], str):
                s.cwd = rec["cwd"]
            if rec.get("gitBranch") and not s.branch and isinstance(rec["gitBranch"], str):
                s.branch = rec["gitBranch"]
            sub = is_sub_file or bool(rec.get("isSidechain"))
            rtype = rec.get("type")
            if rtype == "summary" and rec.get("summary") and isinstance(rec["summary"], str):
                s.summary = rec["summary"]
                continue
            if rec.get("isCompactSummary") or (rtype == "system" and rec.get("subtype") == "compact_boundary"):
                if ts:
                    s.compactions.append(ts)
                continue
            msg = rec.get("message")
            if not isinstance(msg, dict):
                continue
            content = msg.get("content")
            if rtype == "assistant":
                key = (_str(msg.get("id"), None), _str(rec.get("requestId"), None))
                usage = msg.get("usage") or {}
                if key not in seen_msgs and usage and key != (None, None):
                    seen_msgs.add(key)
                    s.calls.append({"key": key, "ts": ts, "model": _str(msg.get("model")) or "unknown", "sub": sub,
                                    **usage_parts(usage)})
                if isinstance(content, list):
                    for b in content:
                        if isinstance(b, dict) and b.get("type") == "tool_use":
                            name = _str(b.get("name"), None) or str(b.get("name") or "?")
                            inp = b.get("input") or {}
                            tid = _str(b.get("id"), None)
                            s.tools[tid] = (name, tool_target(inp), sub)
                            if isinstance(inp, dict):
                                s.tinfo[tid] = {"ranged": bool(inp.get("offset") or inp.get("limit")), "cmd": str(inp.get("command") or "")[:300],
                                                          "bg": bool(inp.get("run_in_background"))}
                            s.tool_counts[name] += 1
                            if not sub and isinstance(inp, dict):
                                note_read_or_edit(s, name, inp)
            elif rtype == "user":
                if isinstance(content, str):
                    if not rec.get("isMeta") and not sub and is_prompt_text(content.strip()):
                        s.prompts += 1
                        if not s.title:
                            s.title = content.strip().splitlines()[0][:90]
                elif isinstance(content, list):
                    for b in content:
                        if not isinstance(b, dict):
                            continue
                        if b.get("type") == "tool_result":
                            tid = _str(b.get("tool_use_id"), None)
                            s.results.append((tid, text_len(b.get("content")), ts, sub))
                            s.rmeta[tid] = {"lines": text_lines(b.get("content")), "err": bool(b.get("is_error"))}
                        elif b.get("type") == "text" and not sub and not rec.get("isMeta"):
                            t = _str(b.get("text")).strip()
                            if is_prompt_text(t):
                                s.prompts += 1
                                if not s.title:
                                    s.title = t.splitlines()[0][:90]
    return sessions


def merge_pieces(sid, pieces):
    """Join the pieces of one session from several files, counting each model call once."""
    out = Session(sid)
    seen = set()
    for pc in pieces:
        for ts in (pc.first_ts, pc.last_ts):
            out.touch(ts)
        out.cwd = out.cwd or pc.cwd
        out.branch = out.branch or pc.branch
        out.title = out.title or pc.title
        out.summary = pc.summary or out.summary
        for c in pc.calls:
            if c["key"] in seen:
                continue
            seen.add(c["key"])
            out.calls.append(c)
        out.tools.update(pc.tools)
        out.tinfo.update(pc.tinfo)
        out.rmeta.update(pc.rmeta)
        out.results.extend(pc.results)
        for path, n in pc.reads.items():
            out.reads[path] = max(out.reads[path], n)
        out.tool_counts.update(pc.tool_counts)
        out.compactions.extend(pc.compactions)
        out.prompts += pc.prompts
    return out


def load_sessions(root):
    """Every session under root (used by tests and one-off reports; the app uses ReportCache)."""
    pieces = defaultdict(list)
    for path in sorted(root.rglob("*.jsonl")):
        for sid, pc in parse_file(path).items():
            pieces[sid].append(pc)
    return {sid: merge_pieces(sid, pcs) for sid, pcs in pieces.items()}
