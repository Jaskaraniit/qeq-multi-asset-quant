"""Corporate actions from a file: history, availability, refusals (P2-I11; P2-D04)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from pg_stores import fresh_store
from pipeline import Pipeline, memory_store, utc
from planted import ACTION_SET, import_actions, with_actions
from synthetic_market import ALPHA, BETA, GAMMA

from qeq.core.enums import AvailabilityClass, CorporateActionType
from qeq.core.errors import DataValidationError, NotFoundError
from qeq.data.corporate_actions.repository import CORPORATE_ACTION_KINDS
from qeq.data.model.batch import BatchState
from qeq.data.model.corporate_actions import CorporateAction
from qeq.data.ports import CorporateActionRepository
from qeq.infra.db.facts import fact_problems

STORES: dict[str, Callable[..., Any]] = {"memory": memory_store, "postgresql": fresh_store}
LOADED = utc("2026-12-22T09:00:00")
SPLIT = {
    "reference": "S1",
    "code": "ALPHA",
    "venue": "XNSE",
    "type": "split",
    "ex_date": "2024-06-10",
    "announcement_date": "2024-05-21",
    "shares_after": "2",
    "shares_before": "1",
}
DIVIDEND = SPLIT | {
    "reference": "D1",
    "type": "cash_dividend",
    "shares_after": "",
    "shares_before": "",
    "cash_amount": "2.50",
    "cash_currency": "INR",
    "pay_date": "2024-06-28",
}


@pytest.fixture(params=sorted(STORES))
def pipeline(request: pytest.FixtureRequest, tmp_path: Path) -> Pipeline:
    return with_actions(Pipeline(tmp_path, LOADED, STORES[request.param]))


def known(pipeline: Pipeline, as_of: datetime, company: Any = ALPHA) -> tuple[CorporateAction, ...]:
    with pipeline.store.unit_of_work() as unit:
        found: tuple[CorporateAction, ...] = unit.actions.for_instrument(
            company.instrument_id, as_of
        )
    return found


def test_a_split_is_known_from_the_end_of_its_announcement_day(pipeline: Pipeline) -> None:
    result = import_actions(pipeline, SPLIT, DIVIDEND)
    assert result.commit is not None
    assert (result.commit.first, result.state) == (2, BatchState.COMMITTED)
    # 21 May 2024 ends at 18:30 UTC in India.
    public = utc("2024-05-21T18:30:00")
    assert known(pipeline, public - timedelta(microseconds=1)) == ()
    dividend, split = known(pipeline, public)
    assert (split.type, split.ratio_numerator) == (CorporateActionType.SPLIT, 2)
    assert (split.available_at, split.availability_class) == (public, AvailabilityClass.MODELLED)
    assert split.availability_rule == "announcement-day-end/1"
    assert str(dividend.cash_amount) == "2.50 INR"
    assert split.recorded_at >= LOADED
    assert known(pipeline, LOADED, BETA) == ()


def test_changed_terms_and_a_cancellation_are_revisions(pipeline: Pipeline) -> None:
    """Announced 2:1 on 21 May, changed to 3:1 on 30 May, cancelled on 5 June."""
    import_actions(pipeline, SPLIT)
    changed = SPLIT | {"shares_after": "3", "changed_on": "2024-05-30"}
    second = import_actions(pipeline, changed, at=utc("2026-12-23T09:00:00"))
    cancelled = changed | {"cancelled": "yes", "changed_on": "2024-06-05"}
    third = import_actions(pipeline, cancelled, at=utc("2026-12-24T09:00:00"))
    assert second.commit is not None
    assert third.commit is not None
    assert (second.commit.corrected, third.commit.withdrawn) == (1, 1)
    ratios = {
        day: [a.ratio_numerator for a in known(pipeline, utc(f"{day}T19:00:00"))]
        for day in ("2024-05-20", "2024-05-29", "2024-05-30", "2024-06-04", "2024-06-05")
    }
    assert ratios == {
        "2024-05-20": [],
        "2024-05-29": [2],
        "2024-05-30": [3],
        "2024-06-04": [3],
        "2024-06-05": [],
    }
    with pipeline.store.unit_of_work() as unit:
        repository: CorporateActionRepository = unit.actions
        assert repository.for_instrument(ALPHA.instrument_id, LOADED) == ()
        (latest,) = unit.actions.latest(ALPHA.instrument_id)
        assert [r.revision for r in unit.actions.history(latest.ca_id)] == [1, 2, 3]
        assert unit.actions.get_revision(latest.ca_id, 1).ratio_numerator == 2
        with pytest.raises(NotFoundError):
            unit.actions.get_revision(latest.ca_id, 4)


def test_an_undated_change_counts_from_its_receipt(pipeline: Pipeline) -> None:
    import_actions(pipeline, DIVIDEND)
    at = utc("2026-12-23T09:00:00")
    import_actions(pipeline, DIVIDEND | {"cash_amount": "3"}, at=at)
    ((before,), (after,)) = (known(pipeline, t) for t in (at, at + timedelta(seconds=1)))
    assert (str(before.cash_amount), str(after.cash_amount)) == ("2.50 INR", "3 INR")
    assert after.availability_rule == "receipt/1"


def test_the_same_terms_again_change_nothing(pipeline: Pipeline) -> None:
    first = import_actions(pipeline, SPLIT)
    assert import_actions(pipeline, SPLIT).already_done
    again = import_actions(pipeline, SPLIT, DIVIDEND)
    assert first.batch_id != again.batch_id
    assert again.commit is not None
    assert (again.commit.first, again.commit.unchanged) == (1, 1)


@pytest.mark.parametrize(
    ("change", "available", "rule"),
    [
        # Friday, 7 June 2024, closes at 10:00 UTC; the ex-date is Monday.
        ({"announcement_date": ""}, "2024-06-07T10:00:00", "session-before-ex/1"),
        # The final state of a changed action says when it changed, not what was before.
        ({"changed_on": "2024-05-30"}, "2024-05-30T18:30:00", "change-day-end/1"),
    ],
)
def test_other_ways_to_model_the_public_time(
    tmp_path: Path, change: dict[str, str], available: str, rule: str
) -> None:
    pipeline = with_actions(Pipeline(tmp_path, LOADED))
    import_actions(pipeline, SPLIT | change)
    (found,) = known(pipeline, LOADED)
    assert (found.available_at, found.availability_rule) == (utc(available), rule)


def test_without_a_basis_the_public_time_is_unknown(tmp_path: Path) -> None:
    """The calendar begins in 2024, so nothing is known about the session before."""
    pipeline = with_actions(Pipeline(tmp_path, LOADED))
    import_actions(pipeline, SPLIT | {"ex_date": "2024-01-01", "announcement_date": ""})
    assert known(pipeline, LOADED) == ()  # never visible
    with pipeline.store.unit_of_work() as unit:
        (stored,) = unit.actions.latest(ALPHA.instrument_id)
    assert stored.availability_class is AvailabilityClass.UNKNOWN


def test_news_received_on_the_day_is_observed(tmp_path: Path) -> None:
    at = utc("2024-05-21T12:00:00")
    pipeline = with_actions(Pipeline(tmp_path, at))
    import_actions(pipeline, SPLIT)
    (found,) = known(pipeline, at + timedelta(seconds=1))
    assert found.availability_class is AvailabilityClass.OBSERVED
    assert found.availability_rule is None


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"reference": ""}, "V01/1: no value for reference"),
        ({"ex_date": "10.06.2024"}, "V01/1: ex_date: '10.06.2024' is not a date"),
        ({"ex_date": "2024-13-10"}, "V01/1: ex_date: '2024-13-10' is not a date"),
        ({"ex_date": ""}, "V01/1: no value for ex_date"),
        ({"type": "gift"}, "V01/1: type: 'gift' is not known"),
        ({"shares_after": "2.5"}, "V01/1: shares_after: '2.5' is not a whole number"),
        ({"shares_after": ""}, "V01/1: a split needs a positive integer ratio"),
        ({"type": "bonus", "shares_after": "1"}, "V01/1: a bonus leaves more shares than before"),
        ({"cancelled": "maybe"}, "V01/1: cancelled: 'maybe' is neither yes nor no"),
        ({"announcement_date": "2024-06-11"}, "V01/1: announcement is not after the ex-date"),
        (
            {"ex_date": "2027-01-04", "announcement_date": "2026-12-23"},
            "V01/1: announcement_date is after the receipt of the file",
        ),
        ({"changed_on": "2026-12-23"}, "V01/1: changed_on is after the receipt of the file"),
        ({"code": "NOBODY"}, "N01/1: no listing has the code 'NOBODY'"),
        ({"venue": "XNYS"}, "N01/1: the listing belongs to XNSE"),
        ({"cash_amount": "1"}, "V01/1: cash_amount and cash_currency belong together"),
        ({"cash_amount": "x", "cash_currency": "INR"}, "V01/1: cash_amount: 'x' is not a plain"),
        ({"cash_amount": "1", "cash_currency": "XXX"}, "V01/1: 'XXX' is not a built-in currency"),
        ({"cash_amount": "1", "cash_currency": "INR"}, "V01/1: a split has no cash amount"),
    ],
)
def test_records_that_are_refused(tmp_path: Path, change: dict[str, str], why: str) -> None:
    pipeline = with_actions(Pipeline(tmp_path, LOADED))
    result = import_actions(pipeline, SPLIT | change)
    assert result.state is BatchState.QUARANTINED  # one of one is more than one percent
    with pipeline.store.unit_of_work() as unit:
        ((rejection,),) = (unit.quality.rejections(result.batch_id),)
        assert unit.actions.latest(ALPHA.instrument_id) == ()
    (finding,) = rejection.findings
    assert f"{finding.rule}: {finding.reason}".startswith(why)
    assert '"type"' in rejection.raw


def test_one_action_is_not_stored_twice(tmp_path: Path) -> None:
    """The same reference twice in a file, or the same action from a second dataset."""
    from dataclasses import replace

    second = replace(ACTION_SET, dataset_id="syn-actions-2")
    pipeline = with_actions(Pipeline(tmp_path, LOADED), second)
    twice = import_actions(pipeline, SPLIT, SPLIT)
    assert twice.report is not None
    assert twice.report.rejected == 2
    import_actions(pipeline, SPLIT)
    # Two dividends of one dataset on one day are two dividends ...
    assert import_actions(pipeline, DIVIDEND, DIVIDEND | {"reference": "D2"}).commit is not None
    # ... but the split of another dataset is the one that is stored already.
    other = import_actions(pipeline, SPLIT | {"reference": "9"}, dataset_id="syn-actions-2")
    assert other.state is BatchState.QUARANTINED
    with pipeline.store.unit_of_work() as unit:
        (rejection,) = unit.quality.rejections(other.batch_id)
    assert rejection.findings[0].rule == "V05/1"


def test_a_change_cannot_be_public_before_what_it_changes(tmp_path: Path) -> None:
    pipeline = with_actions(Pipeline(tmp_path, LOADED))
    import_actions(pipeline, SPLIT)
    early = SPLIT | {"shares_after": "3", "changed_on": "2024-05-20"}
    assert import_actions(pipeline, early).state is BatchState.QUARANTINED


def test_the_last_code_of_a_listing_counts_at_its_delisting(tmp_path: Path) -> None:
    import synthetic_market as market

    gone = market.Company(9, "GONE", "XNSE", end=date(2024, 6, 10))
    pipeline = with_actions(Pipeline(tmp_path, LOADED, companies=(ALPHA, gone)))
    end = SPLIT | {"type": "delisting", "code": "GONE", "shares_after": "", "shares_before": ""}
    merger = SPLIT | {"reference": "M", "type": "merger_stock", "code": "GONE", "new_code": "ALPHA"}
    assert import_actions(pipeline, end, merger).commit is not None
    assert {a.new_instrument_id for a in known(pipeline, LOADED, gone)} == {
        None,
        ALPHA.instrument_id,
    }


@pytest.mark.parametrize(
    ("content", "why"),
    [
        (b"reference,code\nS1,ALPHA\n", "the columns differ from qeq-actions/1"),
        (b"", "the file is empty"),
    ],
)
def test_files_that_are_set_aside(tmp_path: Path, content: bytes, why: str) -> None:
    from qeq.app.market_data.ingest import IngestFile, IngestRequest

    pipeline = with_actions(Pipeline(tmp_path, LOADED))
    request = IngestRequest("syn-actions", None, (IngestFile("a.csv", content),))
    report = pipeline.data.ingest(request).report
    assert report is not None
    assert why in str(report.quarantined)


def test_a_record_with_too_few_cells_is_rejected(tmp_path: Path) -> None:
    from planted import action_file

    from qeq.app.market_data.ingest import IngestFile, IngestRequest

    pipeline = with_actions(Pipeline(tmp_path, LOADED))
    content = action_file([]) + b"S1,ALPHA\n"
    request = IngestRequest("syn-actions", None, (IngestFile("a.csv", content),))
    report = pipeline.data.ingest(request).report
    assert report is not None
    assert (report.records, report.rejected) == (1, 1)
    empty = IngestRequest("syn-actions", None, (IngestFile("a.csv", action_file([])),))
    assert pipeline.data.ingest(empty).state is BatchState.QUARANTINED


def test_options_of_bars_do_not_fit_actions(tmp_path: Path) -> None:
    pipeline = with_actions(Pipeline(tmp_path, LOADED))
    with pytest.raises(DataValidationError) as caught:
        import_actions(pipeline, SPLIT, mapping="syn/1")
    assert caught.value.details["reason"] == "options"
    with pytest.raises(DataValidationError) as caught:
        pipeline.ingest([], mapping=None)
    assert caught.value.details["reason"] == "no_mapping"


def test_a_venue_without_a_calendar(tmp_path: Path) -> None:
    import synthetic_market as market

    calendars = (market.calendar("xnse"),)
    pipeline = with_actions(Pipeline(tmp_path, LOADED, calendars=calendars))
    row = SPLIT | {"code": GAMMA.code, "venue": "XNYS"}
    assert import_actions(pipeline, row).state is BatchState.QUARANTINED


@pytest.mark.parametrize("database", ["postgresql"])
def test_columns_agree_with_the_records(database: str, tmp_path: Path) -> None:
    pipeline = with_actions(Pipeline(tmp_path, LOADED, fresh_store))
    import_actions(pipeline, SPLIT, DIVIDEND)
    with pipeline.store.unit_of_work() as unit:
        assert [p for kind in CORPORATE_ACTION_KINDS for p in fact_problems(unit, kind)] == []
