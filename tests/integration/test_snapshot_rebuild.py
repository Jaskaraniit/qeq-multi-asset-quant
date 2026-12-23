"""The same data give the same snapshot, and nothing stored later changes it (P2-I16;
AC-P2-18, gate NG-4). On PostgreSQL and Parquet, and in memory."""

from __future__ import annotations

import json
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import synthetic_datasets as syn
import synthetic_market as market
from fixings import USDINR, import_values, value
from hypothesis import given, settings
from hypothesis import strategies as st
from loader import CASES_ROOT, load_case
from pg_stores import fresh_store
from pipeline import MovingClock, Pipeline, memory_store, utc
from planted import import_actions
from snapshots import (
    DATASETS,
    FIRST,
    JUNE,
    REQUEST,
    SECOND,
    SPLIT,
    K,
    correct_by_hand,
    create,
    empty,
    everything,
    full_store,
    ingest,
    manifest,
)
from synthetic_market import ALPHA, BETA, GAMMA, row
from universes import MARKET, import_members, member

from qeq.app.market_data import MarketData
from qeq.app.market_data.snapshot import CreateSnapshot, RebuildSnapshot, Snapshots
from qeq.assets.instrument import Instrument
from qeq.core.enums import AssetClass
from qeq.core.errors import (
    DataIntegrityError,
    DataValidationError,
    DomainValidationError,
    NotFoundError,
)
from qeq.data.corporate_actions.repository import ACTION_REFERENCE
from qeq.data.model.commit import Scope
from qeq.data.model.dataset import DatasetKind
from qeq.data.model.knowledge import Recorder
from qeq.data.model.snapshot import MANIFEST_SCHEMA, manifest_differences
from qeq.data.model.universe import Completeness, CompletenessRecord
from qeq.data.pit.panel import SessionRange
from qeq.data.snapshots import SNAPSHOT_KINDS
from qeq.infra.db.facts import fact_problems
from qeq.schema_catalog import build_schema_registry

STORES: dict[str, Callable[..., Any]] = {"memory": memory_store, "postgresql": fresh_store}
CASE = load_case(CASES_ROOT / "snapshot" / "S001-end-to-end.json")
GOLDEN: Any = CASE.expected
CONTROL: Any = load_case(CASES_ROOT / "snapshot" / "S002-wrong-and-incomplete.json").expected
YEARS = ("2024", "2026")


@pytest.fixture(params=sorted(STORES))
def make(request: pytest.FixtureRequest) -> Any:
    return STORES[request.param]


# ----------------------------------------------------------------------------- the same data


@pytest.mark.parametrize(
    "batches",
    [((FIRST,), (SECOND,)), ((FIRST, SECOND),), ((SECOND,), (FIRST,))],
    ids=["two batches", "one batch", "other order"],
)
def test_the_id_is_the_committed_one_for_every_batch_split(
    make: Any, batches: Any, tmp_path: Path
) -> None:
    pipeline = full_store(tmp_path, make, batches)
    snapshot_id = create(pipeline)
    made = build_schema_registry().encode(MANIFEST_SCHEMA, 1, manifest(pipeline, snapshot_id))
    assert json.loads(made.to_bytes()) == CASE.inputs["manifest"]
    assert snapshot_id == GOLDEN["snapshot_id"]


def test_a_rebuild_from_raw_files_gives_the_same_id(make: Any, tmp_path: Path) -> None:
    pipeline = full_store(tmp_path, make)
    correct_by_hand(pipeline)
    snapshot_id = create(pipeline)
    # What comes in later has no part in it.
    pipeline.ingest([row(GAMMA, "2024-06-14", "51")], utc("2026-12-25T09:00:00"))
    report = RebuildSnapshot(pipeline.data, empty(make)).verify(snapshot_id)
    assert report.same, report.differences
    assert (report.rebuilt_id, report.differences) == (snapshot_id, ())
    assert (report.batches, report.raw_files) == (6, 9)
    assert Snapshots(pipeline.data).describe(snapshot_id, report).reproducible is True


def test_a_rebuild_finds_rows_that_no_raw_file_explains(tmp_path: Path) -> None:
    """The negative control: a target that loses one batch."""
    pipeline = full_store(tmp_path)
    snapshot_id = create(pipeline)
    calls: list[str] = []

    class Forgetful(MarketData):
        def ingest(self, request: Any) -> Any:
            calls.append(request.dataset_id)
            return None if calls == ["syn-bars", "syn-bars"] else super().ingest(request)

    opened = empty()

    @contextmanager
    def losing(clock: Any) -> Any:
        with opened(clock) as data:
            yield Forgetful(**{n: getattr(data, n) for n in data.__dataclass_fields__})

    report = RebuildSnapshot(pipeline.data, losing).verify(snapshot_id)
    assert not report.same
    assert "syn-bars.partitions" in report.differences
    assert "syn-bars.raw" in report.differences
    assert not [d for d in report.differences if d.startswith(("syn-fx", "references"))]


