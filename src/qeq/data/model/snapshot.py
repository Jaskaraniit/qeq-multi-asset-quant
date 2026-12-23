"""What a snapshot pins, and what may be said about it (P2-I16; P2-D10, DATA §5.4).

:class:`SnapshotManifest` holds everything that influences a read, and nothing that varies
between two builds of the same data. Its content hash is the snapshot ID. The ID says "the
same data under the same rules". It does not say that the data are complete, right or
approved; those statements are fields of the manifest and are reported on their own.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, fields
from datetime import date, datetime
from enum import StrEnum
from typing import Final

from qeq.core.enums import AvailabilityClass, RevisionBasis
from qeq.core.serialization import SchemaRegistry
from qeq.data.model._codec import register_record
from qeq.data.model._common import fail, instant
from qeq.data.model.batch import sha256_text
from qeq.data.model.dataset import AssessmentStatus, DatasetKind, RiskCategory
from qeq.data.model.reference import slug
from qeq.data.model.universe import Completeness, worst

__all__ = [
    "MANIFEST_SCHEMA",
    "SNAPSHOT_FILE_SCHEMA",
    "SNAPSHOT_SCHEMA",
    "Confidence",
    "Label",
    "ProfileEntry",
    "Snapshot",
    "SnapshotDataset",
    "SnapshotFile",
    "SnapshotManifest",
    "SnapshotPartition",
    "SnapshotReference",
    "SnapshotUniverse",
    "SnapshotYear",
    "SnapshotYearReason",
    "confidence",
    "labels",
    "manifest_differences",
    "register_snapshot_types",
]

_ID: Final = re.compile(r"[0-9a-f]{64}", re.ASCII)


class Confidence(StrEnum):
    """How far the times of the data can be trusted (DATA §5.2.4), from best to worst."""

    OBSERVED = "PIT_OBSERVED"
    MODELLED = "PIT_MODELLED"
    RESTATED = "PIT_RESTATED"
    UNVERIFIED = "PIT_UNVERIFIED"


class Label(StrEnum):
    """A warning that goes with every result from the snapshot."""

    ASSESSMENT_PENDING = "ASSESSMENT_PENDING"
    UNIVERSE_INCOMPLETE = "UNIVERSE_INCOMPLETE"
    MODELLED_AVAILABILITY = "MODELLED_AVAILABILITY"
    RESTATED_HISTORY = "RESTATED_HISTORY"
    UNKNOWN_AVAILABILITY = "UNKNOWN_AVAILABILITY"


def _count(value: object, path: str, minimum: int = 0) -> None:
    if type(value) is not int or value < minimum:
        raise fail(path, f"an int of at least {minimum}", "invalid_number")


@dataclass(frozen=True, slots=True, order=True)
class SnapshotPartition:
    """All rows of a dataset for one venue and year, whatever files they are in."""

    venue: str
    year: int
    rows: int
    #: Over the canonical rows in key order, without their lineage.
    content: str

    def __post_init__(self) -> None:
        _count(self.rows, "partition.rows", 1)
        sha256_text(self.content, "partition.content")


@dataclass(frozen=True, slots=True, order=True)
class ProfileEntry:
    """How many values of a year have which kind of public time."""

    year: int
    availability_class: AvailabilityClass
    values: int

    def __post_init__(self) -> None:
        _count(self.values, "profile.values", 1)


@dataclass(frozen=True, slots=True)
class SnapshotDataset:
    dataset_id: str
    kind: DatasetKind
    #: Version of the table layout; ``None`` for facts, which the references cover.
    schema_version: int | None
    declaration_version: int
    declaration_hash: str
    provider_hash: str
    availability_rule: str
    availability_rule_hash: str
    revision_basis: RevisionBasis
    risk: RiskCategory
    #: The assessment and the owner's decision, as they stood when the snapshot was made.
    assessment: AssessmentStatus
    assessment_version: int
    assessment_hash: str
    #: Version of the newest decision about the dataset; ``None`` if there is none.
    decision_version: int | None
    #: Of the declaration that was in force when each batch was committed.
    declarations_used: tuple[int, ...]
    #: ``name/version`` and content hash of each mapping; layouts of QEQ's own have no hash.
    mappings: tuple[str, ...]
    mapping_hashes: tuple[str, ...]
    rule_sets: tuple[str, ...]
    #: Checksums of the raw files of all committed batches.
    raw: tuple[str, ...]
    partitions: tuple[SnapshotPartition, ...]
    #: First and last day that the data are about; ``None`` if there are none.
    first: date | None
    last: date | None
    #: Listing and day of every refused row: they decide what an empty cell says.
    refused: int
    refused_hash: str
    profile: tuple[ProfileEntry, ...]

    def __post_init__(self) -> None:
        slug(self.dataset_id, "snapshot.dataset_id")
        for name in ("declarations_used", "mappings", "rule_sets", "raw", "partitions", "profile"):
            values = getattr(self, name)
            if tuple(sorted(set(values))) != values:
                raise fail(f"snapshot.{name}", "sorted, each once", "not_sorted")
        if (self.first is None) != (self.last is None):
            raise fail("snapshot.last", "both ends or none", "invalid_range")


@dataclass(frozen=True, slots=True, order=True)
class SnapshotYear:
    venue: str
    year: int
    completeness: Completeness


@dataclass(frozen=True, slots=True)
class SnapshotUniverse:
    """A universe with its completeness, or a dataset of bars taken as a whole market."""

    name: str
    #: Version of the definition; ``None`` for a dataset of bars.
    version: int | None
    years: tuple[SnapshotYear, ...]

    def __post_init__(self) -> None:
        slug(self.name, "snapshot.universe")
        if tuple(sorted(self.years)) != self.years:
            raise fail("snapshot.years", "sorted", "not_sorted")

    @property
    def completeness(self) -> Completeness:
        return worst(*(y.completeness for y in self.years))


@dataclass(frozen=True, slots=True, order=True)
class SnapshotReference:
    """The records of one kind that the snapshot's reads can use, with their public times."""

    kind: str
    revisions: int
    content: str

    def __post_init__(self) -> None:
        _count(self.revisions, "reference.revisions")
        sha256_text(self.content, "reference.content")


