"""What validation found: findings, rejected rows, issues, reports (P2-I09; P2-D16)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Final

from qeq.core.ids import ListingId
from qeq.core.serialization import SchemaRegistry
from qeq.data.model._codec import register_record
from qeq.data.model._common import fail
from qeq.data.model.knowledge import rule_id
from qeq.data.model.reference import slug

__all__ = [
    "ISSUE_SCHEMA",
    "REJECTION_SCHEMA",
    "REPORT_SCHEMA",
    "BatchReport",
    "Finding",
    "QualityIssue",
    "RowRejection",
    "Severity",
    "register_quality_types",
]

_RULE: Final = re.compile(r"[NV]\d\d/[1-9]\d{0,2}", re.ASCII)


class Severity(StrEnum):
    BLOCKING = "blocking"
    WARNING = "warning"
    INFO = "info"


@dataclass(frozen=True, slots=True, order=True)
class Finding:
    """One rule, with its version, and why it was not met."""

    rule: str
    reason: str

    def __post_init__(self) -> None:
        rule: object = self.rule
        if not isinstance(rule, str) or not _RULE.fullmatch(rule):
            raise fail("finding.rule", "a rule and its version, such as V02/1", "invalid_rule")
        if not self.reason:
            raise fail("finding.reason", "a reason", "no_reason")


def _attempt(value: object, path: str) -> None:
    if type(value) is not int or value < 1:
        raise fail(path, "an int of at least 1", "invalid_number")


@dataclass(frozen=True, slots=True)
class RowRejection:
    """A row that was not stored, with its text and every rule it broke."""

    batch_id: str
    #: Which run of the batch.
    attempt: int
    record: int
    raw: str
    findings: tuple[Finding, ...]
    #: As far as they could be found out.
    listing_id: ListingId | None
    session_date: date | None

    def __post_init__(self) -> None:
        _attempt(self.attempt, "rejection.attempt")
        _attempt(self.record, "rejection.record")
        if not self.findings:
            raise fail("rejection.findings", "at least one finding", "no_finding")


@dataclass(frozen=True, slots=True)
class QualityIssue:
    """Something to look at. It changes no value and stores nothing by itself."""

    dataset_id: str
    finding: Finding
    severity: Severity
    venue: str | None
    listing_id: ListingId | None
    session_date: date | None

    def __post_init__(self) -> None:
        slug(self.dataset_id, "issue.dataset_id")
        if not isinstance(self.severity, Severity):
            raise fail("issue.severity", "a Severity", "invalid_severity")


@dataclass(frozen=True, slots=True)
class BatchReport:
    """The counts of one run of a batch: ``records == accepted + rejected``."""

    batch_id: str
    attempt: int
    rule_set: str
    #: Calendar versions that decided which days are sessions.
    calendars: tuple[str, ...]
    records: int
    accepted: int
    rejected: int
    #: Why the whole batch was set aside, or ``None``.
    quarantined: str | None

    def __post_init__(self) -> None:
        _attempt(self.attempt, "report.attempt")
        rule_id(self.rule_set, "report.rule_set")
        counts = (self.records, self.accepted, self.rejected)
        if any(type(n) is not int or n < 0 for n in counts):
            raise fail("report.records", "counts are ints of at least 0", "invalid_number")
        if self.records != self.accepted + self.rejected:
            raise fail("report.records", "accepted plus rejected equals input", "lost_record")


REJECTION_SCHEMA: Final = "qeq.data.row_rejection"
ISSUE_SCHEMA: Final = "qeq.data.quality_issue"
REPORT_SCHEMA: Final = "qeq.data.batch_report"


def register_quality_types(registry: SchemaRegistry) -> None:
    register_record(registry, REJECTION_SCHEMA, 1, RowRejection)
    register_record(registry, ISSUE_SCHEMA, 1, QualityIssue)
    register_record(registry, REPORT_SCHEMA, 1, BatchReport)
