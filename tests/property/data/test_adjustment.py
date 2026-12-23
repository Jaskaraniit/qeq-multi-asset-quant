"""Laws of the adjustment methods, for generated prices and actions (P2-I13)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction
from typing import Any

from hypothesis import given
from hypothesis import strategies as st
from panels import action, panel
from synthetic_market import ALPHA

from qeq.data.corporate_actions.adjust import ADJ_SPLIT_DIVIDEND, adjust

DAYS = [date(2024, 6, 3) + timedelta(days=n) for n in range(8)]
prices = st.decimals(Decimal(20), Decimal(900), places=2)
closes = st.lists(prices, min_size=8, max_size=8)


@st.composite
def actions(draw: st.DrawFn) -> list[Any]:
    """At most one split and one dividend on each day after the first."""
    found = []
    for number, day in enumerate(DAYS[1:]):
        kind = draw(st.sampled_from(["", "", "split", "reverse_split", "cash_dividend", "both"]))
        after, before = draw(st.integers(2, 9)), draw(st.integers(1, 1))
        if kind in ("split", "both"):
            found.append(action(2 * number, "split", day, after=after, before=before))
        elif kind == "reverse_split":
            found.append(action(2 * number, kind, day, after=before, before=after))
        if kind in ("cash_dividend", "both"):
            cash = draw(st.decimals(Decimal("0.01"), Decimal(2), places=2))
            basis = draw(st.sampled_from(["pre_split", "post_split"])) if kind == "both" else None
            found.append(action(2 * number + 1, "cash_dividend", day, cash=cash, cash_basis=basis))
    return found


@given(closes, actions(), st.randoms(use_true_random=False))
def test_ratios_across_each_day(close: list[Decimal], made: list[Any], rng: Any) -> None:
    """The adjusted ratio over an ex-date is ``P(e) / (P(e-1) - D)`` for a dividend and
    ``P(e) n / (P(e-1) d)`` for a split; on any other day it is that of the raw prices."""
    raw = panel(DAYS, close)
    shuffled = rng.sample(made, len(made))
    found = adjust(raw, {ALPHA.listing_id: shuffled}, method=ADJ_SPLIT_DIVIDEND)
    assert found.factors == adjust(raw, {ALPHA.listing_id: made}, method=ADJ_SPLIT_DIVIDEND).factors
    assert found.exact("close", 0, 7) == Fraction(close[7])  # the base day is as it was
    for n in range(1, 8):
        after, before = Fraction(close[n]), Fraction(close[n - 1])
        today = [a for a in made if a.ex_date == DAYS[n]]
        shares = Fraction(1)
        for item in today:
            if item.ratio_numerator is not None:
                shares *= Fraction(item.ratio_numerator, item.ratio_denominator)
        for item in today:
            if item.cash_amount is not None:
                each = Fraction(item.cash_amount.amount)
                before -= each * shares if item.cash_basis == "post_split" else each
        ratio = found.exact("close", 0, n) / found.exact("close", 0, n - 1)
        assert ratio == after * shares / before
        # Money traded does not depend on how shares are counted.
        volume = found.exact("volume", 0, n - 1) / found.exact("volume", 0, n)
        assert volume == shares
