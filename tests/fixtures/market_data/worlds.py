"""Small generated worlds for the point-in-time properties (P2-I12).

A :class:`World` is plain data: lists of facts with the moments at which they became public.
:func:`reader` puts it into a store and opens the product's reader over it.
:func:`cell` answers the same question by looking at every fact, straight from the wording of
P2-D04, P2-D06, P2-D12 and P2-D19. It shares no code with ``qeq.data.pit``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import synthetic_datasets as syn
import synthetic_market as market
from hypothesis import strategies as st

from qeq.assets.instrument import Instrument, Listing
from qeq.core.enums import AssetClass, AvailabilityClass
from qeq.core.ids import ListingId
from qeq.core.time import FixedClock, SessionDate
from qeq.data.batches import BATCH
from qeq.data.calendars.repository import CALENDAR, SESSION
from qeq.data.model.bar_table import BarTable, Cause, RowStatus, StoredBar
from qeq.data.model.batch import batch_for
from qeq.data.model.curated import CuratedFile, Partition
from qeq.data.model.dataset import AvailabilityRule, AvailabilityTerm
from qeq.data.model.knowledge import FactTimes, Recorder
from qeq.data.model.quality import BatchReport, Finding, RowRejection
from qeq.data.model.sessions import (
    CalendarVersion,
    Phase,
    PhaseName,
    Session,
    SessionKind,
    SourceStatus,
    YearStatus,
)
from qeq.data.pit.reader import DatasetReader
from qeq.data.quality import REJECTION, REPORT
from qeq.data.reference import LISTING
from qeq.infra.memory import MemoryStore
from qeq.schema_catalog import build_schema_registry

#: Friday, 1 March 2024, to Tuesday, 12 March.
FIRST, LAST = date(2024, 3, 1), date(2024, 3, 12)
DAYS = [FIRST + timedelta(days=n) for n in range((LAST - FIRST).days + 1)]
#: Opening and closing in UTC; the dataset's documented times end at 14:30 UTC in India.
HOURS = {"XNSE": ((3, 45), (10, 0)), "XNYS": ((14, 30), (21, 0))}
LONG_AGO = datetime(2023, 1, 1, tzinfo=UTC)
NOW = datetime(2026, 12, 22, tzinfo=UTC)
REGISTRY = build_schema_registry()
#: The rule of a dataset that does not say when it publishes.
NEXT_OPEN = AvailabilityRule(
    "next-open/1", (AvailabilityTerm(date(2010, 1, 1), None, None, None, 0, None),)
)


@dataclass(frozen=True)
class Bar:
    listing: int
    day: date
    revision: int
    active: bool
    #: ``None``: nobody knows when it became public.
    available_at: datetime | None
    close: int


@dataclass(frozen=True)
class Life:
    """A listing: venue, first day, day after the last, and when each became public."""

    venue: str
    start: date
    end: date | None
    start_known: datetime
    end_known: datetime


@dataclass(frozen=True)
class World:
    #: ``(venue, day)``: states in the order of storing: open or not, and when that was public.
    sessions: dict[tuple[str, date], tuple[tuple[bool, datetime], ...]]
    lives: tuple[Life, ...]
    bars: tuple[Bar, ...] = ()
    #: ``(listing, day)`` for which a file had a row that was refused.
    refused: frozenset[tuple[int, date]] = field(default_factory=frozenset)
    #: Whether the dataset documents its publication times.
    documented: bool = True


def opens(venue: str, day: date) -> datetime:
    return datetime(day.year, day.month, day.day, *HOURS[venue][0], tzinfo=UTC)


def closes(venue: str, day: date) -> datetime:
    return datetime(day.year, day.month, day.day, *HOURS[venue][1], tzinfo=UTC)


def listing_id(index: int) -> ListingId:
    return market.Company(index + 1, "X", "XNSE").listing_id


# --------------------------------------------------------------------- the reference reader


def is_open(world: World, venue: str, day: date, k: datetime) -> bool:
    states = world.sessions.get((venue, day), ())
    known = [(at, order, state) for order, (state, at) in enumerate(states) if at <= k]
    return bool(known) and max(known)[2]


def public_time(world: World, venue: str, day: date, k: datetime) -> datetime | None:
    """When the dataset's values of ``day`` are public, as far as one can tell at ``k``."""
    floor = closes(venue, day) + timedelta(minutes=30)
    if world.documented:
        # 20:00 at the venue: 14:30 UTC in India; in New York 01:00 UTC before the clock
        # change of 10 March 2024 and 00:00 UTC after it, both on the next day.
        after = datetime(day.year, day.month, day.day, tzinfo=UTC) + timedelta(days=1)
        summer = day >= date(2024, 3, 10)
        clock = {
            "XNSE": datetime(day.year, day.month, day.day, 14, 30, tzinfo=UTC),
            "XNYS": after if summer else after + timedelta(hours=1),
        }[venue]
        return max(floor, clock)
    later = [d for d in DAYS if d > day and is_open(world, venue, d, k)]
    return max(floor, opens(venue, later[0])) if later else None


