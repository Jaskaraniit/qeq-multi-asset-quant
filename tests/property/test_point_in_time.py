"""A read at K never depends on what became public after K (P2-I12; AC-P2-12).

For bars, listings, corporate actions and calendars: the product equals an exhaustive
reference reader, and stays the same bit for bit when facts with a later ``available_at``
are taken away, or when everything was recorded at another time.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

import numpy as np
import pytest
from fixings import USDINR
from hypothesis import Phase, find, given, settings
from hypothesis import strategies as st
from synthetic_market import ALPHA
from universes import INDEX
from worlds import (
    DAYS,
    FIRST,
    LAST,
    LONG_AGO,
    NOW,
    REGISTRY,
    World,
    cell,
    instants,
    is_open,
    listing_id,
    reader,
    worlds,
)

from qeq.assets.instrument import Instrument
from qeq.core.enums import AssetClass, AvailabilityClass, CorporateActionType
from qeq.core.errors import NotFoundError
from qeq.core.ids import CorporateActionId, ListingId
from qeq.core.time import FixedClock, SessionDate
from qeq.data.calendars import VersionedCalendar
from qeq.data.fx.reader import FxReader
from qeq.data.model.bar_table import BarTable, Cause, RowStatus
from qeq.data.model.corporate_actions import CorporateAction
from qeq.data.model.knowledge import FactTimes
from qeq.data.model.rates import StoredValue, ValueTable
from qeq.data.model.universe import Membership
from qeq.data.pit.bars import visible_rows
from qeq.data.pit.panel import BarPanel, Cell, SessionRange
from qeq.data.pit.reader import DatasetReader
from qeq.data.pit.selection import Revision
from qeq.infra.memory import MemoryStore

RANGE = SessionRange(FIRST, LAST)
#: AC-P2-12 asks for this many for each kind of fact.
EXAMPLES = settings(max_examples=1000, deadline=None)


def panel(world: World, k: datetime, recorded: datetime = NOW) -> BarPanel:
    listings = [listing_id(n) for n in range(len(world.lives))]
    return reader(world, recorded).bars(listings, RANGE, as_of=k, fields=("close",))


def same(one: BarPanel, two: BarPanel) -> bool:
    """Bit for bit, the reasons and the availability classes included."""
    arrays: Any = zip(
        (one.status, one.availability, one.words["close"], one.present["close"]),
        (two.status, two.availability, two.words["close"], two.present["close"]),
        strict=True,
    )
    return (one.days, one.currencies) == (two.days, two.currencies) and all(
        a.tobytes() == b.tobytes() for a, b in arrays
    )


def known_only(world: World, k: datetime) -> World:
    """``world`` without anything that became public after ``k``. The first state of a
    listing stays, because a reader must be asked about listings that exist."""
    return replace(
        world,
        sessions={
            key: kept
            for key, states in world.sessions.items()
            if (kept := tuple(s for s in states if s[1] <= k))
        },
        lives=tuple(
            replace(life, end=None) if life.end_known > k else life for life in world.lives
        ),
        bars=tuple(b for b in world.bars if b.available_at is not None and b.available_at <= k),
    )


@EXAMPLES
@given(worlds(), instants)
def test_every_cell_equals_the_reference_reader(world: World, k: datetime) -> None:
    assert not differs(world, k)


@EXAMPLES
@given(worlds(), instants)
def test_later_facts_change_no_bar_and_no_reason(world: World, k: datetime) -> None:
    assert same(panel(world, k), panel(known_only(world, k), k))


@settings(max_examples=200, deadline=None)
@given(worlds(), instants, st.integers(1, 5000))
def test_the_time_of_recording_changes_nothing(world: World, k: datetime, days: int) -> None:
    assert same(panel(world, k), panel(world, k, NOW + timedelta(days=days)))


@EXAMPLES
@given(worlds(), instants)
def test_later_facts_change_no_listing(world: World, k: datetime) -> None:
    full, cut = reader(world), reader(known_only(world, k))
    for index, life in enumerate(world.lives):
        found = full.listing(listing_id(index), as_of=k)
        assert found == cut.listing(listing_id(index), as_of=k)
        assert (found is not None) == (life.start_known <= k)
        if found is not None:
            assert found.valid_to == (life.end if life.end_known <= k else None)


@EXAMPLES
@given(worlds(), instants)
def test_later_facts_change_no_calendar(world: World, k: datetime) -> None:
    full, cut = reader(world), reader(known_only(world, k))
    for venue in ("XNSE", "XNYS"):
        one, two = (r.calendar(venue, as_of=k) for r in (full, cut))
        for day in DAYS:
            session = SessionDate(day)
            assert (
                one.is_session(session) == two.is_session(session) == is_open(world, venue, day, k)
            )


@dataclass(frozen=True)
class Terms:
    """One stored state of an action: which one, its terms, and when they became public."""

    action: int
    ex_day: int
    after: int
    cancelled: bool
    known: datetime | None


terms = st.builds(
    Terms,
    st.integers(0, 2),
    st.integers(0, 20),
    st.integers(2, 9),
    st.booleans(),
    st.none() | instants,
)


def action_id(number: int) -> CorporateActionId:
    return CorporateActionId(UUID(f"019b76da-a802-7000-8000-00000000000{number + 1}"))


def known_actions(stored: Sequence[Terms], k: datetime) -> list[tuple[str, date, int]]:
    """What the product answers after storing the states in this order."""
    unit = MemoryStore(REGISTRY, FixedClock(NOW)).unit_of_work()
    unit.instruments.put(Instrument(ALPHA.instrument_id, AssetClass.EQUITY, "Alpha"))
    for state in stored:
        public = state.known is not None
        unit.actions.put(
            CorporateAction(
                ca_id=action_id(state.action),
                instrument_id=ALPHA.instrument_id,
                type=CorporateActionType.SPLIT,
                ex_date=FIRST + timedelta(days=state.ex_day),
                recorded_at=NOW,
                batch_id="b-1",
                revision=1,
                ratio_numerator=state.after,
                ratio_denominator=1,
                available_at=state.known,
                availability_class=AvailabilityClass.MODELLED
                if public
                else AvailabilityClass.UNKNOWN,
                availability_rule="receipt/1" if public else None,
                cancelled=state.cancelled,
            )
        )
    found = unit.actions.for_instrument(ALPHA.instrument_id, k)
    return [(str(a.ca_id), a.ex_date, a.ratio_numerator or 0) for a in found]


@EXAMPLES
@given(st.lists(terms, max_size=7), instants)
def test_later_facts_change_no_corporate_action(stored: list[Terms], k: datetime) -> None:
    expected = []
    for number in range(3):
        states = [
            (s.known, order, s)
            for order, s in enumerate(stored)
            if s.action == number and s.known is not None and s.known <= k
        ]
        if states:
            _, _, newest = max(states, key=lambda item: item[:2])
            if not newest.cancelled:
                day = FIRST + timedelta(days=newest.ex_day)
                expected.append((str(action_id(number)), day, newest.after))
    found = known_actions(stored, k)
    assert found == sorted(expected, key=lambda item: (item[1], item[0]))
    assert found == known_actions([s for s in stored if s.known and s.known <= k], k)


def test_a_weekday_that_is_not_known_yet_is_no_holiday() -> None:
    """Asking for it is an error, because no answer would be true."""
    world = World({("XNSE", FIRST): ((True, LONG_AGO),)}, ())
    found = reader(world).calendar("XNSE", as_of=LONG_AGO)
    assert found.is_session(SessionDate(FIRST))
    with pytest.raises(NotFoundError) as caught:
        found.is_session(SessionDate(date(2024, 3, 4)))
    assert caught.value.details["reason"] == "unknown"


def differs(world: World, k: datetime) -> bool:
    """Whether the product disagrees with the reference reader anywhere."""
    found = panel(world, k)
    venues = {life.venue for life in world.lives}
    if found.days != tuple(d for d in DAYS if any(is_open(world, v, d, k) for v in venues)):
        return True
    values, status = found.cells("close")
    for row in range(len(world.lives)):
        for column, day in enumerate(found.days):
            name, close = cell(world, row, day, k)
            if Cell(int(status[row, column])).name != name:
                return True
            if close is not None and values[row, column] != close:
                return True
    return False


def _highest_revision(table: BarTable, as_of: datetime, wanted: Any = None) -> Any:
    """Wrong: the highest visible revision, not the latest vintage (P2-D06)."""
    newest: dict[tuple[object, date], tuple[int, int]] = {}
    for number, bar in enumerate(table.rows()):
        if wanted[number] and bar.available_at is not None and bar.available_at <= as_of:
            key = (str(bar.listing_id), bar.session_date)
            newest[key] = max(newest.get(key, (-1, -1)), (bar.revision, number))
    return np.array([newest[key][1] for key in sorted(newest, key=str)], np.int64)


def _by_recording(table: BarTable, as_of: datetime, wanted: Any = None) -> Any:
    """Wrong: everything counts once it is stored, whenever it became public."""
    return visible_rows(table, NOW, wanted)


def _today(self: DatasetReader, mic: str, *, as_of: datetime) -> VersionedCalendar:
    """Wrong: the calendar as it is known now."""
    return self._facts.calendars.get(mic.lower())


def _no_lag(self: DatasetReader, calendar: object, day: date, as_of: datetime) -> Cell:
    """Wrong: a value that is not public yet looks like a gap."""
    return Cell.NO_OBSERVATION


def _latest_record[T](revisions: Sequence[Revision[T]], as_of: datetime) -> Revision[T] | None:
    """Wrong: the listing with the end that was announced later."""
    return revisions[-1]


@pytest.mark.parametrize(
    ("target", "wrong"),
    [
        ("qeq.data.pit.reader.visible_rows", _highest_revision),
        ("qeq.data.pit.reader.visible_rows", _by_recording),
        ("qeq.data.pit.reader.DatasetReader.calendar", _today),
        ("qeq.data.pit.reader.DatasetReader._expected", _no_lag),
        ("qeq.data.pit.reader.known_at", _latest_record),
    ],
    ids=lambda value: getattr(value, "__name__", None),
)
def test_a_wrong_reader_is_caught(
    target: str, wrong: Callable[..., object], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The worlds are varied enough to tell each of these mistakes from the right reader."""
    monkeypatch.setattr(target, wrong)
    limits = settings(max_examples=1000, deadline=None, phases=[Phase.generate])
    find(st.tuples(worlds(), instants), lambda pair: differs(*pair), settings=limits)


