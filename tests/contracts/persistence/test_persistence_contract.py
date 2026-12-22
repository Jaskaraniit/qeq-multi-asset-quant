"""Persistence contract suite (P1-I15; P1-D06; docs/phase1/PERSISTENCE_CONTRACT.md).

Every adapter of the reference-data ports must pass these tests. An adapter is added
by appending a factory to ``FACTORIES``: a callable that returns a fresh, empty store
exposing ``unit_of_work()``, whose units provide ``instruments``, ``specs``,
``commit()`` and ``rollback()``. Phase 2 adds its PostgreSQL factory here; nothing else
changes.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from datetime import date
from typing import Any
from uuid import UUID

import pytest
import synthetic_specs
from pg_stores import fresh_store

from qeq.assets.instrument import IdentifierScheme, Instrument, InstrumentIdentifier
from qeq.core.enums import AssetClass
from qeq.core.errors import ConflictError, DomainValidationError, NotFoundError
from qeq.core.ids import InstrumentId, ListingId
from qeq.core.ports import UnitOfWork
from qeq.core.serialization import SchemaRegistry
from qeq.data.ports import ContractSpecRepository, InstrumentRepository
from qeq.infra.memory import MemoryStore
from qeq.schema_catalog import build_schema_registry

FACTORIES: dict[str, Callable[[], Any]] = {
    "memory": lambda: MemoryStore(build_schema_registry()),
    "postgresql": fresh_store,  # P2-I03: a new database of a real PostgreSQL 17
}

A = InstrumentId(UUID("019b76da-a800-7000-8000-00000000000a"))
B = InstrumentId(UUID("019b76da-a800-7000-8000-00000000000b"))
L = ListingId(UUID("019b76da-a800-7000-8000-00000000000c"))
D = date(2026, 6, 1)


@pytest.fixture(params=sorted(FACTORIES))
def store(request: pytest.FixtureRequest) -> Any:
    return FACTORIES[request.param]()


def test_units_satisfy_the_ports(store: Any) -> None:
    unit: Any = store.unit_of_work()
    as_port: object = unit
    assert isinstance(as_port, UnitOfWork)
    assert isinstance(unit.instruments, InstrumentRepository)
    assert isinstance(unit.specs, ContractSpecRepository)


def test_get_raises_and_find_returns_none(store: Any) -> None:
    with store.unit_of_work() as unit:
        assert unit.instruments.find(A) is None
        with pytest.raises(NotFoundError):
            unit.instruments.get(A)
        with pytest.raises(NotFoundError):
            unit.instruments.get_revision(A, 1)
        assert unit.specs.find(L, on=D) is None
        with pytest.raises(NotFoundError):
            unit.specs.get(L, on=D)
        with pytest.raises(NotFoundError):
            unit.instruments.resolve(IdentifierScheme.ISIN, "XX0000000001", on=D)


def test_writes_append_revisions_and_never_overwrite(store: Any) -> None:
    first = Instrument(A, AssetClass.EQUITY, "Synthetic Equity")
    renamed = Instrument(A, AssetClass.EQUITY, "Synthetic Equity Ltd")
    with store.unit_of_work() as unit:
        assert unit.instruments.put(first) == 1
        assert unit.instruments.put(renamed) == 2
    with store.unit_of_work() as unit:
        assert unit.instruments.get(A) == renamed
        assert unit.instruments.get_revision(A, 1) == first
        assert unit.instruments.get_revision(A, 2) == renamed
        for bad in (0, 3, True):
            with pytest.raises(NotFoundError):
                unit.instruments.get_revision(A, bad)


def test_rollback_discards(store: Any) -> None:
    unit = store.unit_of_work()
    unit.instruments.put(Instrument(A, AssetClass.ETF, "Synthetic ETF"))
    unit.rollback()
    with store.unit_of_work() as check:
        assert check.instruments.find(A) is None

    def fail_inside() -> None:
        with store.unit_of_work() as failing:
            failing.instruments.put(Instrument(B, AssetClass.ETF, "Synthetic ETF"))
            raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        fail_inside()
    with store.unit_of_work() as check:
        assert check.instruments.find(B) is None


def test_writes_are_invisible_until_commit(store: Any) -> None:
    writer = store.unit_of_work()
    writer.instruments.put(Instrument(A, AssetClass.FUTURE, "Synthetic Future"))
    reader = store.unit_of_work()
    assert reader.instruments.find(A) is None
    writer.commit()
    assert store.unit_of_work().instruments.find(A) is not None
    reader.rollback()


def test_a_closed_unit_cannot_be_used(store: Any) -> None:
    unit = store.unit_of_work()
    unit.commit()
    with pytest.raises(ConflictError):
        unit.instruments.find(A)
    with pytest.raises(ConflictError):
        unit.commit()
    with unit:  # exiting an already closed unit does nothing
        pass


def test_concurrent_commits_conflict(store: Any) -> None:
    first, second = store.unit_of_work(), store.unit_of_work()
    first.instruments.put(Instrument(A, AssetClass.EQUITY, "One"))
    second.instruments.put(Instrument(B, AssetClass.EQUITY, "Two"))
    first.commit()
    with pytest.raises(ConflictError):
        second.commit()


def test_time_ranged_identifier_lookup(store: Any) -> None:
    old = InstrumentIdentifier(
        A, IdentifierScheme.TICKER, "SYN", date(2020, 1, 1), date(2026, 1, 1)
    )
    new = InstrumentIdentifier(B, IdentifierScheme.TICKER, "SYN", date(2026, 1, 1))
    with store.unit_of_work() as unit:
        unit.instruments.add_identifier(old)
        unit.instruments.add_identifier(new)
        unit.instruments.add_identifier(new)  # identical: no-op
    with store.unit_of_work() as unit:
        assert unit.instruments.resolve(IdentifierScheme.TICKER, "SYN", on=date(2025, 12, 31)) == A
        assert unit.instruments.resolve(IdentifierScheme.TICKER, "SYN", on=date(2026, 1, 1)) == B
        with pytest.raises(NotFoundError):
            unit.instruments.resolve(IdentifierScheme.TICKER, "SYN", on=date(2019, 12, 31))
        with pytest.raises(NotFoundError):
            unit.instruments.resolve(IdentifierScheme.ISIN, "SYN", on=date(2026, 1, 1))
        assert unit.instruments.identifiers(B) == (new,)
        with pytest.raises(ConflictError):
            unit.instruments.add_identifier(
                InstrumentIdentifier(
                    B, IdentifierScheme.TICKER, "SYN", date(2025, 6, 1), date(2025, 7, 1)
                )
            )
        isin = InstrumentIdentifier(A, IdentifierScheme.ISIN, "XX0000000001", date(2020, 1, 1))
        unit.instruments.add_identifier(isin)
        assert unit.instruments.identifiers(A) == (isin, old)


def test_contract_spec_versions(store: Any) -> None:
    v1 = dataclasses.replace(synthetic_specs.equity(), effective_to=date(2026, 7, 1))
    v2 = dataclasses.replace(
        synthetic_specs.equity(), effective_from=date(2026, 7, 1), lot_size=v1.lot_size * 5
    )
    with store.unit_of_work() as unit:
        unit.specs.put(L, v2)
        unit.specs.put(L, v1)
    with store.unit_of_work() as unit:
        assert unit.specs.versions(L) == (v1, v2)
        assert unit.specs.get(L, on=date(2026, 6, 30)) == v1
        assert unit.specs.get(L, on=date(2026, 7, 1)) == v2
        with pytest.raises(NotFoundError):
            unit.specs.get(L, on=date(2025, 12, 31))
        with pytest.raises(ConflictError):
            unit.specs.put(
                L,
                dataclasses.replace(
                    v2, effective_from=date(2026, 3, 1), effective_to=date(2026, 4, 1)
                ),
            )
        with pytest.raises(ConflictError):
            unit.specs.put(L, synthetic_specs.equity())  # open-ended from 2026-01-01


def test_stored_records_are_serialized(store: Any) -> None:
    spec = synthetic_specs.european_option()
    instrument = Instrument(A, AssetClass.OPTION, "Synthetic Call")
    with store.unit_of_work() as unit:
        unit.instruments.put(instrument)
        unit.specs.put(L, spec)
    with store.unit_of_work() as unit:
        got = unit.instruments.get(A)
        assert got == instrument
        assert got is not instrument  # decoded from bytes, not the same object
        assert unit.specs.get(L, on=date(2026, 3, 1)) == spec


def test_writes_reject_other_types(store: Any) -> None:
    with store.unit_of_work() as unit:
        with pytest.raises(DomainValidationError):
            unit.instruments.put("instrument")
        with pytest.raises(DomainValidationError):
            unit.instruments.add_identifier("identifier")
        with pytest.raises(DomainValidationError):
            unit.specs.put("listing", synthetic_specs.equity())
        unit.rollback()


def test_memory_store_needs_the_schemas() -> None:
    with pytest.raises(DomainValidationError):
        MemoryStore(SchemaRegistry())
