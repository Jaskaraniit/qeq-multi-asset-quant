"""Typed identifiers, UUIDv7 generation and content IDs (P1-I07; owner decision P1-D03).

* Ten identifier types (:class:`InstrumentId`, :class:`OrderId`, ...) each wrap one
  RFC 9562 UUIDv7. They are distinct types: an ``OrderId`` is never equal to an
  ``InstrumentId`` holding the same UUID, a function typed for one rejects the other
  under ``mypy --strict`` (``tests/typing/``), and a constructor given another ID
  type, a string or a UUID of another version raises ``DomainValidationError``.
* :class:`Uuid7Generator` builds UUIDv7 values (RFC 9562 section 5.7) from an
  injected :class:`~qeq.core.ports.Clock` and :class:`~qeq.core.ports.RandomSource`.
  Monotonicity uses RFC 9562 section 6.2 "Method 1": the 12-bit ``rand_a`` field is a
  counter, started at a random value below 2**11 for each new millisecond and
  incremented within a millisecond. When the counter would pass 4095 the timestamp
  moves one millisecond ahead of the clock. When the clock goes backwards the last
  timestamp is kept (never reused with a smaller counter) and a warning is logged.
  Each call is serialised by a lock, so concurrent callers in one process get
  strictly increasing, unique values.
* :class:`DeterministicIdGenerator` gives the same UUIDv7 sequence for the same seed
  on every run and platform: a :class:`SteppingClock` and a :class:`SeededRandomSource`
  (SHA-256 in counter mode; no ``random`` module).
* :class:`ContentId` names content-addressed objects by their canonical content hash
  (P1-I06).
"""

from __future__ import annotations

import hashlib
import logging
import re
import secrets
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Final, Self
from uuid import RFC_4122, UUID

from qeq.core import serialization
from qeq.core.errors import DomainValidationError
from qeq.core.ports import Clock, IdGenerator, RandomSource
from qeq.core.time import SteppingClock, utc_instant

__all__ = [
    "AccountId",
    "ClientOrderId",
    "ContentId",
    "CorporateActionId",
    "DeterministicIdGenerator",
    "ExecutionId",
    "ExperimentId",
    "InstrumentId",
    "ListingId",
    "OrderId",
    "PortfolioId",
    "RunId",
    "SeededRandomSource",
    "SystemRandomSource",
    "Uuid7Generator",
    "uuid7_timestamp_ms",
]

_LOG = logging.getLogger(__name__)
_EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)
_ONE_MS: Final = timedelta(milliseconds=1)
_COUNTER_MAX: Final = 0xFFF
_UUID_TEXT: Final = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", re.ASCII
)
_HEX64: Final = re.compile(r"[0-9a-f]{64}", re.ASCII)


def _fail(path: str, message: str, reason: str) -> DomainValidationError:
    return DomainValidationError(path, message, details={"reason": reason})


def uuid7_timestamp_ms(value: UUID) -> int:
    """The 48-bit Unix-millisecond timestamp of a UUIDv7."""
    return value.int >> 80


# --------------------------------------------------------------------------- identifier types


@dataclass(frozen=True, slots=True, order=True)
class _UuidId:
    """Base of the identifier types. Not exported: use a concrete ID type."""

    value: UUID

    def __post_init__(self) -> None:
        name = type(self).__name__
        candidate: object = self.value  # may be anything at run time; check it
        if isinstance(candidate, _UuidId):
            raise _fail(
                "id",
                f"{name} cannot be built from {type(candidate).__name__}",
                "id_type_mismatch",
            )
        if type(candidate) is not UUID:
            raise _fail("id", f"{name} wraps a UUID, not {type(candidate).__name__}", "not_uuid")
        if self.value.version != 7 or self.value.variant != RFC_4122:
            raise _fail("id", f"{name} wraps an RFC 9562 UUIDv7", "not_uuid7")

    @classmethod
    def new(cls, generator: IdGenerator) -> Self:
        """A new identifier from ``generator``."""
        return cls(generator.next_uuid())

    @classmethod
    def from_str(cls, text: str) -> Self:
        """Parse the canonical lowercase hyphenated form; anything else is rejected."""
        candidate: object = text
        if not isinstance(candidate, str) or not _UUID_TEXT.fullmatch(candidate):
            raise _fail(
                "id",
                f"{cls.__name__} text is a lowercase hyphenated UUIDv7",
                "invalid_uuid_text",
            )
        return cls(UUID(candidate))

    def __str__(self) -> str:
        return str(self.value)


