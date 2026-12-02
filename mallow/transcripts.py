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
            "cr": _count(usage.get("cache_read_input_tokens")), "out": _count(usage.get("output_tokens")),
            # fast mode (speed "fast") and US-only inference (inference_geo "us") bill at a different rate that is not in the price table
            "special": usage.get("speed") == "fast" or usage.get("inference_geo") == "us"}


def _str(v, default=""):
    return v if isinstance(v, str) else default


BIG_RESULT_TOKENS = 5_000

_DRIVE = re.compile(r"^[A-Za-z]:/")


def norm_path(p) -> str:
    """One spelling per file: forward slashes, no doubled or trailing slash, drive paths lower-cased."""
    p = re.sub(r"/+", "/", str(p or "").replace("\\", "/"))
    if len(p) > 1:
        p = p.rstrip("/")
    return p.lower() if _DRIVE.match(p) else p


def _word(*names):
    return r"(?<![\w./-])(?:" + "|".join(names) + r")(?![\w-])"


_BULK = re.compile("|".join([
    _word("prettier", "black", "ruff", "gofmt", "rustfmt", "clang-format", "isort", "autopep8", "dos2unix"),
    r"\beslint\b[^|;&\n]*--fix",
    r"\bgit\s+(?:checkout|restore|stash|apply|pull|merge|rebase|reset|cherry-pick|am)\b"]), re.I)
_MUTATING = re.compile("|".join([
    r"\bsed\b[^|;&\n]*\s(?:-[a-zA-Z]*i|--in-place)",
    r"\bperl\b[^|;&\n]*\s-[a-zA-Z]*i",
    _word("tee", "mv", "cp", "rm", "patch", "Set-Content", "Add-Content", "Out-File", "Move-Item", "Copy-Item",
          "Remove-Item"),
    r"(?:^|\s)\d?>>?(?![>&])\s*(?!/dev/null\b)\S"]), re.I)


def shell_edits(command) -> list:
    """What a shell command may have changed: [] for nothing, [None] for a bulk rewrite of unnamed files, or
    [text] (the normalized, lower-cased command) for a mutating command, resolved against the paths read so far
    when streaks are computed."""
    text = str(command or "").replace("\\", "/").lower()
    if _BULK.search(text):
        return [None]
    if _MUTATING.search(text):
        return [text]
    return []


def longest_runs(reads, edits) -> Counter:
    """Longest run of full reads per path with no edit of it in between. reads: [(ts, path)];
    edits: [(ts, path | None | ("cmd", text))]. An edit of a path resets that path, None resets every path,
    and a command resets the paths read so far that it names (by full path or by a file name of 3+ characters)."""
    events = [(ts, 0, p) for ts, p in reads if ts is not None] + [(ts, 1, p) for ts, p in edits if ts is not None]
    events.sort(key=lambda e: (e[0], e[1]))
    streak, best = {}, Counter()
    for _ts, kind, p in events:
        if kind == 0:
            streak[p] = streak.get(p, 0) + 1
            best[p] = max(best[p], streak[p])
        elif p is None:
            streak.clear()
        elif isinstance(p, tuple):
            text = p[1]
            for path in list(streak):
                base = path.rsplit("/", 1)[-1]
                if path.lower() in text or (len(base) >= 3 and base.lower() in text):
                    streak[path] = 0
        else:
            streak[p] = 0
    return best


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


_VAL = r"""("[^"]*"|'[^']*'|[^\s"']+)"""
_SECRET_WORD = r"(?:key|token|secret|passw(?:or)?d|pwd|credential|auth|signature)"
_REDACTIONS = [
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 [redacted]"),
    (re.compile(r"(?i)\b([A-Za-z0-9_]*" + _SECRET_WORD + r"[A-Za-z0-9_]*)=" + _VAL), r"\1=[redacted]"),
    (re.compile(r"(?i)(--?[A-Za-z0-9-]*" + _SECRET_WORD + r"[A-Za-z0-9-]*)(\s+)(?!-)" + _VAL), r"\1\2[redacted]"),
    (re.compile(r"(?i)\b(authorization|x-api-key|api-key)(\s*:\s*)(?!\[redacted\]|bearer|basic)[^\s\"']+"), r"\1\2[redacted]"),
    (re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}"
                r"|xox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{30,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]*)"), "[redacted]"),
    (re.compile(r"(?<![\w/.\-])[0-9a-fA-F]{32,}(?![\w/.\-])"), "[redacted]"),
    (re.compile(r"(?<![\w/.\-])(?=[A-Za-z0-9+_-]*\d)(?=[A-Za-z0-9+_-]*[A-Z])(?=[A-Za-z0-9+_-]*[a-z])[A-Za-z0-9+_-]{40,}={0,2}(?![\w/.\-])"), "[redacted]"),
]


def redact(text) -> str:
    """Command text with token-like values hidden: bearer tokens, KEY=value and --token value secrets, well-known
    key prefixes, and long hex or base64 strings. For anything that leaves the transcript (the index, the brief)."""
    text = str(text)
    for rx, sub in _REDACTIONS:
        text = rx.sub(sub, text)
    return text


