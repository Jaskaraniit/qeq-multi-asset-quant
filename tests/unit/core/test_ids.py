"""Tests for qeq.core.ids (P1-I07; AC-P1-09; owner decision P1-D03).

Expected UUIDs of the deterministic generator are derived by hand from GNU coreutils
``sha256sum`` output of the seeded stream's blocks (see ``SEED_42_FIRST``), not from
this code. The type-confusion checks for mypy are in ``tests/typing/``.
"""

from __future__ import annotations

import hashlib
import logging
import threading
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import NAMESPACE_DNS, UUID, uuid3

import pytest
from hypothesis import given
from hypothesis import strategies as st

from qeq.core.errors import DomainValidationError
from qeq.core.ids import (
    AccountId,
    ClientOrderId,
    ContentId,
    CorporateActionId,
    DeterministicIdGenerator,
    ExecutionId,
    ExperimentId,
    InstrumentId,
    ListingId,
    OrderId,
    PortfolioId,
    RunId,
    SeededRandomSource,
    SystemRandomSource,
    Uuid7Generator,
    uuid7_timestamp_ms,
)
from qeq.core.ports import IdGenerator, RandomSource
from qeq.core.serialization import Envelope, content_hash
from qeq.core.time import FixedClock, SteppingClock

ID_TYPES = [
    InstrumentId,
    ListingId,
    AccountId,
    PortfolioId,
    OrderId,
    ClientOrderId,
    ExecutionId,
    CorporateActionId,
    RunId,
    ExperimentId,
]
T0 = datetime(2026, 12, 18, 9, 15, 0, 123456, tzinfo=UTC)
# 2026-01-01T00:00Z = 1767225600 s; + 351 days * 86400 = 1797552000; + 09:15:00 (33300 s)
# = 1797585300 s; with .123456 s -> 1797585300123 whole milliseconds.
T0_MS = 1797585300123

# Seed 42, worked by hand. `printf 'qeq-seeded-random-v1:42:0' | sha256sum` gives
#   0b6ee8bda2c65b490f498106ec3aac6898c6a2034e2092fec491ef045a4dc3cd
# UUID 1: unix_ts_ms = 2026-01-01T00:00Z = 1767225600000 = 0x019b76daa800;
#   counter = bytes 0-1 (0x0b6e) >> 5 = 91 = 0x05b; rand_b = bytes 2-9 (0xe8bda2c65b490f49) >> 2
#   = 0x3a2f68b196d243d2, with variant bits 10 -> 0xba2f68b196d243d2.
# UUID 2: one ms later; counter = bytes 10-11 (0x8106) >> 5 = 1032 = 0x408;
#   rand_b = bytes 12-19 (0xec3aac6898c6a203) >> 2 | variant -> 0xbb0eab1a2631a880.
SEED_42_FIRST = [
    UUID("019b76da-a800-705b-ba2f-68b196d243d2"),
    UUID("019b76da-a801-7408-bb0e-ab1a2631a880"),
]


def reason(exc: pytest.ExceptionInfo[DomainValidationError]) -> object:
    return exc.value.to_dict()["details"]


def _uuid7(n: int = 0) -> UUID:
    return DeterministicIdGenerator(n).next_uuid()


class _ScriptedClock:
    """Returns the given instants in order (to model a clock that goes backwards)."""

    def __init__(self, *instants: datetime) -> None:
        self._instants = list(instants)

    def now(self) -> datetime:
        return self._instants.pop(0)


class _BadRandom:
    def __init__(self, value: object) -> None:
        self._value = value

    def getrandbits(self, k: int) -> int:
        return self._value  # type: ignore[return-value]


def _fields(value: UUID) -> tuple[int, int, int, int]:
    """(timestamp ms, version, counter, variant bits) read from the 128-bit integer."""
    number = value.int
    return number >> 80, (number >> 76) & 0xF, (number >> 64) & 0xFFF, (number >> 62) & 0b11


