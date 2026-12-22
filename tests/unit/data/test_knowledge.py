"""The three times of a fact (P2-I02; P2-D04)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, timezone

import pytest
from hypothesis import given
from hypothesis import strategies as st

from qeq.core.enums import AvailabilityClass as C
from qeq.core.errors import DomainValidationError
from qeq.core.serialization import Envelope, parse_canonical
from qeq.core.time import FixedClock, SteppingClock
from qeq.data.model.knowledge import (
    FactTimes,
    Recorder,
    end_of_day,
    require_after_event,
    start_of_day,
    times_data,
    times_from,
)

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
EVENT = datetime(2015, 6, 10, 10, 0, tzinfo=UTC)
RECORDER = Recorder(FixedClock(NOW))
SECOND = timedelta(seconds=1)


def reason(error: pytest.ExceptionInfo[DomainValidationError]) -> object:
    return error.value.details["reason"]


@pytest.mark.parametrize(
    ("known", "kind", "rule", "expected"),
    [
        (None, C.MODELLED, "x/1", "missing_available_at"),
        (None, C.OBSERVED, None, "missing_available_at"),
        (EVENT, C.UNKNOWN, None, "unexpected_available_at"),
        (EVENT, C.MODELLED, None, "invalid_rule"),
        (EVENT, C.MODELLED, "Day End", "invalid_rule"),
        (EVENT, C.MODELLED, "day-end", "invalid_rule"),
        (EVENT, C.MODELLED, "day-end/0", "invalid_rule"),
        (EVENT, C.OBSERVED, "x/1", "unexpected_rule"),
        (EVENT, "observed", None, "invalid_availability_class"),
    ],
)
def test_presence_rules(known: datetime | None, kind: C, rule: str | None, expected: str) -> None:
    with pytest.raises(DomainValidationError) as caught:
        FactTimes(EVENT, known, kind, rule, NOW)
    assert reason(caught) == expected


@pytest.mark.parametrize("event", ["2015-06-10", None, 5])
def test_an_event_is_a_date_or_an_instant(event: object) -> None:
    with pytest.raises(DomainValidationError) as caught:
        FactTimes(event, EVENT, C.OBSERVED, None, NOW)  # type: ignore[arg-type]
    assert reason(caught) == "invalid_event"


def test_a_date_and_an_instant_are_never_converted() -> None:
    day = RECORDER.unknown(date(2015, 6, 10))
    assert type(day.event) is date
    india = timezone(timedelta(hours=5, minutes=30))
    at = RECORDER.unknown(datetime(2015, 6, 10, 15, 30, tzinfo=india))
    assert at.event == EVENT
    assert isinstance(at.event, datetime)
    assert at.event.tzinfo is UTC


def test_an_observed_fact_is_not_available_after_it_was_recorded() -> None:
    assert RECORDER.observed(EVENT, NOW).available_at == NOW
    with pytest.raises(DomainValidationError) as caught:
        RECORDER.observed(EVENT, NOW + SECOND)
    assert reason(caught) == "observed_after_recorded"
    # A modelled or reported time may be later: next year's holiday is stored today.
    later = NOW + timedelta(days=30)
    assert RECORDER.modelled(date(2027, 1, 26), later, "day-start/1").available_at == later
    assert RECORDER.reported(date(2027, 1, 26), later).available_at == later


def test_the_order_for_bars_fixings_and_rates() -> None:
    good = RECORDER.modelled(EVENT, EVENT, "close/1")
    assert require_after_event(good) is good
    assert require_after_event(RECORDER.unknown(EVENT)).available_at is None
    with pytest.raises(DomainValidationError) as early:
        require_after_event(RECORDER.modelled(EVENT, EVENT - SECOND, "close/1"))
    assert reason(early) == "available_before_event"
    with pytest.raises(DomainValidationError) as day:
        require_after_event(RECORDER.modelled(date(2015, 6, 10), EVENT, "close/1"))
    assert reason(day) == "event_not_instant"


def test_an_announced_event_may_be_known_before_it_happens() -> None:
    known = end_of_day(date(2015, 5, 20), "Asia/Kolkata")
    times = RECORDER.modelled(date(2015, 6, 10), known, "announcement-day-end/1")
    assert times.available_at == datetime(2015, 5, 20, 18, 30, tzinfo=UTC)


def test_recorded_at_comes_only_from_the_clock() -> None:
    recorder = Recorder(SteppingClock(NOW, SECOND))
    made = [
        recorder.unknown(EVENT),
        recorder.modelled(EVENT, EVENT, "x/1"),
        recorder.reported(EVENT, EVENT),
        recorder.observed(EVENT, EVENT),
    ]
    assert [t.recorded_at for t in made] == [NOW + i * SECOND for i in range(4)]
    for name in ("unknown", "modelled", "reported", "observed"):
        assert "recorded_at" not in getattr(Recorder, name).__annotations__


@pytest.mark.parametrize(
    ("day", "zone", "start", "hours"),
    [
        (date(2026, 3, 8), "America/New_York", datetime(2026, 3, 8, 5, tzinfo=UTC), 23),
        (date(2026, 11, 1), "America/New_York", datetime(2026, 11, 1, 4, tzinfo=UTC), 25),
        (date(2026, 6, 1), "Asia/Kolkata", datetime(2026, 5, 31, 18, 30, tzinfo=UTC), 24),
    ],
)
def test_day_bounds_follow_the_venue(day: date, zone: str, start: datetime, hours: int) -> None:
    assert start_of_day(day, zone) == start
    assert end_of_day(day, zone) - start == timedelta(hours=hours)
    with pytest.raises(DomainValidationError):
        start_of_day(NOW, zone)


@given(
    event=st.one_of(
        st.dates(date(1990, 1, 1), date(2100, 1, 1)),
        st.datetimes(datetime(1990, 1, 1), datetime(2100, 1, 1), timezones=st.just(UTC)),  # noqa: DTZ001
    ),
    kind=st.sampled_from(C),
)
def test_round_trip(event: date | datetime, kind: C) -> None:
    known = None if kind is C.UNKNOWN else EVENT
    times = FactTimes(event, known, kind, "r/2" if kind is C.MODELLED else None, NOW)
    data = Envelope("qeq.test.times", 1, times_data(times)).to_bytes()
    fields = parse_canonical(data).fields("data", "schema", "schema_version")["data"].as_mapping()
    assert times_from(fields) == times
    assert replace(times, recorded_at=NOW + SECOND) != times
