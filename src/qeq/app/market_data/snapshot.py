"""Snapshots: made, opened, rebuilt from raw files, and gated (P2-I16; P2-D10, P2-D15).

A snapshot pins every input of a later run. Four statements about it are kept apart, because
none follows from another: whether it can be **reproduced**, whether its data are
**complete**, what was **checked**, and whether the owner **approved** its sources.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from datetime import datetime
from itertools import groupby
from typing import Any, Final

from qeq.app.market_data import MarketData
from qeq.app.market_data.batch_run import IngestFile, retried
from qeq.app.market_data.facts import FACT_RULES
from qeq.app.market_data.ingest import IngestRequest
from qeq.core.enums import RevisionBasis
from qeq.core.errors import DataIntegrityError, DataValidationError
from qeq.core.ports import Clock
from qeq.data.batches import BATCH, BATCH_COMMIT, BATCH_KINDS, RAW_OBJECT
from qeq.data.curated import CURATED_KINDS
from qeq.data.datasets import DECLARATION, Datasets
from qeq.data.facts import FactKind, FactStore
from qeq.data.model.batch import IngestBatch, RawObject, RawPayload
from qeq.data.model.commit import BatchCommit
from qeq.data.model.dataset import AssessmentStatus, DatasetKind, RiskCategory
from qeq.data.model.rates import NO_VENUE
from qeq.data.model.snapshot import (
    Confidence,
    Label,
    Snapshot,
    SnapshotDataset,
    SnapshotFile,
    SnapshotYearReason,
    confidence,
    labels,
    manifest_differences,
)
from qeq.data.model.universe import Completeness
from qeq.data.pit.selection import Revision
from qeq.data.pit.snapshot import (
    SnapshotRequest,
    SnapshotView,
    contents,
    manifest_hash,
    references,
)
from qeq.data.pit.view import RecordedFacts
from qeq.data.ports import RawStore
from qeq.data.quality import QUALITY_KINDS
from qeq.data.repositories import FACT_KINDS, Repositories
from qeq.data.snapshots import SNAPSHOT_KINDS

__all__ = [
    "CreateSnapshot",
    "RebuildReport",
    "RebuildSnapshot",
    "SnapshotRequest",
    "SnapshotStatement",
    "Snapshots",
]


@dataclass(frozen=True)
class CreateSnapshot:
    data: MarketData

    def run(self, request: SnapshotRequest) -> str:
        """Store a snapshot of what QEQ holds now, and return its ID. The same data give the
        same ID; then nothing new is stored."""
        return retried(lambda: self._create(request))

    def _create(self, request: SnapshotRequest) -> str:
        with self.data.unit_of_work() as unit:
            # The commit competes with every other writer, so nobody can add a fact with an
            # earlier time of recording once this one is stored.
            ceiling = self.data.clock.now()
            found = contents(
                unit, ceiling, _tables(self.data), request, self.data.clock, unit.registry
            )
            snapshot_id = manifest_hash(found.manifest, unit.registry)
            if unit.snapshots.find(snapshot_id) is None:
                snapshot = Snapshot(
                    snapshot_id,
                    found.manifest,
                    ceiling,
                    found.reasons,
                    found.issues,
                    found.libraries,
                )
                files = [SnapshotFile(snapshot_id, f.path, f.sha256) for f in found.files]
                unit.snapshots.add(snapshot, files)
        return snapshot_id


def _tables(data: MarketData) -> tuple[Any, Any]:
    return data.curated, data.values


@dataclass(frozen=True, slots=True)
class SnapshotStatement:
    """The four statements, each from its own source, and the warnings."""

    snapshot_id: str
    #: ``None`` until a rebuild was tried and its report was given.
    reproducible: bool | None
    completeness: Completeness
    reasons: tuple[SnapshotYearReason, ...]
    #: Rule sets that the rows passed, refused rows and open issues. Passing means that no
    #: known defect was found, not that the values are right.
    rule_sets: tuple[str, ...]
    refused: int
    issues: int
    #: Why the snapshot may not be used for authoritative results; empty if it may.
    not_approved: tuple[str, ...]
    confidence: Confidence
    labels: tuple[Label, ...]


@dataclass(frozen=True)
class Snapshots:
    """Reading and judging stored snapshots."""

    data: MarketData

    @contextmanager
    def open(self, snapshot_id: str) -> Iterator[SnapshotView]:
        """Read what the snapshot holds. For exploration: the labels say what is missing."""
        with self.data.unit_of_work() as unit:
            yield self._view(unit, snapshot_id)

    @contextmanager
    def open_authoritative(self, snapshot_id: str) -> Iterator[SnapshotView]:
        """The same, only if the owner approved every dataset in it, for its coverage and
        methodology. Otherwise an error that names each reason (P2-D15)."""
        with self.data.unit_of_work() as unit:
            problems = _not_approved(unit, unit.snapshots.get(snapshot_id))
            if problems:
                raise DataValidationError(
                    "not for authoritative use: " + "; ".join(problems),
                    details={"reason": "not_approved", "problems": list(problems)},
                )
            yield self._view(unit, snapshot_id)

    def describe(self, snapshot_id: str, rebuild: RebuildReport | None = None) -> SnapshotStatement:
        if rebuild is not None and rebuild.snapshot_id != snapshot_id:
            raise ValueError("the report is about another snapshot")
        with self.data.unit_of_work() as unit:
            snapshot = unit.snapshots.get(snapshot_id)
            problems = _not_approved(unit, snapshot)
        datasets = snapshot.manifest.datasets
        return SnapshotStatement(
            snapshot_id,
            None if rebuild is None else rebuild.same,
            snapshot.manifest.completeness,
            snapshot.reasons,
            tuple(sorted({rule for d in datasets for rule in d.rule_sets})),
            sum(d.refused for d in datasets),
            snapshot.issues,
            problems,
            confidence(snapshot.manifest),
            labels(snapshot.manifest),
        )

    def _view(self, unit: Any, snapshot_id: str) -> SnapshotView:
        """The facts up to the snapshot's ceiling, after checking that they still are the
        ones that its ID was computed from."""
        snapshot = unit.snapshots.get(snapshot_id)
        facts = Repositories(
            RecordedFacts(unit, snapshot.recorded_ceiling), self.data.clock, unit.registry
        )
        request = SnapshotRequest(
            tuple(d.dataset_id for d in snapshot.manifest.datasets),
            snapshot.manifest.knowledge_ceiling,
            tuple(u.name for u in snapshot.manifest.universes if u.version is not None),
        )
        view = SnapshotView(facts, _tables(self.data), snapshot, unit.snapshots.files(snapshot_id))
        found = references(
            unit,
            snapshot.recorded_ceiling,
            _tables(self.data),
            request,
            self.data.clock,
            unit.registry,
        )
        if found != snapshot.manifest.references:
            raise DataIntegrityError(
                "the reference records are not those of the snapshot",
                details={"reason": "other_references", "snapshot_id": snapshot_id},
            )
        return view


def _not_approved(unit: Any, snapshot: Snapshot) -> tuple[str, ...]:
    """Every reason against authoritative use, by dataset. The snapshot is measured against
    the owner's decision that stands now, so a withdrawal also blocks older snapshots."""
    problems = [
        f"{data.dataset_id}: {why}"
        for data in snapshot.manifest.datasets
        for why in _objections(unit.datasets, data)
    ]
    if snapshot.manifest.unsourced_actions:
        problems.append(
            f"{snapshot.manifest.unsourced_actions} corporate actions belong to no dataset"
        )
    return tuple(problems)


