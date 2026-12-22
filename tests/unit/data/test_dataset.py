"""Dataset records, materiality and availability rules (P2-I05; P2-D11, P2-D12, P2-D15)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import synthetic_datasets as syn

from qeq.core.enums import AssetClass, RevisionBasis
from qeq.core.errors import DataValidationError, DomainValidationError, NotFoundError
from qeq.core.time import SessionDate
from qeq.data.calendars import VersionedCalendar
from qeq.data.calendars.seeds import compile_seed, parse_seed
from qeq.data.ingest.availability import available_at
from qeq.data.model.dataset import (
    AvailabilityRule,
    AvailabilityTerm,
    DatasetSubject,
    Delisted,
    material_changes,
)
from qeq.schema_catalog import instances

VENUES = Path(__file__).resolve().parents[3] / "configs" / "venues"
SOURCE = "https://example.org/times"


def calendar(name: str) -> VersionedCalendar:
    seed, digest = parse_seed((VENUES / f"{name}.json").read_bytes())
    made = compile_seed(seed, digest, "x")
    return VersionedCalendar(made.version, [k[-1].record for k in made.days.values()])


def _of(name: str, index: int = 0) -> Any:
    return instances()[(f"qeq.data.{name}", 1)][index]


@pytest.mark.parametrize(
    ("record", "change", "reason"),
    [
        (syn.field("open"), {"name": "Open"}, "invalid_name"),
        (syn.field("open"), {"basis": "raw"}, "invalid_member"),
        (syn.field("open"), {"scale": Decimal(0)}, "invalid_scale"),
        (syn.field("open"), {"scale": 1.0}, "invalid_scale"),
        (syn.field("open"), {"source": " x"}, "invalid_text"),
        (syn.declaration(), {"frequency": "1min"}, "not_daily"),
        (syn.declaration(), {"version": 0}, "invalid_version"),
        (syn.declaration(), {"venues": ()}, "not_unique"),
        (syn.declaration(), {"declared": (syn.field("open"), syn.field("open"))}, "not_unique"),
        (syn.declaration(), {"asset_classes": ("equity",)}, "invalid_member"),
        (syn.declaration(), {"contemporaneity_sessions": 0}, "invalid_window"),
        (syn.declaration(), {"rejection_threshold": Decimal(1)}, "invalid_threshold"),
        (syn.declaration(), {"claim": ""}, "invalid_text"),
        (syn.COVERAGE, {"last_session": date(2014, 1, 1)}, "invalid_range"),
        (syn.COVERAGE, {"first_session": "2015"}, "not_date"),
        (_of("dataset_assessment"), {"dataset_id": "other"}, "other_dataset"),
        (_of("approval_decision"), {"dataset_id": "other"}, "other_dataset"),
        (_of("approval_decision"), {"register_entry": "yes"}, "no_reference"),
        (_of("approval_decision"), {"decided_on": None}, "not_date"),
        (_of("approval_decision"), {"assessment_hash": "x"}, "invalid_hash"),
    ],
)
def test_records_check_themselves(record: Any, change: dict[str, Any], reason: str) -> None:
    with pytest.raises(DomainValidationError) as caught:
        replace(record, **change)
    assert caught.value.details["reason"] == reason


@pytest.mark.parametrize(
    ("term", "reason"),
    [
        ((None, "20:00", 0, None), "no_publication"),
        ((None, None, 1, None), "no_publication"),
        (("17:30", None, 0, None), "no_source"),
        ((None, None, 0, SOURCE), "no_source"),
        (("5pm", None, 0, SOURCE), "invalid_clock"),
        (("17:30", None, 8, SOURCE), "invalid_days"),
    ],
)
def test_a_term_states_either_documented_times_or_none(term: tuple[Any, ...], reason: str) -> None:
    with pytest.raises(DomainValidationError) as caught:
        AvailabilityTerm(date(2015, 1, 1), None, *term)
    assert caught.value.details["reason"] == reason


def test_a_rule_has_terms_without_gaps() -> None:
    with pytest.raises(DomainValidationError):
        AvailabilityRule("x/1", ())
    term = syn.rule().terms[0]
    with pytest.raises(DomainValidationError, match="without gap"):
        AvailabilityRule("x/1", (term, term))


SUBJECT: DatasetSubject = _of("dataset_assessment").subject


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"provider": "other"}, "provider"),
        ({"product": "Other"}, "product"),
        ({"delivery": "network"}, "delivery"),
        ({"declaration_hash": "9" * 64}, "declaration_hash"),
        ({"mapping": "syn/2"}, "mapping"),
        ({"availability_rule": "syn-eod/2"}, "availability_rule"),
        ({"availability_rule_hash": "9" * 64}, "availability_rule_hash"),
        ({"revision_basis": RevisionBasis.VINTAGED}, "revision_basis"),
        ({"licence": "changed"}, "licence"),
    ],
)
def test_each_change_of_the_terms_is_material(change: dict[str, Any], expected: str) -> None:
    assert material_changes(SUBJECT, replace(SUBJECT, **change)) == (expected,)


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ({}, {"venues": ("XNSE", "XBOM")}, ("coverage.venues",)),
        ({}, {"asset_classes": (AssetClass.ETF,)}, ("coverage.asset_classes",)),
        ({}, {"first_session": date(2014, 12, 31)}, ("coverage.first_session",)),
        ({}, {"delisted": Delisted.EXCLUDED}, ("coverage.delisted",)),
        ({"last_session": date(2020, 1, 1)}, {"last_session": None}, ("coverage.last_session",)),
        (
            {"last_session": date(2020, 1, 1)},
            {"last_session": date(2020, 1, 2)},
            ("coverage.last_session",),
        ),
        # Less than what was approved needs no new approval.
        ({}, {"first_session": date(2016, 1, 1)}, ()),
        ({"venues": ("XNSE", "XBOM")}, {"venues": ("XBOM",)}, ()),
        ({}, {"last_session": date(2020, 1, 1)}, ()),
    ],
)
def test_wider_coverage_is_material(
    old: dict[str, Any], new: dict[str, Any], expected: tuple[str, ...]
) -> None:
    approved = replace(SUBJECT, coverage=replace(SUBJECT.coverage, **old))
    current = replace(SUBJECT, coverage=replace(SUBJECT.coverage, **new))
    assert material_changes(approved, current) == expected


def _at(rule: AvailabilityRule, name: str, day: str) -> datetime:
    return available_at(rule, SessionDate.from_iso(day), calendar(name))


def test_the_correction_window_counts_and_follows_the_clock_change() -> None:
    """20:00 in New York is 01:00 UTC in winter and 00:00 UTC in summer."""
    rule = syn.rule()
    assert _at(rule, "xnys", "2026-03-06") == datetime(2026, 3, 7, 1, 0, tzinfo=UTC)
    assert _at(rule, "xnys", "2026-03-09") == datetime(2026, 3, 10, 0, 0, tzinfo=UTC)
    # A half day changes nothing: the provider's times are clock times.
    assert _at(rule, "xnys", "2026-11-27") == datetime(2026, 11, 28, 1, 0, tzinfo=UTC)


def test_without_a_document_it_is_the_next_open() -> None:
    rule = syn.rule(published=None, corrected=None)
    # Friday to Monday; and over the special Saturday session of 2 March 2024.
    assert _at(rule, "xnse", "2024-03-15") == datetime(2024, 3, 18, 3, 45, tzinfo=UTC)
    assert _at(rule, "xnse", "2024-03-01") == datetime(2024, 3, 2, 3, 45, tzinfo=UTC)
    with pytest.raises(NotFoundError):
        _at(rule, "xnse", "2027-12-31")  # the next session is not covered


def test_never_sooner_than_half_an_hour_after_the_close() -> None:
    early = syn.rule(published="16:05", corrected=None)
    assert _at(early, "xnys", "2026-03-06") == datetime(2026, 3, 6, 21, 30, tzinfo=UTC)
    # NSE since 7 December 2026: the auction ends at 15:40, so 16:10 India time.
    at_close = syn.rule(published="15:45", corrected=None)
    assert _at(at_close, "xnse", "2026-12-07") == datetime(2026, 12, 7, 10, 40, tzinfo=UTC)
    assert _at(at_close, "xnse", "2026-07-31") == datetime(2026, 7, 31, 10, 30, tzinfo=UTC)


def test_the_term_in_force_on_the_day_counts() -> None:
    first = AvailabilityTerm(date(2015, 1, 1), date(2026, 3, 9), "18:00", None, 0, SOURCE)
    second = AvailabilityTerm(date(2026, 3, 9), None, "06:00", "07:00", 1, SOURCE)
    rule = AvailabilityRule("syn-two/1", (first, second))
    assert _at(rule, "xnys", "2026-03-06") == datetime(2026, 3, 6, 23, 0, tzinfo=UTC)
    assert _at(rule, "xnys", "2026-03-09") == datetime(2026, 3, 10, 11, 0, tzinfo=UTC)
    late = AvailabilityRule("syn-late/1", (second,))
    with pytest.raises(DataValidationError, match="no term"):
        _at(late, "xnys", "2026-03-06")
