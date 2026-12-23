"""The adjustment methods against cases worked out by hand (P2-I13; AC-P2-15)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from fractions import Fraction
from itertools import permutations
from typing import Any

import numpy as np
import pytest
from loader import CASES_ROOT, GoldenCase, load_case
from panels import action, panel
from synthetic_market import ALPHA, BETA

from qeq.core.analytics import ratio_to_float64
from qeq.core.errors import DataValidationError, DomainValidationError
from qeq.data.corporate_actions.adjust import (
    ADJ_NONE,
    ADJ_SPLIT,
    ADJ_SPLIT_DIVIDEND,
    METHODS,
    AdjustedPanel,
    AdjustmentMethod,
    adjust,
)
from qeq.data.pit.panel import Cell

CASES = [load_case(p) for p in sorted((CASES_ROOT / "adjustment").glob("*.json"))]
DAYS = [date(2024, 6, n) for n in (3, 4, 5, 6, 7)]
EX = DAYS[2]


def raw(*closes: str | None, **options: Any) -> Any:
    made = [None if c is None else Decimal(c) for c in closes]
    return panel(DAYS[: len(made)], made, **options)


def adjusted(
    bars: Any, *actions: Any, method: AdjustmentMethod = ADJ_SPLIT_DIVIDEND
) -> AdjustedPanel:
    return adjust(bars, {ALPHA.listing_id: actions}, method=method)


@pytest.mark.parametrize("case", CASES, ids=[c.id for c in CASES])
def test_golden_case(case: GoldenCase) -> None:
    given: Any = case.inputs
    wanted: Any = case.expected
    days = [date.fromisoformat(d) for d in given["days"]]
    bars = panel(days, [Decimal(c) for c in given["close"]], [Decimal(v) for v in given["volume"]])
    before = {name: held.tobytes() for name, held in bars.words.items()}
    actions = [
        action(
            number,
            item["type"],
            date.fromisoformat(item["ex_date"]),
            **{k: v for k, v in item.items() if k not in ("type", "ex_date")},
        )
        for number, item in enumerate(given["actions"])
    ]
    method = METHODS[given["method"]]
    # The order in which the actions come makes no difference.
    for order in permutations(actions):
        found = adjusted(bars, *order, method=method)
        assert [
            {"ex_date": f.ex_date.isoformat(), "price": str(f.price), "volume": str(f.volume)}
            for f in found.factors[0]
        ] == wanted["factors"]
        for field in ("close", "volume"):
            exact = [found.exact(field, 0, n) for n in range(len(days))]
            assert exact == [Fraction(text) for text in wanted[field]]
            # Rounded once: the nearest double to the exact number.
            values, status = found.cells(field)
            assert values[0].tolist() == [ratio_to_float64(x, purpose="test") for x in exact]
            assert status is bars.status
    assert before == {name: held.tobytes() for name, held in bars.words.items()}
    assert (found.method, found.base_days) == (method, (days[-1],))


def test_there_is_a_case_for_each_method_and_kind_of_action() -> None:
    used = {str(c.inputs["method"]) for c in CASES}
    kinds = {item["type"] for c in CASES for item in c.inputs["actions"]}  # type: ignore[attr-defined]
    assert used == set(METHODS)
    assert kinds == {t.value for t in ADJ_SPLIT_DIVIDEND.applied}
    assert {c.status for c in CASES} == {"proposed"}  # nobody has verified them yet


SPLIT = action(1, "split", EX, after=2, before=1)
DIVIDEND = action(2, "cash_dividend", EX, cash="2")
NEW = BETA.instrument_id.value


@pytest.mark.parametrize(
    ("closes", "actions", "reason"),
    [
        (("100", "100", "99"), [action(1, "rights", EX, after=1, before=5)], "unsupported_action"),
        (
            ("100", "100", "99"),
            [action(1, "spin_off", EX, after=1, before=1, new=NEW)],
            "unsupported_action",
        ),
        (("100", "100", "99"), [action(1, "merger_cash", EX, cash="5")], "unsupported_action"),
        (
            ("100", "100", "99"),
            [action(1, "merger_stock", EX, after=1, before=2, new=NEW)],
            "unsupported_action",
        ),
        (
            ("100", "100", "99"),
            [action(1, "return_of_capital", EX, cash="5")],
            "unsupported_action",
        ),
        (
            ("100", "100", "99"),
            [action(1, "cash_dividend", EX, cash="1", currency="USD")],
            "other_currency",
        ),
        (("100", None, "99"), [DIVIDEND], "no_previous_close"),
        (("100", "2", "1"), [DIVIDEND], "dividend_too_large"),
        (("100", "1.99", "1"), [DIVIDEND], "dividend_too_large"),
        (("100", "100", "49"), [SPLIT, DIVIDEND], "no_cash_basis"),
        (("100", "100", "50"), [action(1, "bonus", EX, after=1, before=1)], "ratio_adds_nothing"),
    ],
)
def test_each_refusal(closes: tuple[str | None, ...], actions: list[Any], reason: str) -> None:
    with pytest.raises(DataValidationError) as caught:
        adjusted(raw(*closes), *actions)
    assert caught.value.details["reason"] == reason


def test_the_split_method_refuses_only_what_changes_the_shares() -> None:
    bars = raw("100", "100", "99")
    paid = action(1, "return_of_capital", EX, cash="5")
    assert adjusted(bars, paid, method=ADJ_SPLIT).factors == ((),)
    rights = action(1, "rights", EX, after=1, before=5)
    with pytest.raises(DataValidationError):
        adjusted(bars, rights, method=ADJ_SPLIT)
    assert adjusted(bars, rights, method=ADJ_NONE).factors == ((),)


def test_a_holiday_before_the_ex_date_is_no_gap() -> None:
    bars = raw("100", None, "99", status={1: Cell.NOT_A_SESSION})
    assert adjusted(bars, DIVIDEND).factors[0][0].price == Fraction(49, 50)


def test_a_listing_without_an_earlier_bar_needs_no_dividend_factor() -> None:
    missing = {0: Cell.NOT_LISTED, 1: Cell.NOT_LISTED}
    bars = raw(None, None, "99", status=missing)
    found = adjusted(bars, DIVIDEND)
    assert np.isnan(found.cells("close")[0][0, :2]).all()
    assert found.exact("close", 0, 2) == 99


def test_a_known_action_after_the_base_day_is_not_applied() -> None:
    """The worked example of P2-D04: public, but no session trades after it yet."""
    bars = raw("100", "100", None, status={2: Cell.NOT_YET_AVAILABLE})
    early = adjusted(bars, SPLIT)
    assert (early.factors, early.base_days) == (((),), (DAYS[1],))
    late = adjusted(raw("100", "100", "50"), SPLIT)
    assert late.exact("close", 0, 0) == 50
    nothing = adjusted(raw(None, None, status=dict.fromkeys((0, 1), Cell.NOT_YET_AVAILABLE)), SPLIT)
    assert nothing.base_days == (None,)


def test_an_adjusted_panel_is_never_taken_for_a_raw_one() -> None:
    once: Any = adjusted(raw("100", "100", "50"), SPLIT)
    with pytest.raises(DataValidationError) as caught:
        adjust(once, {}, method=ADJ_SPLIT)
    assert caught.value.details["reason"] == "not_raw"


def test_a_method_must_be_named() -> None:
    call: Any = adjust
    with pytest.raises(TypeError, match="method"):
        call(raw("100"), {})
    assert [m.label for m in METHODS.values()] == [
        "Raw price",
        "Split-adjusted price",
        "Split- and dividend-adjusted price",
    ]


def test_ratio_to_float64() -> None:
    assert ratio_to_float64(Fraction(1, 3), purpose="x") == 1 / 3
    # Larger than a double can hold as an integer, and still rounded once.
    assert ratio_to_float64(Fraction(10**400 + 1, 10**400), purpose="x") == 1.0
    for value, reason in [
        (Fraction(10**400), "out_of_float_range"),
        (Fraction(1, 10**400), "float_underflow"),
        (0.5, "not_fraction"),
    ]:
        wrong: Any = value
        with pytest.raises(DomainValidationError) as caught:
            ratio_to_float64(wrong, purpose="x")
        assert caught.value.details["reason"] == reason
