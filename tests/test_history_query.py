import unittest
from datetime import datetime, timedelta, timezone

import helpers  # noqa: F401  (puts the repo on sys.path)

from mallow import history_query as hq

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def fake(sid, project="/w/app", end="2026-11-20T10:00:00+00:00", usd=1.0, unpriced=False, findings=(),
         hit_cr=900, den=1000, branch="", title="t", models=("claude-opus-5-5",), prompts=3):
    return {"id": sid, "project": project, "branch": branch, "title": title, "start": end, "end": end, "minutes": 10,
            "usd": usd, "unpriced": unpriced, "unpricedModels": ["claude-x"] if unpriced else [],
            "hit": hit_cr / den if den else 0, "tok": {"cr": hit_cr}, "den": den, "prompts": prompts,
            "models": [[m, 0.5] for m in models], "findings": list(findings)}


def finding(kind="Big tool result", who="claude", usd=0.1, tokens=1000, target=None, tool="Read", **kw):
    f = {"kind": kind, "who": who, "usd": usd, "tokens": tokens, "detail": f"{kind} detail", "fix": "Do the thing."}
    if target:
        f.update(target=target, tool=tool)
    f.update(kw)
    return f


def ago(days):
    return (NOW - timedelta(days=days)).isoformat()


class Query(unittest.TestCase):
    def test_select_by_range(self):
        a = [fake(str(d), end=ago(d)) for d in (3, 20, 60, 200)]
        for key, n in (("7", 1), ("30", 2), ("90", 3), ("all", 4), ("bogus", 2)):
            self.assertEqual(len(hq.select(a, key, now=NOW)), n, key)

    def test_select_by_project_and_search(self):
        a = [fake("1", project="/w/app", title="Fix login", branch="main"),
             fake("2", project="/w/other", title="docs", branch="feature/Search")]
        self.assertEqual([s["id"] for s in hq.select(a, "all", "/w/app")], ["1"])
        self.assertEqual([s["id"] for s in hq.select(a, "all", q="LOGIN")], ["1"])
        self.assertEqual([s["id"] for s in hq.select(a, "all", q="/w/other")], ["2"])
        self.assertEqual([s["id"] for s in hq.select(a, "all", q="feature/search")], ["2"])

    def test_totals(self):
        a = [fake("1", usd=1.5, hit_cr=100, den=100, prompts=2), fake("2", usd=None, unpriced=True, hit_cr=0, den=300),
             fake("3", usd=0.5, hit_cr=100, den=100, prompts=4)]
        t = hq.totals(a)
        self.assertEqual((t["sessions"], t["usd"], t["unpricedSessions"], t["prompts"]), (3, 2.0, 1, 9))
        self.assertEqual(t["unpricedModels"], ["claude-x"])
        self.assertAlmostEqual(t["hit"], 200 / 500)
        self.assertEqual(hq.totals([]), {"sessions": 0, "usd": 0.0, "unpricedSessions": 0, "unpricedModels": [],
                                         "hit": 0, "prompts": 0, "minutes": 0})

    def test_top_findings_rank_by_dollars_then_fill_with_unpriced(self):
        a = [fake(f"p{i}", end=ago(i + 1), findings=[finding(usd=0.1 * (i + 1))]) for i in range(7)]
        a += [fake("u1", findings=[finding("Long session", usd=None, tokens=0)]),
              fake("u2", findings=[finding("Re-read file", usd=None, tokens=0, target="/x.py", count=4)]),
              fake("u3", findings=[finding("Subagent heavy", usd=None, tokens=0)])]
        top = hq.top_findings(a)
        self.assertEqual([t["sid"] for t in top], ["p6", "p5", "p4", "p3", "p2"])
        top = hq.top_findings(a[:2] + a[7:])
        self.assertEqual([t["kind"] for t in top], ["Big tool result", "Big tool result", "Re-read file",
                                                    "Subagent heavy", "Long session"])

    def test_top_findings_group_the_same_file(self):
        a = [fake(f"s{i}", end=ago(i + 1), findings=[finding(usd=0.10 if i != 2 else 0.10, target="/big.py", tokens=500)])
             for i in range(4)]
        a[2]["findings"][0]["usd"] = 0.10
        top = hq.top_findings(a)
        self.assertEqual(len(top), 1)
        self.assertAlmostEqual(top[0]["usd"], 0.40)
        self.assertEqual((top[0]["sessions"], top[0]["tokens"]), (4, 2000))
        a[1]["findings"][0]["usd"] = 0.2
        self.assertEqual(hq.top_findings(a)[0]["sid"], "s1")

    def test_top_findings_ignore_info_and_cap_per_session(self):
        a = [fake("s", findings=[finding(who="info", usd=None)] + [finding(usd=1 + i) for i in range(4)]),
             fake("t", findings=[finding(usd=0.01)])]
        top = hq.top_findings(a)
        self.assertNotIn("info", [t["who"] for t in top])
        self.assertEqual([t["sid"] for t in top].count("s"), 2)
        self.assertEqual(len(top), 3)

    def test_every_top_finding_has_a_one_line_fix(self):
        a = [fake("s", findings=[finding(usd=1), finding("Long session", usd=None)])]
        for t in hq.top_findings(a):
            self.assertTrue(t["fix"] and "\n" not in t["fix"])

    def test_project_rows_sorted_and_named(self):
        a = [fake("1", project="C:\\x\\app", usd=1.0, findings=[finding(), finding(who="info")]),
             fake("2", project="/x/big", usd=5.0), fake("3", project="C:\\x\\app", usd=None, unpriced=True)]
        rows = hq.project_rows(a)
        self.assertEqual([r["name"] for r in rows], ["big", "app"])
        app = rows[1]
        self.assertEqual((app["sessions"], app["usd"], app["unpriced"], app["flags"]), (2, 1.0, 1, 1))
        self.assertEqual(hq.project_rows([fake("4", project="/x/app")])[0]["name"], "app")

    def test_session_rows_paging_and_sorts(self):
        a = [fake(f"s{i}", end=ago(i), usd=float(i)) for i in range(1, 31)]
        total, items = hq.session_rows(a)
        self.assertEqual((total, len(items)), (30, 25))
        self.assertEqual(items[0]["id"], "s1")
        self.assertEqual(len(hq.session_rows(a, offset=25)[1]), 5)
        self.assertEqual(len(hq.session_rows(a, limit=1000)[1]), 30)
        self.assertEqual(len(hq.session_rows(a, limit=1000)[1]), 30)
        self.assertEqual(hq.session_rows(a, offset=-5)[1][0]["id"], "s1")
        b = a + [fake("none", usd=None, unpriced=True)]
        cost = hq.session_rows(b, "cost", limit=100)[1]
        self.assertEqual((cost[0]["id"], cost[-1]["id"]), ("s30", "none"))
        flagged = [fake("f0"), fake("f2", findings=[finding(), finding()]), fake("f1", findings=[finding()])]
        self.assertEqual([r["id"] for r in hq.session_rows(flagged, "flags")[1]], ["f2", "f1", "f0"])
        self.assertEqual(len(hq.session_rows(b, limit=100)[1]), 31)
        self.assertEqual(hq.session_rows(b, limit=100)[1][0].keys() >= {"id", "models", "flags"}, True)


if __name__ == "__main__":
    unittest.main()