# --------------------------------------------------------------------------- UUIDv7 layout


def test_the_ports_are_satisfied() -> None:
    generators: list[IdGenerator] = [
        Uuid7Generator(FixedClock(T0), SystemRandomSource()),
        DeterministicIdGenerator(1),
    ]
    sources: list[RandomSource] = [SystemRandomSource(), SeededRandomSource(1)]
    assert all(isinstance(g.next_uuid(), UUID) for g in generators)
    assert all(0 <= s.getrandbits(8) < 256 for s in sources)


def test_version_variant_and_timestamp_bits() -> None:
    generator = Uuid7Generator(FixedClock(T0), SystemRandomSource())
    for _ in range(200):
        value = generator.next_uuid()
        ms, version, _, variant = _fields(value)
        assert (version, variant) == (7, 0b10)
        assert value.version == 7
        assert ms == T0_MS
        assert uuid7_timestamp_ms(value) == T0_MS


def test_timestamp_follows_a_stepping_clock() -> None:
    generator = Uuid7Generator(SteppingClock(T0, timedelta(milliseconds=3)), SeededRandomSource(7))
    assert [uuid7_timestamp_ms(generator.next_uuid()) for _ in range(4)] == [
        T0_MS,
        T0_MS + 3,
        T0_MS + 6,
        T0_MS + 9,
    ]


def test_counter_starts_below_2_pow_11_and_increments_within_a_millisecond() -> None:
    generator = Uuid7Generator(FixedClock(T0), SeededRandomSource(3))
    values = [generator.next_uuid() for _ in range(100)]
    counters = [_fields(v)[2] for v in values]
    assert counters[0] < 2**11
    assert counters == list(range(counters[0], counters[0] + 100))
    assert values == sorted(values)
    assert len(set(values)) == 100


def test_counter_rollover_moves_the_timestamp_ahead() -> None:
    generator = Uuid7Generator(FixedClock(T0), SeededRandomSource(5))
    values = [generator.next_uuid() for _ in range(5000)]
    assert values == sorted(values)
    assert len(set(values)) == 5000
    timestamps = [uuid7_timestamp_ms(v) for v in values]
    assert timestamps[0] == T0_MS
    assert T0_MS + 1 in timestamps  # rolled over, ahead of the fixed clock
    assert max(timestamps) <= T0_MS + 3
    assert all(_fields(v)[2] <= 0xFFF for v in values)


def test_clock_going_backwards_keeps_monotonicity_and_warns(
    caplog: pytest.LogCaptureFixture,
) -> None:
    clock = _ScriptedClock(T0, T0 - timedelta(seconds=5), T0 + timedelta(milliseconds=1))
    generator = Uuid7Generator(clock, SeededRandomSource(11))
    with caplog.at_level(logging.WARNING, logger="qeq.core.ids"):
        first, second, third = (generator.next_uuid() for _ in range(3))
    assert first < second < third
    assert uuid7_timestamp_ms(second) == T0_MS  # the last timestamp is kept
    assert _fields(second)[2] == _fields(first)[2] + 1
    assert uuid7_timestamp_ms(third) == T0_MS + 1
    assert generator.clock_regressions == 1
    assert [r.getMessage() for r in caplog.records] == [
        "clock went backwards; keeping the last UUIDv7 timestamp"
    ]


def test_an_instant_before_1970_is_rejected() -> None:
    generator = Uuid7Generator(
        FixedClock(datetime(1969, 12, 31, 23, 59, tzinfo=UTC)), SeededRandomSource(1)
    )
    with pytest.raises(DomainValidationError) as exc:
        generator.next_uuid()
    assert reason(exc) == {"reason": "before_epoch"}


def test_the_unix_epoch_itself_is_valid() -> None:
    generator = Uuid7Generator(FixedClock(datetime(1970, 1, 1, tzinfo=UTC)), SeededRandomSource(1))
    assert uuid7_timestamp_ms(generator.next_uuid()) == 0


