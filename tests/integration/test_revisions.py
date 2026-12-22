"""Repeated files, corrections and withdrawals (P2-I10; AC-P2-10, P2-D06)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import synthetic_datasets as syn
import synthetic_market as market
from pg_stores import fresh_store
from pipeline import Pipeline, memory_store, utc
from synthetic_market import ALPHA, BETA, GAMMA, row

from qeq.app.market_data.ingest import IngestRequest
from qeq.core.enums import AvailabilityClass
from qeq.core.errors import ConflictError, DataValidationError
from qeq.data.model.bar_table import Cause, RowStatus, StoredBar
from qeq.data.model.batch import BatchState
from qeq.data.model.commit import Correction, Document, Scope
from qeq.data.model.dataset import DatasetKind, Decision
from qeq.data.pit.selection import vintage_order

OBSERVED, MODELLED = AvailabilityClass.OBSERVED, AvailabilityClass.MODELLED
STORES: dict[str, Callable[..., Any]] = {"memory": memory_store, "postgresql": fresh_store}
#: Friday, 1 March 2024. NSE closes at 10:00 UTC; the next session is Saturday, 2 March.
DAY = date(2024, 3, 1)
LATE = utc("2024-03-01T13:00:00")
JULY = utc("2024-07-01T06:00:00")


@pytest.fixture(params=sorted(STORES))
def pipeline(request: pytest.FixtureRequest, tmp_path: Path) -> Pipeline:
    return Pipeline(tmp_path, LATE, STORES[request.param])


def newest(rows: list[StoredBar]) -> StoredBar:
    return max(rows, key=lambda r: vintage_order(r.available_at, r.revision))


def test_the_same_file_twice_changes_nothing(pipeline: Pipeline) -> None:
    file = [row(ALPHA, DAY), row(GAMMA, DAY)]
    # At 13:00 UTC New York is still open: its bar cannot exist yet.
    first = pipeline.ingest(file, LATE, again=False)
    assert first.report is not None
    assert first.state is BatchState.QUARANTINED
    done = pipeline.ingest([row(ALPHA, DAY), row(BETA, DAY)], LATE)
    assert (done.state, done.already_done) == (BatchState.COMMITTED, False)
    before, table = pipeline.content(), pipeline.table()
    with pipeline.store.unit_of_work() as unit:
        batches = unit.batches.of_dataset("syn-bars")
    again = pipeline.ingest([row(ALPHA, DAY), row(BETA, DAY)], JULY)
    assert (again.batch_id, again.already_done) == (done.batch_id, True)
    assert again.commit == done.commit
    assert (pipeline.content(), len(pipeline.table())) == (before, len(table)) == (before, 2)
    with pipeline.store.unit_of_work() as unit:
        assert unit.batches.of_dataset("syn-bars") == batches


def test_overlapping_files_store_only_what_is_new(pipeline: Pipeline) -> None:
    pipeline.ingest([row(ALPHA, "2024-03-04"), row(ALPHA, "2024-03-05")], JULY)
    result = pipeline.ingest([row(ALPHA, "2024-03-05"), row(ALPHA, "2024-03-06")])
    assert result.commit is not None
    assert (result.commit.first, result.commit.unchanged) == (1, 1)
    assert [r.revision for r in pipeline.rows()] == [0, 0, 0]


def test_a_changed_value_adds_one_revision(pipeline: Pipeline) -> None:
    pipeline.ingest([row(ALPHA, DAY), row(BETA, DAY)], LATE)
    result = pipeline.ingest([row(ALPHA, DAY, "101.05"), row(BETA, DAY)], JULY)
    assert result.commit is not None
    assert (result.commit.corrected, result.commit.unchanged) == (1, 1)
    old, new = pipeline.revisions(ALPHA.listing_id, DAY)
    assert (old.close, old.cause, old.availability_class) == (
        Decimal("101.50"),
        Cause.FIRST,
        OBSERVED,
    )
    assert (new.close, new.revision) == (Decimal("101.05"), 1)
    assert new.cause is Cause.PROVIDER_CORRECTION
    assert new.event_time == old.event_time
    # The last check was in March: the receipt is only an upper bound.
    assert (new.availability_class, new.availability_rule) == (MODELLED, "receipt/1")
    assert new.available_at is not None
    assert (new.available_at - JULY).total_seconds() < 1
    assert len(pipeline.revisions(BETA.listing_id, DAY)) == 1


def test_a_correction_seen_soon_after_a_check_is_observed(pipeline: Pipeline) -> None:
    pipeline.ingest([row(ALPHA, DAY)], LATE)
    pipeline.ingest([row(ALPHA, DAY, "101.05")], utc("2024-03-01T18:00:00"))
    assert pipeline.revisions(ALPHA.listing_id, DAY)[1].availability_class is OBSERVED


def test_a_complete_file_without_changes_counts_as_a_check(pipeline: Pipeline) -> None:
    """The bar was confirmed on 28 June, so a change on 1 July was seen at once."""
    pipeline.ingest([row(ALPHA, DAY)], LATE)
    scope = Scope("XNSE", DAY, date(2024, 6, 28))
    more = [row(ALPHA, DAY), row(ALPHA, "2024-06-28")]
    pipeline.ingest(more, utc("2024-06-28T14:00:00"), complete=(scope,))
    pipeline.ingest([row(ALPHA, DAY, "101.05")], JULY)
    assert pipeline.revisions(ALPHA.listing_id, DAY)[1].availability_class is OBSERVED


def test_a_withdrawn_bar_and_its_return(pipeline: Pipeline) -> None:
    scope = Scope("XNSE", DAY, DAY)
    pipeline.ingest([row(ALPHA, DAY), row(BETA, DAY)], LATE, complete=(scope,))
    result = pipeline.ingest([row(BETA, DAY)], JULY, complete=(scope,))
    assert result.commit is not None
    assert (result.commit.withdrawn, result.commit.unchanged) == (1, 1)
    gone = pipeline.revisions(ALPHA.listing_id, DAY)[-1]
    assert (gone.status, gone.cause, gone.close) == (RowStatus.WITHDRAWN, Cause.WITHDRAWAL, None)
    assert gone.event_time == pipeline.revisions(ALPHA.listing_id, DAY)[0].event_time
    # Still absent: nothing new. Then it comes back.
    august = utc("2024-08-01T06:00:00")
    still = pipeline.ingest([row(BETA, DAY), row(BETA, "2024-07-31")], august, complete=(scope,))
    assert still.commit is not None
    assert still.commit.withdrawn == 0
    pipeline.ingest([row(ALPHA, DAY)], utc("2024-09-02T06:00:00"))
    back = pipeline.revisions(ALPHA.listing_id, DAY)
    assert [(r.revision, r.status) for r in back] == [
        (0, RowStatus.ACTIVE),
        (1, RowStatus.WITHDRAWN),
        (2, RowStatus.ACTIVE),
    ]


def test_a_partial_file_withdraws_nothing(pipeline: Pipeline) -> None:
    pipeline.ingest([row(ALPHA, DAY), row(BETA, DAY)], LATE)
    result = pipeline.ingest([row(BETA, DAY)], JULY)
    assert result.commit is not None
    assert result.commit.withdrawn == 0
    # Complete, but for another venue and other days.
    scopes = (Scope("XNYS", DAY, DAY), Scope("XNSE", date(2024, 3, 4), date(2024, 3, 5)))
    pipeline.ingest([row(BETA, DAY, "7.5")], utc("2024-07-02T06:00:00"), complete=scopes)
    assert len(pipeline.revisions(ALPHA.listing_id, DAY)) == 1


def test_rejected_and_unknown_records_never_cause_a_withdrawal(tmp_path: Path) -> None:
    pipeline = Pipeline(
        tmp_path, LATE, declaration=syn.declaration(rejection_threshold=Decimal("0.9"))
    )
    scope = Scope("XNSE", DAY, DAY)
    pipeline.ingest([row(ALPHA, DAY), row(BETA, DAY)], LATE)
    # ALPHA is in the file, only unusable.
    one = pipeline.ingest([row(ALPHA, DAY, volume="-1"), row(BETA, DAY)], JULY, complete=(scope,))
    assert one.commit is not None
    assert one.commit.withdrawn == 0
    # ALPHA may be the unknown code: nothing is withdrawn, and an issue says so.
    renamed = [row(ALPHA, DAY, code="ALPHANEW"), row(BETA, DAY)]
    two = pipeline.ingest(renamed, complete=(scope,))
    assert two.commit is not None
    assert two.commit.withdrawn == 0
    assert "no withdrawals" in two.issues[0].finding.reason


def lots() -> Any:
    """A mapping that knows that the provider counts in hundreds."""
    return replace(
        market.MAPPING,
        mapping_id="syn/2",
        columns=tuple(
            replace(c, factor=Decimal(100)) if c.target == "volume" else c
            for c in market.MAPPING.columns
        ),
    )


def test_a_mapping_repair_does_not_hide_a_newer_correction(pipeline: Pipeline) -> None:
    with pipeline.store.unit_of_work() as unit:
        unit.datasets.add_mapping(lots())
    old = [row(ALPHA, DAY, "101.50", volume="10")]
    new = [row(ALPHA, DAY, "101.05", volume="10")]
    pipeline.ingest(old, LATE)
    pipeline.ingest(new, JULY)
    december = utc("2024-12-02T06:00:00")
    result = pipeline.ingest(old, december, mapping="syn/2", correction=Correction.MAPPING)
    assert result.commit is not None
    assert (result.commit.corrected, result.commit.first) == (1, 0)
    first, second, repaired = pipeline.revisions(ALPHA.listing_id, DAY)
    assert repaired.cause is Cause.MAPPING_CORRECTION
    assert (repaired.available_at, repaired.availability_class) == (
        first.available_at,
        first.availability_class,
    )
    assert (repaired.close, repaired.volume) == (Decimal("101.50"), Decimal(1000))
    assert repaired.recorded_at > second.recorded_at
    # The repaired old value has the highest number, and the July value still counts.
    assert newest([first, second, repaired]) == second
    # Repairing the July file too brings the right volume to the front.
    pipeline.ingest(new, mapping="syn/2", correction=Correction.MAPPING)
    rows = pipeline.revisions(ALPHA.listing_id, DAY)
    assert (newest(rows).close, newest(rows).volume) == (Decimal("101.05"), Decimal(1000))
    # Doing it again changes nothing.
    again = pipeline.ingest(new, mapping="syn/2", correction=Correction.MAPPING, again=True)
    assert again.commit is not None
    assert (again.commit.corrected, again.commit.unchanged) == (0, 1)


def test_a_repair_of_a_file_that_had_confirmed_a_value(pipeline: Pipeline) -> None:
    """The second file changed nothing, so its repair concerns the first one's vintage."""
    with pipeline.store.unit_of_work() as unit:
        unit.datasets.add_mapping(lots())
    pipeline.ingest([row(ALPHA, DAY, volume="10")], LATE)
    confirming = [row(ALPHA, DAY, volume="10"), row(ALPHA, "2024-06-28")]
    pipeline.ingest(confirming, JULY)
    pipeline.ingest(confirming, mapping="syn/2", correction=Correction.MAPPING)
    first, repaired = pipeline.revisions(ALPHA.listing_id, DAY)
    assert (repaired.volume, repaired.available_at) == (Decimal(1000), first.available_at)


