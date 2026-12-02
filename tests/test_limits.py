import json
from datetime import datetime, timezone

from helpers import Sandbox

from mallow.limits import LimitLog

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc).timestamp()


def lim(five=20, week=50):
    return [{"kind": "five_hour", "percent": five, "resetsAt": "2026-12-01T20:00:00Z"},
            {"kind": "seven_day", "percent": week, "resetsAt": None}]


def line(t, kind="five_hour", pct=10.0):
    return json.dumps({"t": int(t), "kind": kind, "pct": pct, "resets": None})


class Limits(Sandbox):
    def setUp(self):
        super().setUp()
        self.file = self.home / ".mallow" / "limits.jsonl"
        self.file.parent.mkdir()

    def lines(self):
        return self.file.read_text(encoding="utf-8").splitlines() if self.file.exists() else []

    def test_one_sample_per_kind_per_five_minutes(self):
        log = LimitLog(clock=lambda: T0)
        self.assertEqual(log.record(lim(), T0), 2)
        self.assertEqual(log.record(lim(), T0 + 100), 0)
        self.assertEqual(log.record(lim(), T0 + 300), 2)
        self.assertEqual(log.record(lim()[:1], T0 + 700), 1)
        self.assertEqual(log.record(lim(), T0 + 705), 1)               # the other kind is independent
        self.assertEqual(len(self.lines()), 6)

    def test_line_format(self):
        LimitLog(clock=lambda: T0).record([{"kind": "five_hour", "percent": 23.456, "resetsAt": "x"}], T0)
        self.assertEqual(json.loads(self.lines()[0]), {"t": int(T0), "kind": "five_hour", "pct": 23.5, "resets": "x"})

    def test_old_future_and_bad_lines_are_dropped_on_load(self):
        good = [line(T0 - 3600), line(T0 - 7200, "seven_day")]
        self.file.write_text("\n".join([line(T0 - 100 * 86400), line(T0 + 2 * 86400), "{garbage"] + good) + "\n", encoding="utf-8")
        LimitLog(clock=lambda: T0)
        self.assertEqual(self.lines(), good)

    def test_prune_after_a_day_of_uptime(self):
        t = [T0]
        log = LimitLog(clock=lambda: t[0])
        log.record(lim(), T0)
        with open(self.file, "a", encoding="utf-8") as fh:
            fh.write(line(T0 - 95 * 86400) + "\n")
        t[0] = T0 + 86400
        log.record(lim(), T0 + 86400)
        self.assertEqual(len(self.lines()), 4)
        self.assertTrue(all(json.loads(l)["t"] >= T0 for l in self.lines()))

    def test_daily_peaks_fixture(self):
        d = lambda n: T0 - n * 86400
        rows = [(d(5), "five_hour", 30), (d(5) + 600, "five_hour", 40), (d(5), "seven_day", 50),
                (d(3), "five_hour", 80), (d(3), "seven_day", 52), (d(0), "five_hour", 10)]
        self.file.write_text("\n".join(line(t, k, p) for t, k, p in rows) + "\n", encoding="utf-8")
        out = LimitLog(clock=lambda: T0).daily_peaks("30", now=T0, tz=timezone.utc)
        self.assertEqual(len(out["days"]), 30)
        self.assertEqual(out["samples"], 6)
        by = {x["day"]: x for x in out["days"]}
        self.assertEqual(by["2026-11-26"], {"day": "2026-11-26", "fiveHour": 40, "sevenDay": 50})
        self.assertEqual(by["2026-11-28"]["fiveHour"], 80)
        self.assertEqual(by["2026-12-01"], {"day": "2026-12-01", "fiveHour": 10, "sevenDay": None})
        self.assertEqual(out["days"][-1]["day"], "2026-12-01")
        self.assertEqual(sum(1 for x in out["days"] if x["fiveHour"] is None), 27)
        self.assertEqual(out["first"], datetime.fromtimestamp(d(5), timezone.utc).isoformat())

    def test_daily_peaks_all_and_empty(self):
        log = LimitLog(clock=lambda: T0)
        self.assertEqual(log.daily_peaks("all", now=T0, tz=timezone.utc), {"days": [], "samples": 0, "first": None})
        out = log.daily_peaks("30", now=T0, tz=timezone.utc)
        self.assertEqual((len(out["days"]), out["samples"]), (30, 0))
        self.assertTrue(all(x["fiveHour"] is None for x in out["days"]))
        self.file.write_text(line(T0 - 120 * 86400) + "\n", encoding="utf-8")
        out = log.daily_peaks("all", now=T0, tz=timezone.utc)
        self.assertEqual(len(out["days"]), 90)
        self.assertEqual(out["days"][-1]["day"], "2026-12-01")

    def test_a_failed_write_does_not_raise(self):
        blocker = self.home / "blocker"
        blocker.write_text("x", encoding="utf-8")
        self.assertEqual(LimitLog(path=blocker / "limits.jsonl").record(lim(), T0), 0)