def test_making_it_twice_stores_it_once(make: Any, tmp_path: Path) -> None:
    pipeline = full_store(tmp_path, make)
    first = create(pipeline)
    with pipeline.store.unit_of_work() as unit:
        before = unit.snapshots.get(first)
    assert create(pipeline) == first
    with pipeline.store.unit_of_work() as unit:
        assert unit.snapshots.get(first) == before
        used = {f.path for f in unit.snapshots.files(first)}
        assert used == {f.path for n in DATASETS for f in unit.curated.of_dataset(n)}
        assert unit.snapshots.paths_in_use() == used


@settings(max_examples=100, deadline=None)
@given(st.randoms(use_true_random=False))
def test_the_order_of_rows_and_files_does_not_matter(
    tmp_path_factory: pytest.TempPathFactory, random: Any
) -> None:
    """The store hands out its rows and files in any order; other lineage, same ID."""
    if not _PREPARED:
        _PREPARED.append(full_store(tmp_path_factory.mktemp("order")))
    pipeline = _PREPARED[0]
    held = pipeline.data.curated

    class Shuffled:
        def read(self, files: Any) -> Any:
            files = random.sample(files, len(files))
            table = held.read(files)
            order = random.sample(range(len(table)), len(table))
            return type(table)(table.arrow.take(order))

    data = MarketData(
        pipeline.data.unit_of_work,
        pipeline.data.raw,
        Shuffled(),  # type: ignore[arg-type]
        pipeline.data.values,
        pipeline.clock,
        pipeline.data.ids,
    )
    assert CreateSnapshot(data).run(REQUEST) == GOLDEN["snapshot_id"]


_PREPARED: list[Pipeline] = []


# ------------------------------------------------------------------------------ other data


def _with_unit(pipeline: Pipeline, work: Callable[[Any], object]) -> None:
    with pipeline.store.unit_of_work() as unit:
        work(unit)


def _price(p: Pipeline) -> None:
    p.ingest([row(GAMMA, "2024-06-11", "50.01")])


def _raw_only(p: Pipeline) -> None:
    p.ingest([row(GAMMA, "2024-06-11", "50")])


def _refused_day(p: Pipeline) -> None:
    p.ingest([row(GAMMA, "2024-06-14", "50", low="60")])


def _mapping(p: Pipeline) -> None:
    _with_unit(p, lambda u: u.datasets.add_mapping(replace(market.MAPPING, mapping_id="syn/2")))
    p.ingest([row(GAMMA, "2024-06-11", "50")], mapping="syn/2")


def _declare(p: Pipeline, **change: Any) -> None:
    made = syn.declaration(version=2, **change)
    _with_unit(p, lambda u: u.datasets.register(made, syn.assessment(u.datasets, made, version=2)))


def _rule(p: Pipeline) -> None:
    _with_unit(p, lambda u: u.datasets.add_rule(syn.rule("syn-eod/2", "18:00")))
    _declare(p, availability_rule="syn-eod/2")


def _approval(p: Pipeline) -> None:
    _with_unit(p, lambda u: u.datasets.record_decision(syn.decision(u.datasets)))


def _provider(p: Pipeline) -> None:
    _with_unit(p, lambda u: u.datasets.add_provider(replace(syn.PROVIDER, version=2)))


def _name(p: Pipeline) -> None:
    _with_unit(
        p,
        lambda u: u.instruments.put(
            Instrument(BETA.instrument_id, AssetClass.EQUITY, "Another name")
        ),
    )


def _listing_end(p: Pipeline) -> None:
    ended = replace(BETA, end=date(2024, 7, 1)).listing
    known = market.at(Recorder(p.clock), "XNSE", date(2024, 7, 1))
    _with_unit(p, lambda u: u.listings.put(ended, known))


def _calendar(p: Pipeline) -> None:
    changed = market.calendar("xnys", version=2)
    _with_unit(p, lambda u: u.calendars.publish(changed))


def _action(p: Pipeline) -> None:
    import_actions(p, SPLIT | {"ex_date": "2024-06-13"})


def _member(p: Pipeline) -> None:
    import_members(p, member("ALPHA", "2015-01-01", "2024-08-01"))


