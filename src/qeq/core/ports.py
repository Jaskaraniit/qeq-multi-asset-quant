"""Shared ports of the domain kernel (Protocols only; no implementations).

P1-I05 adds :class:`Clock`. Later Phase 1 increments add their ports here
(``IdGenerator`` in P1-I07, ``UnitOfWork`` in P1-I15).
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

__all__ = ["Clock"]


class Clock(Protocol):
    """Source of the current instant, passed to every component that needs the time.

    Implementations: :class:`qeq.core.time.SystemClock` (the wall clock; the only
    component allowed to read it), and :class:`qeq.core.time.FixedClock` and
    :class:`qeq.core.time.SteppingClock` for tests. No QEQ code reads the time any
    other way, and none reads it at import (AC-P1-07).
    """

    def now(self) -> datetime:
        """The current instant as a UTC ``datetime`` at microsecond precision.

        The value satisfies :func:`qeq.core.time.utc_instant`: ``tzinfo`` is UTC.
        """
        ...
