"""From the bytes of a file to a verdict on every record (P2-I09). Nothing is stored here."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date, datetime

from qeq.core.errors import ProviderError
from qeq.data.calendars import VersionedCalendar
from qeq.data.ingest.normalise import Resolver, normalise
from qeq.data.model.dataset import DatasetDeclaration
from qeq.data.model.quality import BatchReport
from qeq.data.model.rows import DecodedRow, RowProblem
from qeq.data.providers import ProviderAdapter
from qeq.data.validate import BLOCKING, Context, RuleSet, Validated, validate
from qeq.data.validate.run import Batch

__all__ = ["examine"]


def examine(
    contents: Sequence[bytes],
    adapter: ProviderAdapter,
    dataset: DatasetDeclaration,
    resolver: Resolver,
    calendars: Mapping[str, VersionedCalendar],
    *,
    batch_id: str,
    attempt: int = 1,
    expected_day: date | None = None,
    received_at: datetime | None = None,
    rule_set: RuleSet = BLOCKING,
) -> Validated:
    """Decode the files of one batch, find the listings and apply the blocking rules.

    A file that cannot be read as declared sets the whole batch aside. Records are numbered
    through all files, in the order of ``contents``.
    """
    rows: list[DecodedRow] = []
    problems: list[RowProblem] = []
    offset = 0
    for content in contents:
        try:
            decoded = adapter.decode(content)
        except ProviderError as error:
            report = BatchReport(
                batch_id,
                attempt,
                rule_set.name,
                tuple(sorted(str(c.ref) for c in calendars.values())),
                0,
                0,
                0,
                f"V01/1: {error.message}",
            )
            return Validated(report, (), (), ())
        rows += [_numbered(row, offset) for row in decoded.rows]
        problems += [RowProblem(p.record + offset, p.raw, p.reason) for p in decoded.problems]
        offset += decoded.records
    placed, unplaced = normalise(rows, resolver)
    return validate(
        Batch(batch_id, attempt, dataset.dataset_id, dataset.rejection_threshold),
        placed,
        unplaced,
        problems,
        rule_set,
        Context(calendars, dataset.venues, expected_day, received_at),
    )


def _numbered(row: DecodedRow, offset: int) -> DecodedRow:
    if not offset:
        return row
    return DecodedRow(
        row.record + offset,
        row.code,
        row.isin,
        row.venue,
        row.session_date,
        row.currency,
        row.values,
        row.raw,
    )