def test_a_manual_correction_counts_from_its_document(pipeline: Pipeline) -> None:
    pipeline.ingest([row(ALPHA, DAY)], LATE)
    document = Document("Synthetic circular 7/2024", date(2024, 3, 20))
    options: dict[str, Any] = {"correction": Correction.MANUAL, "document": document}
    result = pipeline.ingest([row(ALPHA, DAY, "101.40")], JULY, **options)
    assert result.commit is not None
    assert result.commit.document == document
    fixed = pipeline.revisions(ALPHA.listing_id, DAY)[-1]
    assert fixed.cause is Cause.MANUAL_CORRECTION
    assert (fixed.available_at, fixed.availability_rule) == (
        utc("2024-03-20T18:30:00"),  # the end of the day in India
        "document-day-end/1",
    )
    # The provider still serves its old value. That is no news and does not undo the owner's.
    result = pipeline.ingest([row(ALPHA, DAY), row(ALPHA, "2024-06-28")])
    assert result.commit is not None
    assert result.commit.unchanged == 1
    same = pipeline.ingest([row(ALPHA, DAY, "101.40", turnover="")], again=True, **options)
    assert same.commit is not None
    assert same.commit.unchanged == 1


@pytest.mark.parametrize(
    ("rows", "options", "match"),
    [
        ([row(ALPHA, DAY)], {"correction": Correction.MANUAL}, "document"),
        ([row(ALPHA, DAY)], {"document": Document("x", DAY)}, "document"),
        (
            [row(BETA, DAY)],
            {"correction": Correction.MANUAL, "document": Document("x", DAY)},
            "needs a stored bar",
        ),
        (
            [row(ALPHA, DAY)],
            {"correction": Correction.MAPPING, "complete": (Scope("XNSE", DAY, DAY),)},
            "only a provider's file",
        ),
    ],
)
def test_requests_that_do_not_make_sense(
    tmp_path: Path, rows: Any, options: dict[str, Any], match: str
) -> None:
    pipeline = Pipeline(tmp_path, LATE)
    pipeline.ingest([row(ALPHA, DAY)], LATE)
    before = pipeline.content()
    with pytest.raises(DataValidationError, match=match):
        pipeline.ingest(rows, JULY, **options)
    assert pipeline.content() == before


