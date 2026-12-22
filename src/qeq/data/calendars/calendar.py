"""``VersionedCalendar`` and ``ClosingPriceRules`` (P2-I04; P2-D13, AC-P2-05).

There is no "current rule" and no nearest rule. A question about a day that the calendar
does not cover, or whose status was not public yet, raises; it never returns "closed".
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Iterable
from datetime import date, datetime

from qeq.core.calendar import CalendarRef
from qeq.core.errors import DomainValidationError, NotFoundError
from qeq.core.ids import ListingId
from qeq.core.time import SessionDate, utc_instant
from qeq.data.model.sessions import (
    CalendarVersion,
    ClosingMethod,
    ClosingRule,
    GroupMembership,
    Phase,
    RuleScope,
    Session,
    SourceStatus,
)

__all__ = ["ClosingPriceRules", "VersionedCalendar"]

_SATURDAY = 5


class VersionedCalendar:
    """One calendar version, in full or as it was publicly known at ``as_of``.

    Implements the :class:`~qeq.core.calendar.Calendar` port. ``ref`` names the version
    whose entries it uses. With an ``as_of``, days whose status was not public then are
    unknown, so two calendars with one ``ref`` are equal only if ``as_of`` is equal too.
    """

    def __init__(
        self, version: CalendarVersion, days: Iterable[Session], as_of: datetime | None = None
    ) -> None:
        self.version = version
        self.as_of = as_of
        self._days = {session.day.value: session for session in days}
        self._open = sorted(day for day, session in self._days.items() if session.is_open)

    @property
    def ref(self) -> CalendarRef:
        return self.version.ref

    def _on(self, day: date) -> Session | None:
        found = self._days.get(day)
        if found is not None:
            return found
        if not self.version.first_day <= day <= self.version.last_day:
            raise self._missing(day, "outside the days that this calendar covers", "not_covered")
        if day.weekday() < _SATURDAY:
            raise self._missing(day, "its status was not public at the knowledge time", "unknown")
        return None

    def _missing(self, day: date, message: str, reason: str) -> NotFoundError:
        return NotFoundError(
            f"{self.version.calendar_id} version {self.version.version}, "
            f"{day.isoformat()}: {message}",
            details={"calendar": str(self.ref), "day": day.isoformat(), "reason": reason},
        )

    def is_session(self, day: SessionDate) -> bool:
        found = self._on(_plain(day))
        return found is not None and found.is_open

    def sessions(self, start: SessionDate, end: SessionDate) -> tuple[SessionDate, ...]:
        """The sessions from ``start`` to ``end``, both included. Every weekday between
        them must be known, so that a gap in knowledge is not read as a holiday."""
        first, last = _plain(start), _plain(end)
        if last < first:
            raise DomainValidationError(
                "end", "a range runs from start to end", details={"reason": "reversed_range"}
            )
        for ordinal in range(first.toordinal(), last.toordinal() + 1):
            self._on(date.fromordinal(ordinal))
        found = self._open[bisect_left(self._open, first) : bisect_right(self._open, last)]
        return tuple(SessionDate(day) for day in found)

    def session(self, day: SessionDate) -> Session:
        """The session of ``day``; ``NotFoundError`` if there was none."""
        found = self._on(_plain(day))
        if found is None or not found.is_open:
            raise self._missing(day.value, "not a session", "not_a_session")
        return found

    def session_open(self, day: SessionDate) -> datetime:
        return self.session(day).opens

    def session_close(self, day: SessionDate) -> datetime:
        return self.session(day).closes

    def phases(self, day: SessionDate) -> tuple[Phase, ...]:
        return self.session(day).phases

    def next_session(self, day: SessionDate) -> SessionDate:
        """The first session after ``day``. Every day between must be known."""
        ordinal = _plain(day).toordinal()
        self._on(day.value)
        while True:
            ordinal += 1
            found = self._on(date.fromordinal(ordinal))
            if found is not None and found.is_open:
                return found.day

    def previous_session(self, day: SessionDate) -> SessionDate:
        """The last session before ``day``. Every day between must be known."""
        ordinal = _plain(day).toordinal()
        self._on(day.value)
        while True:
            ordinal -= 1
            found = self._on(date.fromordinal(ordinal))
            if found is not None and found.is_open:
                return found.day

    def trade_date(self, at: datetime) -> SessionDate | None:
        """The session to which a trade at ``at`` belongs, or ``None`` between sessions.
        A session can begin on the evening before its date (P2-D13)."""
        at = utc_instant(at, field_path="at")
        middle = bisect_left(self._open, at.date())
        for day in self._open[max(0, middle - 2) : middle + 3]:
            session = self._days[day]
            if any(phase.opens <= at < phase.closes for phase in session.phases):
                return session.day
        return None

    def status(self, year: int) -> SourceStatus:
        """How well the holidays of ``year`` are documented."""
        for entry in self.version.years:
            if entry.year == year:
                return entry.status
        raise NotFoundError(f"{self.ref} does not cover {year}", details={"reason": "not_covered"})


class ClosingPriceRules:
    """The closing-price rules of one venue and the group memberships they depend on."""

    def __init__(
        self, mic: str, rules: Iterable[ClosingRule], memberships: Iterable[GroupMembership]
    ) -> None:
        self.mic = mic
        self._rules = tuple(rules)
        self._groups: dict[tuple[ListingId, str], list[GroupMembership]] = {}
        for item in memberships:
            self._groups.setdefault((item.listing_id, item.group), []).append(item)

    def method(self, listing: ListingId, day: SessionDate) -> ClosingMethod:
        """The method in force on ``day``. ``UNSPECIFIED`` if the rules depend on a trading
        group and the listing's membership is not known. A day without a rule raises."""
        found = self._rule(listing, _plain(day))
        return ClosingMethod.UNSPECIFIED if found is None else found.method

    def _rule(self, listing: ListingId, day: date) -> ClosingRule | None:
        rules = [r for r in self._rules if _covers(r.valid_from, r.valid_to, day)]
        if not rules:
            raise NotFoundError(
                f"no closing-price rule of {self.mic} on {day.isoformat()}",
                details={"mic": self.mic, "day": day.isoformat(), "reason": "no_rule"},
            )
        applying = [r for r in rules if self._applies(r, listing, day)]
        if len(applying) > 1:
            raise NotFoundError(
                f"{len(applying)} closing-price rules of {self.mic} on {day.isoformat()}",
                details={"mic": self.mic, "day": day.isoformat(), "reason": "ambiguous_rule"},
            )
        return applying[0] if applying else None

    def _applies(self, rule: ClosingRule, listing: ListingId, day: date) -> bool:
        if rule.scope is RuleScope.ALL:
            return True
        for item in self._groups.get((listing, rule.group), ()):
            if _covers(item.valid_from, item.valid_to, day):
                return item.member == (rule.scope is RuleScope.MEMBERS)
        return False


def _covers(start: date, end: date | None, day: date) -> bool:
    return start <= day and (end is None or day < end)


def _plain(day: SessionDate) -> date:
    candidate: object = day  # may be anything at run time; check it
    if not isinstance(candidate, SessionDate):
        raise DomainValidationError(
            "day",
            f"a session is named by a SessionDate, not by {type(candidate).__name__}",
            details={"reason": "not_session_date"},
        )
    return candidate.value
