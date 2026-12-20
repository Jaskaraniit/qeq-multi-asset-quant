"""Instants, exchange-local session dates and clocks (P1-I05).

* :func:`utc_instant` turns a timezone-aware :class:`~datetime.datetime` into the
  same instant expressed in UTC (owner decision P1-D16). Naive datetimes are
  rejected, and so is any input finer than one microsecond: nothing is rounded or
  truncated.
* :class:`SessionDate` is an exchange-local trading date. It is built only from a
  plain :class:`~datetime.date` or an ISO ``YYYY-MM-DD`` string, never from a
  ``datetime``, so it can never be derived from a UTC date by accident.
* :class:`SystemClock` is the only place in QEQ that reads the wall clock
  (AC-P1-07; checked by ``tools/check_static.py``). :class:`FixedClock` and
  :class:`SteppingClock` are deterministic clocks for tests. Code that needs the
  time receives a :class:`qeq.core.ports.Clock`; nothing reads the clock at import.

Daylight-saving time (owner decision P1-D23): a wall time that falls in a DST gap
or overlap is accepted as P1-D16 says. Its instant is the one its ``utcoffset()``
defines under PEP 495, so ``fold`` selects the occurrence in an overlap.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Final

from qeq.core.errors import DomainValidationError

__all__ = [
    "UTC",
    "FixedClock",
    "SessionDate",
    "SteppingClock",
    "SystemClock",
    "utc_instant",
]

_ISO_DATE: Final = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)


def utc_instant(dt: datetime, *, field_path: str = "instant") -> datetime:
    """Return the instant ``dt`` denotes as a UTC ``datetime`` (``tzinfo is UTC``).

    Accepts any timezone-aware ``datetime`` and keeps the instant unchanged; only
    its representation changes (P1-D16). The result is always a plain ``datetime``
    with microsecond precision and ``fold == 0``.

    Raises :class:`DomainValidationError` (at ``field_path``) when ``dt`` is not a
    ``datetime``, is naive, has a ``tzinfo`` that returns an invalid UTC offset,
    carries sub-microsecond precision (a ``datetime``
    subclass with a non-zero ``nanosecond`` attribute, as some libraries use), or
    names an instant outside the range a UTC ``datetime`` can represent.
    """
    if not isinstance(dt, datetime):
        raise DomainValidationError(
            field_path,
            f"expected a timezone-aware datetime, not {type(dt).__name__}",
            details={"reason": "not_datetime"},
        )
    try:
        offset = dt.utcoffset()
    except (ValueError, TypeError):
        # The tzinfo returned an offset Python rejects (not a timedelta, or not
        # strictly between -24 h and +24 h). A naive datetime returns None instead.
        raise DomainValidationError(
            field_path,
            "the datetime's tzinfo returned an invalid UTC offset",
            details={"reason": "invalid_offset"},
        ) from None
    if offset is None:
        raise DomainValidationError(
            field_path,
            "naive datetime rejected: an instant needs a time zone",
            details={"reason": "naive_datetime"},
        )
    nanosecond = getattr(dt, "nanosecond", 0)
    if nanosecond != 0:
        raise DomainValidationError(
            field_path,
            "sub-microsecond precision is not supported and is never rounded",
            details={"reason": "sub_microsecond"},
        )
    try:
        converted = dt.astimezone(UTC)
    except OverflowError:
        raise DomainValidationError(
            field_path,
            "the instant is outside the range a UTC datetime can represent",
            details={"reason": "out_of_range"},
        ) from None
    return datetime(
        converted.year,
        converted.month,
        converted.day,
        converted.hour,
        converted.minute,
        converted.second,
        converted.microsecond,
        tzinfo=UTC,
    )


@dataclass(frozen=True, slots=True, order=True)
class SessionDate:
    """An exchange-local trading date (a session of some venue's calendar).

    Built from a plain :class:`~datetime.date` only: a ``datetime`` (a subclass of
    ``date``) is rejected, so a session date is never taken from a timestamp,
    and in particular never from a UTC date. Which session an instant belongs to
    is a calendar question (P2), never a conversion. A ``SessionDate`` is not a
    ``date``: it never compares equal to one, and ordering against one raises
    ``TypeError``.
    """

    value: date

    def __post_init__(self) -> None:
        if type(self.value) is not date:
            reason = "datetime" if isinstance(self.value, datetime) else "not_date"
            raise DomainValidationError(
                "session_date",
                f"a session date is built from a plain date, not from {type(self.value).__name__}",
                details={"reason": reason},
            )

    @classmethod
    def from_iso(cls, text: str) -> SessionDate:
        """Parse exactly ``YYYY-MM-DD``; any other form is rejected."""
        candidate: object = text  # may be anything at run time; check it
        if not isinstance(candidate, str) or not _ISO_DATE.fullmatch(candidate):
            raise DomainValidationError(
                "session_date",
                "expected an ISO date of the form YYYY-MM-DD",
                details={"reason": "not_iso_date"},
            )
        try:
            parsed = date.fromisoformat(candidate)
        except ValueError:
            raise DomainValidationError(
                "session_date",
                f"{candidate!r} is not a valid calendar date",
                details={"reason": "invalid_date"},
            ) from None
        return cls(parsed)

    def isoformat(self) -> str:
        return self.value.isoformat()

    def __str__(self) -> str:
        return self.value.isoformat()


@dataclass(frozen=True, slots=True)
class SystemClock:
    """The wall clock. The only component in QEQ that reads the current time."""

    def now(self) -> datetime:
        """The current instant in UTC, at microsecond precision."""
        return utc_instant(datetime.now(UTC))


@dataclass(frozen=True, slots=True)
class FixedClock:
    """A clock that always returns the same instant (for tests)."""

    instant: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "instant", utc_instant(self.instant, field_path="instant"))

    def now(self) -> datetime:
        return self.instant


@dataclass(slots=True)
class SteppingClock:
    """A clock that returns ``start``, ``start + step``, ``start + 2 * step``, ...

    One step per call to :meth:`now`, for tests that need time to advance
    deterministically. ``step`` must be a positive ``timedelta``. A call after the
    last representable instant raises :class:`DomainValidationError` instead of
    wrapping or repeating a value.
    """

    start: datetime
    step: timedelta
    _next: datetime | None = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        self.start = utc_instant(self.start, field_path="start")
        if not isinstance(self.step, timedelta):
            raise DomainValidationError(
                "step",
                f"step must be a timedelta, not {type(self.step).__name__}",
                details={"reason": "not_timedelta"},
            )
        if self.step <= timedelta(0):
            raise DomainValidationError(
                "step",
                "step must be positive",
                details={"reason": "not_positive"},
            )
        self._next = self.start

    def now(self) -> datetime:
        current = self._next
        if current is None:
            raise DomainValidationError(
                "step",
                "the clock has passed the last instant a UTC datetime can represent",
                details={"reason": "out_of_range"},
            )
        try:
            self._next = current + self.step
        except OverflowError:
            self._next = None
        return current
