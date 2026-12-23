"""Raw panels and corporate actions built directly, for the adjustment tests (P2-I13)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

import numpy as np
from synthetic_market import ALPHA

from qeq.core.enums import AvailabilityClass, CorporateActionType
from qeq.core.ids import CorporateActionId, InstrumentId
from qeq.core.money import Money, builtin_currency
from qeq.data.model.corporate_actions import CashBasis, CorporateAction
from qeq.data.pit.panel import SCALE, BarPanel, Cell

NOW = datetime(2026, 12, 22, tzinfo=UTC)


def words(values: Sequence[Decimal | None]) -> Any:
    """One listing's numbers as the panel holds them."""
    made = np.zeros((1, len(values), 2), np.int64)
    for column, value in enumerate(values):
        if value is not None:
            made[0, column, 0] = int(value.scaleb(SCALE))
    return made


def panel(
    days: Sequence[date],
    close: Sequence[Decimal | None],
    volume: Sequence[Decimal] | None = None,
    status: Mapping[int, Cell] | None = None,
    currency: str = "INR",
) -> BarPanel:
    """Bars of ALPHA. A close of ``None`` is a gap, by default without an observation."""
    volumes = volume or [Decimal(1000)] * len(days)
    codes = np.zeros((1, len(days)), np.int8)
    for column, value in enumerate(close):
        if value is None:
            codes[0, column] = (status or {}).get(column, Cell.NO_OBSERVATION)
    present = codes == Cell.PRESENT
    held: list[Decimal | None] = [
        v if c is not None else None for v, c in zip(volumes, close, strict=True)
    ]
    return BarPanel(
        dataset_id="syn-bars",
        snapshot_id=None,
        as_of=NOW,
        listings=(ALPHA.listing_id,),
        days=tuple(days),
        currencies=(currency,),
        status=codes,
        availability=np.where(present, 2, -1).astype(np.int8),
        words={"close": words(close), "volume": words(held)},
        present={"close": present.copy(), "volume": present.copy()},
    )


def action(number: int, kind: str, ex_date: date, **terms: Any) -> CorporateAction:
    amount, currency = terms.get("cash"), terms.get("currency", "INR")
    basis, new = terms.get("cash_basis"), terms.get("new")
    return CorporateAction(
        ca_id=CorporateActionId(UUID(f"019b76da-a802-7000-8000-{number + 1:012x}")),
        instrument_id=ALPHA.instrument_id,
        type=CorporateActionType(kind),
        ex_date=ex_date,
        recorded_at=NOW,
        batch_id="b-1",
        revision=1,
        ratio_numerator=terms.get("after"),
        ratio_denominator=terms.get("before"),
        cash_amount=None if amount is None else Money(str(amount), builtin_currency(currency)),
        cash_basis=None if basis is None else CashBasis(basis),
        new_instrument_id=None if new is None else InstrumentId(new),
        available_at=NOW,
        availability_class=AvailabilityClass.MODELLED,
        availability_rule="receipt/1",
    )
