"""Shared ports of the domain kernel (Protocols only; no implementations).

P1-I05 adds :class:`Clock`; P1-I07 adds :class:`RandomSource` and :class:`IdGenerator`.
``UnitOfWork`` follows in P1-I15.
"""

from __future__ import annotations

from datetime import datetime
from types import TracebackType
from typing import Protocol, Self, runtime_checkable
from uuid import UUID

__all__ = ["Clock", "IdGenerator", "RandomSource", "UnitOfWork"]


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


class RandomSource(Protocol):
    """Source of random bits, passed to every component that needs randomness.

    Implementations: :class:`qeq.core.ids.SystemRandomSource` (the operating
    system's CSPRNG; the only component allowed to read it) and
    :class:`qeq.core.ids.SeededRandomSource` (deterministic, for tests). No QEQ code
    uses the ``random`` module, ``numpy.random``, ``secrets`` or ``os.urandom``
    directly (static rule RANDOMNESS).
    """

    def getrandbits(self, k: int) -> int:
        """A uniformly distributed integer in ``range(2**k)``; ``k >= 0``."""
        ...


class IdGenerator(Protocol):
    """Source of new identifiers: RFC 9562 UUIDv7 values (owner decision P1-D03).

    Implementations: :class:`qeq.core.ids.Uuid7Generator` and, for tests,
    :class:`qeq.core.ids.DeterministicIdGenerator`. No QEQ code calls ``uuid.uuid4``
    or any other ``uuid`` generator directly (static rule UUID-GEN).
    """

    def next_uuid(self) -> UUID:
        """A new UUIDv7, greater than every UUID this generator returned before."""
        ...


@runtime_checkable
class UnitOfWork(Protocol):
    """A transaction over repositories (P1-I15).

    Writes made through the unit's repositories become visible to other units only
    after :meth:`commit`; :meth:`rollback` discards them. Used as a context manager,
    the unit commits when the block ends normally and rolls back when it raises.
    """

    def commit(self) -> None: ...

    def rollback(self) -> None: ...

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...