def cell(world: World, listing: int, day: date, k: datetime) -> tuple[str, int | None]:
    """The outcome for one listing and day, and the close if there is a bar."""
    life = world.lives[listing]
    if not is_open(world, life.venue, day, k):
        return "NOT_A_SESSION", None
    ended = life.end is not None and life.end_known <= k and day >= life.end
    if life.start_known > k or day < life.start or ended:
        return "NOT_LISTED", None
    rows = [
        (b.available_at, b.revision, b)
        for b in world.bars
        if (b.listing, b.day) == (listing, day)
        and b.available_at is not None
        and b.available_at <= k
    ]
    if rows:
        newest = max(rows, key=lambda r: (r[0], r[1]))[2]
        return ("PRESENT", newest.close) if newest.active else ("WITHDRAWN", None)
    if k < closes(life.venue, day) + timedelta(minutes=30):
        return "NOT_YET_AVAILABLE", None
    public = public_time(world, life.venue, day, k)
    if public is None:
        return "UNKNOWN_AVAILABILITY", None
    if k < public:
        return "NOT_YET_AVAILABLE", None
    return ("REJECTED", None) if (listing, day) in world.refused else ("NO_OBSERVATION", None)


# ---------------------------------------------------------------------------- the product


class HeldBars:
    """A curated store whose files are the rows of one venue, in memory."""

    def __init__(self, tables: dict[str, BarTable]) -> None:
        self._tables = tables

    def read(self, files: Sequence[CuratedFile]) -> BarTable:
        return BarTable.concat([self._tables[f.partition.venue] for f in files])

    def write(self, *arguments: Any) -> Any:
        raise NotImplementedError

    def verify(self, file: CuratedFile) -> None:
        raise NotImplementedError


def _stored(bar: Bar, venue: str) -> StoredBar:
    value = Decimal(bar.close) if bar.active else None
    known = bar.available_at
    return StoredBar(
        listing_id=listing_id(bar.listing),
        session_date=bar.day,
        revision=bar.revision,
        status=RowStatus.ACTIVE if bar.active else RowStatus.WITHDRAWN,
        cause=(Cause.FIRST if bar.revision == 0 else Cause.PROVIDER_CORRECTION)
        if bar.active
        else Cause.WITHDRAWAL,
        currency=market.CURRENCY[venue].code,
        open=value,
        high=value,
        low=value,
        close=value,
        volume=value,
        turnover=None,
        vwap=None,
        event_time=closes(venue, bar.day),
        available_at=known,
        availability_class=AvailabilityClass.UNKNOWN
        if known is None
        else AvailabilityClass.MODELLED,
        availability_rule=None if known is None else "receipt/1",
        quality_flags=0,
        batch_id="b-1",
        recorded_at=NOW,
    )


def _calendar(unit: Any, world: World, venue: str, recorder: Recorder) -> None:
    name, unverified = venue.lower(), SourceStatus.UNVERIFIED
    version = CalendarVersion(
        calendar_id=name,
        version=1,
        mic=venue,
        zone=market.ZONES[venue],
        first_day=FIRST,
        last_day=LAST,
        seed_hash="0" * 64,
        tzdata="2026.6",
        documents=(),
        years=(YearStatus(2024, unverified),),
    )
    unit.append(CALENDAR, version, recorder.unknown(FIRST))
    groups = []
    for (mic, day), states in world.sessions.items():
        if mic == venue:
            made = []
            for state, at in states:
                phase = Phase(PhaseName.CONTINUOUS, opens(venue, day), closes(venue, day))
                record = Session(
                    name,
                    1,
                    SessionDate(day),
                    SessionKind.REGULAR if state else SessionKind.CLOSED,
                    (phase,) if state else (),
                    None,
                    None,
                    unverified,
                )
                made.append((record, recorder.modelled(day, at, "day-start/1")))
            groups.append(made)
    unit.append_many(SESSION, groups, calendar_id=name)


