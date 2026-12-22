"""Properties of the real calendars (P2-I04; PHASE2_TEST_STRATEGY §6)."""

from __future__ import annotations

import json
from datetime import date, timedelta
from functools import cache
from itertools import pairwise
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from qeq.core.time import SessionDate
from qeq.data.calendars import VersionedCalendar
from qeq.data.calendars.seeds import CompiledCalendar, compile_seed, parse_seed

VENUES = Path(__file__).resolve().parents[3] / "configs" / "venues"
FIRST, LAST = date(2015, 1, 1), date(2027, 12, 31)
names = st.sampled_from(["arcx", "xbom", "xnse", "xnys"])
days = st.dates(FIRST, LAST)


@cache
def compiled(name: str, extra_from: date | None = None) -> CompiledCalendar:
    data = json.loads((VENUES / f"{name}.json").read_text(encoding="utf-8"))
    if extra_from is not None:  # the last schedule ends, and a shorter day begins
        last = data["schedules"][-1]
        new = last | {"effective_from": extra_from.isoformat()}
        new["regular"] = [["continuous", "10:00", "12:00"]]
        new["half_day"] = [["continuous", "10:00", "11:00"]]
        last["effective_to"] = extra_from.isoformat()
        data["schedules"].append(new)
    seed, digest = parse_seed(json.dumps(data).encode())
    return compile_seed(seed, digest, "x")


@cache
def calendar(name: str) -> VersionedCalendar:
    found = compiled(name)
    return VersionedCalendar(found.version, [k[-1].record for k in found.days.values()])


@settings(deadline=None)  # the first use of a calendar compiles it
@given(names, days, days, days)
def test_ranges_join_without_gap_or_overlap(name: str, a: date, b: date, c: date) -> None:
    a, b, c = sorted((a, b, c))
    found = calendar(name)
    whole = found.sessions(SessionDate(a), SessionDate(c))
    first = found.sessions(SessionDate(a), SessionDate(b))
    rest = found.sessions(SessionDate(b + timedelta(days=1)), SessionDate(c)) if b < c else ()
    assert whole == first + rest
    assert all(found.is_session(day) for day in whole)


def test_sessions_open_before_they_close_and_never_overlap() -> None:
    for name in ("arcx", "bats", "xase", "xbom", "xnas", "xnse", "xnys"):
        found = calendar(name)
        everything = found.sessions(SessionDate(FIRST), SessionDate(LAST))
        for day in everything:
            session = found.session(day)
            assert session.phases[0].opens <= session.opens < session.closes
            assert found.trade_date(session.opens) == day
        for one, two in pairwise(everything):
            ends = max(phase.closes for phase in found.phases(one))
            assert ends <= found.phases(two)[0].opens


@settings(max_examples=15, deadline=None)  # each example compiles 13 years
@given(names, st.dates(date(2027, 1, 2), LAST))
def test_a_later_rule_changes_no_earlier_session(name: str, start: date) -> None:
    old, new = compiled(name), compiled(name, start)
    assert old.days.keys() == new.days.keys()
    for day, states in old.days.items():
        if day < start:
            assert new.days[day] == states
