"""Building the manifest of a snapshot, and reading through one (P2-I16; P2-D10).

A manifest is a function of a set of rows, a set of reference records and a set of
versions. Everything is sorted by a unique key and written in the canonical encoding, so the
order of rows, and how they were split into files and batches, cannot matter. What a read
can use is in the manifest; how it came here is stored beside it.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Final

import pyarrow as pa

from qeq.core.enums import AvailabilityClass
from qeq.core.errors import DataIntegrityError, DataValidationError, NotFoundError
from qeq.core.ports import Clock
from qeq.core.serialization import SchemaRegistry, content_hash
from qeq.data.batches import BATCH_COMMIT
from qeq.data.calendars.repository import CALENDAR, CLOSING_RULE, GROUP_MEMBER, SESSION
from qeq.data.corporate_actions.repository import ACTION_REFERENCE, CORPORATE_ACTION
from qeq.data.datasets import ASSESSMENT, AVAILABILITY_RULE, DECLARATION, MAPPING, PROVIDER
from qeq.data.facts import FactKind, FactStore
from qeq.data.fx.reader import FxReader, RateSeriesReader
from qeq.data.fx.series import SERIES
from qeq.data.model.bar_table import AVAILABILITY_CODES, BAR_SCHEMA_VERSION
from qeq.data.model.curated import CuratedFile
from qeq.data.model.dataset import DatasetDeclaration, DatasetKind
from qeq.data.model.rates import ValueTable
from qeq.data.model.snapshot import (
    MANIFEST_SCHEMA,
    ProfileEntry,
    Snapshot,
    SnapshotDataset,
    SnapshotFile,
    SnapshotManifest,
    SnapshotPartition,
    SnapshotReference,
    SnapshotUniverse,
    SnapshotYear,
    SnapshotYearReason,
)
from qeq.data.model.stored_table import logical_hash
from qeq.data.model.universe import Completeness, UniverseDefinition
from qeq.data.pit.reader import DatasetReader
from qeq.data.pit.selection import Revision
from qeq.data.pit.view import RecordedFacts
from qeq.data.ports import CuratedStore, TableStore, ValueStore
from qeq.data.quality import REJECTION, REPORT
from qeq.data.reference import IDENTIFIER, INSTRUMENT, LISTING, LISTING_SPEC
from qeq.data.repositories import Repositories
from qeq.data.universe.completeness import completeness, of_bars
from qeq.data.universe.reader import UniverseReader
from qeq.data.universe.repository import COMPLETENESS, MEMBER, UNIVERSE

__all__ = [
    "Contents",
    "SnapshotRequest",
    "SnapshotView",
    "contents",
    "manifest_hash",
    "references",
]

_CLASSES: Final = {code: name for name, code in AVAILABILITY_CODES.items()}
_VALUES: Final = (DatasetKind.FX_FIXING, DatasetKind.RATE_SERIES)
#: Fields of a corporate action that say how the record came here.
_LINEAGE: Final = ("batch_id", "recorded_at")


@dataclass(frozen=True, slots=True)
class SnapshotRequest:
    """What a snapshot is about. Nothing is added silently: a dataset that a read would
    need and that is not named is an error."""

    datasets: tuple[str, ...]
    #: The latest moment at which the snapshot may be asked.
    knowledge_ceiling: datetime
    universes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Contents:
    """The manifest, and what is stored beside it."""

    manifest: SnapshotManifest
    files: tuple[CuratedFile, ...]
    reasons: tuple[SnapshotYearReason, ...]
    issues: int
    libraries: tuple[str, ...]


def manifest_hash(manifest: SnapshotManifest, registry: SchemaRegistry) -> str:
    """The snapshot ID."""
    return registry.encode(MANIFEST_SCHEMA, 1, manifest).content_hash()


def _refuse(message: str, reason: str) -> DataValidationError:
    return DataValidationError(message, details={"reason": reason})


def contents(
    store: FactStore,
    ceiling: datetime,
    tables: tuple[CuratedStore, ValueStore],
    request: SnapshotRequest,
    clock: Clock,
    registry: SchemaRegistry,
) -> Contents:
    """What a snapshot of ``request`` holds, from the facts recorded up to ``ceiling``."""
    return _builder(store, ceiling, tables, request, clock, registry).build()


def references(
    store: FactStore,
    ceiling: datetime,
    tables: tuple[CuratedStore, ValueStore],
    request: SnapshotRequest,
    clock: Clock,
    registry: SchemaRegistry,
) -> tuple[SnapshotReference, ...]:
    """Only the hashes of the reference records, without reading a file."""
    return _builder(store, ceiling, tables, request, clock, registry).references()


def _builder(
    store: FactStore,
    ceiling: datetime,
    tables: tuple[CuratedStore, ValueStore],
    request: SnapshotRequest,
    clock: Clock,
    registry: SchemaRegistry,
) -> _Builder:
    view = RecordedFacts(store, ceiling)
    return _Builder(view, tables, request, Repositories(view, clock, registry), registry)


class _Builder:
    def __init__(
        self,
        view: RecordedFacts,
        tables: tuple[CuratedStore, ValueStore],
        request: SnapshotRequest,
        facts: Repositories,
        registry: SchemaRegistry,
    ) -> None:
        self._view, self._request = view, request
        self._facts, self._registry = facts, registry
        self._bars, self._values = tables
        if not request.datasets or len(set(request.datasets)) != len(request.datasets):
            raise _refuse("name at least one dataset, each once", "datasets")
        self._declared = {name: facts.datasets.declaration(name) for name in request.datasets}
        self._universes = [facts.universes.definition(name) for name in request.universes]
        for universe in self._universes:
            if universe.dataset_id not in self._declared:
                raise _refuse(
                    f"{universe.universe_id} needs the dataset {universe.dataset_id}",
                    "missing_dataset",
                )
        for data in self._declared.values():
            if data.kind is DatasetKind.ADJUSTED_BY_PROVIDER:
                raise _refuse(f"{data.dataset_id} holds values that a provider adjusted", "kind")
        self._files = {name: facts.curated.of_dataset(name) for name in self._declared}
        self._venues = {
            venue
            for data in self._declared.values()
            if data.kind is DatasetKind.BAR_DAILY
            for venue in data.venues
        } | {venue for universe in self._universes for venue in universe.venues}
        listings = [r for r in view.history(LISTING) if r.record.exchange.mic in self._venues]
        self._listings = {r.record.listing_id for r in listings}
        self._instruments = {r.record.instrument_id for r in listings}
        self._actions = self._relevant_actions()
        self._sources = {
            r.record.ca_id: r.record.dataset_id for r in view.history(ACTION_REFERENCE)
        }
        named = {self._sources[i] for i in self._actions if i in self._sources}
        missing = sorted(named - self._declared.keys())
        if missing:
            raise _refuse(
                f"corporate actions of these listings come from {', '.join(missing)}: "
                "name it as well",
                "missing_dataset",
            )

    def _relevant_actions(self) -> dict[Any, list[Revision[Any]]]:
        """The whole history of every action that ever was about one of the instruments."""
        found = defaultdict(list)
        for revision in self._view.history(CORPORATE_ACTION):
            found[revision.record.ca_id].append(revision)
        return {
            ca_id: history
            for ca_id, history in found.items()
            if any(r.record.instrument_id in self._instruments for r in history)
        }

    def build(self) -> Contents:
        datasets = tuple(self._dataset(self._declared[name]) for name in sorted(self._declared))
        universes, reasons = self._completeness(datasets)
        manifest = SnapshotManifest(
            self._request.knowledge_ceiling,
            datasets,
            universes,
            self.references(),
            sum(ca_id not in self._sources for ca_id in self._actions),
        )
        return Contents(
            manifest,
            tuple(f for name in sorted(self._files) for f in self._files[name]),
            reasons,
            sum(len(self._facts.quality.issues(name)) for name in self._declared),
            (f"pyarrow {pa.__version__}",),
        )

    # -- datasets
    def _dataset(self, data: DatasetDeclaration) -> SnapshotDataset:
        name, datasets = data.dataset_id, self._facts.datasets
        assessment = datasets.assessment(name)
        decisions = datasets.decisions(name)
        commits = self._view.history(BATCH_COMMIT, dataset_id=name)
        known = {b.batch_id: b for b in self._facts.batches.of_dataset(name)}
        batches = [known[c.record.batch_id] for c in commits]
        mappings = sorted({b.mapping for b in batches})
        partitions, profile = self._partitions(data)
        if data.kind in (DatasetKind.CORPORATE_ACTION, DatasetKind.UNIVERSE):
            profile, first, last = self._dated_facts(data)
        else:
            files = self._files[name]
            first = min((f.first_session for f in files), default=None)
            last = max((f.last_session for f in files), default=None)
        refused = self._refused(name) if data.kind is DatasetKind.BAR_DAILY else []
        rule = datasets.rule(data.availability_rule)
        return SnapshotDataset(
            dataset_id=name,
            kind=data.kind,
            schema_version=self._schema_version(data.kind),
            declaration_version=data.version,
            declaration_hash=datasets.hash_of(DECLARATION, data),
            provider_hash=datasets.hash_of(PROVIDER, datasets.provider(data.provider)),
            availability_rule=rule.rule_id,
            availability_rule_hash=datasets.hash_of(AVAILABILITY_RULE, rule),
            revision_basis=data.revision_basis,
            risk=assessment.risk,
            assessment=datasets.status(name),
            assessment_version=assessment.version,
            assessment_hash=datasets.hash_of(ASSESSMENT, assessment),
            decision_version=max((d.version for d in decisions), default=None),
            declarations_used=self._declarations_used(name, [c.times.recorded_at for c in commits]),
            mappings=tuple(mappings),
            mapping_hashes=tuple(
                datasets.hash_of(MAPPING, datasets.mapping(m))
                for m in mappings
                if data.kind is DatasetKind.BAR_DAILY
            ),
            rule_sets=tuple(sorted({c.record.rule_set for c in commits})),
            raw=tuple(sorted({digest for b in batches for digest in b.inputs})),
            partitions=partitions,
            first=first,
            last=last,
            refused=len(refused),
            refused_hash=content_hash(refused),
            profile=profile,
        )

    @staticmethod
    def _schema_version(kind: DatasetKind) -> int | None:
        if kind is DatasetKind.BAR_DAILY:
            return BAR_SCHEMA_VERSION
        return ValueTable.VERSION if kind in _VALUES else None

    def _declarations_used(self, name: str, moments: Iterable[datetime]) -> tuple[int, ...]:
        """The declarations under which the batches were read. A batch does not say it
        itself, but both have the time at which they were recorded."""
        versions = [
            (r.times.recorded_at, r.record.version)
            for r in self._view.history(DECLARATION, dataset_id=name)
        ]
        return tuple(sorted({max(v for t, v in versions if t <= at) for at in moments}))

    def _partitions(
        self, data: DatasetDeclaration
    ) -> tuple[tuple[SnapshotPartition, ...], tuple[ProfileEntry, ...]]:
        groups = defaultdict(list)
        for file in self._files[data.dataset_id]:
            groups[file.partition].append(file)
        store: TableStore[Any] = self._values if data.kind in _VALUES else self._bars
        found, counts = [], Counter[tuple[int, AvailabilityClass]]()
        for partition, files in groups.items():
            table = store.read(files)
            found.append(
                SnapshotPartition(partition.venue, partition.year, len(table), logical_hash(table))
            )
            for entry in pa.array(table.arrow["availability_class"]).value_counts().to_pylist():
                counts[partition.year, _CLASSES[entry["values"]]] += entry["counts"]
        return tuple(sorted(found)), _profile(counts)

    def _dated_facts(
        self, data: DatasetDeclaration
    ) -> tuple[tuple[ProfileEntry, ...], date | None, date | None]:
        """For actions and memberships: their public times by year, and the days they span."""
        days: list[date] = []
        counts = Counter[tuple[int, AvailabilityClass]]()
        if data.kind is DatasetKind.CORPORATE_ACTION:
            for ca_id, history in self._actions.items():
                if self._sources.get(ca_id) != data.dataset_id:
                    continue
                for revision in history:
                    days.append(revision.record.ex_date)
                    counts[days[-1].year, revision.times.availability_class] += 1
        else:
            names = [u.universe_id for u in self._universes if u.dataset_id == data.dataset_id]
            for member in (m for n in names for m in self._facts.universes.memberships(n)):
                days.append(member.record.valid_from)
                counts[days[-1].year, member.times.availability_class] += 1
                if member.record.valid_to is not None:
                    days.append(member.record.valid_to)
        return _profile(counts), min(days, default=None), max(days, default=None)

    def _refused(self, name: str) -> list[list[object]]:
        """Listing and day of the refused rows of every batch's last run."""
        batches = {b.batch_id for b in self._facts.batches.of_dataset(name)}
        last: dict[str, int] = {}
        for report in (r.record for r in self._view.history(REPORT)):
            last[report.batch_id] = max(last.get(report.batch_id, 0), report.attempt)
        found = {
            (str(r.listing_id), r.session_date)
            for r in (item.record for item in self._view.history(REJECTION))
            if r.batch_id in batches
            and r.attempt == last[r.batch_id]
            and r.listing_id is not None
            and r.session_date is not None
        }
        return [list(pair) for pair in sorted(found)]

    # -- completeness
    def _completeness(
        self, datasets: Sequence[SnapshotDataset]
    ) -> tuple[tuple[SnapshotUniverse, ...], tuple[SnapshotYearReason, ...]]:
        bars = {d.dataset_id: d for d in datasets if d.kind is DatasetKind.BAR_DAILY}
        ends = [d for data in bars.values() for d in (data.first, data.last) if d is not None]
        found: list[SnapshotUniverse] = []
        reasons: list[SnapshotYearReason] = []

        def add(
            name: str,
            version: int | None,
            venues: Iterable[str],
            years: Iterable[int],
            verdict: Callable[[str, int], tuple[Completeness, str]],
        ) -> None:
            entries = []
            for venue in sorted(venues):
                for year in years:
                    value, why = verdict(venue, year)
                    entries.append(SnapshotYear(venue, year, value))
                    reasons.append(SnapshotYearReason(name, venue, year, why))
            found.append(SnapshotUniverse(name, version, tuple(entries)))

        for name, data in bars.items():
            years = () if data.first is None else _years([data.first, data.last or data.first])
            add(
                name,
                None,
                self._declared[name].venues,
                years,
                lambda venue, year, name=name: self._of_bars(bars[name], venue, year),  # type: ignore[misc]
            )
        for universe in self._universes:

            def judged(
                venue: str, year: int, universe: UniverseDefinition = universe
            ) -> tuple[Completeness, str]:
                if universe.dataset_id in bars:
                    return self._of_bars(bars[universe.dataset_id], venue, year)
                return completeness(self._facts, universe, venue, year)

            starts = [
                m.record.valid_from for m in self._facts.universes.memberships(universe.universe_id)
            ]
            span = ends or [*starts, self._request.knowledge_ceiling.date()]
            add(universe.universe_id, universe.version, universe.venues, _years(span), judged)
        return tuple(sorted(found, key=lambda u: u.name)), tuple(sorted(reasons))

    def _of_bars(self, data: SnapshotDataset, venue: str, year: int) -> tuple[Completeness, str]:
        if not any((p.venue, p.year) == (venue, year) for p in data.partitions):
            return Completeness.INCOMPLETE, f"{data.dataset_id} has no bars at all"
        return of_bars(self._facts, data.dataset_id, venue, year)

    # -- reference records
    def references(self) -> tuple[SnapshotReference, ...]:
        calendars = {venue.lower() for venue in self._venues}
        universes = {u.universe_id for u in self._universes}
        used: list[tuple[FactKind[Any], Callable[[Any], bool]]] = [
            (INSTRUMENT, lambda r: r.instrument_id in self._instruments),
            (LISTING, lambda r: r.listing_id in self._listings),
            (IDENTIFIER, lambda r: r.instrument_id in self._instruments),
            (LISTING_SPEC, lambda r: r.listing_id in self._listings),
            (CALENDAR, lambda r: r.calendar_id in calendars),
            (SESSION, lambda r: r.calendar_id in calendars),
            (CLOSING_RULE, lambda r: r.mic in self._venues),
            (GROUP_MEMBER, lambda r: r.listing_id in self._listings),
            (CORPORATE_ACTION, lambda r: r.ca_id in self._actions),
            (ACTION_REFERENCE, lambda r: r.ca_id in self._actions),
            (UNIVERSE, lambda r: r.universe_id in universes),
            (MEMBER, lambda r: r.universe_id in universes),
            (COMPLETENESS, lambda r: r.universe_id in universes),
            (SERIES, lambda r: r.dataset_id in self._declared),
        ]
        found = []
        for kind, wanted in used:
            entries = [self._entry(kind, r) for r in self._view.history(kind) if wanted(r.record)]
            entries.sort(key=lambda e: (e["key"], e["revision"]))
            found.append(SnapshotReference(kind.table, len(entries), content_hash(entries)))
        return tuple(sorted(found))

    def _entry(self, kind: FactKind[Any], item: Revision[Any]) -> dict[str, Any]:
        """A record with its public times. When QEQ recorded it is lineage; so is the event
        time that a store fills in for a record that came without any times."""
        record = self._registry.encode(kind.schema, kind.version, item.record)
        data = {k: v for k, v in record.data.items() if k not in _LINEAGE}
        times = item.times
        return {
            "key": [str(value) for value in kind.key_of(kind.columns(item.record))],
            "revision": item.revision,
            "schema_version": kind.version,
            "record": data,
            "event": None if times.available_at is None else times.event,
            "available_at": times.available_at,
            "availability_class": times.availability_class,
            "availability_rule": times.availability_rule,
        }


