"""Findings, rejections, issues and reports check themselves (P2-I09)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Any
from uuid import UUID

import pytest
from pipeline import MovingClock, memory_store, utc

from qeq.core.errors import DomainValidationError
from qeq.core.ids import ListingId
from qeq.data.model.quality import Finding
from qeq.data.validate import Validated
from qeq.schema_catalog import instances


@pytest.mark.parametrize(
    ("schema", "change", "reason"),
    [
        ("row_rejection", {"attempt": 0}, "invalid_number"),
        ("row_rejection", {"record": 0}, "invalid_number"),
        ("row_rejection", {"findings": ()}, "no_finding"),
        ("quality_issue", {"severity": "warning"}, "invalid_severity"),
        ("quality_issue", {"dataset_id": "A"}, "invalid_id"),
        ("batch_report", {"attempt": True}, "invalid_number"),
        ("batch_report", {"accepted": 3}, "lost_record"),
        ("batch_report", {"accepted": -1, "rejected": 4}, "invalid_number"),
        ("batch_report", {"rule_set": "blocking"}, "invalid_rule"),
    ],
)
def test_records_check_themselves(schema: str, change: dict[str, Any], reason: str) -> None:
    record: Any = instances()[(f"qeq.data.{schema}", 1)][0]
    with pytest.raises(DomainValidationError) as caught:
        replace(record, **change)
    assert caught.value.details["reason"] == reason


@pytest.mark.parametrize(("rule", "text"), [("V2/1", "x"), ("V02", "x"), (2, "x"), ("V02/1", "")])
def test_a_finding_names_a_rule_version_and_a_reason(rule: Any, text: str) -> None:
    with pytest.raises(DomainValidationError):
        Finding(rule, text)


def test_only_the_last_run_of_a_batch_says_which_days_were_refused() -> None:
    """A run that was repeated, for example with a corrected calendar, was replaced."""
    records = instances()
    report: Any = records[("qeq.data.batch_report", 1)][0]
    refused: Any = records[("qeq.data.row_rejection", 1)][0]
    listing = ListingId(UUID(int=0x019B76DA_A800_7000_8000_000000000001))
    first, second, day = replace(report, attempt=1), replace(report, attempt=2), date(2024, 6, 14)
    refused = replace(
        refused, batch_id=report.batch_id, attempt=1, listing_id=listing, session_date=day
    )
    store = memory_store(MovingClock(utc("2026-12-22T09:00:00")))
    with store.unit_of_work() as unit:
        unit.quality.add(Validated(first, (), (refused,), ()))
        assert unit.quality.rejected_days(listing, {report.batch_id}) == {day}
        assert unit.quality.rejected_days(listing, set()) == frozenset()
        unit.quality.add(Validated(second, (), (), ()))
        assert unit.quality.rejected_days(listing, {report.batch_id}) == frozenset()
