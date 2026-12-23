"""What a new file changes in the stored bars (P2-I10; P2-D05, P2-D06, DATA §5.3).

Stored rows never change. A difference becomes the next revision of the bar, and its cause
decides from when it counts:

====================  ===============================================================
Cause                 ``available_at`` of the new revision
====================  ===============================================================
first                 The dataset's rule, or the receipt if it was contemporaneous
provider correction   The receipt of the changed value
mapping correction    That of the vintage it repairs: the world knew the right value
manual correction     The end of the day on which the cited document was published
withdrawal            The receipt of the complete file that no longer has the bar
====================  ===============================================================
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from typing import Final

from qeq.core.enums import AvailabilityClass
from qeq.core.errors import DataValidationError, NotFoundError
from qeq.core.ids import ListingId
from qeq.core.time import SessionDate
from qeq.data.calendars import VersionedCalendar
from qeq.data.ingest.availability import available_at
from qeq.data.model.bar_table import VALUES, Cause, RowStatus, StoredBar
from qeq.data.model.commit import Correction, Document, Scope
from qeq.data.model.dataset import AvailabilityRule
from qeq.data.model.knowledge import end_of_day
from qeq.data.pit.selection import vintage_order
from qeq.data.validate import Candidate

__all__ = ["DOCUMENT_RULE", "RECEIPT_RULE", "Arrival", "Changes", "Key", "compare"]

#: Rules of the times that no dataset rule covers.
RECEIPT_RULE: Final = "receipt/1"
DOCUMENT_RULE: Final = "document-day-end/1"

type Key = tuple[ListingId, date]
type _Times = tuple[datetime | None, AvailabilityClass, str | None]


@dataclass(frozen=True, slots=True)
class Arrival:
    """The circumstances of one batch."""

    batch_id: str
    #: When QEQ first had these bytes.
    received_at: datetime
    recorded_at: datetime
    correction: Correction
    document: Document | None
    rule: AvailabilityRule
    contemporaneity_sessions: int
    calendars: Mapping[str, VersionedCalendar]
    #: When the bytes of each stored batch were received.
    received: Mapping[str, datetime]
    #: Batches with the same bytes as this one, under another mapping.
    same_bytes: frozenset[str]
    #: Earlier files that were complete for a venue and a range, with their receipt.
    checks: Sequence[tuple[Scope, datetime]]


@dataclass(slots=True)
class Changes:
    rows: list[StoredBar] = field(default_factory=list)
    first: int = 0
    corrected: int = 0
    withdrawn: int = 0
    unchanged: int = 0
    #: Rows of a file that is older than what is stored. They change nothing.
    outdated: int = 0


def _newest(rows: Iterable[StoredBar]) -> StoredBar:
    return max(rows, key=lambda r: vintage_order(r.available_at, r.revision))


def _contemporaneous(
    calendar: VersionedCalendar, since: datetime, until: datetime, sessions: int
) -> bool:
    """Whether fewer than ``sessions`` sessions closed between the two moments. False if the
    calendar does not say."""
    passed = 0
    day = since.date() - timedelta(days=1)
    try:
        while day <= until.date() + timedelta(days=1):
            if calendar.is_session(SessionDate(day)):
                closes = calendar.session_close(SessionDate(day))
                passed += since < closes < until
                if passed >= sessions:
                    return False
            day += timedelta(days=1)
    except NotFoundError:
        return False
    return True


class _Clockwork:
    """The times of new revisions."""

    def __init__(self, arrival: Arrival) -> None:
        self.arrival = arrival
        self._modelled: dict[tuple[str, date], _Times] = {}

    def first(self, venue: str, day: date) -> _Times:
        key = (venue, day)
        if key not in self._modelled:
            self._modelled[key] = self._first(venue, SessionDate(day))
        return self._modelled[key]

    def _first(self, venue: str, day: SessionDate) -> _Times:
        a, calendar = self.arrival, self.arrival.calendars[venue]
        closes = calendar.session_close(day)
        if _contemporaneous(calendar, closes, a.received_at, a.contemporaneity_sessions):
            return a.received_at, AvailabilityClass.OBSERVED, None
        try:
            return available_at(a.rule, day, calendar), AvailabilityClass.MODELLED, a.rule.rule_id
        except NotFoundError:  # the rule needs a session that the calendar does not cover
            return None, AvailabilityClass.UNKNOWN, None

    def receipt(self, venue: str, day: date, previous: datetime) -> _Times:
        """``OBSERVED`` only if the value was checked shortly before; otherwise the receipt
        is just the latest moment at which the change can have become public."""
        a = self.arrival
        for scope, at in a.checks:
            if scope.covers(venue, day) and at < a.received_at:
                previous = max(previous, at)
        if _contemporaneous(
            a.calendars[venue], previous, a.received_at, a.contemporaneity_sessions
        ):
            return a.received_at, AvailabilityClass.OBSERVED, None
        return a.received_at, AvailabilityClass.MODELLED, RECEIPT_RULE

    def document(self, venue: str) -> _Times:
        document = self.arrival.document
        if document is None:
            raise DataValidationError(
                "a manual correction needs a dated document", details={"reason": "no_document"}
            )
        zone = self.arrival.calendars[venue].version.zone
        known = end_of_day(document.published, zone)
        return known, AvailabilityClass.MODELLED, DOCUMENT_RULE


def _same(row: StoredBar, candidate: Candidate) -> bool:
    return (
        row.status is RowStatus.ACTIVE
        and row.currency == candidate.currency
        and row.values() == tuple(candidate.values.get(name) for name in VALUES)
    )


def _row(
    candidate: Candidate, revision: int, cause: Cause, times: _Times, clockwork: _Clockwork
) -> StoredBar:
    a = clockwork.arrival
    calendar = a.calendars[candidate.venue]
    return StoredBar(
        listing_id=candidate.listing_id,
        session_date=candidate.day,
        revision=revision,
        status=RowStatus.ACTIVE,
        cause=cause,
        currency=candidate.currency,
        **{name: candidate.values.get(name) for name in VALUES},
        event_time=calendar.session_close(SessionDate(candidate.day)),
        available_at=times[0],
        availability_class=times[1],
        availability_rule=times[2],
        quality_flags=0,
        batch_id=a.batch_id,
        recorded_at=a.recorded_at,
    )


def compare(
    stored: Iterable[StoredBar],
    candidates: Sequence[Candidate],
    seen: frozenset[Key],
    complete: Sequence[tuple[Scope, ListingVenues]],
    arrival: Arrival,
) -> Changes:
    """The new revisions that ``candidates`` bring.

    ``stored`` holds every revision of the bars concerned. ``seen`` are all bars that the
    file mentions, rejected ones included. ``complete`` names the venues and ranges for which
    the file is declared complete: only there does an absent bar count as withdrawn.
    """
    history: dict[Key, list[StoredBar]] = defaultdict(list)
    for row in stored:
        history[(row.listing_id, row.session_date)].append(row)
    clockwork = _Clockwork(arrival)
    changes = Changes()
    for candidate in candidates:
        old = history.get((candidate.listing_id, candidate.day), [])
        if not old:
            _add_first(candidate, clockwork, changes)
        elif arrival.correction is Correction.MANUAL:
            _add_manual(candidate, old, clockwork, changes)
        elif arrival.correction is Correction.MAPPING:
            _repair(candidate, old, clockwork, changes)
        else:
            _add_provider(candidate, old, clockwork, changes)
    for scope, venues in complete:
        for (listing_id, day), old in history.items():
            if (listing_id, day) not in seen and scope.covers(venues[listing_id], day):
                _withdraw(old, venues[listing_id], clockwork, changes)
    return changes


type ListingVenues = Mapping[ListingId, str]


def _add_first(candidate: Candidate, clockwork: _Clockwork, changes: Changes) -> None:
    if clockwork.arrival.correction is Correction.MANUAL:
        raise DataValidationError(
            "a manual correction needs a stored bar",
            details={"reason": "nothing_to_correct", "day": candidate.day.isoformat()},
        )
    times = clockwork.first(candidate.venue, candidate.day)
    changes.rows.append(_row(candidate, 0, Cause.FIRST, times, clockwork))
    changes.first += 1


def _next(old: Sequence[StoredBar]) -> int:
    return max(row.revision for row in old) + 1


def _from_provider(old: Sequence[StoredBar]) -> StoredBar:
    """The provider's latest value. A manual correction is the owner's, not the provider's:
    the provider still serving the old value is no news."""
    return _newest(row for row in old if row.cause is not Cause.MANUAL_CORRECTION)


def _add_provider(
    candidate: Candidate, old: Sequence[StoredBar], clockwork: _Clockwork, changes: Changes
) -> None:
    a, base = clockwork.arrival, _from_provider(old)
    if a.received[base.batch_id] > a.received_at:
        changes.outdated += 1
    elif _same(base, candidate):
        changes.unchanged += 1
    else:
        times = clockwork.receipt(candidate.venue, candidate.day, a.received[base.batch_id])
        cause = Cause.PROVIDER_CORRECTION
        changes.rows.append(_row(candidate, _next(old), cause, times, clockwork))
        changes.corrected += 1


def _add_manual(
    candidate: Candidate, old: Sequence[StoredBar], clockwork: _Clockwork, changes: Changes
) -> None:
    if _same(_newest(old), candidate):
        changes.unchanged += 1
        return
    times = clockwork.document(candidate.venue)
    cause = Cause.MANUAL_CORRECTION
    changes.rows.append(_row(candidate, _next(old), cause, times, clockwork))
    changes.corrected += 1


def _repair(
    candidate: Candidate, old: Sequence[StoredBar], clockwork: _Clockwork, changes: Changes
) -> None:
    """The same bytes under a corrected mapping. The vintage that they brought gets a new
    revision with the vintage's own times, so a newer provider value stays in front."""
    a = clockwork.arrival
    brought = [r for r in old if r.batch_id in a.same_bytes]
    if not brought:  # the bytes changed nothing then: they confirmed what was stored
        before = [r for r in old if a.received[r.batch_id] <= a.received_at]
        if not before:
            changes.outdated += 1
            return
        brought = [_from_provider(before)]
    vintage = _newest(brought)
    now = max((r for r in old if r.available_at == vintage.available_at), key=lambda r: r.revision)
    if _same(now, candidate):
        changes.unchanged += 1
        return
    times = (vintage.available_at, vintage.availability_class, vintage.availability_rule)
    cause = Cause.MAPPING_CORRECTION
    changes.rows.append(_row(candidate, _next(old), cause, times, clockwork))
    changes.corrected += 1


def _withdraw(
    old: Sequence[StoredBar], venue: str, clockwork: _Clockwork, changes: Changes
) -> None:
    a, base = clockwork.arrival, _from_provider(old)
    if base.status is RowStatus.WITHDRAWN or a.received[base.batch_id] > a.received_at:
        return
    times = clockwork.receipt(venue, base.session_date, a.received[base.batch_id])
    changes.rows.append(
        replace(
            base,
            revision=_next(old),
            status=RowStatus.WITHDRAWN,
            cause=Cause.WITHDRAWAL,
            open=None,
            high=None,
            low=None,
            close=None,
            volume=None,
            turnover=None,
            vwap=None,
            available_at=times[0],
            availability_class=times[1],
            availability_rule=times[2],
            batch_id=a.batch_id,
            recorded_at=a.recorded_at,
        )
    )
    changes.withdrawn += 1
