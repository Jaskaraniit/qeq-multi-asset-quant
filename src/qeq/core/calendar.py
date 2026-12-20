"""References to exchanges and trading calendars, and the ``Calendar`` port (P1-I05).

This module holds no calendar data: schedules, holidays, session generation,
calendar providers and storage belong to ``qeq.data`` from P2 (DATA_ARCHITECTURE §9).

* :class:`ExchangeRef`: a venue by its ISO 10383 MIC, four uppercase ASCII letters
  or digits.
* :class:`CalendarRef`: a calendar ID and a version (owner decision P1-D22). The ID
  is a lowercase ASCII slug; the version is a positive integer. Two versions of one
  calendar are different references.
* :class:`Calendar`: the port declared by owner decision P1-D21. Methods only.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Protocol

from qeq.core.errors import DomainValidationError
from qeq.core.time import SessionDate

__all__ = ["Calendar", "CalendarRef", "ExchangeRef"]

_MIC: Final = re.compile(r"[A-Z0-9]{4}", re.ASCII)
_CALENDAR_ID: Final = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}", re.ASCII)


@dataclass(frozen=True, slots=True, order=True)
class ExchangeRef:
    """A trading venue identified by its ISO 10383 Market Identifier Code."""

    mic: str

    def __post_init__(self) -> None:
        if type(self.mic) is not str:
            raise DomainValidationError(
                "mic",
                f"a MIC is a str, not {type(self.mic).__name__}",
                details={"reason": "not_str"},
            )
        if not _MIC.fullmatch(self.mic):
            raise DomainValidationError(
                "mic",
                "a MIC is exactly four uppercase ASCII letters or digits (ISO 10383)",
                details={"reason": "invalid_mic"},
            )

    def __str__(self) -> str:
        return self.mic


@dataclass(frozen=True, slots=True, order=True)
class CalendarRef:
    """A versioned trading calendar: ``calendar_id`` plus ``version`` (P1-D22).

    ``calendar_id`` is 1 to 64 lowercase ASCII letters, digits, ``_`` or ``-``,
    starting with a letter or digit (for example ``"xnse"``). ``version`` is an
    integer of at least 1; ``bool`` is rejected. References are equal only when
    both fields are equal, and order by ID, then version.
    """

    calendar_id: str
    version: int

    def __post_init__(self) -> None:
        if type(self.calendar_id) is not str:
            raise DomainValidationError(
                "calendar_id",
                f"a calendar ID is a str, not {type(self.calendar_id).__name__}",
                details={"reason": "not_str"},
            )
        if not _CALENDAR_ID.fullmatch(self.calendar_id):
            raise DomainValidationError(
                "calendar_id",
                "a calendar ID is 1-64 lowercase ASCII letters, digits, '_' or '-', "
                "starting with a letter or digit",
                details={"reason": "invalid_calendar_id"},
            )
        if type(self.version) is not int:
            raise DomainValidationError(
                "version",
                f"a calendar version is an int, not {type(self.version).__name__}",
                details={"reason": "not_int"},
            )
        if self.version < 1:
            raise DomainValidationError(
                "version",
                "a calendar version is at least 1",
                details={"reason": "not_positive"},
            )

    def __str__(self) -> str:
        return f"{self.calendar_id}@{self.version}"


class Calendar(Protocol):
    """A versioned trading calendar (owner decision P1-D21). Implemented in P2.

    The version in :attr:`ref` pins what the calendar contains, so no method takes
    an "as known at" argument. Behaviour for days that are not sessions, and for
    an empty or reversed range, is specified with the implementation in P2.
    """

    @property
    def ref(self) -> CalendarRef:
        """The calendar ID and version this object represents."""
        ...

    def is_session(self, day: SessionDate) -> bool:
        """Whether ``day`` is a trading session of this calendar."""
        ...

    def sessions(self, start: SessionDate, end: SessionDate) -> Sequence[SessionDate]:
        """The sessions from ``start`` to ``end``, both included, in ascending order."""
        ...

    def session_open(self, day: SessionDate) -> datetime:
        """The opening instant of session ``day``, as a UTC ``datetime``."""
        ...

    def session_close(self, day: SessionDate) -> datetime:
        """The closing instant of session ``day``, as a UTC ``datetime``."""
        ...
