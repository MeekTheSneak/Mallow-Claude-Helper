"""A small log of the plan-limit percentages the plugin reports, charted as the daily peak (spec section 8)."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timedelta, timezone

from . import paths

KEEP_DAYS = 90
SAMPLE_GAP_SECONDS = 300
KINDS = ("five_hour", "seven_day")
FIELDS = {"five_hour": "fiveHour", "seven_day": "sevenDay"}
PRUNE_EVERY = 24 * 3600
FUTURE_SLACK = 24 * 3600


class LimitLog:
    """One JSON line per limit kind per 5 minutes in ~/.mallow/limits.jsonl, kept 90 days."""

    def __init__(self, path=None, clock=time.time):
        self.path = path or paths.state_dir() / "limits.jsonl"
        self.clock = clock
        self.lock = threading.RLock()
        self.last = {}                                   # kind -> time of its last sample
        self.pruned_at = clock()
        with self.lock:
            self._load(rewrite=True)

    def _read(self) -> list:
        out = []
        try:
            text = self.path.read_text(encoding="utf-8")
        except OSError:
            return out
        for line in text.splitlines():
            try:
                d = json.loads(line)
                if isinstance(d, dict) and isinstance(d["t"], (int, float)) and isinstance(d["kind"], str) \
                        and isinstance(d["pct"], (int, float)) and not isinstance(d["t"], bool):
                    out.append(d)
            except (ValueError, KeyError, TypeError):
                continue
        return out

    def _load(self, rewrite) -> None:
        now = self.clock()
        raw = 0
        try:
            raw = len(self.path.read_text(encoding="utf-8").splitlines())
        except OSError:
            pass
        keep = [d for d in self._read() if now - KEEP_DAYS * 86400 <= d["t"] <= now + FUTURE_SLACK]
        for d in keep:
            self.last[d["kind"]] = max(self.last.get(d["kind"], 0), d["t"])
        if rewrite and len(keep) != raw:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_name(self.path.name + ".tmp")
                tmp.write_text("".join(json.dumps(d) + "\n" for d in keep), encoding="utf-8")
                tmp.replace(self.path)
            except OSError:
                pass

    def record(self, limits, now=None) -> int:
        """Saves one sample per kind not sampled in the last 5 minutes. Returns how many lines were written."""
        try:
            with self.lock:
                now = self.clock() if now is None else now
                if now - self.pruned_at >= PRUNE_EVERY:
                    self.pruned_at = now
                    self._load(rewrite=True)
                lines = []
                for l in limits or []:
                    kind = l.get("kind")
                    if not isinstance(kind, str) or now - self.last.get(kind, 0) < SAMPLE_GAP_SECONDS:
                        continue
                    lines.append((kind, json.dumps({"t": int(now), "kind": kind, "pct": round(float(l["percent"]), 1),
                                                    "resets": l.get("resetsAt")})))
                    self.last[kind] = now
                if not lines:
                    return 0
                try:
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                    with open(self.path, "a", encoding="utf-8") as fh:
                        fh.write("".join(s + "\n" for _k, s in lines))
                except OSError:
                    for kind, _s in lines:                 # not saved: let the next report try again
                        self.last.pop(kind, None)
                    return 0
                return len(lines)
        except Exception:
            return 0

    def daily_peaks(self, range_key="30", now=None, tz=None) -> dict:
        with self.lock:
            now = self.clock() if now is None else now
            samples = sorted(self._read(), key=lambda d: d["t"])
        day_of = lambda t: datetime.fromtimestamp(t, tz).date()
        today = day_of(now)
        n = {"7": 7, "30": 30, "90": 90}.get(range_key)
        if n is None:
            if range_key != "all":
                n = 30
            elif not samples:
                return {"days": [], "samples": 0, "first": None}
            else:
                n = min(KEEP_DAYS, (today - day_of(samples[0]["t"])).days + 1)
        start = today - timedelta(days=max(1, n) - 1)
        days = [start + timedelta(days=i) for i in range((today - start).days + 1)]
        peaks = {d: {"fiveHour": None, "sevenDay": None} for d in days}
        count = 0
        for s in samples:
            d = day_of(s["t"])
            field = FIELDS.get(s["kind"])
            if d not in peaks or field is None:
                continue
            count += 1
            cur = peaks[d][field]
            peaks[d][field] = s["pct"] if cur is None else max(cur, s["pct"])
        first = datetime.fromtimestamp(samples[0]["t"], tz or timezone.utc).isoformat() if samples else None
        return {"days": [{"day": d.isoformat(), **peaks[d]} for d in days], "samples": count, "first": first}
