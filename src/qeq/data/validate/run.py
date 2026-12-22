"""Running a rule set over a batch (P2-I09; P2-D16)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from qeq.core.ids import ListingId
from qeq.data.model.quality import (
    BatchReport,
    Finding,
    QualityIssue,
    RowRejection,
    Severity,
)
from qeq.data.model.rows import RowProblem
from qeq.data.validate.rules import Candidate, Context, RuleSet, Scope

__all__ = ["Unplaced", "Validated", "validate"]


@dataclass(frozen=True, slots=True)
class Unplaced:
    """A decoded row for which no listing, or a contradicting one, was found."""

    record: int
    raw: str
    finding: Finding
    listing_id: ListingId | None
    day: date | None


@dataclass(frozen=True, slots=True)
class Validated:
    """The outcome for a whole batch. Nothing of it may be stored if it is quarantined."""

    report: BatchReport
    accepted: tuple[Candidate, ...]
    rejections: tuple[RowRejection, ...]
    issues: tuple[QualityIssue, ...]


@dataclass(frozen=True, slots=True)
class Batch:
    """Which run this is and what the dataset allows."""

    batch_id: str
    attempt: int
    dataset_id: str
    rejection_threshold: Decimal


def _missing_sessions(
    rows: Sequence[Candidate], failed: dict[int, list[Finding]], dataset_id: str
) -> list[QualityIssue]:
    """One issue for each day on which several listings have bars but the calendar has no
    session: that is how an unrecorded special session shows itself (P2-D16)."""
    listings: dict[tuple[str, date], set[ListingId]] = defaultdict(set)
    for row in rows:
        if any(f.rule.startswith("V04/") for f in failed.get(row.record, ())):
            listings[(row.venue, row.day)].add(row.listing_id)
    return [
        QualityIssue(
            dataset_id,
            Finding("V04/1", f"possible missing session: bars of {len(found)} listings"),
            Severity.WARNING,
            venue,
            None,
            day,
        )
        for (venue, day), found in sorted(listings.items())
        if len(found) > 1
    ]


def validate(
    batch: Batch,
    rows: Sequence[Candidate],
    unplaced: Sequence[Unplaced],
    problems: Sequence[RowProblem],
    rule_set: RuleSet,
    context: Context,
) -> Validated:
    """Check every row against every rule. ``rows``, ``unplaced`` and ``problems`` together
    are all records of the file."""
    failed: dict[int, list[Finding]] = defaultdict(list)
    whole: list[Finding] = []
    for rule in rule_set.rules:
        for record, reason in rule.check(rows, context):
            finding = Finding(rule.name, reason)
            if rule.scope is Scope.FILE or record is None:
                whole.append(finding)
            else:
                failed[record].append(finding)

    def rejection(
        record: int,
        raw: str,
        findings: Sequence[Finding],
        listing_id: ListingId | None,
        day: date | None,
    ) -> RowRejection:
        return RowRejection(
            batch.batch_id, batch.attempt, record, raw, tuple(findings), listing_id, day
        )

    rejections = [
        *(rejection(p.record, p.raw, [Finding("V01/1", p.reason)], None, None) for p in problems),
        *(rejection(u.record, u.raw, [u.finding], u.listing_id, u.day) for u in unplaced),
        *(
            rejection(r.record, r.raw, failed[r.record], r.listing_id, r.day)
            for r in rows
            if r.record in failed
        ),
    ]
    records = len(rows) + len(unplaced) + len(problems)
    quarantined: str | None = None
    if whole:
        quarantined = f"{whole[0].rule}: {whole[0].reason}"
    elif not records:
        quarantined = "V01/1: the file holds no record"
    elif len(rejections) > batch.rejection_threshold * records:
        quarantined = (
            f"{len(rejections)} of {records} rows rejected, more than the limit of "
            f"{batch.rejection_threshold}"
        )
    return Validated(
        BatchReport(
            batch.batch_id,
            batch.attempt,
            rule_set.name,
            tuple(sorted(str(c.ref) for c in context.calendars.values())),
            records,
            records - len(rejections),
            len(rejections),
            quarantined,
        ),
        tuple(r for r in rows if r.record not in failed),
        tuple(sorted(rejections, key=lambda r: r.record)),
        tuple(_missing_sessions(rows, failed, batch.dataset_id)),
    )