@dataclass(frozen=True, slots=True, order=True)
class InstrumentId(_UuidId):
    """An instrument, never reused (ADR-0014)."""


@dataclass(frozen=True, slots=True, order=True)
class ListingId(_UuidId):
    """A listing of an instrument on one venue (ADR-0014)."""


@dataclass(frozen=True, slots=True, order=True)
class AccountId(_UuidId):
    """An account."""


@dataclass(frozen=True, slots=True, order=True)
class PortfolioId(_UuidId):
    """A portfolio."""


@dataclass(frozen=True, slots=True, order=True)
class OrderId(_UuidId):
    """An order, assigned by QEQ."""


@dataclass(frozen=True, slots=True, order=True)
class ClientOrderId(_UuidId):
    """The client order ID QEQ sends with an order."""


@dataclass(frozen=True, slots=True, order=True)
class ExecutionId(_UuidId):
    """An execution (fill), assigned by QEQ."""


@dataclass(frozen=True, slots=True, order=True)
class CorporateActionId(_UuidId):
    """A corporate action."""


@dataclass(frozen=True, slots=True, order=True)
class RunId(_UuidId):
    """A run (backtest, research job, ...)."""


@dataclass(frozen=True, slots=True, order=True)
class ExperimentId(_UuidId):
    """A research experiment."""


@dataclass(frozen=True, slots=True, order=True)
class ContentId:
    """A content-addressed object: the lowercase hex SHA-256 of its canonical bytes."""

    value: str

    def __post_init__(self) -> None:
        if type(self.value) is not str or not _HEX64.fullmatch(self.value):
            raise _fail(
                "content_id", "a content ID is 64 lowercase hex digits", "invalid_content_id"
            )

    @classmethod
    def of(cls, value: object) -> Self:
        """The content ID of ``value``: :func:`qeq.core.serialization.content_hash`."""
        return cls(serialization.content_hash(value))

    @classmethod
    def of_envelope(cls, envelope: serialization.Envelope) -> Self:
        """The content ID of a persisted object: the hash of its envelope."""
        return cls(envelope.content_hash())

    def __str__(self) -> str:
        return self.value


# --------------------------------------------------------------------------- random sources


def _check_bits(k: object) -> int:
    if type(k) is not int or k < 0:
        raise _fail("k", "the number of random bits is an int >= 0", "invalid_bit_count")
    return k


@dataclass(frozen=True, slots=True)
class SystemRandomSource:
    """The operating system's CSPRNG. The only QEQ component that reads it."""

    def getrandbits(self, k: int) -> int:
        return secrets.randbits(_check_bits(k))


@dataclass(slots=True)
class SeededRandomSource:
    """Deterministic random bits for tests: SHA-256 in counter mode.

    Block ``i`` is ``SHA-256("qeq-seeded-random-v1:<seed>:<i>")`` (ASCII, decimal
    ``seed`` and ``i``). ``getrandbits(k)`` takes the next ``ceil(k / 8)`` bytes of the
    stream, reads them as a big-endian integer and keeps its top ``k`` bits. The
    output is the same on every platform and can be checked with ``sha256sum``.
    Not for secrets: anyone who knows the seed knows every bit.
    """

    seed: int
    _buffer: bytearray = field(init=False, repr=False, compare=False)
    _block: int = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if type(self.seed) is not int:
            raise _fail("seed", "the seed is an int", "invalid_seed")
        self._buffer = bytearray()
        self._block = 0

    def _take(self, count: int) -> bytes:
        while len(self._buffer) < count:
            message = f"qeq-seeded-random-v1:{self.seed}:{self._block}".encode("ascii")
            self._buffer += hashlib.sha256(message).digest()
            self._block += 1
        taken = bytes(self._buffer[:count])
        del self._buffer[:count]
        return taken

    def getrandbits(self, k: int) -> int:
        bits = _check_bits(k)
        if bits == 0:
            return 0
        size = (bits + 7) // 8
        return int.from_bytes(self._take(size), "big") >> (size * 8 - bits)