def test_an_older_file_processed_again_changes_no_newer_value(pipeline: Pipeline) -> None:
    """A listing was missing at first. After it was added, the old file is processed again:
    the missing bar enters, and the corrected one stays corrected."""
    delta = market.Company(9, "DELTA", "XNSE")
    old = [row(ALPHA, DAY)] * 1 + [row(BETA, day) for day in _sessions(120)] + [row(delta, DAY)]
    first = pipeline.ingest(old, JULY)
    assert first.report is not None
    assert (first.report.rejected, first.state) == (1, BatchState.COMMITTED)
    pipeline.ingest([row(ALPHA, DAY, "101.05")], utc("2024-08-01T06:00:00"))
    with pipeline.store.unit_of_work() as unit:
        market.list_company(unit, pipeline.clock, delta)
    result = pipeline.ingest(old, utc("2024-09-02T06:00:00"), again=True)
    assert result.batch_id != first.batch_id
    assert result.commit is not None
    assert (result.commit.first, result.commit.outdated) == (1, 1)
    (bar,) = pipeline.revisions(delta.listing_id, DAY)
    assert bar.availability_class is MODELLED
    assert newest(pipeline.revisions(ALPHA.listing_id, DAY)).close == Decimal("101.05")


def _sessions(count: int) -> list[date]:
    from qeq.core.time import SessionDate
    from qeq.data.calendars import VersionedCalendar

    made = market.calendar("xnse")
    calendar = VersionedCalendar(made.version, [k[-1].record for k in made.days.values()])
    found = calendar.sessions(SessionDate(date(2024, 1, 1)), SessionDate(date(2024, 6, 28)))
    return [day.value for day in found][:count]


