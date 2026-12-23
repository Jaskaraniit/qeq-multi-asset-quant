"""Members of a universe as known at K, always with its completeness (P2-I14; P2-D18)."""

from __future__ import annotations

from collections.abc import Callable, Collection
from datetime import date, datetime
from fractions import Fraction

from qeq.core.errors import DataValidationError, LookAheadError, NotFoundError
from qeq.core.ids import ListingId
from qeq.core.time import SessionDate
from qeq.data.model.universe import (
    Universe,
    UniverseDefinition,
    UniverseKind,
    worst,
)
from qeq.data.pit.panel import Cell, SessionRange
from qeq.data.pit.reader import DatasetReader
from qeq.data.pit.selection import within
from qeq.data.repositories import Repositories
from qeq.data.universe.completeness import completeness

__all__ = ["UniverseReader"]


class UniverseReader:
    """Implements :class:`~qeq.data.ports.UniverseSource`."""

    def __init__(
        self,
        facts: Repositories,
        bars: Callable[[str], DatasetReader],
        until: datetime | None = None,
        names: Collection[str] | None = None,
    ) -> None:
        """``bars`` opens the reader of a dataset, for universes that follow a rule. In a
        snapshot, ``until`` ends the knowledge times and ``names`` are its universes."""
        self._facts = facts
        self._bars = bars
        self._until, self._names = until, names

    def members(self, universe_id: str, on: date, *, as_of: datetime) -> Universe:
        """The members on ``on`` as known at ``as_of``."""
        if self._names is not None and universe_id not in self._names:
            raise NotFoundError(
                f"the snapshot has no universe {universe_id}", details={"reason": "universe"}
            )
        universe, as_of = self._facts.universes.definition(universe_id), within(as_of, self._until)
        years = {on.year}
        if universe.kind is UniverseKind.IMPORTED:
            # A list may leave out that a member was delisted; the listing itself says so.
            members = tuple(
                i
                for i in self._facts.universes.members(universe_id, on, as_of)
                if (known := self._facts.listings.as_of(i, as_of)) is not None
                and known.is_valid_on(on)
            )
        elif universe.kind is UniverseKind.TRADED:
            members = self._traded(universe, on, as_of)
        else:
            members, first = self._top(universe, on, as_of)
            years |= set(range(first.year, on.year))
        verdicts = {
            (venue, year): completeness(self._facts, universe, venue, year)
            for venue in universe.venues
            for year in sorted(years)
        }
        return Universe(
            universe,
            on,
            as_of,
            members,
            worst(*(value for value, _ in verdicts.values())),
            tuple(f"{v} {y}: {value.value}, {why}" for (v, y), (value, why) in verdicts.items()),
        )

    def _traded(
        self, universe: UniverseDefinition, on: date, as_of: datetime
    ) -> tuple[ListingId, ...]:
        """Listings with volume on ``on``. Before the values of that session are public the
        question has no answer."""
        reader = self._bars(universe.dataset_id)
        venues = []
        for venue in universe.venues:
            state = reader.expected(venue, on, as_of=as_of)
            if state in (Cell.NOT_YET_AVAILABLE, Cell.UNKNOWN_AVAILABILITY):
                raise LookAheadError(
                    f"who traded at {venue} on {on.isoformat()} was not public",
                    details={"venue": venue, "day": on.isoformat()},
                )
            if state is not Cell.NOT_A_SESSION:
                venues.append(venue)
        return tuple(i for i, value in self._values(reader, venues, [on], as_of).items() if value)

    def _top(
        self, universe: UniverseDefinition, on: date, as_of: datetime
    ) -> tuple[tuple[ListingId, ...], date]:
        """The ``size`` listings with the largest close times volume over the last
        ``window`` sessions up to ``on`` whose values were public. Equal values are ordered
        by listing ID, so the result never depends on the order of rows."""
        reader, total = self._bars(universe.dataset_id), dict[ListingId, Fraction]()
        assert universe.window is not None  # noqa: S101 - the definition checks it
        starts = []
        for venue in universe.venues:
            days = self._public_sessions(reader, venue, on, as_of, universe.window)
            starts.append(days[-1])
            total |= self._values(reader, [venue], days, as_of)
        currencies = {
            self._facts.listings.get(i).spec.quote_currency.code for i, v in total.items() if v
        }
        if len(currencies) > 1:
            raise DataValidationError(
                f"traded values in {sorted(currencies)} cannot be ranked together",
                details={"reason": "currencies"},
            )
        alive = [
            (i, value)
            for i, value in total.items()
            if value
            and (known := reader.listing(i, as_of=as_of)) is not None
            and known.is_valid_on(on)
        ]
        ranked = sorted(alive, key=lambda item: (-item[1], str(item[0])))
        return tuple(sorted(i for i, _ in ranked[: universe.size])), min(starts)

    def _public_sessions(
        self, reader: DatasetReader, venue: str, on: date, as_of: datetime, count: int
    ) -> list[date]:
        """The last ``count`` sessions up to ``on`` that were public, newest first."""
        calendar = reader.calendar(venue, as_of=as_of)
        found: list[date] = []
        day = SessionDate(on)
        if not calendar.is_session(day):
            day = calendar.previous_session(day)
        while len(found) < count:
            if reader.expected(venue, day.value, as_of=as_of) is Cell.NO_OBSERVATION:
                found.append(day.value)
            if len(found) < count:
                day = calendar.previous_session(day)
        return found

    def _values(
        self, reader: DatasetReader, venues: list[str], days: list[date], as_of: datetime
    ) -> dict[ListingId, Fraction]:
        """Close times volume, exact and added up, of each listing with a bar."""
        span = SessionRange(min(days), max(days))
        listings = reader.with_bars(venues, span, as_of=as_of)
        if not listings:
            return {}
        panel = reader.bars(listings, span, as_of=as_of, fields=("close", "volume"))
        wanted = [n for n, day in enumerate(panel.days) if day in set(days)]
        return {
            listing: sum(
                (
                    Fraction(panel.exact("close", row, n)) * Fraction(panel.exact("volume", row, n))
                    for n in wanted
                    if panel.status[row, n] == Cell.PRESENT
                ),
                Fraction(0),
            )
            for row, listing in enumerate(listings)
        }
