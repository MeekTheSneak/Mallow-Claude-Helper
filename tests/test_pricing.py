import re
import unittest

from mallow import pricing as P

ROWS = {
    "claude-fable-5-2": (8, 10, 16, 0.20, 40), "claude-mythos-5-2": (8, 10, 16, 0.20, 40),
    "claude-fable-5-1": (10, 12.50, 20, 0.25, 50), "claude-mythos-5-1": (10, 12.50, 20, 0.25, 50),
    "claude-fable-5": (10, 12.50, 20, 1, 50), "claude-mythos-5": (10, 12.50, 20, 1, 50),
    "claude-opus-5-5": (4, 5, 8, 0.20, 20),
    "claude-opus-5": (5, 6.25, 10, 0.50, 25), "claude-opus-4-8": (5, 6.25, 10, 0.50, 25),
    "claude-opus-4-7": (5, 6.25, 10, 0.50, 25), "claude-opus-4-6": (5, 6.25, 10, 0.50, 25),
    "claude-opus-4-5": (5, 6.25, 10, 0.50, 25),
    "claude-opus-4-1": (15, 18.75, 30, 1.50, 75), "claude-opus-4": (15, 18.75, 30, 1.50, 75),
    "claude-sonnet-5-5": (2, 2.50, 4, 0.10, 10), "claude-sonnet-5": (2, 2.50, 4, 0.20, 10),
    "claude-sonnet-4-6": (3, 3.75, 6, 0.30, 15), "claude-sonnet-4-5": (3, 3.75, 6, 0.30, 15),
    "claude-sonnet-4": (3, 3.75, 6, 0.30, 15),
    "claude-haiku-5-5": (0.10, 0.125, 0.20, 0.01, 0.50),
    "claude-haiku-4-5": (1, 1.25, 2, 0.10, 5),
}
LOW_CACHE = {"claude-fable-5-1": 0.025, "claude-fable-5-2": 0.025, "claude-mythos-5-1": 0.025,
             "claude-mythos-5-2": 0.025, "claude-opus-5-5": 0.05, "claude-sonnet-5-5": 0.05}


def call(model, **kw):
    c = {"model": model, "in": 0, "cw5": 0, "cw1h": 0, "cr": 0, "out": 0}
    c.update(kw)
    return c


class Pricing(unittest.TestCase):
    def test_table_matches_the_published_rows(self):
        self.assertEqual(set(P.PRICES), set(ROWS))
        for k, row in ROWS.items():
            self.assertEqual(tuple(P.PRICES[k]), row, k)
        self.assertEqual(tuple(P.HAIKU_55_LONG), (0.50, 0.625, 1.0, 0.05, 2.50))

    def test_table_follows_the_published_multipliers(self):
        for k, p in P.PRICES.items():
            self.assertAlmostEqual(p.cw5, p.inp * 1.25, 9, k)
            self.assertAlmostEqual(p.cw1h, p.inp * 2, 9, k)
            self.assertAlmostEqual(p.out, p.inp * 5, 9, k)
            self.assertAlmostEqual(p.cr, p.inp * LOW_CACHE.get(k, 0.1), 9, k)
        short, long_ = P.PRICES[P.HAIKU_55], P.HAIKU_55_LONG
        for a, b in zip(short, long_):
            self.assertAlmostEqual(b, a * 5, 9)

    def test_normalize(self):
        for raw, want in [("claude-opus-5-5-20261101", "claude-opus-5-5"),
                          ("claude-sonnet-4-5-20250929", "claude-sonnet-4-5"),
                          ("Claude-Opus-5-5[1m]", "claude-opus-5-5"),
                          ("claude-opus-4-20250514", "claude-opus-4"),
                          ("claude-opus-4-1-20250805", "claude-opus-4-1"),
                          ("claude-sonnet-5-latest", "claude-sonnet-5")]:
            self.assertEqual(P.normalize(raw), want)

    def test_unknown_ids_have_no_price(self):
        for m in ["", None, "<synthetic>", "claude-3-5-haiku-20241022", "claude-3-7-sonnet-20250219",
                  "claude-mythos-preview", "us.anthropic.claude-sonnet-4-5-20250929-v1:0", "claude-opus-9",
                  "claude-opus"]:
            self.assertIsNone(P.price_for(m), m)

    def test_call_usd_golden_values(self):
        self.assertAlmostEqual(P.call_usd(call("claude-opus-5-5", **{"in": 1000, "cw5": 10000, "cr": 100000, "out": 2000})), 0.114, 9)
        self.assertAlmostEqual(P.call_usd(call("claude-sonnet-5", cw1h=1_000_000)), 4.0, 9)
        for key, want in zip(("in", "cw5", "cw1h", "cr", "out"), (8.0, 10.0, 16.0, 0.2, 40.0)):
            self.assertAlmostEqual(P.call_usd(call("claude-fable-5-2", **{key: 1_000_000})), want, 9)
        self.assertAlmostEqual(P.call_usd(call("claude-opus-4-1", out=1_000_000)), 75.0, 9)

    def test_haiku_55_switches_price_at_100k_prompt_tokens(self):
        m = "claude-haiku-5-5"
        self.assertAlmostEqual(P.call_usd(call(m, **{"in": 50000, "cr": 40000, "out": 1000})), 0.0059, 9)
        self.assertAlmostEqual(P.call_usd(call(m, **{"in": 50000, "cr": 60000, "out": 1000})), 0.0305, 9)
        self.assertAlmostEqual(P.call_usd(call(m, **{"in": 50000, "cr": 50000})), 0.0055, 9)   # exactly 100,000: short
        self.assertAlmostEqual(P.call_usd(call(m, **{"in": 50000, "cw1h": 50001})), 0.025 + 0.050001, 9)

    def test_unknown_model_calls(self):
        self.assertIsNone(P.call_usd(call("claude-3-5-haiku-20241022", out=10)))
        self.assertEqual(P.call_usd(call("<synthetic>")), 0.0)

    def test_fast_mode_and_us_only_calls_have_no_figure(self):
        from mallow.transcripts import usage_parts
        base = {"input_tokens": 10, "output_tokens": 10}
        std = {**usage_parts({**base, "speed": "standard", "inference_geo": "global"}), "model": "claude-opus-5-5"}
        self.assertIsNotNone(P.call_usd(std))
        for extra in ({"speed": "fast"}, {"inference_geo": "us"}):
            self.assertIsNone(P.call_usd({**usage_parts({**base, **extra}), "model": "claude-opus-5-5"}))

    def test_source_and_date_are_recorded(self):
        self.assertTrue(P.PRICING_URL.startswith("https://") and P.PRICING_URL.endswith("/about-claude/pricing"))
        self.assertRegex(P.PRICING_CHECKED, r"^\d{4}-\d{2}-\d{2}$")