@pytest.mark.parametrize("bad", [-1, 2**62, 2**11, 1.5, None, True])
def test_a_misbehaving_random_source_is_rejected(bad: object) -> None:
    generator = Uuid7Generator(FixedClock(T0), _BadRandom(bad))
    with pytest.raises(DomainValidationError) as exc:
        generator.next_uuid()
    assert reason(exc) == {"reason": "invalid_random"}


def test_concurrent_callers_get_unique_increasing_values() -> None:
    generator = Uuid7Generator(FixedClock(T0), SystemRandomSource())
    results: list[list[UUID]] = [[] for _ in range(8)]

    def work(slot: list[UUID]) -> None:
        for _ in range(400):
            slot.append(generator.next_uuid())

    threads = [threading.Thread(target=work, args=(slot,)) for slot in results]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    everything = [value for slot in results for value in slot]
    assert len(set(everything)) == 3200
    assert all(slot == sorted(slot) for slot in results)


# --------------------------------------------------------------------------- deterministic


def test_deterministic_generator_matches_the_hand_derived_values() -> None:
    generator = DeterministicIdGenerator(42)
    assert [generator.next_uuid() for _ in range(2)] == SEED_42_FIRST


def test_deterministic_generator_is_reproducible() -> None:
    first, second = DeterministicIdGenerator(2026), DeterministicIdGenerator(2026)
    assert [first.next_uuid() for _ in range(500)] == [second.next_uuid() for _ in range(500)]
    other = DeterministicIdGenerator(2027)
    assert DeterministicIdGenerator(2026).next_uuid() != other.next_uuid()


def test_deterministic_generator_start_and_step() -> None:
    generator = DeterministicIdGenerator(1, start=T0, step=timedelta(seconds=1))
    assert [uuid7_timestamp_ms(generator.next_uuid()) for _ in range(2)] == [
        T0_MS,
        T0_MS + 1000,
    ]


def _independent_stream(seed: int, count: int) -> bytes:
    """The seeded stream, rebuilt directly from its definition (hashlib only)."""
    out = b""
    block = 0
    while len(out) < count:
        out += hashlib.sha256(f"qeq-seeded-random-v1:{seed}:{block}".encode("ascii")).digest()
        block += 1
    return out[:count]


