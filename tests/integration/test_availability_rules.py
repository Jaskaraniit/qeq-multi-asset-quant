"""No rule gives a time before the documented one, on any session (AC-P2-13; P2-D12)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta
from functools import cache
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
import synthetic_datasets as syn
import synthetic_market as market
from pipeline import MovingClock, memory_store, utc

from qeq.core.errors import DataValidationError, NotFoundError
from qeq.core.time import SessionDate
from qeq.data.calendars import VersionedCalendar
from qeq.data.ingest.availability import available_at
from qeq.data.model.dataset import AvailabilityRule, AvailabilityTerm

VENUES = Path(__file__).resolve().parents[2] / "configs" / "venues"
#: Every seed of the repository, and the years that all of them were written for.
SEEDS = sorted(p.stem for p in VENUES.glob("*.json") if p.stem != "library_differences")
TERM = AvailabilityTerm(date(2010, 1, 1), None, "17:30", "20:00", 0, "https://example.org/times")
SWITCH = date(2026, 1, 1)
RULES = {
    "with corrections": (TERM,),
    "without corrections": (replace(TERM, corrections_until=None),),
    "the next day": (replace(TERM, published_at="06:00", corrections_until="09:00", days_after=1),),
    "from 2026 on later": (
        replace(TERM, valid_to=SWITCH),
        replace(TERM, valid_from=SWITCH, published_at="18:00", corrections_until="21:30"),
    ),
    "not documented": (replace(TERM, published_at=None, corrections_until=None, source=None),),
}


@cache
def calendar(name: str) -> VersionedCalendar:
    import json

    years = [y["year"] for y in json.loads((VENUES / f"{name}.json").read_bytes())["years"]]
    clock = MovingClock(utc("2026-12-22T09:00:00"))
    first = max(min(years), 2024)
    with memory_store(clock).unit_of_work() as unit:
        unit.calendars.publish(market.calendar(name, date(first, 1, 1), date(max(years), 12, 31)))
        return unit.calendars.get(name)


@pytest.mark.parametrize("name", SEEDS)
@pytest.mark.parametrize("terms", RULES)
def test_no_session_is_public_too_early(name: str, terms: str) -> None:
    made, cal = AvailabilityRule("test/1", RULES[terms]), calendar(name)
    zone = ZoneInfo(cal.version.zone)
    span = (SessionDate(cal.version.first_day), SessionDate(cal.version.last_day))
    checked = 0
    for session in cal.sessions(*span):
        try:
            found = available_at(made, session, cal)
        except NotFoundError:  # the last session has no next one
            assert session == cal.sessions(*span)[-1]
            assert terms == "not documented"
            continue
        checked += 1
        assert found > cal.session_close(session)
        term = next(t for t in RULES[terms] if t.valid_to is None or session.value < t.valid_to)
        day = session.value + timedelta(days=term.days_after)
        for clock_time in (term.published_at, term.corrections_until):
            if clock_time is not None:
                documented = datetime.fromisoformat(f"{day}T{clock_time}").replace(tzinfo=zone)
                assert found >= documented
        if term.published_at is None:
            assert found >= cal.session_open(cal.next_session(session))
    assert checked > 200


def test_a_dataset_without_a_stored_rule_is_not_registered() -> None:
    store = memory_store(MovingClock(utc("2026-12-22T09:00:00")))
    made: Any = syn.declaration(availability_rule="nothing/1")
    with store.unit_of_work() as unit:
        unit.datasets.add_rule(syn.rule())
        unit.datasets.add_provider(syn.PROVIDER)
        known = syn.assessment(unit.datasets, syn.declaration())
    with pytest.raises((DataValidationError, NotFoundError)), store.unit_of_work() as unit:
        unit.datasets.register(made, known)
    with store.unit_of_work() as unit, pytest.raises(NotFoundError):
        unit.datasets.declaration("syn-bars")
