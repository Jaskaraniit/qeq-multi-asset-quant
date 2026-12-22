"""Synthetic stored bars for tests (P2-I07)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from qeq.core.enums import AvailabilityClass
from qeq.core.ids import ListingId
from qeq.data.model.bar_table import BarTable, Cause, RowStatus, StoredBar

BATCH = "b-" + "0" * 32
RECORDED = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)


def listing(number: int) -> ListingId:
    return ListingId(UUID(f"019b76da-a800-7000-8000-{number:012x}"))


def bar(number: int, day: date, close: str = "101.50", **change: Any) -> StoredBar:
    """A bar of listing ``number``, known at 18:30 UTC, eight hours after the close."""
    closes = datetime.combine(day, time(10, 0), UTC)
    price = Decimal(close)
    made = StoredBar(
        listing_id=listing(number),
        session_date=day,
        revision=0,
        status=RowStatus.ACTIVE,
        cause=Cause.FIRST,
        currency="INR",
        open=price,
        high=price + 1,
        low=price - 1,
        close=price,
        volume=Decimal(1000),
        turnover=None,
        vwap=None,
        event_time=closes,
        available_at=closes + timedelta(hours=8, minutes=30),
        availability_class=AvailabilityClass.MODELLED,
        availability_rule="syn-eod/1",
        quality_flags=0,
        batch_id=BATCH,
        recorded_at=RECORDED,
    )
    return replace(made, **change)


def withdrawn(row: StoredBar, **change: Any) -> StoredBar:
    """The next revision of ``row``, saying that the provider no longer serves it."""
    empty = dict.fromkeys(("open", "high", "low", "close", "volume", "turnover", "vwap"))
    made = replace(
        row,
        revision=row.revision + 1,
        status=RowStatus.WITHDRAWN,
        cause=Cause.WITHDRAWAL,
        **empty,  # type: ignore[arg-type]
    )
    return replace(made, **change)


def days(count: int, start: date = date(2024, 3, 1)) -> list[date]:
    return [start + timedelta(days=n) for n in range(count)]


def table(listings: int = 3, count: int = 4, batch_id: str = BATCH) -> BarTable:
    return BarTable.from_rows(
        bar(number, day, f"{100 + number}.{index:02d}", batch_id=batch_id)
        for number in range(1, listings + 1)
        for index, day in enumerate(days(count))
    )
