"""The "Export for Claude" text: a port of Mallow 1.0's brief(), reading the dollar-era findings. No money in it."""
from __future__ import annotations

import re
from collections import defaultdict

from .history_query import _name, parse_ts
from .transcripts import redact

HEAD = ("# Claude Code usage review\n\nThese are patterns from my recent sessions that waste usage. Please make the "
        "changes below. Keep each new CLAUDE.md rule to one line, and show me the diff before committing.\n\n")


def kTok(t) -> str:
    return f"{round(t / 1000)}k" if t >= 1000 else str(round(t))


def _day(t, tz) -> str:
    t = t.astimezone(tz) if tz else t.astimezone()
    return f"{t.strftime('%b')} {t.day}"


def brief_name(scope_label) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(scope_label).lower()).strip("-")
    return f"claude-usage-brief-{slug or 'all'}.md"


def _project_items(lst) -> list:
    items = []
    bases = sorted(s["baseline"] for s in lst if s.get("baseline"))
    med = bases[len(bases) // 2] if bases else 0
    if med >= 30000:
        items.append(f"Sessions here start with about {kTok(med)} tokens loaded before any work. Review CLAUDE.md and "
                     "anything it imports, and cut what isn't needed in every session. Then list the MCP servers, "
                     "plugins and skills this setup loads, and point out any this project doesn't use.")
    big = {}
    for s in lst:
        for f in s.get("findings", []):
            if f.get("kind") == "Big tool result" and f.get("who") == "claude":
                e = big.setdefault((f.get("tool"), redact(f.get("target") or "")),
                                   {"tool": f.get("tool") or "", "target": redact(f.get("target") or "(no target)"), "toks": 0, "n": 0})
                e["toks"] = max(e["toks"], f.get("toks") or 0)
                e["n"] += 1
    groups = {"Read": [], "Bash": [], "other": []}
    for e in sorted(big.values(), key=lambda e: -e["toks"]):
        groups[e["tool"] if e["tool"] in ("Read", "Bash") else "other"].append(e)

    def li(e):
        pre = "" if e["tool"] in ("Read", "Bash") else f"{e['tool']}: "
        times = f", {e['n']} times" if e["n"] > 1 else ""
        return f"   - {pre}{e['target']} (about {kTok(e['toks'])} tokens{times})"
    if groups["Read"]:
        items.append("These files were read in full and were large:\n" + "\n".join(li(e) for e in groups["Read"][:6]) +
                     "\n   Add a CLAUDE.md rule to read them by line range, and a few lines outlining what is in each so a full read is rarely needed. If one is this big because it does too much, suggest how to split it.")
    if groups["Bash"]:
        items.append("These commands printed very long output:\n" + "\n".join(li(e) for e in groups["Bash"][:5]) +
                     "\n   Add a CLAUDE.md note on how to run each one quietly (a quiet flag, or piping through tail or grep), and use that form from now on.")
    if groups["other"]:
        items.append("These tool calls returned large results:\n" + "\n".join(li(e) for e in groups["other"][:5]) +
                     "\n   Add guidance for narrowing them, like tighter search patterns or result limits.")
    rr = {}
    for s in lst:
        for f in s.get("findings", []):
            if f.get("kind") == "Re-read file":
                t = redact(f.get("target") or "")
                rr[t] = max(rr.get(t, 0), f.get("count") or 0)
    top = sorted(rr.items(), key=lambda kv: -kv[1])[:6]
    if top:
        items.append("These files were re-read many times in one session:\n" +
                     "\n".join(f"   - {t} ({n} times)" for t, n in top) +
                     "\n   Add a short summary of each to CLAUDE.md covering what lives where.")
    subs = sum(1 for s in lst if any(f.get("kind") == "Subagent heavy" for f in s.get("findings", [])))
    if subs:
        items.append(f"Subagents used most of the usage in {subs} session{'s' if subs > 1 else ''}. Add a CLAUDE.md rule: "
                     "use subagents for wide searches across many files, and handle quick lookups directly.")
    return items


def build_brief(analyses, scope, tz=None) -> str:
    by = defaultdict(list)
    for s in analyses:
        by[s.get("project", "")].append(s)
    parts = []
    for path, lst in by.items():
        items = _project_items(lst)
        if not items:
            continue
        starts = sorted(t for t in (parse_ts(s.get("start")) or parse_ts(s.get("end")) for s in lst) if t)
        ends = sorted(t for t in (parse_ts(s.get("end")) or parse_ts(s.get("start")) for s in lst) if t)
        d0, d1 = (_day(starts[0], tz), _day(ends[-1], tz)) if starts and ends else ("", "")
        when = f"on {d0}" if d0 == d1 else f"from {d0} to {d1}"
        n = len(lst)
        parts.append(f"## {_name(path)}\nPath: {path}\nBased on {n} Claude Code session{'s' if n > 1 else ''} {when}.\n\n" +
                     "\n\n".join(f"{i}. {t}" for i, t in enumerate(items, 1)))
    if not parts:
        return f"# Claude Code usage review\n\nNothing in {scope} needs changes from Claude right now.\n"
    return HEAD + "\n\n".join(parts) + "\n"
