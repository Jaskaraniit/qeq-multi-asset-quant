"""The factor of one action, worked out by hand (P2-I11; P2-D17)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from fractions import Fraction
from uuid import UUID

import pytest

from qeq.core.enums import CorporateActionType as T
from qeq.core.errors import DataValidationError
from qeq.core.ids import CorporateActionId, InstrumentId
from qeq.core.money import INR, USD, Currency, Money
from qeq.data.corporate_actions.factors import dividend_factor, split_factor
from qeq.data.model.corporate_actions import CorporateAction

SPLIT = CorporateAction(
    ca_id=CorporateActionId(UUID("019b76da-a802-7000-8000-000000000001")),
    instrument_id=InstrumentId(UUID("019b76da-a802-7000-8000-000000000002")),
    type=T.SPLIT,
    ex_date=date(2024, 6, 10),
    recorded_at=datetime(2026, 12, 22, tzinfo=UTC),
    batch_id="b",
    revision=1,
    ratio_numerator=2,
    ratio_denominator=1,
)


def dividend(amount: str, currency: Currency = INR, kind: T = T.CASH_DIVIDEND) -> CorporateAction:
    return replace(
        SPLIT,
        type=kind,
        ratio_numerator=None,
        ratio_denominator=None,
        cash_amount=Money(amount, currency),
    )


@pytest.mark.parametrize(
    ("kind", "after", "before", "factor"),
    [
        (T.SPLIT, 2, 1, Fraction(1, 2)),
        (T.SPLIT, 3, 2, Fraction(2, 3)),
        (T.REVERSE_SPLIT, 1, 10, Fraction(10)),
        (T.BONUS, 2, 1, Fraction(1, 2)),  # one new share for each share held
        (T.STOCK_DIVIDEND, 21, 20, Fraction(20, 21)),  # five percent
    ],
)
def test_split_factors(kind: T, after: int, before: int, factor: Fraction) -> None:
    action = replace(SPLIT, type=kind, ratio_numerator=after, ratio_denominator=before)
    assert split_factor(action) == factor


def test_a_bonus_stated_as_one_to_one_is_refused() -> None:
    """Taken literally it would leave the price alone, although the shares double."""
    action = replace(SPLIT, type=T.BONUS, ratio_numerator=1, ratio_denominator=1)
    with pytest.raises(DataValidationError) as caught:
        split_factor(action)
    assert caught.value.details["reason"] == "ratio_adds_nothing"


def test_dividend_factors() -> None:
    assert dividend_factor(dividend("2"), Decimal(100), "INR") == Fraction(98, 100)
    special = dividend("99.99", kind=T.SPECIAL_DIVIDEND)
    assert dividend_factor(special, Decimal(100), "INR") == Fraction(1, 10_000)


@pytest.mark.parametrize(
    ("action", "reason"),
    [
        (dividend("100"), "dividend_too_large"),
        (dividend("101"), "dividend_too_large"),
        (dividend("1", USD), "other_currency"),
        (dividend("1", kind=T.RETURN_OF_CAPITAL), "not_a_dividend"),
        (SPLIT, "not_a_dividend"),
    ],
)
def test_dividends_that_give_no_factor(action: CorporateAction, reason: str) -> None:
    with pytest.raises(DataValidationError) as caught:
        dividend_factor(action, Decimal(100), "INR")
    assert caught.value.details["reason"] == reason


def test_a_dividend_is_no_split() -> None:
    with pytest.raises(DataValidationError) as caught:
        split_factor(dividend("1"))
    assert caught.value.details["reason"] == "not_a_split"
