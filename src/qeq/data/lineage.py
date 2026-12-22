"""From a stored bar back to the bytes it came from (P2-I10; FR-DATA-001, AC-P2-06)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from qeq.core.errors import DataIntegrityError
from qeq.data.batches import Batches
from qeq.data.quality import Quality

__all__ = ["Lineage", "lineage"]


@dataclass(frozen=True, slots=True)
class Lineage:
    batch_id: str
    #: Checksums of the raw files.
    raw: tuple[str, ...]
    mapping: str
    rule_set: str
    calendars: tuple[str, ...]


def lineage(batch_ids: Iterable[str], batches: Batches, quality: Quality) -> dict[str, Lineage]:
    """The origin of the rows of each batch. A batch that is not completely recorded is an
    integrity error: no stored row may exist without its origin."""
    found = {}
    for batch_id in sorted(set(batch_ids)):
        batch = batches.get(batch_id)
        for digest in batch.inputs:
            batches.raw(batch.dataset_id, digest)
        reports = quality.reports(batch_id)
        if not reports or reports[-1].quarantined is not None:
            raise DataIntegrityError(
                f"batch {batch_id} has stored rows but no passed report",
                details={"batch_id": batch_id},
            )
        found[batch_id] = Lineage(
            batch_id,
            batch.inputs,
            batch.mapping,
            reports[-1].rule_set,
            reports[-1].calendars,
        )
    return found