def tool_target(inp):
    if not isinstance(inp, dict):
        return ""
    for key in ("file_path", "notebook_path", "command", "url", "pattern", "query", "path", "description", "prompt"):
        if inp.get(key):
            return redact(str(inp[key]).replace("\n", " "))[:140]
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
        self.results = []          # (tool_use_id, chars, ts, sub) of big results only
        self.read_events = []      # (ts, path): full reads on the main thread
        self.edit_events = []      # (ts, path | None | ("cmd", text)): edits from any thread
        self.reads = Counter()     # path -> longest run of full reads with no edit between (set when merged)
        self.tool_counts = Counter()
        self.compactions = []      # compact_boundary records; Claude Code also writes an isCompactSummary record for each
        self.compact_summaries = []   # of those, kept only for files that have no boundary records
        self.prompts = 0
        self.prompt_keys = []      # (ts, text start) per prompt and (tid, name, ts) per tool use, so a resumed copy counts once
        self.tool_keys = []
        self.first_ts = None
        self.last_ts = None

    def touch(self, ts):
        if ts is None:
            return
        if self.first_ts is None or ts < self.first_ts:
            self.first_ts = ts
        if self.last_ts is None or ts > self.last_ts:
            self.last_ts = ts


def note_events(s, name, inp, ts, sub) -> None:
    """Records the reads and edits that the re-read rule needs. Edits count from every thread; reads from the main one."""
    fp = inp.get("file_path") or inp.get("notebook_path")
    if name in EDIT_TOOLS:
        if fp and isinstance(fp, str):
            s.edit_events.append((ts, norm_path(fp)))
    elif name == "Read":
        if not sub and fp and isinstance(fp, str) and not (inp.get("offset") or inp.get("limit")) and not is_scratch(fp):
            s.read_events.append((ts, norm_path(fp)))
    elif name in ("Bash", "PowerShell"):
        for e in shell_edits(inp.get("command")):
            s.edit_events.append((ts, None if e is None else ("cmd", e)))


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
            is_boundary = rtype == "system" and rec.get("subtype") == "compact_boundary"
            if rec.get("isCompactSummary") or is_boundary:
                if ts:
                    (s.compactions if is_boundary else s.compact_summaries).append(ts)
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
                            s.tool_counts[name] += 1
                            s.tool_keys.append((tid, name, ts))
                            if isinstance(inp, dict):
                                note_events(s, name, inp, ts, sub)
            elif rtype == "user":
                if isinstance(content, str):
                    if not rec.get("isMeta") and not sub and is_prompt_text(content.strip()):
                        s.prompts += 1
                        s.prompt_keys.append((ts, content.strip()[:60]))
                        if not s.title:
                            s.title = content.strip().splitlines()[0][:90]
                elif isinstance(content, list):
                    for b in content:
                        if not isinstance(b, dict):
                            continue
                        if b.get("type") == "tool_result":
                            tid = _str(b.get("tool_use_id"), None)
                            n = text_len(b.get("content"))
                            if n >= BIG_RESULT_TOKENS * CHARS_PER_TOKEN:
                                s.results.append((tid, n, ts, sub))
                        elif b.get("type") == "text" and not sub and not rec.get("isMeta"):
                            t = _str(b.get("text")).strip()
                            if is_prompt_text(t):
                                s.prompts += 1
                                s.prompt_keys.append((ts, t[:60]))
                                if not s.title:
                                    s.title = t.splitlines()[0][:90]
    for s in sessions.values():                         # only the big results are analysed, so only their tools stay
        keep = {r[0] for r in s.results}
        s.tools = {k: v for k, v in s.tools.items() if k in keep}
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
        out.results.extend(pc.results)
        out.read_events.extend(pc.read_events)
        out.edit_events.extend(pc.edit_events)
        out.tool_keys.extend(pc.tool_keys)
        out.compactions.extend(pc.compactions)
        out.compact_summaries.extend(pc.compact_summaries)
        out.prompt_keys.extend(pc.prompt_keys)
    # a resumed copy repeats events, so equal ones count once
    out.results = list(dict.fromkeys(out.results))
    out.compactions = list(dict.fromkeys(out.compactions or out.compact_summaries))   # one compaction writes both records
    out.prompt_keys = list(dict.fromkeys(out.prompt_keys))
    out.tool_keys = list(dict.fromkeys(out.tool_keys))
    out.prompts = len(out.prompt_keys)
    out.tool_counts = Counter(k[1] for k in out.tool_keys)
    out.read_events = list(dict.fromkeys(out.read_events))
    out.edit_events = list(dict.fromkeys(out.edit_events))
    out.reads = longest_runs(out.read_events, out.edit_events)
    return out


def load_sessions(root):
    """Every session under root (used by tests and one-off reports; the app uses ReportCache)."""
    pieces = defaultdict(list)
    for path in sorted(root.rglob("*.jsonl")):
        for sid, pc in parse_file(path).items():
            pieces[sid].append(pc)
    return {sid: merge_pieces(sid, pcs) for sid, pcs in pieces.items()}
