"""Commit records check themselves (P2-I10)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime
from typing import Any

import pytest

from qeq.core.errors import QeqError
from qeq.data.model.commit import Correction, Document, Scope
from qeq.schema_catalog import instances

PROVIDER, MANUAL = instances()[("qeq.data.batch_commit", 1)]
DAY = date(2024, 3, 1)


@pytest.mark.parametrize(
    "change",
    [
        {"correction": "provider"},
        {"document": Document("x", DAY)},
        {"rule_set": "blocking"},
        {"received_at": datetime(2024, 3, 1)},  # noqa: DTZ001 - the defect under test
    ],
)
def test_a_commit_checks_itself(change: dict[str, Any]) -> None:
    record: Any = PROVIDER
    with pytest.raises(QeqError):
        replace(record, **change)


def test_a_manual_commit_needs_a_document() -> None:
    record: Any = MANUAL
    assert record.correction is Correction.MANUAL
    with pytest.raises(QeqError):
        replace(record, document=None)


@pytest.mark.parametrize(
    ("reference", "published"), [("", DAY), (" ", DAY), (3, DAY), ("x", "2024-03-01")]
)
def test_a_document_has_a_reference_and_a_date(reference: Any, published: Any) -> None:
    with pytest.raises(QeqError):
        Document(reference, published)


@pytest.mark.parametrize(
    ("venue", "first", "last"),
    [("nse", DAY, DAY), ("XNSE", DAY, date(2024, 2, 1)), ("XNSE", "2024-03-01", DAY)],
)
def test_a_scope_is_a_venue_and_a_range(venue: str, first: Any, last: Any) -> None:
    with pytest.raises(QeqError):
        Scope(venue, first, last)


def test_a_scope_covers_its_ends() -> None:
    scope = Scope("XNSE", DAY, date(2024, 3, 4))
    assert scope.covers("XNSE", DAY)
    assert scope.covers("XNSE", date(2024, 3, 4))
    assert not scope.covers("XNSE", date(2024, 3, 5))
    assert not scope.covers("XNYS", DAY)
