"""What every import shares: files land, a batch starts, conflicts are tried again (P2-I10).

The steps before anything is decided about the content. Bars (:mod:`.ingest`) and small
files of facts (:mod:`.facts`) differ only in the last transaction.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Final

from qeq.core.errors import ConflictError, DataValidationError
from qeq.core.ports import Clock
from qeq.data.model.batch import BatchState, IngestBatch, RawObject, RawPayload, batch_for
from qeq.data.model.commit import BatchCommit
from qeq.data.model.dataset import AssessmentStatus, DatasetDeclaration
from qeq.data.model.quality import BatchReport, QualityIssue
from qeq.data.ports import RawStore

__all__ = ["TRIES", "BatchRun", "IngestFile", "IngestResult", "earlier_result", "retried"]

#: How often a transaction is tried when other writers commit first.
TRIES: Final = 3


@dataclass(frozen=True, slots=True)
class IngestFile:
    name: str
    content: bytes


@dataclass(frozen=True, slots=True)
class IngestResult:
    batch_id: str
    state: BatchState
    #: Another run, before this one or at the same time, came to this result.
    already_done: bool
    report: BatchReport | None
    commit: BatchCommit | None
    issues: tuple[QualityIssue, ...]


def _nothing(name: str) -> None:
    """The default step: does nothing."""


def earlier_result(unit: Any, batch: IngestBatch) -> IngestResult | None:
    """The result if another run has committed the batch or set it aside, else ``None``."""
    state = unit.batches.state(batch.batch_id)
    if state not in (BatchState.COMMITTED, BatchState.QUARANTINED):
        return None
    commit = next(
        (c for c in unit.batches.commits(batch.dataset_id) if c.batch_id == batch.batch_id), None
    )
    report = unit.quality.reports(batch.batch_id)[-1]
    return IngestResult(batch.batch_id, state, True, report, commit, ())


def retried[T](work: Callable[[], T]) -> T:
    """Repeat ``work`` if another writer committed first. It starts from the new state."""
    for _ in range(TRIES - 1):
        try:
            return work()
        except ConflictError as conflict:
            if conflict.details.get("sqlstate") is None and "retry" not in conflict.message:
                raise
    return work()


@dataclass(frozen=True)
class BatchRun[U]:
    unit_of_work: Callable[[], AbstractContextManager[U]]
    raw: RawStore
    clock: Clock
    #: Called with a name between critical steps; the fault tests stop there.
    step: Callable[[str], None] = _nothing

    def _retry[T](self, work: Callable[[], T]) -> T:
        return retried(work)

    def _dataset(self, unit: Any, dataset_id: str) -> DatasetDeclaration:
        """The declaration, unless the owner rejected the dataset."""
        dataset: DatasetDeclaration = unit.datasets.declaration(dataset_id)
        if unit.datasets.status(dataset_id) is AssessmentStatus.REJECTED:
            raise DataValidationError(
                f"the owner rejected {dataset_id}; no new batches", details={"reason": "rejected"}
            )
        return dataset

    def _land(
        self, dataset: DatasetDeclaration, files: Sequence[IngestFile], origin: str
    ) -> list[RawObject]:
        if not files:
            raise DataValidationError("a batch has at least one file", details={"reason": "empty"})
        return [
            self.raw.land(
                RawPayload(
                    dataset.provider,
                    dataset.dataset_id,
                    file.content,
                    file.name,
                    origin,
                    self.clock.now(),
                )
            )
            for file in files
        ]

    def _start(
        self, dataset_id: str, landed: Sequence[RawObject], mapping: str, again: bool
    ) -> IngestBatch:
        """Record the files and their batch, or find the batch that they made before."""
        digests = [raw.sha256 for raw in landed]
        with self.unit_of_work() as opened:
            unit: Any = opened
            for raw in landed:
                unit.batches.add_raw(raw)
            batch = batch_for(dataset_id, digests, mapping)
            known = [
                b
                for b in unit.batches.of_dataset(dataset_id)
                if (b.inputs, b.mapping) == (batch.inputs, batch.mapping)
            ]
            last = max(known, key=lambda b: b.generation, default=None)
            if last is not None:
                batch = last
                if again and unit.batches.state(last.batch_id) is BatchState.COMMITTED:
                    batch = batch_for(dataset_id, digests, mapping, last.generation + 1)
            unit.batches.start(batch)
        return batch

    def _begin(self, batch: IngestBatch) -> IngestResult | None:
        """Start a run of the batch, unless it is committed already."""
        with self.unit_of_work() as opened:
            unit: Any = opened
            if unit.batches.state(batch.batch_id) is BatchState.COMMITTED:
                return earlier_result(unit, batch)
            unit.batches.advance(batch.batch_id, BatchState.NORMALISED)
        return None

    def _attempt(self, unit: Any, batch: IngestBatch) -> int:
        """The number of the present run."""
        events = unit.batches.events(batch.batch_id)
        return sum(e.state is BatchState.NORMALISED for e in events)
