"""From a small file of facts to stored records (P2-I11).

The same steps as for bars: files land, a run starts, one transaction stores the report, the
rejected records and the new facts together. A reader knows one layout (``qeq.data.ingest``).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final, Protocol

from qeq.app.market_data.batch_run import BatchRun, IngestFile, IngestResult, earlier_result
from qeq.app.market_data.ingest import newest_calendars
from qeq.core.errors import DataValidationError, ProviderError
from qeq.data.ingest.normalise import Resolver
from qeq.data.ingest.records import (
    Counts,
    FactArrival,
    FileRecord,
    Layout,
    RefusedError,
    read_records,
)
from qeq.data.model.batch import BatchState, IngestBatch
from qeq.data.model.commit import BatchCommit, Correction
from qeq.data.model.dataset import DatasetKind
from qeq.data.model.quality import BatchReport, Finding, RowRejection
from qeq.data.model.rows import RowProblem
from qeq.data.validate import Validated

__all__ = ["FACT_RULES", "FactImport", "FactReader", "FactRequest"]

#: Every rule of a layout has version 1; a change makes a new name.
FACT_RULES: Final = "facts/1"


class FactReader[T](Protocol):
    """Knows one layout and where its facts are stored."""

    @property
    def layout(self) -> Layout: ...
    @property
    def kind(self) -> DatasetKind: ...
    def examine(
        self, records: Sequence[FileRecord], unit: Any, arrival: FactArrival
    ) -> tuple[Mapping[int, T], Mapping[int, RefusedError]]:
        """The fact of each record, or why it has none. Stores nothing."""
        ...

    def store(
        self, found: Sequence[tuple[FileRecord, T]], unit: Any, arrival: FactArrival
    ) -> Counts:
        """Store what is new or changed."""
        ...


@dataclass(frozen=True, slots=True)
class FactRequest:
    dataset_id: str
    files: tuple[IngestFile, ...]
    again: bool = False
    origin: str = "file import"


@dataclass(frozen=True)
class FactImport(BatchRun[Any]):
    readers: tuple[FactReader[Any], ...] = field(kw_only=True)

    def run(self, request: FactRequest) -> IngestResult:
        with self.unit_of_work() as unit:
            dataset = self._dataset(unit, request.dataset_id)
        reader = next((r for r in self.readers if r.kind is dataset.kind), None)
        if reader is None:
            raise DataValidationError(
                f"{dataset.dataset_id} holds {dataset.kind.value}, which no layout covers",
                details={"reason": "kind"},
            )
        landed = self._land(dataset, request.files, request.origin)
        layout = reader.layout.layout_id
        batch = self._retry(lambda: self._start(request.dataset_id, landed, layout, request.again))
        self.step("landed")
        done = self._retry(lambda: self._begin(batch))
        return done or self._retry(lambda: self._store(batch, reader))

    def _store(self, batch: IngestBatch, reader: FactReader[Any]) -> IngestResult:
        with self.unit_of_work() as unit:
            done = earlier_result(unit, batch)
            if done is not None:
                return done
            dataset = unit.datasets.declaration(batch.dataset_id)
            calendars = newest_calendars(unit, dataset)
            arrival = FactArrival(
                batch.batch_id,
                batch.dataset_id,
                unit.batches.received_at(batch),
                calendars,
                Resolver(dataset.provider, unit.symbols, unit.listings, unit.instruments),
            )
            contents = [
                self.raw.open(unit.batches.raw(batch.dataset_id, digest)) for digest in batch.inputs
            ]
            records: list[FileRecord] = []
            problems: list[RowProblem] = []
            whole: str | None = None
            try:
                records, problems = read_records(contents, reader.layout)
            except ProviderError as error:
                whole = f"V01/1: {error.message}"
            found, refused = reader.examine(records, unit, arrival)
            attempt = self._attempt(unit, batch)
            rejections = [
                RowRejection(batch.batch_id, attempt, number, raw, (finding,), None, None)
                for number, raw, finding in sorted(
                    [
                        *((p.record, p.raw, Finding("V01/1", p.reason)) for p in problems),
                        *(
                            (r.record, r.raw, refused[r.record].finding)
                            for r in records
                            if r.record in refused
                        ),
                    ]
                )
            ]
            total = len(records) + len(problems)
            if whole is None and not total:
                whole = "V01/1: the file holds no record"
            if whole is None and len(rejections) > dataset.rejection_threshold * total:
                whole = f"{len(rejections)} of {total} records rejected, more than the limit"
            report = BatchReport(
                batch.batch_id,
                attempt,
                FACT_RULES,
                tuple(sorted(str(c.ref) for c in calendars.values())),
                total,
                total - len(rejections),
                len(rejections),
                whole,
            )
            self.step("validated")
            unit.quality.add(Validated(report, (), tuple(rejections), ()))
            if whole is not None:
                unit.batches.advance(batch.batch_id, BatchState.QUARANTINED, whole)
                return IngestResult(batch.batch_id, BatchState.QUARANTINED, False, report, None, ())
            unit.batches.advance(batch.batch_id, BatchState.VALIDATED)
            taken = [(r, found[r.record]) for r in records if r.record in found]
            counts = reader.store(taken, unit, arrival)
            commit = BatchCommit(
                batch.batch_id,
                batch.dataset_id,
                arrival.received_at,
                Correction.PROVIDER,
                None,
                (),
                FACT_RULES,
                counts.first,
                counts.changed,
                counts.withdrawn,
                counts.unchanged,
                0,
            )
            unit.batches.commit(commit)
            self.step("registering")
        self.step("committed")
        return IngestResult(batch.batch_id, BatchState.COMMITTED, False, report, commit, ())