def test_a_batch_set_aside_can_run_again(pipeline: Pipeline) -> None:
    delta = market.Company(9, "DELTA", "XNSE")
    aside = pipeline.ingest([row(delta, DAY)], JULY)
    assert (aside.state, aside.commit) == (BatchState.QUARANTINED, None)
    assert len(pipeline.table()) == 0
    with pipeline.store.unit_of_work() as unit:
        market.list_company(unit, pipeline.clock, delta)
    result = pipeline.ingest([row(delta, DAY)])
    assert (result.batch_id, result.state) == (aside.batch_id, BatchState.COMMITTED)
    with pipeline.store.unit_of_work() as unit:
        assert [r.attempt for r in unit.quality.reports(aside.batch_id)] == [1, 2]
        states = [e.state.value for e in unit.batches.events(aside.batch_id)]
    assert states == [
        "landed",
        "normalised",
        "quarantined",
        "normalised",
        "validated",
        "committed",
    ]


def test_the_order_of_batches_does_not_change_the_content(tmp_path: Path) -> None:
    files = [[row(c, f"2024-03-{d:02d}") for c in (ALPHA, BETA)] for d in (4, 5, 6, 7)]
    found = set()
    for index, order in enumerate((files, files[::-1], [[r for file in files for r in file]])):
        pipeline = Pipeline(tmp_path / str(index), JULY)
        for file in order:
            pipeline.ingest(file, JULY)
        found.add(pipeline.content())
    assert len(found) == 1


