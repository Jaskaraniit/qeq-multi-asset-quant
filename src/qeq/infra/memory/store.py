"""In-memory store, unit of work and repositories (P1-I15).

A :class:`MemoryStore` holds committed data. A :class:`MemoryUnitOfWork` copies it on
entry, its repositories read and write that private copy, and :meth:`~MemoryUnitOfWork.commit`
publishes the copy back, checking that nobody else committed in between (optimistic,
like a serialisable transaction). Records are kept as canonical envelope bytes and
decoded on every read.
"""

from __future__ import annotations

import copy
import threading
from dataclasses import dataclass, field
from datetime import date
from types import TracebackType
from typing import Self, cast

from qeq.core.errors import ConflictError, DomainValidationError, NotFoundError
from qeq.core.ids import InstrumentId, ListingId
from qeq.core.serialization import SchemaRegistry
from qeq.data.ports import ContractSpec, IdentifierScheme, Instrument, InstrumentIdentifier

__all__ = [
    "MemoryContractSpecRepository",
    "MemoryInstrumentRepository",
    "MemoryStore",
    "MemoryUnitOfWork",
]

_INSTRUMENT = "qeq.assets.instrument"
_IDENTIFIER = "qeq.assets.instrument_identifier"
_SPEC = "qeq.assets.contract_spec"


@dataclass
class _Tables:
    instruments: dict[str, list[bytes]] = field(default_factory=dict)
    identifiers: list[bytes] = field(default_factory=list)
    specs: dict[str, list[bytes]] = field(default_factory=dict)


class MemoryStore:
    """Committed data, shared by the units of work made from it."""

    def __init__(self, registry: SchemaRegistry) -> None:
        for schema in (_INSTRUMENT, _IDENTIFIER, _SPEC):
            if not registry.is_registered(schema, 1):
                raise DomainValidationError(
                    "registry",
                    f"{schema} v1 is not registered",
                    details={"reason": "unregistered_schema"},
                )
        self.registry = registry
        self._tables = _Tables()
        self._version = 0
        self._lock = threading.Lock()

    def unit_of_work(self) -> MemoryUnitOfWork:
        return MemoryUnitOfWork(self)

    def _snapshot(self) -> tuple[_Tables, int]:
        with self._lock:
            return copy.deepcopy(self._tables), self._version

    def _publish(self, tables: _Tables, read_version: int) -> None:
        with self._lock:
            if self._version != read_version:
                raise ConflictError(
                    "another unit of work committed first; retry",
                    details={"read_version": read_version, "current_version": self._version},
                )
            self._tables = tables
            self._version += 1


class MemoryUnitOfWork:
    """A transaction over the in-memory repositories."""

    def __init__(self, store: MemoryStore) -> None:
        self._store = store
        self._tables, self._read_version = store._snapshot()
        self._closed = False
        self.instruments = MemoryInstrumentRepository(self)
        self.specs = MemoryContractSpecRepository(self)

    @property
    def registry(self) -> SchemaRegistry:
        return self._store.registry

    def tables(self) -> _Tables:
        if self._closed:
            raise ConflictError("this unit of work is closed", details={"reason": "closed"})
        return self._tables

    def commit(self) -> None:
        tables = self.tables()
        self._store._publish(tables, self._read_version)
        self._closed = True

    def rollback(self) -> None:
        self._tables = _Tables()
        self._closed = True

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._closed:
            return
        if exc_type is None:
            self.commit()
        else:
            self.rollback()


def _overlap(a_from: date, a_to: date | None, b_from: date, b_to: date | None) -> bool:
    return (b_to is None or a_from < b_to) and (a_to is None or b_from < a_to)