# --------------------------------------------------------------------------- generators


class Uuid7Generator:
    """RFC 9562 UUIDv7 generator with a monotonic counter (owner decision P1-D03).

    Layout (RFC 9562 section 5.7): 48-bit ``unix_ts_ms``, version ``0b0111``, 12-bit
    ``rand_a`` used as a counter (section 6.2 Method 1), variant ``0b10``, 62-bit
    ``rand_b`` drawn fresh for every value.

    * New millisecond: the counter restarts at a random value below 2**11, leaving
      at least 2048 values for that millisecond.
    * Same millisecond, or a clock that went backwards: the counter is incremented,
      keeping the last timestamp; a backwards clock is logged at WARNING and counted
      in :attr:`clock_regressions`.
    * Counter past 4095: the timestamp is moved one millisecond ahead of the clock.
    * An instant before 1970 raises ``DomainValidationError``. The 48-bit timestamp
      lasts until the year 10889, beyond the last ``datetime`` (9999), so it cannot
      overflow.

    Thread-safe: one lock serialises :meth:`next_uuid`.
    """

    __slots__ = ("_clock", "_counter", "_last_ms", "_lock", "_random", "clock_regressions")

    def __init__(self, clock: Clock, random: RandomSource) -> None:
        self._clock = clock
        self._random = random
        self._last_ms = -1
        self._counter = 0
        self._lock = threading.Lock()
        self.clock_regressions = 0

    def _bits(self, k: int) -> int:
        value = self._random.getrandbits(k)
        if type(value) is not int or not 0 <= value < (1 << k):
            raise _fail(
                "random", f"the random source returned an invalid {k}-bit value", "invalid_random"
            )
        return value

    def _clock_ms(self) -> int:
        instant = utc_instant(self._clock.now(), field_path="clock")
        ms = (instant - _EPOCH) // _ONE_MS
        if ms < 0:
            raise _fail("clock", "UUIDv7 needs an instant at or after 1970-01-01", "before_epoch")
        return ms

    def next_uuid(self) -> UUID:
        with self._lock:
            now_ms = self._clock_ms()
            if now_ms > self._last_ms:
                self._last_ms = now_ms
                self._counter = self._bits(11)
            else:
                if now_ms < self._last_ms:
                    self.clock_regressions += 1
                    _LOG.warning(
                        "clock went backwards; keeping the last UUIDv7 timestamp",
                        extra={"clock_ms": now_ms, "last_ms": self._last_ms},
                    )
                self._counter += 1
                if self._counter > _COUNTER_MAX:
                    self._last_ms += 1
                    self._counter = self._bits(11)
            value = (
                (self._last_ms << 80)
                | (0x7 << 76)
                | (self._counter << 64)
                | (0b10 << 62)
                | self._bits(62)
            )
            return UUID(int=value)


#: Default start of :class:`DeterministicIdGenerator`: 2026-01-01T00:00:00Z.
DETERMINISTIC_START: Final = datetime(2026, 1, 1, tzinfo=UTC)


class DeterministicIdGenerator:
    """Reproducible UUIDv7 values for tests: the same seed gives the same sequence.

    A :class:`Uuid7Generator` over a :class:`SteppingClock` (``start``, then one
    ``step`` per value; default 2026-01-01T00:00:00Z and 1 ms) and a
    :class:`SeededRandomSource` (``seed``).
    """

    __slots__ = ("_generator",)

    def __init__(
        self, seed: int, *, start: datetime = DETERMINISTIC_START, step: timedelta = _ONE_MS
    ) -> None:
        self._generator = Uuid7Generator(SteppingClock(start, step), SeededRandomSource(seed))

    def next_uuid(self) -> UUID:
        return self._generator.next_uuid()