def _evidence(p: Pipeline) -> None:
    record = CompletenessRecord("syn-market", "XNSE", 2024, Completeness.INCOMPLETE, None)
    _with_unit(p, lambda u: u.universes.record_completeness(record))


def _definition(p: Pipeline) -> None:
    _with_unit(p, lambda u: u.universes.define(replace(MARKET, version=2, description="B")))


def _fixing(p: Pipeline) -> None:
    import_values(p, value("2024-06-10", "84"))


def _series(p: Pipeline) -> None:
    _with_unit(p, lambda u: u.series.define(replace(USDINR, version=2, source="Other")))


def _new_year(p: Pipeline) -> None:
    ingest(p, (market.csv_file([row(ALPHA, "2024-01-02")]),))


CHANGES: dict[str, tuple[Callable[[Pipeline], None], set[str]]] = {
    "one price": (_price, {"syn-bars.partitions", "syn-bars.raw"}),
    "a raw file that changes no row": (_raw_only, {"syn-bars.raw"}),
    "a refused day": (_refused_day, {"syn-bars.refused", "syn-bars.refused_hash"}),
    "a mapping": (_mapping, {"syn-bars.mappings", "syn-bars.mapping_hashes"}),
    "a declaration": (
        lambda p: _declare(p, claim="other"),
        {"syn-bars.declaration_version", "syn-bars.declaration_hash"},
    ),
    "a rule": (_rule, {"syn-bars.availability_rule", "syn-bars.availability_rule_hash"}),
    "an approval": (_approval, {"syn-bars.assessment", "syn-bars.decision_version"}),
    "the provider": (_provider, {f"{n}.provider_hash" for n in DATASETS}),
    "a name": (_name, {"references.instrument"}),
    "the end of a listing": (_listing_end, {"references.listing"}),
    "a calendar": (_calendar, {"references.trading_calendar"}),
    "a corporate action": (_action, {"references.corporate_action", "syn-actions.raw"}),
    "a member": (_member, {"references.universe_member", "syn-members.raw"}),
    "evidence": (_evidence, {"references.universe_completeness", "universes.syn-market"}),
    "a universe": (_definition, {"references.universe", "universes.syn-market"}),
    "a fixing": (_fixing, {"syn-fx.partitions", "syn-fx.raw"}),
    "a series": (_series, {"references.series"}),
    "an earlier session": (_new_year, {"syn-bars.first", "syn-bars.partitions"}),
}


@pytest.mark.parametrize("name", sorted(CHANGES))
def test_every_single_change_gives_another_id(name: str, tmp_path: Path) -> None:
    change, expected = CHANGES[name]
    pipeline = full_store(tmp_path)
    first = create(pipeline)
    answers = everything(pipeline, first)
    change(pipeline)
    pipeline.clock.set(utc("2026-12-26T09:00:00"))
    second = create(pipeline)
    assert second != first
    found = manifest_differences(manifest(pipeline, first), manifest(pipeline, second))
    assert expected <= set(found)
    # The older snapshot answers as before.
    assert everything(pipeline, first) == answers


def test_the_knowledge_ceiling_is_part_of_the_id(tmp_path: Path) -> None:
    pipeline = full_store(tmp_path)
    first, second = (
        create(pipeline, replace(REQUEST, knowledge_ceiling=k))
        for k in (K, K - timedelta(microseconds=1))
    )
    assert first != second
    assert manifest_differences(manifest(pipeline, first), manifest(pipeline, second)) == (
        "knowledge_ceiling",
    )


def test_facts_that_no_read_can_reach_change_nothing(tmp_path: Path) -> None:
    pipeline = full_store(tmp_path)
    first = create(pipeline)
    other = syn.declaration(dataset_id="syn-unrelated")
    lonely = market.Company(77, "LONELY", "XNAS")
    with pipeline.store.unit_of_work() as unit:
        unit.datasets.register(other, syn.assessment(unit.datasets, other))
        unit.instruments.put(Instrument(lonely.instrument_id, AssetClass.EQUITY, "Lonely"))
    assert create(pipeline) == first


# ----------------------------------------------------------------- later data, older snapshot


def test_later_data_leave_an_old_snapshot_as_it_was(make: Any, tmp_path: Path) -> None:
    pipeline = full_store(tmp_path, make)
    snapshot_id = create(pipeline)
    before = everything(pipeline, snapshot_id)
    pipeline.clock.set(utc("2026-12-26T09:00:00"))
    for change in (_price, _refused_day, _name, _listing_end, _action, _member, _fixing, _series):
        change(pipeline)
    assert everything(pipeline, snapshot_id) == before
    newest = create(pipeline, replace(REQUEST, knowledge_ceiling=utc("2026-12-26T09:00:00")))
    assert everything(pipeline, newest, utc("2026-12-26T09:00:00")) != before