def _objections(datasets: Datasets, data: SnapshotDataset) -> Iterator[str]:
    if data.assessment is not AssessmentStatus.OWNER_APPROVED:
        yield f"{data.assessment.value} when the snapshot was made"
    status = datasets.status(data.dataset_id)
    if status is not AssessmentStatus.OWNER_APPROVED:
        yield f"{status.value} now"
        return
    subject = datasets.assessment(data.dataset_id).subject
    declared = datasets.declaration(data.dataset_id, data.declaration_version)
    coverage = subject.coverage
    terms = {
        "declaration": {*data.declarations_used, data.declaration_version}
        <= {subject.declaration_version}
        and data.declaration_hash == subject.declaration_hash,
        "mapping": set(data.mappings) <= {subject.mapping},
        "availability rule": (data.availability_rule, data.availability_rule_hash)
        == (subject.availability_rule, subject.availability_rule_hash),
        "venues": {p.venue for p in data.partitions} - {NO_VENUE} <= set(coverage.venues),
        "asset classes": set(declared.asset_classes) <= set(coverage.asset_classes),
        "first day": data.first is None or data.first >= coverage.first_session,
        "last day": data.last is None
        or coverage.last_session is None
        or data.last <= coverage.last_session,
    }
    for name, covered in terms.items():
        if not covered:
            yield f"the approval does not cover its {name}"
    if any(entry.availability_class.value == "unknown" for entry in data.profile):
        yield "some values have no known time of publication"
    restated = data.revision_basis in (RevisionBasis.LATEST_ONLY, RevisionBasis.UNKNOWN)
    if restated and data.risk is RiskCategory.HIGH:
        yield "restated values of a high-risk dataset need a waiver, and there is none"