def _profile(counts: Counter[tuple[int, AvailabilityClass]]) -> tuple[ProfileEntry, ...]:
    return tuple(sorted(ProfileEntry(*key, number) for key, number in counts.items()))


def _years(days: Sequence[date]) -> tuple[int, ...]:
    return tuple(range(min(days).year, max(days).year + 1))


class SnapshotView:
    """Readers that see exactly what the snapshot holds, whatever was stored since."""

    def __init__(
        self,
        facts: Repositories,
        tables: tuple[CuratedStore, ValueStore],
        snapshot: Snapshot,
        files: Sequence[SnapshotFile],
    ) -> None:
        """``facts`` must be limited to the snapshot's ``recorded_ceiling``."""
        self._facts = facts
        self._bars, self._values = tables
        self.snapshot = snapshot
        self._until = snapshot.manifest.knowledge_ceiling
        registered = {f.path: f for f in facts.curated.all()}
        self._files: dict[str, list[CuratedFile]] = defaultdict(list)
        for file in files:
            known = registered.get(file.path)
            if known is None or known.sha256 != file.sha256:
                raise DataIntegrityError(
                    f"{file.path} is not registered as the snapshot recorded it",
                    details={"reason": "other_file", "path": file.path},
                )
            self._files[known.partition.dataset_id].append(known)

    def _dataset(self, dataset_id: str, *kinds: DatasetKind) -> list[CuratedFile]:
        data = self.snapshot.manifest.dataset(dataset_id)
        if data is None or data.kind not in kinds:
            raise NotFoundError(
                f"the snapshot has no such dataset {dataset_id}", details={"reason": "dataset"}
            )
        return self._files[dataset_id]

    def bars(self, dataset_id: str) -> DatasetReader:
        """The bars of one dataset, with the reference records around them."""
        files = self._dataset(dataset_id, DatasetKind.BAR_DAILY)
        return DatasetReader(
            self._facts, self._bars, dataset_id, files, self.snapshot.snapshot_id, self._until
        )

    def universes(self) -> UniverseReader:
        names = {u.name for u in self.snapshot.manifest.universes if u.version is not None}
        return UniverseReader(self._facts, self.bars, self._until, names)

    def fixings(self, dataset_id: str) -> FxReader:
        files = self._dataset(dataset_id, DatasetKind.FX_FIXING)
        return FxReader(self._facts, self._values, dataset_id, files, self._until)

    def rates(self, dataset_id: str) -> RateSeriesReader:
        files = self._dataset(dataset_id, DatasetKind.RATE_SERIES)
        return RateSeriesReader(self._facts, self._values, dataset_id, files, self._until)
