"""From files to registered bars, safely repeatable (P2-I10; P2-D06, P2-D09, DATA §6.1).

A run has three transactions: the files have landed; a run has started; everything the run
decided is stored. Only the last one makes bars visible, all at once. An interrupted run
is repeated from the start and gives the same content. If another process commits first, the
last transaction is repeated on the new state, at most :data:`TRIES` times.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date
from typing import Final, Protocol

from qeq.core.errors import ConflictError, DataValidationError, NotFoundError
from qeq.core.ids import ListingId
from qeq.core.ports import Clock
from qeq.data.batches import Batches
from qeq.data.calendars import VersionedCalendar
from qeq.data.calendars.repository import Calendars
from qeq.data.curated import CuratedFiles
from qeq.data.datasets import Datasets
from qeq.data.ingest.examine import examine
from qeq.data.ingest.normalise import Resolver
from qeq.data.ingest.revisions import Arrival, Changes, compare
from qeq.data.model.bar_table import BarTable, StoredBar
from qeq.data.model.batch import (
    BatchState,
    IngestBatch,
    RawObject,
    RawPayload,
    batch_for,
)
from qeq.data.model.commit import BatchCommit, Correction, Document, Scope
from qeq.data.model.curated import Partition
from qeq.data.model.dataset import AssessmentStatus, DatasetDeclaration, DatasetKind
from qeq.data.model.quality import BatchReport, Finding, QualityIssue, Severity
from qeq.data.model.rows import FileMapping
from qeq.data.ports import CuratedStore, RawStore
from qeq.data.providers import FileBarsAdapter
from qeq.data.quality import Quality
from qeq.data.reference import Instruments, Listings, ProviderSymbols
from qeq.data.validate import Validated

__all__ = ["TRIES", "IngestBatch", "IngestFile", "IngestRequest", "IngestResult", "Ingestion"]

#: How often the last transaction is tried when other writers commit first.
TRIES: Final = 3


@dataclass(frozen=True, slots=True)
class IngestFile:
    name: str
    content: bytes


@dataclass(frozen=True, slots=True)
class IngestRequest:
    """One batch: the files, how to read them and why they come."""

    dataset_id: str
    mapping: str
    files: tuple[IngestFile, ...]
    correction: Correction = Correction.PROVIDER
    #: Needed exactly for a manual correction.
    document: Document | None = None
    #: Where the files are declared complete. Only there can a missing bar be a withdrawal.
    complete: tuple[Scope, ...] = ()
    expected_day: date | None = None
    #: Process the same files once more, for example after missing listings were added.
    again: bool = False
    origin: str = "file import"


@dataclass(frozen=True, slots=True)
class IngestResult:
    batch_id: str
    state: BatchState
    #: Another run, before this one or at the same time, came to this result.
    already_done: bool
    report: BatchReport | None
    commit: BatchCommit | None
    issues: tuple[QualityIssue, ...]


class IngestUnit(Protocol):
    """The parts of a unit of work that ingestion needs."""

    @property
    def batches(self) -> Batches: ...
    @property
    def calendars(self) -> Calendars: ...
    @property
    def curated(self) -> CuratedFiles: ...
    @property
    def datasets(self) -> Datasets: ...
    @property
    def instruments(self) -> Instruments: ...
    @property
    def listings(self) -> Listings: ...
    @property
    def quality(self) -> Quality: ...
    @property
    def symbols(self) -> ProviderSymbols: ...


def _nothing(name: str) -> None:
    """The default step: does nothing."""


@dataclass(frozen=True)
class Ingestion:
    unit_of_work: Callable[[], AbstractContextManager[IngestUnit]]
    raw: RawStore
    curated: CuratedStore
    clock: Clock
    #: Called with a name between critical steps; the fault tests stop there.
    step: Callable[[str], None] = _nothing

    def run(self, request: IngestRequest) -> IngestResult:
        """Ingest the files of ``request``, or find that this was done already."""
        landed = self._land(request)
        batch = self._retry(lambda: self._start(request, landed))
        self.step("landed")  # point 3 of the failure matrix
        done = self._retry(lambda: self._begin(batch))
        if done is not None:
            return done
        return self._retry(lambda: self._store(request, batch))

    def _retry[T](self, work: Callable[[], T]) -> T:
        """Repeat ``work`` if another writer committed first. It starts from the new state."""
        for _ in range(TRIES - 1):
            try:
                return work()
            except ConflictError as conflict:
                if conflict.details.get("sqlstate") is None and "retry" not in conflict.message:
                    raise
        return work()

    # -- first transaction
    def _land(self, request: IngestRequest) -> list[RawObject]:
        if (request.document is None) == (request.correction is Correction.MANUAL):
            raise DataValidationError(
                "a document is given exactly for a manual correction",
                details={"reason": "document"},
            )
        if request.complete and request.correction is not Correction.PROVIDER:
            raise DataValidationError(
                "only a provider's file can be complete", details={"reason": "complete"}
            )
        if not request.files:
            raise DataValidationError("a batch has at least one file", details={"reason": "empty"})
        with self.unit_of_work() as unit:
            dataset = unit.datasets.declaration(request.dataset_id)
            unit.datasets.mapping(request.mapping)
            if dataset.kind is not DatasetKind.BAR_DAILY:
                raise DataValidationError(
                    f"{dataset.dataset_id} does not hold daily bars", details={"reason": "kind"}
                )
            if unit.datasets.status(request.dataset_id) is AssessmentStatus.REJECTED:
                raise DataValidationError(
                    f"the owner rejected {dataset.dataset_id}; no new batches",
                    details={"reason": "rejected"},
                )
        return [
            self.raw.land(
                RawPayload(
                    dataset.provider,
                    dataset.dataset_id,
                    file.content,
                    file.name,
                    request.origin,
                    self.clock.now(),
                )
            )
            for file in request.files
        ]

    def _start(self, request: IngestRequest, landed: Sequence[RawObject]) -> IngestBatch:
        digests = [raw.sha256 for raw in landed]
        with self.unit_of_work() as unit:
            for raw in landed:
                unit.batches.add_raw(raw)
            batch = batch_for(request.dataset_id, digests, request.mapping)
            known = [
                b
                for b in unit.batches.of_dataset(request.dataset_id)
                if (b.inputs, b.mapping) == (batch.inputs, batch.mapping)
            ]
            last = max(known, key=lambda b: b.generation, default=None)
            if last is not None:
                batch = last
                if request.again and unit.batches.state(last.batch_id) is BatchState.COMMITTED:
                    batch = batch_for(
                        request.dataset_id, digests, request.mapping, last.generation + 1
                    )
            unit.batches.start(batch)
        return batch

    # -- second transaction
    def _begin(self, batch: IngestBatch) -> IngestResult | None:
        with self.unit_of_work() as unit:
            if unit.batches.state(batch.batch_id) is BatchState.COMMITTED:
                return _done(unit, batch)
            unit.batches.advance(batch.batch_id, BatchState.NORMALISED)
        return None

    # -- third transaction
    def _store(self, request: IngestRequest, batch: IngestBatch) -> IngestResult:
        with self.unit_of_work() as unit:
            state = unit.batches.state(batch.batch_id)
            if state is BatchState.COMMITTED:
                return _done(unit, batch)  # another process was faster
            if state is BatchState.QUARANTINED:  # another process came to that verdict
                report = unit.quality.reports(batch.batch_id)[-1]
                return IngestResult(batch.batch_id, state, True, report, None, ())
            dataset = unit.datasets.declaration(request.dataset_id)
            calendars = _calendars(unit, dataset)
            contents = [
                self.raw.open(unit.batches.raw(batch.dataset_id, digest)) for digest in batch.inputs
            ]
            received = unit.batches.received_at(batch)
            attempt = sum(
                e.state is BatchState.NORMALISED for e in unit.batches.events(batch.batch_id)
            )
            found = examine(
                contents,
                _adapter(unit, dataset, unit.datasets.mapping(batch.mapping)),
                dataset,
                Resolver(dataset.provider, unit.symbols, unit.listings, unit.instruments),
                calendars,
                batch_id=batch.batch_id,
                attempt=attempt,
                expected_day=request.expected_day,
                received_at=received,
            )
            self.step("validated")  # point 4
            unit.quality.add(found)
            if found.report.quarantined is not None:
                state = BatchState.QUARANTINED
                unit.batches.advance(batch.batch_id, state, found.report.quarantined)
                return IngestResult(batch.batch_id, state, False, found.report, None, found.issues)
            unit.batches.advance(batch.batch_id, BatchState.VALIDATED)
            changes, held = self._changes(request, batch, unit, dataset, calendars, found)
            unit.quality.add_issues(held)
            self._write(unit, batch, changes, _venues(unit, changes.rows))
            commit = BatchCommit(
                batch.batch_id,
                batch.dataset_id,
                received,
                request.correction,
                request.document,
                request.complete,
                found.report.rule_set,
                changes.first,
                changes.corrected,
                changes.withdrawn,
                changes.unchanged,
                changes.outdated,
            )
            unit.batches.commit(commit)
            self.step("registering")  # point 7
        self.step("committed")  # point 8
        issues = (*found.issues, *held)
        return IngestResult(
            batch.batch_id, BatchState.COMMITTED, False, found.report, commit, issues
        )

    def _changes(
        self,
        request: IngestRequest,
        batch: IngestBatch,
        unit: IngestUnit,
        dataset: DatasetDeclaration,
        calendars: dict[str, VersionedCalendar],
        found: Validated,
    ) -> tuple[Changes, list[QualityIssue]]:
        others = {b.batch_id: b for b in unit.batches.of_dataset(batch.dataset_id)}
        commits = unit.batches.commits(batch.dataset_id)
        seen = frozenset(
            [
                *((c.listing_id, c.day) for c in found.accepted),
                *(
                    (r.listing_id, r.session_date)
                    for r in found.rejections
                    if r.listing_id is not None and r.session_date is not None
                ),
            ]
        )
        # A record without a listing may be a stored bar under a new code. Then nothing says
        # what is missing, and nothing is withdrawn.
        unknown = [r for r in found.rejections if r.listing_id is None]
        complete = () if unknown else request.complete
        held = [
            QualityIssue(
                batch.dataset_id,
                Finding("N01/1", "no withdrawals: the file has records without a listing"),
                Severity.WARNING,
                scope.venue,
                None,
                scope.first,
            )
            for scope in request.complete
            if unknown
        ]
        days = {c.day for c in found.accepted}
        stored = self._stored(unit, batch.dataset_id, days, complete)
        venues = _venues(unit, stored)
        arrival = Arrival(
            batch_id=batch.batch_id,
            received_at=unit.batches.received_at(batch),
            recorded_at=self.clock.now(),
            correction=request.correction,
            document=request.document,
            rule=unit.datasets.rule(dataset.availability_rule),
            contemporaneity_sessions=dataset.contemporaneity_sessions,
            calendars=calendars,
            received={k: unit.batches.received_at(b) for k, b in others.items()},
            same_bytes=frozenset(k for k, b in others.items() if b.inputs == batch.inputs),
            checks=[(scope, c.received_at) for c in commits for scope in c.complete],
        )
        changes = compare(
            stored, found.accepted, seen, [(scope, venues) for scope in complete], arrival
        )
        return changes, held

    def _stored(
        self, unit: IngestUnit, dataset_id: str, days: set[date], complete: Sequence[Scope]
    ) -> list[StoredBar]:
        """Every stored revision on the days that the batch is about."""
        first = min([*days, *(s.first for s in complete)], default=None)
        last = max([*days, *(s.last for s in complete)], default=None)
        if first is None or last is None:
            return []
        files = [
            f
            for f in unit.curated.of_dataset(dataset_id)
            if f.first_session <= last and first <= f.last_session
        ]
        table = self.curated.read(files)
        if not complete:
            return table.on_days(days).rows()
        return table.between(first, last).rows()

    def _write(
        self,
        unit: IngestUnit,
        batch: IngestBatch,
        changes: Changes,
        venues: dict[ListingId, str],
    ) -> None:
        parts: dict[Partition, list[StoredBar]] = defaultdict(list)
        for row in changes.rows:
            key = Partition(batch.dataset_id, venues[row.listing_id], row.session_date.year)
            parts[key].append(row)
        files = [
            self.curated.write(partition, batch.batch_id, BarTable.from_rows(rows))
            for partition, rows in sorted(parts.items())
        ]
        unit.curated.register(files, self.curated)


def _done(unit: IngestUnit, batch: IngestBatch) -> IngestResult:
    commit = next(c for c in unit.batches.commits(batch.dataset_id) if c.batch_id == batch.batch_id)
    report = unit.quality.reports(batch.batch_id)[-1]
    return IngestResult(batch.batch_id, BatchState.COMMITTED, True, report, commit, ())


def _calendars(unit: IngestUnit, dataset: DatasetDeclaration) -> dict[str, VersionedCalendar]:
    """The newest calendar of each venue of the dataset that has one. V04 rejects the bars
    of a venue without."""
    found = {}
    for venue in dataset.venues:
        try:
            found[venue] = unit.calendars.get(venue.lower())
        except NotFoundError:
            continue
    return found


def _venues(unit: IngestUnit, rows: Sequence[StoredBar]) -> dict[ListingId, str]:
    return {
        listing_id: unit.listings.get(listing_id).exchange.mic
        for listing_id in {row.listing_id for row in rows}
    }


def _adapter(
    unit: IngestUnit, dataset: DatasetDeclaration, mapping: FileMapping
) -> FileBarsAdapter:
    return FileBarsAdapter(unit.datasets.provider(dataset.provider), mapping)