# ------------------------------------------------------------------------------------ rebuild


@dataclass(frozen=True, slots=True)
class RebuildReport:
    """Whether raw files and reference data gave the same snapshot once more."""

    snapshot_id: str
    rebuilt_id: str
    #: Entries of the manifest that differ.
    differences: tuple[str, ...]
    batches: int
    raw_files: int

    @property
    def same(self) -> bool:
        return self.snapshot_id == self.rebuilt_id


class _SetClock:
    """Shows the time at which the original step was recorded."""

    def __init__(self, now: datetime) -> None:
        self.time = now

    def now(self) -> datetime:
        return self.time


#: Bars and values are made again from the raw files. Everything else is reference data or
#: the record of what came in, and is copied.
_REBUILT: Final = (DatasetKind.BAR_DAILY, DatasetKind.FX_FIXING, DatasetKind.RATE_SERIES)
_NOT_COPIED: Final = frozenset(
    k.table for k in (*BATCH_KINDS, *CURATED_KINDS, *QUALITY_KINDS, *SNAPSHOT_KINDS)
)


@dataclass(frozen=True)
class _Step:
    """One recorded event of the original store: some facts of one record, or a batch."""

    at: datetime
    order: int
    kind: FactKind[Any] | None
    facts: tuple[Revision[Any], ...]
    batch: IngestBatch | None = None
    commit: BatchCommit | None = None


@dataclass(frozen=True)
class RebuildSnapshot:
    """Repeats the history of a snapshot in an empty store: every fact and every committed
    batch, in the order and at the times at which QEQ recorded them."""

    data: MarketData
    #: Opens the use cases over an empty store and an empty folder, with this clock.
    empty: Callable[[Clock], AbstractContextManager[MarketData]]

    def verify(self, snapshot_id: str) -> RebuildReport:
        with self.data.unit_of_work() as unit:
            snapshot: Snapshot = unit.snapshots.get(snapshot_id)
            names = {d.dataset_id for d in snapshot.manifest.datasets}
            view = RecordedFacts(unit, snapshot.recorded_ceiling)
            steps = _history(view, names)
            raw = {
                (r.record.dataset_id, r.record.sha256): r.record
                for r in view.history(RAW_OBJECT)
                if r.record.dataset_id in names
            }
        clock = _SetClock(snapshot.recorded_ceiling)
        request = SnapshotRequest(
            tuple(sorted(names)),
            snapshot.manifest.knowledge_ceiling,
            tuple(u.name for u in snapshot.manifest.universes if u.version is not None),
        )
        with self.empty(clock) as target:
            for item in raw.values():
                clock.time = item.received_at
                target.raw.land(_payload(item, self.data.raw))
            for is_batch, group in groupby(steps, key=lambda s: s.commit is not None):
                if is_batch:
                    for step in group:
                        _repeat(step, raw, self.data.raw, target, clock)
                else:
                    _copy(group, target, clock)
            clock.time = snapshot.recorded_ceiling
            rebuilt_id = CreateSnapshot(target).run(request)
            with target.unit_of_work() as unit:
                rebuilt = unit.snapshots.get(rebuilt_id)
        return RebuildReport(
            snapshot_id,
            rebuilt_id,
            manifest_differences(snapshot.manifest, rebuilt.manifest),
            sum(s.commit is not None for s in steps),
            len(raw),
        )