def test_a_question_after_the_ceiling_is_an_error(tmp_path: Path) -> None:
    pipeline = full_store(tmp_path)
    snapshot_id = create(pipeline)
    late: Any = {"as_of": K + timedelta(microseconds=1)}
    span = SessionRange(date(2024, 6, 3), date(2024, 6, 7))
    with Snapshots(pipeline.data).open(snapshot_id) as view:
        bars = view.bars("syn-bars")
        age: Any = {"max_age": timedelta(days=9999)}
        execution = bars.execution([ALPHA.listing_id], span)
        questions: list[Callable[[], object]] = [
            lambda: bars.bars([ALPHA.listing_id], span, **late),
            lambda: bars.listing(ALPHA.listing_id, **late),
            lambda: bars.identifiers(ALPHA.instrument_id, **late),
            lambda: bars.corporate_actions(ALPHA.instrument_id, **late),
            lambda: bars.calendar("XNSE", **late),
            lambda: bars.expected("XNSE", span.first, **late),
            lambda: bars.with_bars(["XNSE"], span, **late),
            lambda: execution.field(ALPHA.listing_id, span.first, "close", at=late["as_of"]),
            lambda: view.universes().members("syn-market", span.first, **late),
            lambda: view.fixings("syn-fx").fixing("USD", "INR", **late, **age),
            lambda: view.rates("syn-rates").rate("syn-bill", **late, **age),
        ]
        for ask in questions:
            with pytest.raises(DataValidationError) as caught:
                ask()
            assert caught.value.details["reason"] == "after_ceiling"
        for name, read in (
            ("syn-fx", view.bars),
            ("syn-bars", view.fixings),
            ("syn-bars", view.rates),
            ("other", view.bars),
        ):
            with pytest.raises(NotFoundError):
                read(name)
        with pytest.raises(NotFoundError):  # stored, but not part of this snapshot
            view.universes().members("syn-index", span.first, as_of=K)


def test_a_clock_that_ran_backwards_is_noticed(tmp_path: Path) -> None:
    """Only this can bring a fact under the ceiling of a stored snapshot."""
    pipeline = full_store(tmp_path)
    snapshot_id = create(pipeline)
    pipeline.clock.set(utc("2026-12-23T00:00:00"))
    _name(pipeline)
    with (
        pytest.raises(DataIntegrityError) as caught,
        Snapshots(pipeline.data).open(snapshot_id),
    ):
        pass
    assert caught.value.details["reason"] == "other_references"


def test_a_file_that_is_not_the_recorded_one_is_refused(tmp_path: Path) -> None:
    pipeline = full_store(tmp_path)
    snapshot_id = create(pipeline)
    with pipeline.store.unit_of_work() as unit:
        file = next(f for f in unit.curated.of_dataset("syn-bars") if f.partition.venue == "XNYS")
    path = tmp_path / file.path
    path.chmod(0o644)
    path.write_bytes(path.read_bytes()[:-1] + b"x")
    with pytest.raises(DataIntegrityError):
        everything(pipeline, snapshot_id)


# --------------------------------------------------------------------- refused and controls


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"datasets": ()}, "datasets"),
        ({"datasets": (*DATASETS, "syn-bars")}, "datasets"),
        ({"datasets": ("syn-bars", "syn-members")}, "missing_dataset"),  # actions exist
        ({"datasets": ("syn-actions", "syn-bars")}, "missing_dataset"),  # members' source
        ({"knowledge_ceiling": utc("2027-01-01T00:00:00")}, "future_ceiling"),
    ],
)
def test_a_request_that_is_not_possible(
    change: dict[str, Any], reason: str, tmp_path: Path
) -> None:
    pipeline = full_store(tmp_path)
    with pytest.raises((DataValidationError, DomainValidationError)) as caught:
        create(pipeline, replace(REQUEST, **change))
    assert caught.value.details["reason"] == reason


def test_values_that_a_provider_adjusted_are_refused(tmp_path: Path) -> None:
    pipeline = full_store(tmp_path)
    made = syn.declaration(dataset_id="syn-adj", kind=DatasetKind.ADJUSTED_BY_PROVIDER)
    _with_unit(pipeline, lambda u: u.datasets.register(made, syn.assessment(u.datasets, made)))
    with pytest.raises(DataValidationError, match="adjusted"):
        create(pipeline, replace(REQUEST, datasets=(*DATASETS, "syn-adj")))
    with (
        pytest.raises(NotFoundError),
        Snapshots(pipeline.data).open("0" * 64),
    ):
        pass