class MemoryInstrumentRepository:
    def __init__(self, unit: MemoryUnitOfWork) -> None:
        self._unit = unit

    def _encode(self, schema: str, record: object) -> bytes:
        return self._unit.registry.encode(schema, 1, record).to_bytes()

    def _instrument(self, data: bytes) -> Instrument:
        # Only this repository writes these bytes, under the Instrument schema.
        return cast(Instrument, self._unit.registry.decode(data))

    def _identifier(self, data: bytes) -> InstrumentIdentifier:
        # Only this repository writes these bytes, under the InstrumentIdentifier schema.
        return cast(InstrumentIdentifier, self._unit.registry.decode(data))

    def put(self, instrument: Instrument) -> int:
        if not isinstance(instrument, Instrument):
            raise DomainValidationError(
                "instrument", "expected an Instrument", details={"reason": "wrong_type"}
            )
        revisions = self._unit.tables().instruments.setdefault(str(instrument.instrument_id), [])
        revisions.append(self._encode(_INSTRUMENT, instrument))
        return len(revisions)

    def find(self, instrument_id: InstrumentId) -> Instrument | None:
        revisions = self._unit.tables().instruments.get(str(instrument_id))
        return None if not revisions else self._instrument(revisions[-1])

    def get(self, instrument_id: InstrumentId) -> Instrument:
        found = self.find(instrument_id)
        if found is None:
            raise NotFoundError(
                f"no instrument {instrument_id}", details={"instrument_id": str(instrument_id)}
            )
        return found

    def get_revision(self, instrument_id: InstrumentId, revision: int) -> Instrument:
        revisions = self._unit.tables().instruments.get(str(instrument_id), [])
        if type(revision) is not int or not 1 <= revision <= len(revisions):
            raise NotFoundError(
                f"no revision {revision} of instrument {instrument_id}",
                details={"instrument_id": str(instrument_id), "revision": str(revision)},
            )
        return self._instrument(revisions[revision - 1])

    def add_identifier(self, identifier: InstrumentIdentifier) -> None:
        if not isinstance(identifier, InstrumentIdentifier):
            raise DomainValidationError(
                "identifier", "expected an InstrumentIdentifier", details={"reason": "wrong_type"}
            )
        stored = self._unit.tables().identifiers
        data = self._encode(_IDENTIFIER, identifier)
        if data in stored:
            return
        for other in map(self._identifier, stored):
            if (
                other.scheme is identifier.scheme
                and other.value == identifier.value
                and _overlap(
                    other.valid_from, other.valid_to, identifier.valid_from, identifier.valid_to
                )
            ):
                raise ConflictError(
                    f"{identifier.scheme.value} {identifier.value} already held in that period",
                    details={"scheme": identifier.scheme.value, "value": identifier.value},
                )
        stored.append(data)

    def resolve(self, scheme: IdentifierScheme, value: str, *, on: date) -> InstrumentId:
        for identifier in map(self._identifier, self._unit.tables().identifiers):
            if (
                identifier.scheme is scheme
                and identifier.value == value
                and identifier.is_valid_on(on)
            ):
                return identifier.instrument_id
        raise NotFoundError(
            f"no instrument held {scheme.value} {value} on {on.isoformat()}",
            details={"scheme": scheme.value, "value": value, "on": on.isoformat()},
        )

    def identifiers(self, instrument_id: InstrumentId) -> tuple[InstrumentIdentifier, ...]:
        found = [
            i
            for i in map(self._identifier, self._unit.tables().identifiers)
            if i.instrument_id == instrument_id
        ]
        return tuple(sorted(found, key=lambda i: (i.scheme.value, i.value, i.valid_from)))


class MemoryContractSpecRepository:
    def __init__(self, unit: MemoryUnitOfWork) -> None:
        self._unit = unit

    def _spec(self, data: bytes) -> ContractSpec:
        # Only this repository writes these bytes, under the ContractSpec schema.
        return cast(ContractSpec, self._unit.registry.decode(data))

    def versions(self, listing_id: ListingId) -> tuple[ContractSpec, ...]:
        stored = self._unit.tables().specs.get(str(listing_id), [])
        return tuple(sorted(map(self._spec, stored), key=lambda s: s.effective_from))

    def put(self, listing_id: ListingId, spec: ContractSpec) -> None:
        key: object = listing_id
        if not isinstance(key, ListingId) or not isinstance(spec, ContractSpec):
            raise DomainValidationError(
                "spec", "expected a ListingId and a ContractSpec", details={"reason": "wrong_type"}
            )
        for other in self.versions(listing_id):
            if _overlap(
                other.effective_from, other.effective_to, spec.effective_from, spec.effective_to
            ):
                raise ConflictError(
                    f"the version from {spec.effective_from.isoformat()} overlaps a stored version",
                    details={
                        "listing_id": str(listing_id),
                        "effective_from": spec.effective_from.isoformat(),
                    },
                )
        data = self._unit.registry.encode(_SPEC, 1, spec).to_bytes()
        self._unit.tables().specs.setdefault(str(listing_id), []).append(data)

    def find(self, listing_id: ListingId, *, on: date) -> ContractSpec | None:
        for spec in self.versions(listing_id):
            if spec.is_effective_on(on):
                return spec
        return None

    def get(self, listing_id: ListingId, *, on: date) -> ContractSpec:
        found = self.find(listing_id, on=on)
        if found is None:
            raise NotFoundError(
                f"no contract spec of listing {listing_id} on {on.isoformat()}",
                details={"listing_id": str(listing_id), "on": on.isoformat()},
            )
        return found