@dataclass(frozen=True, slots=True)
class SnapshotManifest:
    #: The latest knowledge time at which the snapshot may be asked.
    knowledge_ceiling: datetime
    datasets: tuple[SnapshotDataset, ...]
    universes: tuple[SnapshotUniverse, ...]
    references: tuple[SnapshotReference, ...]
    #: Corporate actions that belong to no dataset, so nobody can approve their source.
    unsourced_actions: int

    def __post_init__(self) -> None:
        ceiling = instant(self.knowledge_ceiling, "snapshot.knowledge_ceiling")
        object.__setattr__(self, "knowledge_ceiling", ceiling)
        for name, key in (
            ("datasets", "dataset_id"),
            ("universes", "name"),
            ("references", "kind"),
        ):
            keys = [getattr(entry, key) for entry in getattr(self, name)]
            if sorted(set(keys)) != keys:
                raise fail(f"snapshot.{name}", "sorted, each once", "not_sorted")
        if not self.datasets:
            raise fail("snapshot.datasets", "at least one dataset", "empty")

    @property
    def completeness(self) -> Completeness:
        return worst(*(u.completeness for u in self.universes))

    def dataset(self, dataset_id: str) -> SnapshotDataset | None:
        return next((d for d in self.datasets if d.dataset_id == dataset_id), None)


@dataclass(frozen=True, slots=True, order=True)
class SnapshotYearReason:
    """Why a year has its completeness, in words."""

    name: str
    venue: str
    year: int
    reason: str


@dataclass(frozen=True, slots=True)
class Snapshot:
    """A stored snapshot: the manifest, and beside it what does not belong to its identity."""

    snapshot_id: str
    manifest: SnapshotManifest
    #: Facts that QEQ recorded later do not exist for this snapshot.
    recorded_ceiling: datetime
    reasons: tuple[SnapshotYearReason, ...]
    #: Open quality issues of its datasets when it was made.
    issues: int
    #: ``name version`` of the libraries that wrote and read the files.
    libraries: tuple[str, ...]

    def __post_init__(self) -> None:
        if not _ID.fullmatch(self.snapshot_id):
            raise fail("snapshot.snapshot_id", "a SHA-256 in lowercase hex", "invalid_hash")
        ceiling = instant(self.recorded_ceiling, "snapshot.recorded_ceiling")
        object.__setattr__(self, "recorded_ceiling", ceiling)
        if self.manifest.knowledge_ceiling > ceiling:
            raise fail(
                "snapshot.knowledge_ceiling", "not after the snapshot was made", "future_ceiling"
            )