def control(root: Path, make: Any = memory_store) -> Pipeline:
    """A price that is wrong by a factor of ten, and no file at all for 2025."""
    calendars = (
        market.calendar("xnse", date(2024, 1, 1), date(2026, 12, 31)),
        market.calendar("xnys"),
    )
    made = syn.declaration(venues=("XNSE",))
    pipeline = Pipeline(
        root, utc("2026-12-22T09:00:00"), make, calendars=calendars, declaration=made
    )
    for year in YEARS:
        rows = [row(ALPHA, f"{year}-06-{d:02d}", "1000" if d == 4 else "100") for d in (3, 4, 5)]
        scope = Scope("XNSE", date(int(year), 6, 3), date(int(year), 6, 5))
        done = pipeline.ingest(rows, complete=(scope,))
        assert done.commit is not None
    pipeline.clock.set(utc("2026-12-24T09:00:00"))
    return pipeline


def test_wrong_and_incomplete_data_rebuild_to_a_stable_id_and_keep_their_labels(
    make: Any, tmp_path: Path
) -> None:
    pipeline = control(tmp_path, make)
    snapshot_id = create(pipeline, replace(REQUEST, datasets=("syn-bars",), universes=()))
    assert snapshot_id == CONTROL["snapshot_id"]
    report = RebuildSnapshot(pipeline.data, empty(make)).verify(snapshot_id)
    said = Snapshots(pipeline.data).describe(snapshot_id, report)
    assert said.reproducible is True
    assert said.completeness is Completeness.INCOMPLETE
    assert [label.value for label in said.labels] == CONTROL["labels"]
    assert [f"{r.year}: {r.reason}" for r in said.reasons] == CONTROL["reasons"]
    assert "syn-bars: proposed now" in said.not_approved
    with Snapshots(pipeline.data).open(snapshot_id) as view:
        panel = view.bars("syn-bars").bars(
            [ALPHA.listing_id], SessionRange(date(2024, 6, 4), date(2024, 6, 4)), as_of=K
        )
    assert panel.exact("close", 0, 0) == Decimal(1000)  # still wrong


def test_an_action_without_a_dataset_is_counted(tmp_path: Path) -> None:
    pipeline = full_store(tmp_path)
    with pipeline.store.unit_of_work() as unit:
        (split,) = unit.actions.latest(ALPHA.instrument_id)
        own = replace(split, ca_id=type(split.ca_id)(ALPHA.instrument_id.value))
        unit.actions.put(own)
        assert unit.history(ACTION_REFERENCE, ca_id=own.ca_id.value) == ()
    said = Snapshots(pipeline.data).describe(create(pipeline))
    assert "1 corporate actions belong to no dataset" in said.not_approved


def test_a_snapshot_of_series_alone(tmp_path: Path) -> None:
    """No venue, so no calendar and no completeness; nobody has shown it, so unknown."""
    pipeline = full_store(tmp_path)
    found = manifest(
        pipeline, create(pipeline, replace(REQUEST, datasets=("syn-fx",), universes=()))
    )
    assert (found.universes, found.completeness) == ((), Completeness.UNKNOWN)
    assert {r.kind for r in found.references if r.revisions} == {"series"}


def test_a_list_without_bars_covers_its_own_years(tmp_path: Path) -> None:
    pipeline = full_store(tmp_path)
    request = replace(REQUEST, datasets=("syn-actions", "syn-members"), universes=("syn-market",))
    (universe,) = manifest(pipeline, create(pipeline, request)).universes
    assert [y.year for y in universe.years] == list(range(2015, 2027))


@pytest.mark.parametrize("store", ["postgresql"])
def test_columns_agree_and_a_file_in_use_cannot_go(store: str, tmp_path: Path) -> None:
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    pipeline = full_store(tmp_path, STORES[store])
    create(pipeline)
    with pipeline.store.unit_of_work() as unit:
        assert [p for kind in SNAPSHOT_KINDS for p in fact_problems(unit, kind)] == []
    for table in ("curated_file", "snapshot", "snapshot_file"):
        with (
            pytest.raises(DBAPIError),
            pipeline.store.engine.begin() as connection,
        ):
            connection.execute(text(f"DELETE FROM catalog.{table}"))
    assert isinstance(pipeline.clock, MovingClock)
    assert JUNE[0] == "2024-06-03"