def test_a_rejected_dataset_takes_no_new_batches(tmp_path: Path) -> None:
    pipeline = Pipeline(tmp_path, LATE)
    with pipeline.store.unit_of_work() as unit:
        unit.datasets.record_decision(syn.decision(unit.datasets, decision=Decision.REJECTED))
    with pytest.raises(DataValidationError, match="rejected syn-bars"):
        pipeline.ingest([row(ALPHA, DAY)])


def test_adjusted_datasets_are_not_bars(tmp_path: Path) -> None:
    kind = DatasetKind.ADJUSTED_BY_PROVIDER
    pipeline = Pipeline(tmp_path, LATE, declaration=syn.declaration(kind=kind))
    with pytest.raises(DataValidationError, match="does not hold daily bars"):
        pipeline.ingest([row(ALPHA, DAY)])


def test_a_batch_needs_a_file(tmp_path: Path) -> None:
    pipeline = Pipeline(tmp_path, LATE)
    with pytest.raises(DataValidationError, match="at least one file"):
        pipeline.data.ingest(IngestRequest("syn-bars", "syn/1", ()))


def test_conflicts_are_retried_three_times(tmp_path: Path) -> None:
    """Another writer commits during each of the first runs of the last transaction."""
    pipeline = Pipeline(tmp_path, LATE)
    left = [2]

    def interfere(name: str) -> None:
        if name == "registering" and left[0]:
            left[0] -= 1
            with pipeline.store.unit_of_work() as unit:
                market.list_company(
                    unit, pipeline.clock, market.Company(50 + left[0], f"X{left[0]}", "XNSE")
                )

    pipeline.step = interfere
    assert pipeline.ingest([row(ALPHA, DAY)]).state is BatchState.COMMITTED
    assert len(pipeline.table()) == 1
    left[0] = 3
    with pytest.raises(ConflictError):
        pipeline.ingest([row(BETA, DAY)])
    assert len(pipeline.table()) == 1


def test_a_rule_beyond_the_calendar_gives_unknown_availability(tmp_path: Path) -> None:
    pipeline = Pipeline(
        tmp_path,
        utc("2026-01-02T06:00:00"),
        declaration=syn.declaration(availability_rule="syn-open/1"),
        rules=(syn.rule("syn-open/1", None, None),),
    )
    pipeline.ingest([row(ALPHA, "2024-12-31")])
    (bar,) = pipeline.rows()
    assert (bar.available_at, bar.availability_class) == (None, AvailabilityClass.UNKNOWN)
