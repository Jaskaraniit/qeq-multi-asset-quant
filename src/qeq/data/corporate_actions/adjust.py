"""Adjusted price series by a named method (P2-I13; P2-D17, DATA §8).

An adjusted value is never stored. It is calculated from raw bars and the corporate actions
known at the panel's ``as_of``, by a method that the caller must name. All factors are exact
fractions, and a price is rounded once, when it becomes a ``float64``.

Prices are stated in the shares of the **base day**: the last day of the panel whose values
were public. An action counts if its ex-date lies after the first day of the panel and not
after the base day. A later action is visible, but no session of the panel trades after it.

None of the methods says what a holder earned. ``adj_split_dividend`` equals one special
policy, reinvesting the gross dividend at a price at which nobody can trade.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from fractions import Fraction
from typing import Final

import numpy as np

from qeq.core.analytics import Float64Array, ratio_to_float64
from qeq.core.enums import CorporateActionType
from qeq.core.errors import DataValidationError, NotFoundError
from qeq.core.ids import CorporateActionId, ListingId
from qeq.data.corporate_actions.factors import DIVIDEND_TYPES, SPLIT_TYPES, split_factor
from qeq.data.model.bar_table import PRICES
from qeq.data.model.corporate_actions import CashBasis, CorporateAction
from qeq.data.pit.panel import BarPanel, Cell, Status

__all__ = [
    "ADJ_NONE",
    "ADJ_SPLIT",
    "ADJ_SPLIT_DIVIDEND",
    "METHODS",
    "AdjustedPanel",
    "AdjustmentFactor",
    "AdjustmentMethod",
    "adjust",
]

_T = CorporateActionType


@dataclass(frozen=True, slots=True)
class AdjustmentMethod:
    """A named version of a formula. A changed formula is a new version."""

    name: str
    version: int
    #: What the numbers are, for tables and charts.
    label: str
    applied: frozenset[CorporateActionType]
    #: Actions whose effect on a price the method cannot state. It stops at them.
    refused: frozenset[CorporateActionType]

    def __str__(self) -> str:
        return f"{self.name}/{self.version}"


#: They change both the shares and what a share stands for.
_COMPLEX: Final = frozenset({_T.RIGHTS, _T.SPIN_OFF, _T.MERGER_CASH, _T.MERGER_STOCK})

ADJ_NONE: Final = AdjustmentMethod("adj_none", 1, "Raw price", frozenset(), frozenset())
ADJ_SPLIT: Final = AdjustmentMethod("adj_split", 1, "Split-adjusted price", SPLIT_TYPES, _COMPLEX)
ADJ_SPLIT_DIVIDEND: Final = AdjustmentMethod(
    "adj_split_dividend",
    1,
    "Split- and dividend-adjusted price",
    SPLIT_TYPES | DIVIDEND_TYPES,
    _COMPLEX | {_T.RETURN_OF_CAPITAL},
)
METHODS: Final = {str(m): m for m in (ADJ_NONE, ADJ_SPLIT, ADJ_SPLIT_DIVIDEND)}


@dataclass(frozen=True, slots=True)
class AdjustmentFactor:
    """The joint effect of all actions of one listing with one ex-date."""

    ex_date: date
    actions: tuple[CorporateActionId, ...]
    #: Prices before the ex-date are multiplied by this ...
    price: Fraction
    #: ... and volumes by this.
    volume: Fraction


@dataclass(frozen=True, eq=False)
class AdjustedPanel:
    """Adjusted bars. Not a :class:`BarPanel`: nothing that expects raw prices takes it."""

    method: AdjustmentMethod
    dataset_id: str
    snapshot_id: str | None
    as_of: datetime
    listings: tuple[ListingId, ...]
    days: tuple[date, ...]
    currencies: tuple[str | None, ...]
    #: For each listing the day whose shares the prices are stated in.
    base_days: tuple[date | None, ...]
    #: For each listing, by ex-date.
    factors: tuple[tuple[AdjustmentFactor, ...], ...]
    status: Status
    _raw: BarPanel

    def _factor(self, field: str, listing: int, day: int) -> Fraction:
        product = Fraction(1)
        if field in (*PRICES, "vwap", "volume"):
            for factor in self.factors[listing]:
                if self.days[day] < factor.ex_date:
                    product *= factor.volume if field == "volume" else factor.price
        return product

    def exact(self, field: str, listing: int, day: int) -> Fraction:
        """The adjusted number before any rounding."""
        raw = Fraction(self._raw.exact(field, listing, day))
        return raw * self._factor(field, listing, day)

    def cells(self, field: str) -> tuple[Float64Array, Status]:
        """Values as ``float64``, NaN where there is none, and the status of every cell."""
        values = self._raw.cells(field)[0].copy()
        present = self._raw.has(field)
        for row, factors in enumerate(self.factors):
            if not factors:
                continue
            last = max(factor.ex_date for factor in factors)
            for column in np.flatnonzero(present[row]).tolist():
                if self.days[column] < last:
                    values[row, column] = ratio_to_float64(
                        self.exact(field, row, column), purpose="adjusted_price"
                    )
        values.setflags(write=False)
        return values, self.status


def _refuse(message: str, reason: str, listing: ListingId, day: date) -> DataValidationError:
    return DataValidationError(
        f"{listing} on {day.isoformat()}: {message}",
        details={"reason": reason, "listing_id": str(listing), "day": day.isoformat()},
    )


def _previous_close(panel: BarPanel, row: int, ex_date: date) -> Decimal | None:
    """The close of the last session before ``ex_date``, or ``None`` if the listing has no
    bar at all before it. Raises if that very session has none: an older close would give
    another factor without saying so."""
    before = [c for c, day in enumerate(panel.days) if day < ex_date]
    if not (panel.status[row, before] == Cell.PRESENT).any():
        return None
    for column in reversed(before):
        if panel.status[row, column] != Cell.NOT_A_SESSION:
            break
    try:
        return panel.exact("close", row, column)
    except NotFoundError as error:
        raise _refuse(
            f"the close before the ex-date is missing ({error.message})",
            "no_previous_close",
            panel.listings[row],
            ex_date,
        ) from None


def _dividend(
    panel: BarPanel, row: int, day: date, actions: Sequence[CorporateAction], split: Fraction
) -> Fraction:
    """``(P - D) / P`` for all cash with one ex-date, in shares before a split of that day."""
    paid = [a for a in actions if a.type in DIVIDEND_TYPES]
    if not paid:
        return Fraction(1)
    listing, currency = panel.listings[row], panel.currencies[row]
    total = Fraction(0)
    for action in paid:
        cash = action.cash_amount
        if cash is None or cash.currency.code != currency:
            code = None if cash is None else cash.currency.code
            raise _refuse(
                f"dividend in {code}, prices in {currency}", "other_currency", listing, day
            )
        amount = Fraction(cash.amount)
        if any(a.type in SPLIT_TYPES for a in actions):
            if action.cash_basis is None:
                raise _refuse(
                    "a split and a dividend share the ex-date, and the shares that the "
                    "dividend refers to are not stated",
                    "no_cash_basis",
                    listing,
                    day,
                )
            if action.cash_basis is CashBasis.POST_SPLIT:
                amount /= split  # what one old share receives
        total += amount
    close = _previous_close(panel, row, day)
    if close is None:
        return Fraction(1)
    if total >= Fraction(close):
        raise _refuse(
            "the dividend is not smaller than the previous close",
            "dividend_too_large",
            listing,
            day,
        )
    return 1 - total / Fraction(close)


def _factors(
    panel: BarPanel,
    row: int,
    base: date | None,
    actions: Sequence[CorporateAction],
    method: AdjustmentMethod,
) -> tuple[AdjustmentFactor, ...]:
    groups: dict[date, list[CorporateAction]] = {}
    for action in actions:
        if base is not None and panel.days[0] < action.ex_date <= base:
            groups.setdefault(action.ex_date, []).append(action)
    found = []
    for day, group in sorted(groups.items()):
        for action in group:
            if action.type in method.refused:
                raise _refuse(
                    f"{method} cannot state the effect of a {action.type.value} ({action.ca_id})",
                    "unsupported_action",
                    panel.listings[row],
                    day,
                )
        applied = sorted((a for a in group if a.type in method.applied), key=lambda a: a.ca_id)
        if not applied:
            continue
        split = Fraction(1)
        for action in applied:
            if action.type in SPLIT_TYPES:
                split *= split_factor(action)
        cash = _dividend(panel, row, day, applied, split)
        found.append(
            AdjustmentFactor(day, tuple(a.ca_id for a in applied), split * cash, 1 / split)
        )
    return tuple(found)


def adjust(
    panel: BarPanel,
    actions: Mapping[ListingId, Sequence[CorporateAction]],
    *,
    method: AdjustmentMethod,
) -> AdjustedPanel:
    """``panel`` adjusted by ``method``. ``actions`` are those known at the panel's
    ``as_of``. The derivation is complete or refused; no listing is left out silently."""
    given: object = panel
    if not isinstance(given, BarPanel):
        raise DataValidationError(
            "only raw bars can be adjusted",
            details={"reason": "not_raw", "type": type(given).__name__},
        )
    bases: list[date | None] = []
    factors = []
    for row, listing in enumerate(panel.listings):
        public = np.flatnonzero(panel.status[row] != Cell.NOT_YET_AVAILABLE)
        base = panel.days[int(public[-1])] if len(public) else None
        bases.append(base)
        factors.append(_factors(panel, row, base, actions.get(listing, ()), method))
    return AdjustedPanel(
        method,
        panel.dataset_id,
        panel.snapshot_id,
        panel.as_of,
        panel.listings,
        panel.days,
        panel.currencies,
        tuple(bases),
        tuple(factors),
        panel.status,
        panel,
    )
