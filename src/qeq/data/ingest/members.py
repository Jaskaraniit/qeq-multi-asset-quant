"""Members of universes from a file (P2-I14; P2-D04, P2-D18).

Layout ``qeq-members/1``. A membership runs from ``valid_from`` up to, not including,
``valid_to``. Start and end become public at different times: at the end of the day on which
they were announced; without a date, at the start of the day on which they take effect; and
never later than the receipt of the file. A later file can add, move or remove an end; the
change counts from its announcement, or else from the receipt.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final, Protocol

from qeq.core.enums import AvailabilityClass
from qeq.core.errors import DomainValidationError, NotFoundError
from qeq.data.facts import by_key, overlap
from qeq.data.ingest.records import Counts, FactArrival, FileRecord, Layout, RefusedError
from qeq.data.model.dataset import DatasetKind
from qeq.data.model.knowledge import FactTimes, end_of_day, start_of_day
from qeq.data.model.universe import Membership, UniverseKind
from qeq.data.pit.selection import Revision
from qeq.data.universe.repository import MEMBER, Universes

__all__ = ["MEMBERS", "MemberReader", "MemberRow"]

MEMBERS: Final = Layout(
    "qeq-members/1",
    (
        "universe",
        "code",
        "venue",
        "valid_from",
        "valid_to",
        "start_announced",
        "end_announced",
    ),
)


@dataclass(frozen=True, slots=True)
class MemberRow:
    """One record: the membership, and the times of its start and of its end or change."""

    member: Membership
    start: FactTimes
    end: FactTimes | None
    #: The newest stored revision of the same membership.
    stored: Revision[Membership] | None


class MemberUnit(Protocol):
    @property
    def universes(self) -> Universes: ...


def _moment(announced: date | None, effective: date, zone: str, received: datetime) -> FactTimes:
    """When the start or the end was public."""
    if announced is None:
        known, rule = start_of_day(effective, zone), "effective-day-start/1"
    else:
        known, rule = end_of_day(announced, zone), "announcement-day-end/1"
        if start_of_day(announced, zone) > received:
            raise RefusedError("announced after the receipt of the file")
    if received < known:
        return FactTimes(effective, received, AvailabilityClass.OBSERVED, None, received)
    return FactTimes(effective, known, AvailabilityClass.MODELLED, rule, received)


@dataclass(frozen=True)
class MemberReader:
    """Reads ``qeq-members/1`` into the universes of a dataset."""

    layout: Layout = MEMBERS
    kind: DatasetKind = DatasetKind.UNIVERSE

    def examine(
        self, records: Sequence[FileRecord], unit: MemberUnit, arrival: FactArrival
    ) -> tuple[dict[int, MemberRow], dict[int, RefusedError]]:
        """The membership of each record, or why it has none. Stores nothing."""
        found: dict[int, MemberRow] = {}
        refused: dict[int, RefusedError] = {}
        for record in records:
            try:
                row = self._one(record, unit, arrival)
                for number, other in found.items():
                    if _clash(row.member, other.member):
                        raise RefusedError(f"overlaps record {number}", "V05/1")
                found[record.record] = row
            except RefusedError as error:
                refused[record.record] = error
            except DomainValidationError as error:
                refused[record.record] = RefusedError(error.message)
        return found, refused

    def _one(self, record: FileRecord, unit: MemberUnit, arrival: FactArrival) -> MemberRow:
        try:
            universe = unit.universes.definition(record.text("universe"))
        except NotFoundError as error:
            raise RefusedError(error.message, "N01/1") from None
        if (universe.kind, universe.dataset_id) != (UniverseKind.IMPORTED, arrival.dataset_id):
            raise RefusedError(f"{universe.universe_id} does not take members from this dataset")
        first, last = record.day("valid_from"), record.find_day("valid_to")
        venue, code = record.text("venue"), record.text("code")
        listing = arrival.resolver.listing(code, first)
        if listing is None or listing.exchange.mic != venue:
            raise RefusedError(f"no listing of {venue} has the code {code!r} on the day", "N01/1")
        calendar = arrival.calendars.get(venue)
        if venue not in universe.venues or calendar is None:
            raise RefusedError(f"{universe.universe_id} does not cover {venue}", "V04/1")
        zone, received = calendar.version.zone, arrival.received_at
        member = Membership(universe.universe_id, listing.listing_id, first, last)
        history = by_key(
            MEMBER, unit.universes.memberships(universe.universe_id, listing.listing_id)
        )
        stored = None
        for revisions in history.values():
            newest = max(revisions, key=lambda r: r.revision)
            if newest.record.valid_from == first:
                stored = newest
            elif _clash(member, newest.record):
                raise RefusedError("overlaps a stored membership of this listing", "V05/1")
        announced = record.find_day("end_announced")
        end = None if last is None else _moment(announced, last, zone, received)
        if stored is not None and stored.record.valid_to != last:
            end = self._change(stored, last, announced, end, zone, received)
        return MemberRow(
            member,
            _moment(record.find_day("start_announced"), first, zone, received),
            end,
            stored,
        )

    def _change(
        self,
        stored: Revision[Membership],
        last: date | None,
        announced: date | None,
        end: FactTimes | None,
        zone: str,
        received: datetime,
    ) -> FactTimes:
        """When a different end was public. A first end counts like any other; an end that
        moved or was taken back counts from its announcement or from the receipt."""
        event = last or stored.record.valid_from
        if announced is not None:
            times = _moment(announced, event, zone, received)
        elif end is not None and stored.record.valid_to is None:
            times = end
        else:
            times = FactTimes(event, received, AvailabilityClass.MODELLED, "receipt/1", received)
        before = stored.times.available_at
        if before is not None and times.available_at is not None and times.available_at < before:
            raise RefusedError("the change would be public before what it changes")
        return times

    def store(
        self, found: Sequence[tuple[FileRecord, MemberRow]], unit: MemberUnit, arrival: FactArrival
    ) -> Counts:
        """Store new memberships and changed ends."""
        counts = Counts()
        for _, row in found:
            if row.stored is None:
                unit.universes.record(row.member, start=row.start, end=row.end)
                counts.first += 1
            elif row.stored.record == row.member or row.end is None:
                counts.unchanged += 1
            else:
                unit.universes.change(row.member, row.end)
                counts.changed += 1
        return counts


def _clash(one: Membership, other: Membership) -> bool:
    """Two memberships of one listing in one universe that share a day."""
    return (one.universe_id, one.listing_id) == (other.universe_id, other.listing_id) and overlap(
        one.valid_from, one.valid_to, other.valid_from, other.valid_to
    )
