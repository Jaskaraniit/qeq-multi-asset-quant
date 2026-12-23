"""What a snapshot says about itself: four statements and its warnings (P2-I16; AC-P2-18,
P2-D10, DATA §5.2.4)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from pg_stores import fresh_store
from pipeline import memory_store, utc
from snapshots import create, empty, full_store

from qeq.app.market_data.snapshot import RebuildSnapshot, Snapshots
from qeq.core.enums import AvailabilityClass, RevisionBasis
from qeq.core.errors import DomainValidationError
from qeq.data.model.dataset import AssessmentStatus, DatasetKind, RiskCategory
from qeq.data.model.snapshot import (
    Confidence,
    Label,
    ProfileEntry,
    Snapshot,
    SnapshotDataset,
    SnapshotManifest,
    SnapshotReference,
    SnapshotUniverse,
    SnapshotYear,
    confidence,
    labels,
    manifest_differences,
)
from qeq.data.model.universe import Completeness

STORES: dict[str, Callable[..., Any]] = {"memory": memory_store, "postgresql": fresh_store}
OBS, REP, MOD, UNK = (
    AvailabilityClass.OBSERVED,
    AvailabilityClass.PROVIDER_REPORTED,
    AvailabilityClass.MODELLED,
    AvailabilityClass.UNKNOWN,
)
FIRST, LATEST = RevisionBasis.FIRST_RELEASE, RevisionBasis.LATEST_ONLY
LOW, HIGH = RiskCategory.LOW, RiskCategory.HIGH


def dataset(
    name: str = "a",
    classes: tuple[AvailabilityClass, ...] = (OBS,),
    basis: RevisionBasis = FIRST,
    risk: RiskCategory = LOW,
    status: AssessmentStatus = AssessmentStatus.OWNER_APPROVED,
) -> SnapshotDataset:
    return SnapshotDataset(
        dataset_id=name,
        kind=DatasetKind.BAR_DAILY,
        schema_version=1,
        declaration_version=1,
        declaration_hash="a" * 64,
        provider_hash="a" * 64,
        availability_rule="x/1",
        availability_rule_hash="a" * 64,
        revision_basis=basis,
        risk=risk,
        assessment=status,
        assessment_version=1,
        assessment_hash="a" * 64,
        decision_version=1,
        declarations_used=(1,),
        mappings=("m/1",),
        mapping_hashes=("a" * 64,),
        rule_sets=("blocking/1",),
        raw=(),
        partitions=(),
        first=None,
        last=None,
        refused=0,
        refused_hash="a" * 64,
        profile=tuple(sorted(ProfileEntry(2024, c, 1) for c in classes)),
    )


def years(*values: Completeness) -> tuple[SnapshotUniverse, ...]:
    entries = tuple(SnapshotYear("XNSE", 2020 + n, value) for n, value in enumerate(values))
    return (SnapshotUniverse("u", 1, entries),)


COMPLETE = years(Completeness.COMPLETE)


def manifest(*datasets: SnapshotDataset, universes: Any = COMPLETE) -> SnapshotManifest:
    return SnapshotManifest(utc("2026-12-22T00:00:00"), datasets, universes, (), 0)


@pytest.mark.parametrize(
    ("made", "expected"),
    [
        ((dataset(classes=(OBS, REP)),), Confidence.OBSERVED),
        ((dataset(classes=(OBS, MOD)),), Confidence.MODELLED),
        ((dataset(classes=(OBS,), basis=RevisionBasis.VINTAGED),), Confidence.OBSERVED),
        ((dataset(classes=(OBS,), basis=LATEST),), Confidence.RESTATED),
        ((dataset(classes=(MOD,), basis=LATEST),), Confidence.RESTATED),
        ((dataset(classes=(OBS,), basis=RevisionBasis.UNKNOWN),), Confidence.RESTATED),
        ((dataset(classes=(OBS,), basis=LATEST, risk=HIGH),), Confidence.UNVERIFIED),
        ((dataset(classes=(OBS,), risk=HIGH),), Confidence.OBSERVED),
        ((dataset(classes=(OBS, UNK)),), Confidence.UNVERIFIED),
        # The worst dataset decides, in either order.
        ((dataset("a", (MOD,)), dataset("b", (OBS,), LATEST)), Confidence.RESTATED),
        ((dataset("a", (OBS,), LATEST), dataset("b", (MOD,))), Confidence.RESTATED),
        ((dataset("a", (OBS,)), dataset("b", (UNK,))), Confidence.UNVERIFIED),
    ],
)
def test_the_confidence_is_that_of_the_worst_dataset(made: Any, expected: Confidence) -> None:
    assert confidence(manifest(*made)) is expected


@pytest.mark.parametrize(
    ("made", "expected"),
    [
        (manifest(dataset()), set()),
        (
            manifest(dataset("a"), dataset("b", status=AssessmentStatus.PROPOSED)),
            {Label.ASSESSMENT_PENDING},
        ),
        (
            manifest(dataset(status=AssessmentStatus.REASSESSMENT_REQUIRED)),
            {Label.ASSESSMENT_PENDING},
        ),
        (
            manifest(dataset(), universes=years(Completeness.COMPLETE, Completeness.UNKNOWN)),
            {Label.UNIVERSE_INCOMPLETE},
        ),
        (manifest(dataset(), universes=()), {Label.UNIVERSE_INCOMPLETE}),
        (manifest(dataset(classes=(MOD,))), {Label.MODELLED_AVAILABILITY}),
        (manifest(dataset(basis=LATEST)), {Label.RESTATED_HISTORY}),
        (manifest(dataset(classes=(UNK,))), {Label.UNKNOWN_AVAILABILITY}),
    ],
)
def test_each_warning_has_its_own_cause(made: SnapshotManifest, expected: set[Label]) -> None:
    assert set(labels(made)) == expected


def test_the_worst_year_decides_the_completeness() -> None:
    made = manifest(
        dataset(),
        universes=years(Completeness.UNKNOWN, Completeness.INCOMPLETE, Completeness.COMPLETE),
    )
    assert made.completeness is Completeness.INCOMPLETE


@pytest.mark.parametrize("store", sorted(STORES))
def test_the_four_statements_are_apart(store: str, tmp_path: Path) -> None:
    pipeline = full_store(tmp_path, STORES[store])
    snapshot_id = create(pipeline)
    use = Snapshots(pipeline.data)
    said = use.describe(snapshot_id)
    assert said.reproducible is None  # nobody has tried
    assert said.completeness is Completeness.UNKNOWN
    assert (said.rule_sets, said.refused) == (("blocking/1", "facts/1"), 1)
    assert len(said.not_approved) == 10
    assert said.confidence is Confidence.RESTATED
    assert said.labels == (
        Label.ASSESSMENT_PENDING,
        Label.UNIVERSE_INCOMPLETE,
        Label.MODELLED_AVAILABILITY,
        Label.RESTATED_HISTORY,
    )
    report = RebuildSnapshot(pipeline.data, empty(STORES[store])).verify(snapshot_id)
    after = use.describe(snapshot_id, report)
    # A successful rebuild changes the first statement and none of the others.
    assert replace(after, reproducible=None) == said
    assert after.reproducible is True
    assert use.describe(snapshot_id, replace(report, rebuilt_id="0" * 64)).reproducible is False
    with pytest.raises(ValueError, match="another snapshot"):
        use.describe(snapshot_id, replace(report, snapshot_id="0" * 64))


def test_differences_name_what_is_missing() -> None:
    one, other = manifest(dataset("a")), manifest(dataset("a"), dataset("b"), universes=())
    assert manifest_differences(one, one) == ()
    assert manifest_differences(one, other) == ("b", "universes.u")
    assert manifest_differences(other, one) == ("b", "universes.u")


GOOD = manifest(dataset())


@pytest.mark.parametrize(
    "make",
    [
        lambda: replace(GOOD, datasets=()),
        lambda: replace(GOOD, datasets=(dataset("b"), dataset("a"))),
        lambda: replace(GOOD, datasets=(dataset("a"), dataset("a"))),
        lambda: replace(dataset(), raw=("b" * 64, "a" * 64)),
        lambda: replace(dataset(), first=utc("2024-01-01T00:00:00").date()),
        lambda: SnapshotUniverse("u", 1, years(*[Completeness.COMPLETE] * 2)[0].years[::-1]),
        lambda: SnapshotReference("listing", -1, "a" * 64),
        lambda: SnapshotReference("listing", 1, "A" * 64),
        lambda: ProfileEntry(2024, OBS, 0),
        lambda: Snapshot("x", GOOD, utc("2026-12-22T00:00:00"), (), 0, ()),
        lambda: Snapshot("a" * 64, GOOD, utc("2026-12-21T00:00:00"), (), 0, ()),
    ],
)
def test_a_record_checks_itself(make: Callable[[], object]) -> None:
    with pytest.raises(DomainValidationError):
        make()