def _payload(item: RawObject, store: RawStore) -> RawPayload:
    return RawPayload(
        item.provider,
        item.dataset_id,
        store.open(item),
        item.original_name,
        item.origin,
        item.received_at,
    )


def _history(view: FactStore, names: set[str]) -> list[_Step]:
    steps: list[_Step] = []

    def add(number: int, kind: FactKind[Any], revisions: Sequence[Revision[Any]]) -> None:
        # Revisions that one call stored belong together: an open range and its end.
        groups: dict[tuple[Any, ...], list[Revision[Any]]] = {}
        for item in revisions:
            key = (kind.key_of(kind.columns(item.record)), item.times.recorded_at)
            groups.setdefault(key, []).append(item)
        steps.extend(_Step(at, number, kind, tuple(g)) for (_, at), g in groups.items())

    copied: set[str] = set()
    kinds = {r.record.dataset_id: r.record.kind for r in view.history(DECLARATION)}
    commits = {r.record.batch_id: r for r in view.history(BATCH_COMMIT)}
    for item in view.history(BATCH):
        batch = item.record
        if batch.dataset_id not in names:
            continue
        commit = commits.get(batch.batch_id)
        if commit is not None and kinds[batch.dataset_id] in _REBUILT:
            at = commit.times.recorded_at
            steps.append(_Step(at, len(FACT_KINDS), None, (), batch, commit.record))
        else:
            copied.add(batch.batch_id)
    for number, kind in enumerate(FACT_KINDS):
        found = view.history(kind)
        if kind.table not in _NOT_COPIED:
            add(number, kind, found)
        elif kind is RAW_OBJECT:
            add(number, kind, [r for r in found if r.record.dataset_id in names])
        elif kind.table not in {k.table for k in (*CURATED_KINDS, *SNAPSHOT_KINDS)}:
            add(number, kind, [r for r in found if getattr(r.record, "batch_id", None) in copied])
    return sorted(steps, key=lambda s: (s.at, s.order))


def _copy(steps: Iterator[_Step], target: MarketData, clock: _SetClock) -> None:
    with target.unit_of_work() as unit:
        for step in steps:
            clock.time = step.at
            assert step.kind is not None  # noqa: S101 - only batches have none
            unit.append_all(step.kind, [(r.record, r.times) for r in step.facts])


def _repeat(
    step: _Step,
    raw: dict[tuple[str, str], RawObject],
    store: RawStore,
    target: MarketData,
    clock: _SetClock,
) -> None:
    """Bring in the files of a committed batch again, as they were brought in then."""
    batch, commit = step.batch, step.commit
    assert batch is not None and commit is not None  # noqa: S101, PT018
    clock.time = step.at
    files = [raw[batch.dataset_id, digest] for digest in batch.inputs]
    bars = commit.rule_set != FACT_RULES
    target.ingest(
        IngestRequest(
            batch.dataset_id,
            batch.mapping if bars else None,
            tuple(IngestFile(f.original_name, store.open(f)) for f in files),
            correction=commit.correction,
            document=commit.document,
            complete=commit.complete,
            again=batch.generation > 1,
            origin=files[0].origin,
        )
    )
