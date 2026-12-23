"""Universes: members at K, rules over public bars, completeness (P2-I14; AC-P2-16)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
import synthetic_datasets as syn
import synthetic_market as market
from pg_stores import fresh_store
from pipeline import Pipeline, memory_store, utc
from synthetic_market import ALPHA, BETA, GAMMA, row
from universes import (
    INDEX,
    MARKET,
    TOP,
    TRADED,
    codes,
    import_members,
    member,
    members,
    with_universes,
)

from qeq.core.errors import (
    ConflictError,
    DataValidationError,
    DomainValidationError,
    LookAheadError,
    NotFoundError,
)
from qeq.data.model.batch import BatchState
from qeq.data.model.commit import Scope
from qeq.data.model.dataset import Delisted
from qeq.data.model.universe import (
    Completeness,
    CompletenessRecord,
    Membership,
    UniverseDefinition,
    worst,
)
from qeq.data.universe.repository import UNIVERSE_KINDS
from qeq.infra.db.facts import fact_problems

STORES: dict[str, Callable[..., Any]] = {"memory": memory_store, "postgresql": fresh_store}
NOW = utc("2026-12-22T09:00:00")
LATE = utc("2026-12-30T00:00:00")
#: Ends on 1 July 2021, announced on 14 May 2021.
GONE = market.Company(7, "GONE", "XNSE", date(2015, 1, 1), date(2021, 7, 1), date(2021, 5, 14))
ALL = (ALPHA, BETA, GAMMA, GONE)
WHOLE = (
    member("ALPHA", "2015-01-01"),
    member("BETA", "2015-01-01"),
    member("GONE", "2015-01-01", "2021-07-01", end_announced="2021-05-14"),
)


@pytest.fixture(params=sorted(STORES))
def pipeline(request: pytest.FixtureRequest, tmp_path: Path) -> Pipeline:
    return with_universes(Pipeline(tmp_path, NOW, STORES[request.param], companies=ALL))


def of(pipeline: Pipeline, universe: str, on: str, as_of: str) -> list[str]:
    return codes(members(pipeline, universe, on, utc(as_of)), ALL)


def test_a_later_delisted_member_is_there_before_its_end(pipeline: Pipeline) -> None:
    assert import_members(pipeline, *WHOLE).commit is not None
    everyone, rest = ["ALPHA", "BETA", "GONE"], ["ALPHA", "BETA"]
    for day in ("2015-01-01", "2018-06-01", "2021-06-30"):
        assert of(pipeline, "syn-market", day, "2026-12-30T00:00:00") == everyone
        assert of(pipeline, "syn-market", day, f"{day}T12:00:00") == everyone
    assert of(pipeline, "syn-market", "2021-07-01", "2026-12-30T00:00:00") == rest
    # On 1 May 2021 nobody knew that GONE would not be there in July.
    assert of(pipeline, "syn-market", "2021-07-01", "2021-05-01T00:00:00") == everyone


def test_the_end_is_hidden_until_it_is_known(pipeline: Pipeline) -> None:
    import_members(pipeline, *WHOLE)
    # The list says: known when 14 May ends. The listing's own end is known when it begins.
    known = utc("2021-05-13T18:30:00")
    after = date(2021, 7, 1)
    before = members(pipeline, "syn-market", after, known - timedelta(microseconds=1))
    assert GONE.listing_id in before.members
    assert GONE.listing_id not in members(pipeline, "syn-market", after, known).members


def test_an_announced_member_is_invisible_before(pipeline: Pipeline) -> None:
    import_members(pipeline, member("ALPHA", "2020-06-15", start_announced="2020-05-04"))
    assert of(pipeline, "syn-market", "2020-06-15", "2020-05-04T18:29:59") == []
    assert of(pipeline, "syn-market", "2020-06-15", "2020-05-04T18:30:00") == ["ALPHA"]
    assert of(pipeline, "syn-market", "2020-06-14", "2020-05-04T18:30:00") == []


def test_ends_can_be_added_moved_and_taken_back(pipeline: Pipeline) -> None:
    first = member("ALPHA", "2020-01-01", universe="syn-index")
    import_members(pipeline, first)
    ended = import_members(
        pipeline,
        first | {"valid_to": "2023-01-02", "end_announced": "2022-12-01"},
        at=utc("2026-12-23T09:00:00"),
    )
    assert ended.commit is not None
    assert (ended.commit.first, ended.commit.corrected) == (0, 1)
    assert of(pipeline, "syn-index", "2023-01-02", "2022-11-30T00:00:00") == ["ALPHA"]
    assert of(pipeline, "syn-index", "2023-01-02", "2022-12-02T00:00:00") == []
    # The same file again changes nothing.
    same = import_members(
        pipeline,
        first | {"valid_to": "2023-01-02", "end_announced": "2022-12-01"},
        member("BETA", "2020-01-01", universe="syn-index"),
    )
    assert same.commit is not None
    assert (same.commit.first, same.commit.unchanged) == (1, 1)
    # The very first file again is a batch that is done: equal bytes are never news (P2-D09).
    assert import_members(pipeline, first, at=utc("2026-12-24T08:30:00")).already_done
    assert of(pipeline, "syn-index", "2023-01-02", "2026-12-24T08:45:00") == ["BETA"]
    # Taken back in a new file, without a date: known only from the receipt.
    gone = member("GONE", "2015-01-01", "2021-07-01", universe="syn-index")
    import_members(pipeline, first, gone, at=utc("2026-12-24T09:00:00"))
    assert of(pipeline, "syn-index", "2023-01-02", "2026-12-24T08:00:00") == ["BETA"]
    assert of(pipeline, "syn-index", "2023-01-02", "2026-12-24T10:00:00") == ["ALPHA", "BETA"]
    # An end without a date that comes later counts from the day on which it takes effect.
    beta = member("BETA", "2020-01-01", "2024-01-01", universe="syn-index")
    import_members(pipeline, beta, at=utc("2026-12-25T09:00:00"))
    assert of(pipeline, "syn-index", "2024-01-01", "2023-12-31T18:00:00") == ["BETA"]
    assert of(pipeline, "syn-index", "2024-01-01", "2023-12-31T18:30:00") == []


@pytest.mark.parametrize(
    ("rows", "why"),
    [
        ([member("ALPHA", "2020-01-01", universe="nothing")], "N01/1: no universe nothing"),
        ([member("ALPHA", "2020-01-01", universe="syn-traded")], "V01/1: syn-traded does not take"),
        ([member("NOBODY", "2020-01-01")], "N01/1: no listing of XNSE has the code"),
        ([member("GAMMA", "2020-01-01")], "N01/1: no listing of XNSE has the code"),
        ([member("GAMMA", "2020-01-01", venue="XNYS")], "V04/1: syn-market does not cover XNYS"),
        ([member("ALPHA", "2020-01-02", "2020-01-02")], "V01/1: valid_to is a date after"),
        ([member("ALPHA", "")], "V01/1: no value for valid_from"),
        ([member("BETA", "2020-01-01", start_announced="2027-01-01")], "V01/1: announced after"),
        (
            [member("BETA", "2020-01-01"), member("BETA", "2021-01-01")],
            "V05/1: overlaps record 1",
        ),
        ([member("ALPHA", "2016-01-01")], "V05/1: overlaps a stored membership"),
        (
            [member("ALPHA", "2015-01-01", "2020-01-01", end_announced="2014-01-01")],
            "V01/1: the change would be public before",
        ),
    ],
)
def test_records_that_are_refused(tmp_path: Path, rows: list[dict[str, str]], why: str) -> None:
    pipeline = with_universes(Pipeline(tmp_path, NOW, companies=ALL))
    import_members(pipeline, member("ALPHA", "2015-01-01"))
    result = import_members(pipeline, *rows)
    assert result.state is BatchState.QUARANTINED
    with pipeline.store.unit_of_work() as unit:
        rejection = unit.quality.rejections(result.batch_id)[-1]
    (finding,) = rejection.findings
    assert f"{finding.rule}: {finding.reason}".startswith(why)


# ------------------------------------------------------------------------------------ rules

WEEK = [date(2024, 4, n) for n in (1, 2, 3, 4, 5)]


def trading(pipeline: Pipeline) -> Pipeline:
    """Close times volume by day: ALPHA 100 x 10; BETA 50 x 20; DELTA 1 x 5, then 1 x 5000."""
    rows = []
    for number, day in enumerate(WEEK):
        rows.append(row(ALPHA, day, "100", volume="10"))
        rows.append(row(BETA, day, "50", volume="20" if number != 1 else "0"))
        rows.append(row(DELTA, day, "2", volume="5" if number < 4 else "50000"))
    pipeline.ingest(rows)
    return pipeline


DELTA = market.Company(9, "DELTA", "XNSE")


@pytest.fixture(params=sorted(STORES))
def traded(request: pytest.FixtureRequest, tmp_path: Path) -> Pipeline:
    made = Pipeline(tmp_path, NOW, STORES[request.param], companies=(ALPHA, BETA, GAMMA, DELTA))
    return trading(with_universes(made))


def named(pipeline: Pipeline, universe: str, on: date, as_of: str) -> list[str]:
    return codes(members(pipeline, universe, on, utc(as_of)), (ALPHA, BETA, GAMMA, DELTA))


def test_who_traded_on_a_day(traded: Pipeline) -> None:
    late = "2026-12-30T00:00:00"
    assert named(traded, "syn-traded", WEEK[0], late) == ["ALPHA", "BETA", "DELTA"]
    # BETA had a bar but no trade on 2 April.
    assert named(traded, "syn-traded", WEEK[1], late) == ["ALPHA", "DELTA"]
    assert named(traded, "syn-traded", date(2024, 4, 7), late) == []  # a Sunday
    # At noon nobody can know who traded today. The answer is an error, not an empty list.
    with pytest.raises(LookAheadError):
        named(traded, "syn-traded", WEEK[2], "2024-04-03T12:00:00")


def test_the_largest_by_value_use_only_what_was_public(traded: Pipeline) -> None:
    # Three sessions up to 5 April: ALPHA and BETA 3,000 each, DELTA 100,020.
    assert named(traded, "syn-top", WEEK[4], "2024-04-05T15:00:00") == ["ALPHA", "DELTA"]
    # An hour before publication the last public session is 4 April, and DELTA is small.
    # ALPHA and BETA are equal; the listing ID decides, always in the same way.
    assert named(traded, "syn-top", WEEK[4], "2024-04-05T14:00:00") == ["ALPHA", "BETA"]
    # On Sunday the last three sessions count. The special Saturdays are not in April.
    assert named(traded, "syn-top", date(2024, 4, 7), "2026-12-30T00:00:00") == ["ALPHA", "DELTA"]
    one = replace(TOP, version=2, size=1, window=2)
    with traded.store.unit_of_work() as unit:
        unit.universes.define(one)
    # 3 and 4 April are equal for ALPHA and BETA: the first ID wins the only place.
    assert named(traded, "syn-top", WEEK[3], "2026-12-30T00:00:00") == ["ALPHA"]


def test_values_in_two_currencies_are_not_ranked(traded: Pipeline) -> None:
    traded.ingest([row(GAMMA, day) for day in WEEK])
    both = replace(TOP, universe_id="both", venues=("XNSE", "XNYS"))
    with traded.store.unit_of_work() as unit:
        unit.universes.define(both)
    with pytest.raises(DataValidationError) as caught:
        members(traded, "both", WEEK[4], LATE)
    assert caught.value.details["reason"] == "currencies"


# ----------------------------------------------------------------------------- completeness


def test_a_whole_market_list_without_a_known_listing_is_incomplete(pipeline: Pipeline) -> None:
    import_members(pipeline, *WHOLE[:2])
    then = members(pipeline, "syn-market", "2018-06-01", LATE)
    assert then.completeness is Completeness.INCOMPLETE
    assert then.reasons == (
        "XNSE 2018: incomplete, 1 listings of XNSE in 2018 are no members: GONE",
    )
    # After its end the list lacks nobody, but that is no evidence of completeness.
    assert members(pipeline, "syn-market", "2022-06-01", LATE).completeness is Completeness.UNKNOWN
    # A recorded verdict does not outweigh a listing that is missing.
    with pipeline.store.unit_of_work() as unit:
        unit.universes.record_completeness(
            CompletenessRecord("syn-market", "XNSE", 2018, Completeness.COMPLETE, "a note")
        )
    assert members(pipeline, "syn-market", "2018-06-01", LATE).completeness is (
        Completeness.INCOMPLETE
    )


def test_a_recorded_verdict_counts_with_its_evidence(pipeline: Pipeline) -> None:
    import_members(pipeline, member("ALPHA", "2015-01-01", universe="syn-index"))
    assert members(pipeline, "syn-index", "2018-06-01", LATE).completeness is Completeness.UNKNOWN
    with pipeline.store.unit_of_work() as unit:
        for value in (Completeness.INCOMPLETE, Completeness.COMPLETE):
            unit.universes.record_completeness(
                CompletenessRecord("syn-index", "XNSE", 2018, value, "Fact sheet 2018")
            )
    found = members(pipeline, "syn-index", "2018-06-01", LATE)
    assert (found.completeness, found.reasons) == (
        Completeness.COMPLETE,
        ("XNSE 2018: complete, Fact sheet 2018",),
    )


def test_complete_needs_evidence() -> None:
    with pytest.raises(DomainValidationError) as caught:
        CompletenessRecord("syn-index", "XNSE", 2018, Completeness.COMPLETE, None)
    assert caught.value.details["reason"] == "no_evidence"


def year_of_files(pipeline: Pipeline, first: date, last: date, *more: market.Row) -> None:
    days = market.calendar("xnse").days
    rows = [row(ALPHA, d) for d, s in days.items() if first <= d <= last and s[-1].record.is_open]
    complete = (Scope("XNSE", first, last),)
    assert pipeline.ingest([*rows, *more], complete=complete).commit is not None


@pytest.mark.parametrize(
    ("ranges", "strange", "value", "why"),
    [
        ([], 0, Completeness.UNKNOWN, "no file is declared complete for this venue"),
        (
            [(date(2024, 1, 1), date(2024, 12, 31))],
            0,
            Completeness.COMPLETE,
            "complete files for all",
        ),
        (
            [(date(2024, 1, 1), date(2024, 6, 30)), (date(2024, 7, 2), date(2024, 12, 31))],
            0,
            Completeness.INCOMPLETE,
            "1 of ",
        ),
        (
            [(date(2024, 1, 1), date(2024, 12, 31))],
            1,
            Completeness.INCOMPLETE,
            "1 records of complete files have no listing",
        ),
    ],
)
def test_the_archive_decides_for_a_rule_over_bars(
    tmp_path: Path,
    ranges: list[tuple[date, date]],
    strange: int,
    value: Completeness,
    why: str,
) -> None:
    pipeline = with_universes(Pipeline(tmp_path, NOW))
    if not ranges:
        pipeline.ingest([row(ALPHA, date(2024, 4, 1))])
    for first, last in ranges:
        more = [row(ALPHA, date(2024, 4, 1), code="NOBODY")] * strange
        year_of_files(pipeline, first, last, *more)
    found = members(pipeline, "syn-traded", "2024-04-01", LATE)
    assert found.completeness is value
    assert why in found.reasons[0]


def test_other_limits_of_an_archive(tmp_path: Path) -> None:
    pipeline = with_universes(Pipeline(tmp_path / "a", NOW))
    year_of_files(pipeline, date(2024, 1, 1), date(2024, 12, 31))
    in_2025 = members(pipeline, "syn-traded", "2024-12-31", LATE)
    assert in_2025.completeness is Completeness.COMPLETE
    # A provider that leaves out delisted companies is never complete.
    with pipeline.store.unit_of_work() as unit:
        without = replace(syn.PROVIDER, version=2, delisted=Delisted.EXCLUDED)
        unit.datasets.add_provider(without)
    found = members(pipeline, "syn-traded", "2024-04-01", LATE)
    assert "leaves out" in found.reasons[0]
    # A calendar that covers a part of the year cannot confirm the year.
    half = market.calendar("xnse", date(2024, 1, 1), date(2024, 6, 30))
    short = with_universes(Pipeline(tmp_path / "b", NOW, calendars=(half,)))
    year_of_files(short, date(2024, 1, 1), date(2024, 6, 30))
    assert (
        "does not cover all of 2024" in members(short, "syn-traded", "2024-04-01", LATE).reasons[0]
    )


def test_worst() -> None:
    complete, unknown, incomplete = Completeness
    assert worst(complete, complete) is complete
    assert worst(complete, unknown) is unknown
    assert worst(unknown, incomplete, complete) is incomplete
    assert worst() is unknown


# --------------------------------------------------------------------- definitions and rows


@pytest.mark.parametrize(
    "change",
    [
        {"version": 0},
        {"kind": "imported"},
        {"venues": ()},
        {"venues": ("XNSE", "XNSE")},
        {"whole_market": 1},
        {"size": 5},
        {"description": " "},
    ],
)
def test_a_definition_checks_itself(change: dict[str, Any]) -> None:
    given: Any = MARKET
    with pytest.raises(DomainValidationError):
        replace(given, **change)


@pytest.mark.parametrize("change", [{"size": 0}, {"window": None}, {"whole_market": True}])
def test_a_selection_checks_itself(change: dict[str, Any]) -> None:
    given: Any = TOP
    with pytest.raises(DomainValidationError):
        replace(given, **change)


@pytest.mark.parametrize(
    ("kind", "change"),
    [
        (Membership, {"listing_id": "x"}),
        (Membership, {"valid_to": date(2015, 1, 1)}),
        (CompletenessRecord, {"year": 18}),
        (CompletenessRecord, {"value": "complete"}),
        (CompletenessRecord, {"evidence": " "}),
    ],
)
def test_records_check_themselves(kind: type, change: dict[str, Any]) -> None:
    good: Any = {
        Membership: Membership("syn-index", ALPHA.listing_id, date(2015, 1, 1)),
        CompletenessRecord: CompletenessRecord(
            "syn-index", "XNSE", 2018, Completeness.UNKNOWN, None
        ),
    }[kind]
    with pytest.raises(DomainValidationError):
        replace(good, **change)


def test_versions_of_a_definition(pipeline: Pipeline) -> None:
    with pipeline.store.unit_of_work() as unit:
        with pytest.raises(ConflictError):
            unit.universes.define(MARKET)
        with pytest.raises(NotFoundError):
            unit.universes.definition("nothing")
        newer: UniverseDefinition = replace(INDEX, version=2, description="Another")
        unit.universes.define(newer)
        assert unit.universes.definition("syn-index") == newer
        assert unit.universes.definition("syn-traded") == TRADED


@pytest.mark.parametrize("database", ["postgresql"])
def test_columns_agree_with_the_records(database: str, tmp_path: Path) -> None:
    pipeline = with_universes(Pipeline(tmp_path, NOW, fresh_store, companies=ALL))
    import_members(pipeline, *WHOLE)
    with pipeline.store.unit_of_work() as unit:
        unit.universes.record_completeness(
            CompletenessRecord("syn-index", "XNSE", 2018, Completeness.UNKNOWN, None)
        )
        assert [p for kind in UNIVERSE_KINDS for p in fact_problems(unit, kind)] == []
