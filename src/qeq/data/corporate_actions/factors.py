"""The exact price factor of one corporate action (P2-I11, P2-I13; P2-D17, DATA §8).

QEQ states a ratio as shares **after** to shares **before**: a split of one share into two is
2:1, and so is a bonus of one new share for each share held. A price before the ex-date is
multiplied by the factor. Factors are exact fractions; nothing is rounded here.
"""

from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
from typing import Final

from qeq.core.enums import CorporateActionType
from qeq.core.errors import DataValidationError
from qeq.data.model.corporate_actions import CorporateAction

__all__ = ["DIVIDEND_TYPES", "SPLIT_TYPES", "dividend_factor", "split_factor"]

_T = CorporateActionType
#: Only the number of shares changes.
SPLIT_TYPES: Final = frozenset({_T.SPLIT, _T.REVERSE_SPLIT, _T.BONUS, _T.STOCK_DIVIDEND})
#: Cash leaves the company.
DIVIDEND_TYPES: Final = frozenset({_T.CASH_DIVIDEND, _T.SPECIAL_DIVIDEND})
_MORE_SHARES: Final = frozenset({_T.SPLIT, _T.BONUS, _T.STOCK_DIVIDEND})


def _refuse(action: CorporateAction, message: str, reason: str) -> DataValidationError:
    return DataValidationError(
        f"{action.type.value} of {action.ex_date.isoformat()}: {message}",
        details={"reason": reason, "ca_id": str(action.ca_id)},
    )


def split_factor(action: CorporateAction) -> Fraction:
    """Shares before over shares after."""
    after, before = action.ratio_numerator, action.ratio_denominator
    if action.type not in SPLIT_TYPES or after is None or before is None:
        raise _refuse(action, "it does not only change the number of shares", "not_a_split")
    if action.type in _MORE_SHARES and after <= before:
        # "1:1" is how a bonus of one new share per share is announced; here it would mean
        # that nothing happens.
        raise _refuse(action, f"the ratio {after}:{before} adds no shares", "ratio_adds_nothing")
    return Fraction(before, after)


def dividend_factor(action: CorporateAction, previous_close: Decimal, currency: str) -> Fraction:
    """``(P - D) / P`` for the last close ``P`` before the ex-date and the gross dividend."""
    cash = action.cash_amount
    if action.type not in DIVIDEND_TYPES or cash is None:
        raise _refuse(action, "it is no cash dividend", "not_a_dividend")
    if cash.currency.code != currency:
        raise _refuse(
            action, f"paid in {cash.currency.code}, prices in {currency}", "other_currency"
        )
    if cash.amount >= previous_close:
        raise _refuse(action, "not smaller than the previous close", "dividend_too_large")
    return 1 - Fraction(cash.amount) / Fraction(previous_close)