@dataclass(frozen=True)
class Spell:
    """A membership of one of three listings, with the moments of its start and end."""

    listing: int
    first: int
    length: int | None
    start_known: datetime
    end_known: datetime


spells = st.builds(
    Spell,
    st.integers(0, 2),
    st.integers(0, 11),
    st.none() | st.integers(1, 8),
    instants,
    instants,
).map(lambda s: replace(s, end_known=max(s.start_known, s.end_known)))


def known_members(stored: Sequence[Spell], on: date, k: datetime) -> list[ListingId]:
    """What the product answers. Spells that share a day with an earlier one are left out."""
    unit = MemoryStore(REGISTRY, FixedClock(NOW)).unit_of_work()
    unit.universes.define(INDEX)
    for spell in stored:
        first = FIRST + timedelta(days=spell.first)
        last = None if spell.length is None else first + timedelta(days=spell.length)
        member = Membership("syn-index", listing_id(spell.listing), first, last)
        start = FactTimes(first, spell.start_known, AvailabilityClass.MODELLED, "x/1", NOW)
        end = None if last is None else replace(start, event=last, available_at=spell.end_known)
        unit.universes.record(member, start=start, end=end)
    return list(unit.universes.members("syn-index", on, k))


@EXAMPLES
@given(st.lists(spells, max_size=5), st.sampled_from(DAYS), instants)
def test_later_facts_change_no_membership(made: list[Spell], on: date, k: datetime) -> None:
    stored: list[Spell] = []
    for spell in made:  # one spell for each listing keeps the ranges apart
        if all(spell.listing != other.listing for other in stored):
            stored.append(spell)
    expected = []
    for spell in stored:
        first = FIRST + timedelta(days=spell.first)
        ended = (
            spell.length is not None
            and spell.end_known <= k
            and on >= first + timedelta(days=spell.length)
        )
        if spell.start_known <= k and first <= on and not ended:
            expected.append(listing_id(spell.listing))
    assert known_members(stored, on, k) == sorted(expected)
    cut = [replace(s, length=None) if s.end_known > k else s for s in stored if s.start_known <= k]
    assert known_members(cut, on, k) == sorted(expected)


