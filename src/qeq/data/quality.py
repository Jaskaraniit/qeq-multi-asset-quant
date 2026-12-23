"""Stored reports, rejected rows and issues (P2-I09; P2-D16)."""

from __future__ import annotations

from collections.abc import Container, Iterable
from datetime import date
from hashlib import sha256
from typing import Final

from qeq.core.ids import ListingId
from qeq.core.serialization import canonical_bytes
from qeq.data.facts import FactKind, FactStore
from qeq.data.model.quality import (
    ISSUE_SCHEMA,
    REJECTION_SCHEMA,
    REPORT_SCHEMA,
    BatchReport,
    QualityIssue,
    RowRejection,
)
from qeq.data.validate.run import Validated

__all__ = ["QUALITY_KINDS", "Quality"]


def _issue_id(issue: QualityIssue) -> str:
    """The same issue found again is the same issue."""
    text = canonical_bytes(
        [
            issue.dataset_id,
            issue.finding.rule,
            issue.finding.reason,
            issue.severity,
            issue.venue,
            None if issue.listing_id is None else str(issue.listing_id),
            issue.session_date,
        ]
    )
    return sha256(text).hexdigest()


REPORT: Final = FactKind[BatchReport](
    table="batch_report",
    schema=REPORT_SCHEMA,
    version=1,
    record_type=BatchReport,
    columns=lambda r: {
        "batch_id": r.batch_id,
        "attempt": r.attempt,
        "records": r.records,
        "accepted": r.accepted,
        "rejected": r.rejected,
        "quarantined": r.quarantined is not None,
    },
    key=("batch_id", "attempt"),
)
REJECTION: Final = FactKind[RowRejection](
    table="row_rejection",
    schema=REJECTION_SCHEMA,
    version=1,
    record_type=RowRejection,
    columns=lambda r: {
        "batch_id": r.batch_id,
        "attempt": r.attempt,
        "record": r.record,
        "listing_id": None if r.listing_id is None else r.listing_id.value,
        "session_date": r.session_date,
    },
    key=("batch_id", "attempt", "record"),
)
ISSUE: Final = FactKind[QualityIssue](
    table="quality_issue",
    schema=ISSUE_SCHEMA,
    version=1,
    record_type=QualityIssue,
    columns=lambda r: {
        "issue_id": _issue_id(r),
        "dataset_id": r.dataset_id,
        "rule": r.finding.rule,
        "severity": r.severity.value,
        "listing_id": None if r.listing_id is None else r.listing_id.value,
        "session_date": r.session_date,
    },
    key=("issue_id",),
)
QUALITY_KINDS: Final = (REPORT, REJECTION, ISSUE)


class Quality:
    """What validation found, for each batch and dataset."""

    def __init__(self, store: FactStore) -> None:
        self._store = store

    def add(self, found: Validated) -> None:
        """Store the report of one run with its rejected rows and issues."""
        report = found.report
        self._store.append(REPORT, report)
        self._store.append_many(
            REJECTION,
            [[(item, None)] for item in found.rejections],
            batch_id=report.batch_id,
            attempt=report.attempt,
        )
        self.add_issues(found.issues)

    def add_issues(self, issues: Iterable[QualityIssue]) -> int:
        """Store issues that are not known yet, and return their number."""
        new = {}
        for issue in issues:
            key = _issue_id(issue)
            if key not in new and not self._store.history(ISSUE, issue_id=key):
                new[key] = issue
        return self._store.append_many(ISSUE, [[(item, None)] for item in new.values()])

    def reports(self, batch_id: str) -> tuple[BatchReport, ...]:
        """The reports of a batch, one for each run."""
        return tuple(r.record for r in self._store.history(REPORT, batch_id=batch_id))

    def rejections(self, batch_id: str) -> tuple[RowRejection, ...]:
        """The rows rejected by the last run of a batch."""
        reports = self.reports(batch_id)
        if not reports:
            return ()
        found = self._store.history(REJECTION, batch_id=batch_id, attempt=reports[-1].attempt)
        return tuple(r.record for r in found)

    def rejected_days(self, listing_id: ListingId, batches: Container[str]) -> frozenset[date]:
        """Sessions for which one of these batches had a row of the listing that was refused.
        Only the last run of a batch counts: an earlier one was replaced by it."""
        found = [
            r.record
            for r in self._store.history(REJECTION, listing_id=listing_id.value)
            if r.record.batch_id in batches
        ]
        last = {b: self.reports(b)[-1].attempt for b in {r.batch_id for r in found}}
        return frozenset(
            r.session_date
            for r in found
            if r.session_date is not None and r.attempt == last[r.batch_id]
        )

    def issues(self, dataset_id: str) -> tuple[QualityIssue, ...]:
        found = (r.record for r in self._store.history(ISSUE, dataset_id=dataset_id))
        return tuple(sorted(found, key=lambda i: (i.finding, str(i.session_date), _issue_id(i))))