@given(seed=st.integers(), sizes=st.lists(st.integers(0, 130), max_size=12))
def test_property_seeded_source_follows_its_definition(seed: int, sizes: list[int]) -> None:
    source = SeededRandomSource(seed)
    stream = _independent_stream(seed, sum((k + 7) // 8 for k in sizes))
    offset = 0
    for k in sizes:
        size = (k + 7) // 8
        expected = int.from_bytes(stream[offset : offset + size], "big") >> (size * 8 - k)
        offset += size
        value = source.getrandbits(k)
        assert value == expected
        assert 0 <= value < 2**k or (k == 0 and value == 0)


@pytest.mark.parametrize("bad", [-1, 1.0, None, True, "8"])
def test_random_sources_reject_invalid_bit_counts(bad: object) -> None:
    for source in (SeededRandomSource(1), SystemRandomSource()):
        with pytest.raises(DomainValidationError) as exc:
            source.getrandbits(bad)  # type: ignore[arg-type]
        assert reason(exc) == {"reason": "invalid_bit_count"}


@pytest.mark.parametrize("bad", ["42", 4.2, None, True])
def test_seeded_source_rejects_non_int_seeds(bad: object) -> None:
    with pytest.raises(DomainValidationError) as exc:
        SeededRandomSource(bad)  # type: ignore[arg-type]
    assert reason(exc) == {"reason": "invalid_seed"}


def test_system_random_source_range() -> None:
    source = SystemRandomSource()
    assert source.getrandbits(0) == 0
    assert all(0 <= source.getrandbits(13) < 2**13 for _ in range(200))


# --------------------------------------------------------------------------- ID types


def test_the_ten_id_types_are_distinct() -> None:
    value = _uuid7()
    ids = [id_type(value) for id_type in ID_TYPES]
    assert len({type(i) for i in ids}) == 10
    for left in ids:
        for right in ids:
            assert (left == right) is (type(left) is type(right))
    assert len(set(ids)) == 10


@pytest.mark.parametrize("id_type", ID_TYPES)
def test_an_id_refuses_another_id_type(id_type: type[Any]) -> None:
    # type[Any]: the point is to pass a wrong ID type at run time (mypy rejects it
    # statically; see tests/typing/).
    other = OrderId(_uuid7()) if id_type is InstrumentId else InstrumentId(_uuid7())
    with pytest.raises(DomainValidationError) as exc:
        id_type(other)
    assert reason(exc) == {"reason": "id_type_mismatch"}


@pytest.mark.parametrize(
    ("value", "why"),
    [
        ("019b76da-a800-705b-ba2f-68b196d243d2", "not_uuid"),
        (0x019B76DAA800705BBA2F68B196D243D2, "not_uuid"),
        (None, "not_uuid"),
        (uuid3(NAMESPACE_DNS, "qeq"), "not_uuid7"),  # version 3
        (UUID("019b76da-a800-705b-3a2f-68b196d243d2"), "not_uuid7"),  # NCS variant
        (UUID(int=0), "not_uuid7"),
    ],
)
def test_ids_wrap_only_uuid7(value: object, why: str) -> None:
    with pytest.raises(DomainValidationError) as exc:
        OrderId(value)  # type: ignore[arg-type]
    assert exc.value.field_path == "id"
    assert reason(exc) == {"reason": why}


def test_ids_round_trip_through_text_and_order_by_value() -> None:
    generator = DeterministicIdGenerator(9)
    first, second = OrderId.new(generator), OrderId.new(generator)
    assert first < second
    assert OrderId.from_str(str(first)) == first
    assert str(first) == str(first.value)
    with pytest.raises(FrozenInstanceError):
        first.value = second.value  # type: ignore[misc]
    assert not hasattr(first, "__dict__")


@pytest.mark.parametrize(
    "text",
    [
        "019B76DA-A800-705B-BA2F-68B196D243D2",
        "{019b76da-a800-705b-ba2f-68b196d243d2}",
        "urn:uuid:019b76da-a800-705b-ba2f-68b196d243d2",
        "019b76daa800705bba2f68b196d243d2",
        "019b76da-a800-405b-ba2f-68b196d243d2",  # version 4
        " 019b76da-a800-705b-ba2f-68b196d243d2",
        "",
    ],
)
def test_from_str_accepts_only_the_canonical_uuid7_text(text: str) -> None:
    with pytest.raises(DomainValidationError) as exc:
        OrderId.from_str(text)
    assert reason(exc) == {"reason": "invalid_uuid_text"}


def test_from_str_rejects_non_text() -> None:
    with pytest.raises(DomainValidationError):
        OrderId.from_str(SEED_42_FIRST[0])  # type: ignore[arg-type]


# --------------------------------------------------------------------------- ContentId


def test_content_id_is_the_canonical_content_hash() -> None:
    value = {"a": 1}
    assert ContentId.of(value).value == content_hash(value)
    envelope = Envelope("qeq.test.X", 1, {"a": 1})
    assert ContentId.of_envelope(envelope).value == envelope.content_hash()
    assert str(ContentId.of(value)) == content_hash(value)


@pytest.mark.parametrize("bad", ["A" * 64, "a" * 63, "a" * 65, "g" * 64, 7, None])
def test_content_id_validation(bad: object) -> None:
    with pytest.raises(DomainValidationError) as exc:
        ContentId(bad)  # type: ignore[arg-type]
    assert reason(exc) == {"reason": "invalid_content_id"}
