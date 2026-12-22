"""The bar table: exact values, row rules, and the logical hash (P2-I07; P2-D03, P2-D10)."""

from __future__ import annotations

import random
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from typing import Any

import pytest
import synthetic_bars as syn
from hypothesis import given
from hypothesis import strategies as st

from qeq.core.enums import AvailabilityClass
from qeq.core.errors import DataIntegrityError, DataValidationError, DomainValidationError
from qeq.data.model.bar_table import (
    BAR_TABLE,
    BarTable,
    Cause,
    RowStatus,
    canonical_row,
    logical_hash,
)

DAY = date(2024, 3, 1)
exact = st.decimals(-(10**28), 10**28, places=9, allow_nan=False)


@given(st.lists(exact, min_size=1, max_size=20))
def test_nine_decimals_come_back_exactly(values: list[Decimal]) -> None:
    rows = [syn.bar(1, DAY + timedelta(days=i), volume=v, turnover=v) for i, v in enumerate(values)]
    assert [r.volume for r in BarTable.from_rows(rows).rows()] == values


def test_rows_come_back_equal() -> None:
    row = syn.bar(1, DAY, vwap=Decimal("101.4"))
    unknown = syn.bar(
        2,
        DAY,
        available_at=None,
        availability_class=AvailabilityClass.UNKNOWN,
        availability_rule=None,
    )
    rows = [row, syn.withdrawn(row), unknown]
    assert BarTable.from_rows(rows).rows() == rows
    assert len(BarTable.concat([])) == 0


@pytest.mark.parametrize(
    "value", [Decimal("0.0000000001"), Decimal("1e30"), Decimal("NaN"), 1.5, 3]
)
def test_what_does_not_fit_is_refused_not_rounded(value: Any) -> None:
    with pytest.raises(DataValidationError):
        BarTable.from_rows([syn.bar(1, DAY, volume=value)])


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"close": None}, "missing_values"),
        ({"cause": Cause.WITHDRAWAL, "revision": 1}, "missing_values"),
        ({"status": RowStatus.WITHDRAWN}, "withdrawn_values"),
        ({"revision": -1}, "revision_cause"),
        ({"revision": 1}, "revision_cause"),
        ({"cause": Cause.PROVIDER_CORRECTION}, "revision_cause"),
        ({"available_at": None}, "missing_available_at"),
        ({"availability_class": AvailabilityClass.UNKNOWN}, "unexpected_available_at"),
        ({"available_at": datetime(2024, 3, 1, 9, tzinfo=UTC)}, "available_before_event"),
        (
            {
                "availability_class": AvailabilityClass.OBSERVED,
                "available_at": syn.RECORDED + timedelta(seconds=1),
                "availability_rule": None,
            },
            "observed_after_recorded",
        ),
    ],
)
def test_rows_that_break_a_rule_are_refused(change: dict[str, Any], reason: str) -> None:
    with pytest.raises((DataValidationError, DomainValidationError)) as caught:
        BarTable.from_rows([replace(syn.bar(1, DAY), **change)])
    assert caught.value.details["reason"] == reason


def test_other_columns_are_an_error() -> None:
    with pytest.raises(DataIntegrityError, match="other columns"):
        BarTable(syn.table().arrow.drop_columns(["vwap"]))


def test_a_repeated_identity_is_an_error() -> None:
    row = syn.bar(1, DAY)
    with pytest.raises(DataIntegrityError) as caught:
        BarTable.from_rows([row, replace(row, close=Decimal("1.5"))]).require_unique()
    assert caught.value.details["day"] == "2024-03-01"


def test_the_hash_uses_the_canonical_encoding() -> None:
    row = syn.bar(1, DAY, turnover=Decimal("5.5"), quality_flags=3)
    unknown = syn.bar(
        2,
        DAY,
        available_at=None,
        availability_class=AvailabilityClass.UNKNOWN,
        availability_rule=None,
        event_time=datetime(2024, 3, 1, 10, 0, 0, 123, tzinfo=UTC),
    )
    table = BarTable.from_rows([unknown, syn.withdrawn(row), row])
    lines = b"".join(canonical_row(r) + b"\n" for r in table.sorted().rows())
    assert logical_hash(table) == sha256(lines).hexdigest()


def test_the_hash_of_a_row_typed_by_hand() -> None:
    """Computed with coreutils ``sha256sum`` from a line typed by hand:

    ``{"availability_class":2,"availability_rule":"syn-eod/1","available_at":
    "2024-03-01T18:30:00.000000Z","cause":0,"close":"101.500000000","currency":"INR", ...}``
    """
    expected = "c63a9aa0a03e606f4452311b33fd2950a737bd0e5edc34ceb4af4570055f6f7b"
    assert logical_hash(BarTable.from_rows([syn.bar(1, DAY)])) == expected


def test_the_hash_ignores_order_and_lineage_but_no_value() -> None:
    rows = syn.table().rows()
    expected = logical_hash(BarTable.from_rows(rows))
    shuffled = list(rows)
    random.Random(7).shuffle(shuffled)  # noqa: S311 - a fixed order, not a secret
    moved = [
        replace(r, batch_id="b-" + "9" * 32, recorded_at=syn.RECORDED + timedelta(days=1))
        for r in shuffled
    ]
    assert logical_hash(BarTable.from_rows(moved)) == expected
    changes: list[dict[str, Any]] = [
        {"close": Decimal("100.99")},
        {"quality_flags": 1},
        {"available_at": rows[0].event_time + timedelta(hours=9)},
        {"availability_rule": "syn-eod/2"},
        {"currency": "USD"},
        {"turnover": Decimal(1)},
    ]
    for change in changes:
        assert logical_hash(BarTable.from_rows([replace(rows[0], **change), *rows[1:]])) != expected


def test_the_schema_has_no_float_column() -> None:
    assert not [f.name for f in BAR_TABLE if "float" in str(f.type) or "double" in str(f.type)]
