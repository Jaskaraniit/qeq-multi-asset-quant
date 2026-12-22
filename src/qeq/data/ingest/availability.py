"""When a session's values can have been public (P2-I05; P2-D12, DATA §5.2.1)."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Final
from zoneinfo import ZoneInfo

from qeq.core.errors import DataValidationError
from qeq.core.time import SessionDate, utc_instant
from qeq.data.calendars import VersionedCalendar
from qeq.data.model.dataset import AvailabilityRule, AvailabilityTerm

__all__ = ["MINIMUM_LAG", "available_at"]

#: No daily bar is available sooner than this after the close (DATA §5.2.1).
MINIMUM_LAG: Final = timedelta(minutes=30)


def available_at(
    rule: AvailabilityRule, session: SessionDate, calendar: VersionedCalendar
) -> datetime:
    """The modelled ``available_at`` of the values of ``session``.

    The latest of: half an hour after the close, the documented publication time, and the
    end of the documented correction window, because a value stored later may already
    contain a correction. Without a documented time it is the open of the next session.
    """
    term = _term(rule, session)
    earliest = calendar.session_close(session) + MINIMUM_LAG
    if term.published_at is None:
        return max(earliest, calendar.session_open(calendar.next_session(session)))
    day = session.value + timedelta(days=term.days_after)
    zone = ZoneInfo(calendar.version.zone)
    documented = [
        utc_instant(datetime.combine(day, time.fromisoformat(clock), zone))
        for clock in (term.published_at, term.corrections_until)
        if clock is not None
    ]
    return max(earliest, *documented)


def _term(rule: AvailabilityRule, session: SessionDate) -> AvailabilityTerm:
    for term in rule.terms:
        if term.valid_from <= session.value and (
            term.valid_to is None or session.value < term.valid_to
        ):
            return term
    raise DataValidationError(
        f"{rule.rule_id} has no term for {session}",
        details={"rule": rule.rule_id, "session": session.isoformat(), "reason": "no_term"},
    )