@dataclass(frozen=True)
class Published:
    """One stored state of a fixing: its day, value (``None`` = withdrawn), public time."""

    day: int
    value: int | None
    known: datetime | None


#: The first state of a day has a value; later ones may withdraw it.
published = st.builds(
    Published, st.integers(0, 6), st.none() | st.integers(1, 99), st.none() | instants
)


class HeldValues:
    """A store of fixings in memory."""

    def __init__(self, table: ValueTable) -> None:
        self._table = table

    def read(self, files: Sequence[object]) -> ValueTable:
        return self._table

    def write(self, *arguments: Any) -> Any:
        raise NotImplementedError

    def verify(self, file: object) -> None:
        raise NotImplementedError


def fixed(day: int) -> datetime:
    return datetime(2024, 3, 1, 7, 30, tzinfo=UTC) + timedelta(days=day)


def newest_fixing(stored: Sequence[Published], k: datetime) -> tuple[date, Decimal] | None:
    """What the product answers after storing the states in this order."""
    rows, revisions = [], dict[int, int]()
    for state in stored:
        revision = revisions.get(state.day, 0)
        revisions[state.day] = revision + 1
        active = state.value is not None or revision == 0
        public = None if state.known is None else max(state.known, fixed(state.day))
        cause = Cause.WITHDRAWAL if not active else Cause.PROVIDER_CORRECTION
        rows.append(
            StoredValue(
                "syn-usdinr",
                fixed(state.day).date(),
                revision,
                RowStatus.ACTIVE if active else RowStatus.WITHDRAWN,
                cause if revision else Cause.FIRST,
                Decimal(state.value or 1) if active else None,
                fixed(state.day),
                public,
                AvailabilityClass.UNKNOWN if public is None else AvailabilityClass.MODELLED,
                None if public is None else "receipt/1",
                0,
                "b-1",
                NOW,
            )
        )
    unit = MemoryStore(REGISTRY, FixedClock(NOW)).unit_of_work()
    unit.series.define(USDINR)
    source = FxReader(unit, HeldValues(ValueTable.from_rows(rows)), "syn-fx")
    try:
        found = source.fixing("USD", "INR", as_of=k, max_age=timedelta(days=99))
    except NotFoundError:
        return None
    return found.day, found.rate.rate


@EXAMPLES
@given(st.lists(published, max_size=9), instants)
def test_later_facts_change_no_fixing(stored: list[Published], k: datetime) -> None:
    states: dict[int, list[tuple[datetime, int, int | None]]] = {}
    for state in stored:
        group = states.setdefault(state.day, [])
        value = state.value if group else state.value or 1
        known = datetime.max.replace(tzinfo=UTC) if state.known is None else state.known
        group.append((max(known, fixed(state.day)), len(group), value))
    expected = None
    for day, group in sorted(states.items()):
        visible = [s for s in group if s[0] <= k]
        if visible and (newest := max(visible, key=lambda s: s[:2])[2]) is not None:
            expected = (fixed(day).date(), Decimal(newest))
    assert newest_fixing(stored, k) == expected
    # Without what became public after K. The first state of a day keeps its place, because
    # the number of a revision says in which order the states were stored.
    cut = [
        s if s.known is not None and max(s.known, fixed(s.day)) <= k else replace(s, known=None)
        for s in stored
    ]
    assert newest_fixing(cut, k) == expected
