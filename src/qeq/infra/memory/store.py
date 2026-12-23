"""In-memory store and unit of work (P1-I15; generic facts since P2-I03).

A :class:`MemoryStore` holds committed data. A :class:`MemoryUnitOfWork` copies it on
entry, its repositories read and write that private copy, and :meth:`~MemoryUnitOfWork.commit`
publishes the copy back, checking that nobody else committed in between (optimistic,
like a serialisable transaction). Records are kept as canonical envelope bytes and
decoded on every read.
"""

from __future__ import annotations

import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import TracebackType
from typing import Self, cast

from qeq.core.errors import ConflictError, DomainValidationError
from qeq.core.ports import Clock
from qeq.core.serialization import SchemaRegistry
from qeq.core.time import SystemClock
from qeq.data.batches import BATCH_KINDS, Batches
from qeq.data.calendars.repository import CALENDAR_KINDS, Calendars
from qeq.data.corporate_actions.repository import CORPORATE_ACTION_KINDS, CorporateActions
from qeq.data.curated import CURATED_KINDS, CuratedFiles
from qeq.data.datasets import DATASET_KINDS, Datasets
from qeq.data.facts import Column, FactKind, check_exclusive, many_numbered, numbered
from qeq.data.model.knowledge import FactTimes, Recorder
from qeq.data.pit.selection import Revision
from qeq.data.quality import QUALITY_KINDS, Quality
from qeq.data.reference import (
    REFERENCE_KINDS,
    ContractSpecs,
    Instruments,
    Listings,
    ProviderSymbols,
)

__all__ = ["MemoryStore", "MemoryUnitOfWork"]


@dataclass(frozen=True, slots=True)
class _Row:
    columns: Mapping[str, Column]
    revision: int
    data: bytes
    times: FactTimes


type _Tables = dict[str, list[_Row]]


class MemoryStore:
    """Committed data, shared by the units of work made from it."""

    def __init__(self, registry: SchemaRegistry, clock: Clock | None = None) -> None:
        for kind in (
            *REFERENCE_KINDS,
            *CALENDAR_KINDS,
            *DATASET_KINDS,
            *BATCH_KINDS,
            *CURATED_KINDS,
            *QUALITY_KINDS,
            *CORPORATE_ACTION_KINDS,
        ):
            if not registry.is_registered(kind.schema, kind.version):
                raise DomainValidationError(
                    "registry",
                    f"{kind.schema} v{kind.version} is not registered",
                    details={"reason": "unregistered_schema"},
                )
        self.registry = registry
        self.clock: Clock = clock or SystemClock()
        self._tables: _Tables = {}
        self._version = 0
        self._lock = threading.Lock()

    def unit_of_work(self) -> MemoryUnitOfWork:
        return MemoryUnitOfWork(self)

    def _snapshot(self) -> tuple[_Tables, int]:
        with self._lock:
            return {name: list(rows) for name, rows in self._tables.items()}, self._version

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
    """A transaction over the in-memory store. It is its own :class:`FactStore`."""

    def __init__(self, store: MemoryStore) -> None:
        self._store = store
        self._tables, self._read_version = store._snapshot()
        self._closed = False
        self.instruments = Instruments(self)
        self.listings = Listings(self)
        self.symbols = ProviderSymbols(self)
        self.specs = ContractSpecs(self)
        self.calendars = Calendars(self, Recorder(store.clock))
        self.datasets = Datasets(self, store.registry)
        self.batches = Batches(self, store.clock)
        self.curated = CuratedFiles(self)
        self.quality = Quality(self)
        self.actions = CorporateActions(self, store.clock)

    def _open_tables(self) -> _Tables:
        if self._closed:
            raise ConflictError("this unit of work is closed", details={"reason": "closed"})
        return self._tables

    def append[T](self, kind: FactKind[T], record: T, times: FactTimes | None = None) -> int:
        return self.append_all(kind, ((record, times),))[0]

    def append_all[T](
        self, kind: FactKind[T], revisions: Sequence[tuple[T, FactTimes | None]]
    ) -> tuple[int, ...]:
        tables = self._open_tables()
        last = kind.one_key([record for record, _ in revisions])
        now, key = self._store.clock.now(), kind.key_of(last)
        rows = tables.setdefault(kind.table, [])
        first = 1 + sum(1 for row in rows if kind.key_of(row.columns) == key)
        new = numbered(kind, revisions, first, now)
        if kind.exclusive:
            shared = self.history(kind, **{name: last[name] for name in kind.exclusive})
            check_exclusive(kind, (*shared, *new))
        rows += [self._row(kind, item) for item in new]
        return tuple(item.revision for item in new)

    def _row[T](self, kind: FactKind[T], item: Revision[T]) -> _Row:
        envelope = self._store.registry.encode(kind.schema, kind.version, item.record)
        return _Row(kind.columns(item.record), item.revision, envelope.to_bytes(), item.times)

    def append_many[T](
        self,
        kind: FactKind[T],
        records: Sequence[Sequence[tuple[T, FactTimes | None]]],
        **where: Column,
    ) -> int:
        rows = self._open_tables().setdefault(kind.table, [])
        stored: dict[tuple[Column, ...], int] = {}
        for row in rows:
            key = kind.key_of(row.columns)
            stored[key] = max(stored.get(key, 0), row.revision)
        new = many_numbered(kind, records, stored, where, self._store.clock.now())
        rows += [self._row(kind, item) for item in new]
        return len(new)

    def history[T](self, kind: FactKind[T], **where: Column) -> tuple[Revision[T], ...]:
        rows = [
            row
            for row in self._open_tables().get(kind.table, [])
            if all(row.columns[name] == value for name, value in where.items())
        ]
        rows.sort(key=lambda row: (*map(str, kind.key_of(row.columns)), row.revision))
        # Only append() writes these bytes, under the kind's own schema.
        decode = self._store.registry.decode
        return tuple(Revision(cast(T, decode(r.data)), r.revision, r.times) for r in rows)

    def commit(self) -> None:
        self._store._publish(self._open_tables(), self._read_version)
        self._closed = True

    def rollback(self) -> None:
        self._tables = {}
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
