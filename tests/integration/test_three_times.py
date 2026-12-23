"""The three times of every kind of backfilled record (AC-P2-03; the table in P2-D04).

One case per row of that table. Everything is loaded in December 2026 and concerns 2015 or
2024. Each case states the three expected values, worked out by hand; India is 5:30 ahead of
UTC.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import synthetic_market as market
from pg_stores import fresh_store
from pipeline import Pipeline, utc
from planted import import_actions, with_actions
from synthetic_market import ALPHA, row
from universes import import_members, member, with_universes

from qeq.core.enums import AvailabilityClass
from qeq.data.calendars.repository import SESSION
from qeq.data.corporate_actions.repository import CORPORATE_ACTION
from qeq.data.model.bar_table import Cause
from qeq.data.model.knowledge import Recorder, start_of_day
from qeq.data.reference import LISTING, LISTING_SPEC

LOADED = utc("2026-12-22T09:00:00")
MODELLED = AvailabilityClass.MODELLED
#: Ends on 1 July 2021, announced on 14 May 2021.
ENDED = market.Company(7, "ENDED", "XNSE", date(2015, 1, 1), date(2021, 7, 1), date(2021, 5, 14))
#: The same without an announcement date.
QUIET = market.Company(8, "QUIET", "XNSE", date(2015, 1, 1), date(2021, 7, 1))


@dataclass(frozen=True)
class Times:
    event: date | datetime
    available_at: datetime | None
    availability_class: AvailabilityClass
    recorded_at: datetime


def of_bar(pipeline: Pipeline, revision: int) -> Times:
    bar = pipeline.revisions(ALPHA.listing_id, "2024-03-01")[revision]
    return Times(bar.event_time, bar.available_at, bar.availability_class, bar.recorded_at)


def of_listing(company: market.Company, revision: int) -> Callable[[Pipeline], Times]:
    def found(pipeline: Pipeline) -> Times:
        with pipeline.store.unit_of_work() as unit:
            history = unit.history(LISTING, listing_id=company.listing_id.value)
        t = history[revision].times
        return Times(t.event, t.available_at, t.availability_class, t.recorded_at)

    return found


def first_bar(pipeline: Pipeline) -> Times:
    pipeline.ingest([row(ALPHA, "2024-03-01")])
    return of_bar(pipeline, 0)


def corrected_bar(pipeline: Pipeline) -> Times:
    pipeline.ingest([row(ALPHA, "2024-03-01")])
    pipeline.ingest([row(ALPHA, "2024-03-01", "7.5")], utc("2026-12-29T09:00:00"))
    assert pipeline.revisions(ALPHA.listing_id, "2024-03-01")[1].cause is (
        Cause.PROVIDER_CORRECTION
    )
    return of_bar(pipeline, 1)


def specification(pipeline: Pipeline) -> Times:
    spec = replace(ALPHA.listing.spec, effective_from=date(2024, 4, 1))
    recorder = Recorder(pipeline.clock)
    known = start_of_day(date(2024, 4, 1), "Asia/Kolkata")
    with pipeline.store.unit_of_work() as unit:
        times = recorder.modelled(date(2024, 4, 1), known, "day-start/1")
        unit.specs.record(ALPHA.listing_id, spec, start=times)
        (stored,) = unit.history(LISTING_SPEC, listing_id=ALPHA.listing_id.value)
    t = stored.times
    return Times(t.event, t.available_at, t.availability_class, t.recorded_at)


def corporate_action(*changes: dict[str, str]) -> Callable[[Pipeline], Times]:
    """The times of the last of several states of one split."""
    split = {
        "reference": "S",
        "code": "ALPHA",
        "venue": "XNSE",
        "type": "split",
        "ex_date": "2024-06-10",
        "shares_after": "2",
        "shares_before": "1",
    }

    def found(pipeline: Pipeline) -> Times:
        with_actions(pipeline)
        for change in changes:
            import_actions(pipeline, split | change)
        with pipeline.store.unit_of_work() as unit:
            history = unit.history(CORPORATE_ACTION, instrument_id=ALPHA.instrument_id.value)
        assert len(history) == len(changes)
        t = history[-1].times
        return Times(t.event, t.available_at, t.availability_class, t.recorded_at)

    return found


def membership(revision: int) -> Callable[[Pipeline], Times]:
    """The start or the end of a membership of ALPHA."""

    def found(pipeline: Pipeline) -> Times:
        with_universes(pipeline)
        row_ = member("ALPHA", "2024-02-01", "2024-06-03", end_announced="2024-05-06")
        import_members(pipeline, row_)
        with pipeline.store.unit_of_work() as unit:
            t = unit.universes.memberships("syn-market")[revision].times
        return Times(t.event, t.available_at, t.availability_class, t.recorded_at)

    return found


def session(day: date) -> Callable[[Pipeline], Times]:
    def found(pipeline: Pipeline) -> Times:
        with pipeline.store.unit_of_work() as unit:
            history = unit.history(SESSION, calendar_id="xnse", session_date=day)
        t = history[-1].times
        return Times(t.event, t.available_at, t.availability_class, t.recorded_at)

    return found


#: ``record: (how to store it, event, available_at)``; class and ``recorded_at`` follow.
CASES: dict[str, tuple[Callable[[Pipeline], Times], Any, datetime]] = {
    # The dataset's rule: publication 17:30, corrections until 20:00 India time.
    "daily bar": (first_bar, utc("2024-03-01T10:00:00"), utc("2024-03-01T14:30:00")),
    # The session stays; the change counts from its receipt.
    "correction of a bar": (
        corrected_bar,
        utc("2024-03-01T10:00:00"),
        utc("2026-12-29T09:00:00"),
    ),
    "corporate action": (
        corporate_action({"announcement_date": "2024-05-21"}),
        date(2024, 6, 10),
        utc("2024-05-21T18:30:00"),
    ),
    # The close of Friday, the session before the ex-date.
    "corporate action without announcement": (
        corporate_action({}),
        date(2024, 6, 10),
        utc("2024-06-07T10:00:00"),
    ),
    # The ex-date moved; the news of that counts, not the first announcement.
    "changed corporate action": (
        corporate_action(
            {"announcement_date": "2024-05-21"},
            {
                "announcement_date": "2024-05-21",
                "ex_date": "2024-06-12",
                "changed_on": "2024-06-03",
            },
        ),
        date(2024, 6, 12),
        utc("2024-06-03T18:30:00"),
    ),
    # No announcement: known when the day begins.
    "start of a universe membership": (
        membership(0),
        date(2024, 2, 1),
        utc("2024-01-31T18:30:00"),
    ),
    "end of a universe membership": (
        membership(1),
        date(2024, 6, 3),
        utc("2024-05-06T18:30:00"),
    ),
    "start of a listing": (of_listing(ENDED, 0), date(2015, 1, 1), utc("2014-12-31T18:30:00")),
    # The end is a revision of its own, known from its announcement.
    "end of a listing": (of_listing(ENDED, 1), date(2021, 7, 1), utc("2021-05-13T18:30:00")),
    "end without announcement": (
        of_listing(QUIET, 1),
        date(2021, 7, 1),
        utc("2021-06-30T18:30:00"),
    ),
    "contract specification": (specification, date(2024, 4, 1), utc("2024-03-31T18:30:00")),
    # The circular is dated 29 February 2024.
    "session with a dated circular": (
        session(date(2024, 3, 2)),
        date(2024, 3, 2),
        utc("2024-02-29T18:30:00"),
    ),
    "holiday without a document": (
        session(date(2024, 5, 20)),
        date(2024, 5, 20),
        utc("2024-05-19T18:30:00"),
    ),
}


@pytest.mark.parametrize("record", sorted(CASES))
def test_the_three_times(record: str, tmp_path: Path) -> None:
    store, event, available = CASES[record]
    pipeline = Pipeline(tmp_path, LOADED, fresh_store, companies=(ALPHA, ENDED, QUIET))
    found = store(pipeline)
    assert found.event == event
    assert found.available_at is not None
    assert timedelta(0) <= found.available_at - available < timedelta(seconds=1)
    assert found.availability_class is MODELLED  # nothing of a backfill is observed
    assert found.recorded_at >= LOADED
