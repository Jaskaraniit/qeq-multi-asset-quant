"""The table of stored values: rows, days, columns and identities (P2-I15)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

import pyarrow as pa
import pytest
from pipeline import utc

from qeq.core.enums import AvailabilityClass
from qeq.core.errors import DataIntegrityError
from qeq.data.model.bar_table import Cause, RowStatus
from qeq.data.model.rates import StoredValue, ValueTable

FIRST = StoredValue(
    "s",
    date(2024, 6, 3),
    0,
    RowStatus.ACTIVE,
    Cause.FIRST,
    Decimal("83.25"),
    utc("2024-06-03T07:30:00"),
    utc("2024-06-03T08:00:00"),
    AvailabilityClass.MODELLED,
    "x/1",
    0,
    "b-1",
    utc("2026-12-22T09:00:00"),
)


def on(day: int, series: str = "s") -> StoredValue:
    added = timedelta(days=day - 3)
    return replace(
        FIRST,
        series_id=series,
        day=FIRST.day + added,
        event_time=FIRST.event_time + added,
        available_at=utc(f"2024-06-{day:02d}T08:00:00"),
    )


def test_rows_come_back_as_they_were_and_days_can_be_chosen() -> None:
    table = ValueTable.from_rows([on(5), on(3), on(4, "t")])
    assert table.sorted().rows() == [on(3), on(5), on(4, "t")]
    assert table.on_days([date(2024, 6, 3), date(2024, 6, 4)]).rows() == [on(3), on(4, "t")]
    assert table.between(date(2024, 6, 4), date(2024, 6, 5)).rows() == [on(5), on(4, "t")]
    assert table.of_series("t").rows() == [on(4, "t")]


def test_an_empty_table_is_a_table() -> None:
    empty = ValueTable.concat([])
    assert len(empty) == 0
    assert empty.require_unique() is empty


def test_other_columns_are_refused() -> None:
    with pytest.raises(DataIntegrityError) as caught:
        ValueTable(pa.table({"value": [1.5]}))
    assert caught.value.details["reason"] == "other_schema"


def test_a_repeated_identity_is_named() -> None:
    with pytest.raises(DataIntegrityError) as caught:
        ValueTable.from_rows([on(3), on(4), on(4)]).require_unique()
    assert caught.value.details["reason"] == "duplicate_row"
    assert caught.value.details["day"] == "2024-06-04"