@dataclass(frozen=True, slots=True)
class SnapshotFile:
    """A curated file that a snapshot reads. It may never be removed."""

    snapshot_id: str
    path: str
    sha256: str

    def __post_init__(self) -> None:
        sha256_text(self.snapshot_id, "snapshot_file.snapshot_id")
        sha256_text(self.sha256, "snapshot_file.sha256")


def confidence(manifest: SnapshotManifest) -> Confidence:
    """The label of a run that reads everything in the snapshot (DATA §5.2.4).

    Restated values of a high-risk dataset need a waiver of the owner. There is no such
    waiver yet, so they give the worst label.
    """
    found = Confidence.OBSERVED
    for data in manifest.datasets:
        classes = {entry.availability_class for entry in data.profile}
        restated = data.revision_basis in (RevisionBasis.LATEST_ONLY, RevisionBasis.UNKNOWN)
        if AvailabilityClass.UNKNOWN in classes or (restated and data.risk is RiskCategory.HIGH):
            return Confidence.UNVERIFIED
        if restated:
            found = Confidence.RESTATED
        elif AvailabilityClass.MODELLED in classes and found is Confidence.OBSERVED:
            found = Confidence.MODELLED
    return found


def labels(manifest: SnapshotManifest) -> tuple[Label, ...]:
    """The warnings that follow from the manifest. None is ever dropped because the ID is
    stable: wrong and incomplete data have a stable ID too."""
    classes = {e.availability_class for d in manifest.datasets for e in d.profile}
    bases = {d.revision_basis for d in manifest.datasets}
    holds = {
        Label.ASSESSMENT_PENDING: any(
            d.assessment is not AssessmentStatus.OWNER_APPROVED for d in manifest.datasets
        ),
        Label.UNIVERSE_INCOMPLETE: manifest.completeness is not Completeness.COMPLETE,
        Label.MODELLED_AVAILABILITY: AvailabilityClass.MODELLED in classes,
        Label.RESTATED_HISTORY: bool(bases & {RevisionBasis.LATEST_ONLY, RevisionBasis.UNKNOWN}),
        Label.UNKNOWN_AVAILABILITY: AvailabilityClass.UNKNOWN in classes,
    }
    return tuple(label for label in Label if holds[label])


def manifest_differences(one: SnapshotManifest, other: SnapshotManifest) -> tuple[str, ...]:
    """The names of the entries that differ, for example ``syn-bars.partitions``."""
    found = [
        name
        for name in ("knowledge_ceiling", "unsourced_actions")
        if getattr(one, name) != getattr(other, name)
    ]
    first, second = ({d.dataset_id: d for d in m.datasets} for m in (one, other))
    for name in sorted(first.keys() | second.keys()):
        left, right = first.get(name), second.get(name)
        if left is None or right is None:
            found.append(name)
            continue
        found += [
            f"{name}.{f.name}"
            for f in fields(SnapshotDataset)
            if getattr(left, f.name) != getattr(right, f.name)
        ]
    for group, key in (("universes", "name"), ("references", "kind")):
        entries = [{getattr(e, key): e for e in getattr(m, group)} for m in (one, other)]
        found += [
            f"{group}.{name}"
            for name in sorted(entries[0].keys() | entries[1].keys())
            if entries[0].get(name) != entries[1].get(name)
        ]
    return tuple(found)


MANIFEST_SCHEMA: Final = "qeq.data.snapshot_manifest"
SNAPSHOT_SCHEMA: Final = "qeq.data.snapshot"
SNAPSHOT_FILE_SCHEMA: Final = "qeq.data.snapshot_file"


def register_snapshot_types(registry: SchemaRegistry) -> None:
    register_record(registry, MANIFEST_SCHEMA, 1, SnapshotManifest)
    register_record(registry, SNAPSHOT_SCHEMA, 1, Snapshot)
    register_record(registry, SNAPSHOT_FILE_SCHEMA, 1, SnapshotFile)