def reader(world: World, recorded: datetime = NOW) -> DatasetReader:
    """The product's reader over ``world``, with everything recorded at ``recorded``."""
    clock = FixedClock(recorded)
    recorder = Recorder(clock)
    store = MemoryStore(REGISTRY, clock)
    unit = store.unit_of_work()
    unit.datasets.add_rule(NEXT_OPEN)
    rule = "syn-eod/1" if world.documented else "next-open/1"
    syn.register(unit.datasets, syn.declaration(availability_rule=rule))
    tables = {}
    for venue in HOURS:
        _calendar(unit, world, venue, recorder)
        rows = [_stored(b, venue) for b in world.bars if world.lives[b.listing].venue == venue]
        tables[venue] = BarTable.from_rows(rows)
    for index, life in enumerate(world.lives):
        company = market.Company(index + 1, f"C{index}", life.venue, life.start, life.end)
        unit.instruments.put(_instrument(company))
        listing: Listing = company.listing
        start = FactTimes(life.start, life.start_known, AvailabilityClass.MODELLED, "x/1", recorded)
        states: list[Any] = [(replace(listing, valid_to=None), start)]
        if life.end is not None:
            states.append((listing, replace(start, event=life.end, available_at=life.end_known)))
        unit.append_all(LISTING, states)
    batch = batch_for("syn-bars", ["a" * 64], "syn/1")
    unit.append(BATCH, batch)
    refused = [
        RowRejection(
            batch.batch_id, 1, number, "x", (Finding("V02/1", "x"),), listing_id(listing), day
        )
        for number, (listing, day) in enumerate(sorted(world.refused), 1)
    ]
    count = len(refused)
    unit.append(
        REPORT, BatchReport(batch.batch_id, 1, "blocking/1", (), count, 0, count, "all refused")
    )
    unit.append_many(REJECTION, [[(r, None)] for r in refused], batch_id=batch.batch_id, attempt=1)
    files = [
        CuratedFile(
            path=f"curated/{venue}",
            partition=Partition("syn-bars", venue, 2024),
            batch_id="b-1",
            rows=1,
            sha256="0" * 64,
            logical_hash="0" * 64,
            first_session=FIRST,
            last_session=LAST,
            schema_version=1,
            size=1,
        )
        for venue in HOURS
    ]
    return DatasetReader(unit, HeldBars(tables), "syn-bars", files)


def _instrument(company: market.Company) -> Instrument:
    return Instrument(company.instrument_id, AssetClass.EQUITY, company.code)


# ---------------------------------------------------------------------------- generation

instants = st.integers(0, (LAST - FIRST).days * 24 + 23).map(
    lambda h: datetime(2024, 3, 1, tzinfo=UTC) + timedelta(hours=h)
)
days = st.sampled_from(DAYS)


@st.composite
def worlds(draw: st.DrawFn) -> World:
    sessions: dict[tuple[str, date], tuple[tuple[bool, datetime], ...]] = {}
    for venue in HOURS:
        changed = draw(st.dictionaries(days, instants, max_size=3))
        for day in DAYS:
            weekday = day.weekday() < 5
            states: list[tuple[bool, datetime]] = [(True, LONG_AGO)] if weekday else []
            if day in changed:  # a late holiday, or a special session on a weekend
                states.append((not weekday, changed[day]))
            if states:
                sessions[(venue, day)] = tuple(states)
    lives = []
    for _ in range(draw(st.integers(1, 3))):
        # Half of the listings exist all the time, so that most bars can be seen.
        start, end, known, ended = FIRST, None, LONG_AGO, LONG_AGO
        if draw(st.booleans()):
            start = draw(st.sampled_from(DAYS[:8]))
            end = draw(st.sampled_from([None, *(d for d in DAYS if d > start)]))
            known, ended = sorted((draw(instants), draw(instants)))
        lives.append(Life(draw(st.sampled_from(sorted(HOURS))), start, end, known, ended))
    # Few bars with several revisions each, whose public times come in any order.
    places = st.tuples(st.integers(0, len(lives) - 1), st.sampled_from(DAYS[:8]))
    state = st.tuples(
        st.sampled_from([True, True, False]),
        st.sampled_from([None, 0, 1, 24, 48, 72, 96]) | st.integers(0, 200),
        st.integers(1, 999),
    )
    bars = []
    for (listing, day), revisions in draw(
        st.dictionaries(places, st.lists(state, min_size=1, max_size=3), max_size=5)
    ).items():
        for revision, (active, lag, close) in enumerate(revisions):
            base = closes(lives[listing].venue, day)
            public = None if lag is None else base + timedelta(hours=lag)
            bars.append(Bar(listing, day, revision, active or revision == 0, public, close))
    refused = draw(st.frozensets(places, max_size=4))
    return World(sessions, tuple(lives), tuple(bars), refused, draw(st.booleans()))
