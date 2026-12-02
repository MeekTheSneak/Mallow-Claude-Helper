"""Slices of the history for the page: filters, totals, top findings, project and session rows.
Pure functions over the list from HistoryIndex.analyses()."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

RANGE_DAYS = {"7": 7, "30": 30, "90": 90, "all": None}
SORTS = ("new", "cost", "flags")
KIND_ORDER = ("Re-read file", "Subagent heavy", "Long session")
MAX_PER_SESSION = 2


def parse_ts(s):
    """An aware datetime from an ISO string, or None."""
    if not isinstance(s, str) or not s:
        return None
    try:
        t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _end(a):
    return parse_ts(a.get("end")) or datetime.min.replace(tzinfo=timezone.utc)


def select(analyses, range_key="30", project="all", q="", now=None) -> list:
    key = range_key if range_key in RANGE_DAYS else "30"
    days = RANGE_DAYS[key]
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days) if days else None
    needle = (q or "").lower()
    out = []
    for a in analyses:
        if cutoff is not None:
            end = parse_ts(a.get("end"))
            if end is None or end < cutoff:
                continue
        if project != "all" and a.get("project") != project:
            continue
        if needle and needle not in f"{a.get('title', '')} {a.get('project', '')} {a.get('branch', '')}".lower():
            continue
        out.append(a)
    return out


def _cr(a):
    tok = a.get("tok")
    if isinstance(tok, dict) and "cr" in tok:
        return tok["cr"]
    return (a.get("hit") or 0) * (a.get("den") or 0)


def _hit(sel):
    den = sum(a.get("den") or 0 for a in sel)
    return sum(_cr(a) for a in sel) / den if den else 0


def totals(sel) -> dict:
    models = set()
    for a in sel:
        if a.get("unpriced"):
            models.update(a.get("unpricedModels") or [])
    return {"sessions": len(sel), "usd": float(sum(a["usd"] for a in sel if a.get("usd") is not None)),
            "unpricedSessions": sum(1 for a in sel if a.get("unpriced")), "unpricedModels": sorted(models)[:5],
            "hit": _hit(sel), "prompts": sum(a.get("prompts") or 0 for a in sel),
            "minutes": sum(a.get("minutes") or 0 for a in sel)}


def _flags(a) -> int:
    return sum(1 for f in a.get("findings", []) if f.get("who") != "info")


def top_findings(sel, n=5) -> list:
    groups = {}
    for a in sorted(sel, key=_end, reverse=True):                # newest first, so ties go to the newest
        for i, f in enumerate(a.get("findings", [])):
            if f.get("who") == "info":
                continue
            key = (f["kind"], f.get("tool"), f["target"]) if f.get("target") else ("one", a["id"], i)
            groups.setdefault(key, []).append((a, f))
    items = []
    for members in groups.values():
        a, f = max(members, key=lambda m: -1 if m[1].get("usd") is None else m[1]["usd"])
        known = [m[1]["usd"] for m in members if m[1].get("usd") is not None]
        items.append({"sid": a["id"], "title": a.get("title", ""), "project": a.get("project", ""), "kind": f["kind"],
                      "who": f.get("who", ""), "detail": f.get("detail", ""), "fix": f.get("fix", ""),
                      "usd": round(sum(known), 6) if known else None,
                      "tokens": sum(m[1].get("tokens") or 0 for m in members), "sessions": len(members),
                      "_end": _end(a), "_n": max(m[1].get("count") or 0 for m in members)})
    newest = lambda it: -it["_end"].timestamp()
    priced = sorted((i for i in items if i["usd"] is not None), key=lambda i: (-i["usd"], newest(i)))
    unpriced = sorted((i for i in items if i["usd"] is None),
                      key=lambda i: (KIND_ORDER.index(i["kind"]) if i["kind"] in KIND_ORDER else len(KIND_ORDER),
                                     -i["_n"], -i["tokens"], newest(i)))
    chosen, per = [], defaultdict(int)
    for it in priced + unpriced:
        if len(chosen) >= n:
            break
        if per[it["sid"]] >= MAX_PER_SESSION:
            continue
        per[it["sid"]] += 1
        chosen.append(it)
    for it in chosen:
        del it["_end"], it["_n"]
    return chosen


def _name(path) -> str:
    parts = [p for p in str(path).replace("\\", "/").split("/") if p]
    return parts[-1] if parts else str(path)


def project_rows(sel) -> list:
    by = defaultdict(list)
    for a in sel:
        by[a.get("project", "")].append(a)
    rows = [{"path": p, "name": _name(p), "sessions": len(l),
             "usd": float(sum(a["usd"] for a in l if a.get("usd") is not None)),
             "unpriced": sum(1 for a in l if a.get("unpriced")), "hit": _hit(l), "flags": sum(_flags(a) for a in l)}
            for p, l in by.items()]
    rows.sort(key=lambda r: (-r["usd"], -r["sessions"]))
    return rows


def session_rows(sel, sort="new", offset=0, limit=25):
    sort = sort if sort in SORTS else "new"
    ordered = sorted(sel, key=_end, reverse=True)
    if sort == "cost":
        ordered.sort(key=lambda a: (a.get("usd") is None, -(a.get("usd") or 0)))
    elif sort == "flags":
        ordered.sort(key=lambda a: -_flags(a))
    offset, limit = max(0, int(offset)), max(1, min(100, int(limit)))
    items = [{"id": a["id"], "title": a.get("title", ""), "branch": a.get("branch", ""), "start": a.get("start"),
              "end": a.get("end"), "minutes": a.get("minutes", 0), "usd": a.get("usd"),
              "unpriced": bool(a.get("unpriced")), "hit": a.get("hit", 0), "flags": _flags(a),
              "models": [m[0] for m in (a.get("models") or [])[:2]], "prompts": a.get("prompts", 0)}
             for a in ordered[offset:offset + limit]]
    return len(ordered), items
