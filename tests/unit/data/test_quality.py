"""Findings, rejections, issues and reports check themselves (P2-I09)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from qeq.core.errors import DomainValidationError
from qeq.data.model.quality import Finding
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
