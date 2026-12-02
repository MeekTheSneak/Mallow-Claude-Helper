"""API-equivalent prices (USD per million tokens), from Anthropic's official pricing page.
Unknown models get no price: Mallow shows no dollar figure for them rather than a guess."""
from __future__ import annotations

import re
from typing import NamedTuple, Optional

PRICING_URL = "https://platform.claude.com/docs/en/about-claude/pricing"
PRICING_CHECKED = "2026-12-01"


class Price(NamedTuple):
    inp: float
    cw5: float
    cw1h: float
    cr: float
    out: float


PRICES = {}
for _ids, _row in [
    (("claude-fable-5-2", "claude-mythos-5-2"), (8, 10, 16, 0.20, 40)),
    (("claude-fable-5-1", "claude-mythos-5-1"), (10, 12.50, 20, 0.25, 50)),
    (("claude-fable-5", "claude-mythos-5"), (10, 12.50, 20, 1, 50)),
    (("claude-opus-5-5",), (4, 5, 8, 0.20, 20)),
    (("claude-opus-5", "claude-opus-4-8", "claude-opus-4-7", "claude-opus-4-6", "claude-opus-4-5"), (5, 6.25, 10, 0.50, 25)),
    (("claude-opus-4-1", "claude-opus-4"), (15, 18.75, 30, 1.50, 75)),
    (("claude-sonnet-5-5",), (2, 2.50, 4, 0.10, 10)),
    (("claude-sonnet-5",), (2, 2.50, 4, 0.20, 10)),
    (("claude-sonnet-4-6", "claude-sonnet-4-5", "claude-sonnet-4"), (3, 3.75, 6, 0.30, 15)),
    (("claude-haiku-5-5",), (0.10, 0.125, 0.20, 0.01, 0.50)),
    (("claude-haiku-4-5",), (1, 1.25, 2, 0.10, 5)),
]:
    for _id in _ids:
        PRICES[_id] = Price(*_row)

HAIKU_55 = "claude-haiku-5-5"
HAIKU_55_LONG = Price(0.50, 0.625, 1.0, 0.05, 2.50)
LONG_PROMPT_TOKENS = 100_000


def normalize(model) -> str:
    m = str(model or "").strip().lower()
    m = re.sub(r"\[[^\]]*\]$", "", m)
    m = re.sub(r"-latest$", "", m)
    return re.sub(r"-\d{8}$", "", m)


def price_for(model, prompt_tokens=0) -> Optional[Price]:
    key = normalize(model)
    if key == HAIKU_55 and prompt_tokens > LONG_PROMPT_TOKENS:
        return HAIKU_55_LONG
    return PRICES.get(key)


def call_usd(c) -> Optional[float]:
    """One call's API-equivalent dollars; None when it has tokens and its model has no price."""
    if not (c["in"] or c["cw5"] or c["cw1h"] or c["cr"] or c["out"]):
        return 0.0
    p = price_for(c["model"], c["in"] + c["cw5"] + c["cw1h"] + c["cr"])
    if p is None or c.get("special"):          # fast mode and US-only inference have no price in the table: no figure
        return None
    return (c["in"] * p.inp + c["cw5"] * p.cw5 + c["cw1h"] * p.cw1h + c["cr"] * p.cr + c["out"] * p.out) / 1e6
