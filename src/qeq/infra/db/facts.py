"""PostgreSQL store of reference facts (P2-I03; P2-D07).

A :class:`PostgresUnitOfWork` is one serialisable transaction. It reads and writes the same
:class:`~qeq.data.facts.FactKind` records as the in-memory store and applies the same rules;
the database then enforces them once more with its own constraints. Two units that both
write never both commit: the second gets :class:`~qeq.core.errors.ConflictError` and can
be repeated from the start.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import datetime
from hashlib import sha256
from types import TracebackType
from typing import Any, Final, Self, cast

from sqlalchemy import Connection, Engine, Row, func, select, update
from sqlalchemy.dialects.postgresql import Range, insert
from sqlalchemy.exc import DBAPIError

from qeq.core.enums import AvailabilityClass
from qeq.core.errors import ConflictError
from qeq.core.ports import Clock
from qeq.core.serialization import SchemaRegistry
from qeq.core.time import utc_instant
from qeq.data.batches import Batches
from qeq.data.calendars.repository import Calendars
from qeq.data.corporate_actions import CorporateActions
from qeq.data.curated import CuratedFiles
from qeq.data.datasets import Datasets
from qeq.data.facts import (
    VALID_FROM,
    VALID_TO,
    Column,
    FactKind,
    check_exclusive,
    many_numbered,
    numbered,
)
from qeq.data.model.knowledge import FactTimes, Recorder
from qeq.data.pit.selection import Revision
from qeq.data.quality import Quality
from qeq.data.reference import ContractSpecs, Instruments, Listings, ProviderSymbols
from qeq.infra.db.schema import STORE_VERSION, current_table, table

__all__ = ["PostgresStore", "PostgresUnitOfWork", "fact_problems"]

#: Errors that mean "somebody else wrote first" or "this contradicts what is stored":
#: serialisation failure, deadlock, unique violation, exclusion violation.
CONFLICTS: Final = {
    "40001": "another transaction committed first; retry",
    "40P01": "another transaction committed first; retry",
    "23505": "the record is already stored",
    "23P01": "overlapping ranges",
}


@contextmanager
def conflicts() -> Iterator[None]:
    """Turn the database's conflict errors into ``ConflictError``."""
    try:
        yield
    except DBAPIError as error:
        state = getattr(error.orig, "sqlstate", None)
        if state not in CONFLICTS:
            raise
        reason = CONFLICTS[state]
        raise ConflictError(reason, details={"sqlstate": state}) from None


class PostgresStore:
    """Makes units of work on one database."""

    def __init__(self, engine: Engine, registry: SchemaRegistry, clock: Clock) -> None:
        self.engine = engine
        self.registry = registry
        self.clock = clock

    def unit_of_work(self) -> PostgresUnitOfWork:
        return PostgresUnitOfWork(self)


def _times(row: Row[Any]) -> FactTimes:
    known = row.available_at
    return FactTimes(
        event=row.event_date if row.event_at is None else utc_instant(row.event_at),
        available_at=None if known is None else utc_instant(known),
        availability_class=AvailabilityClass(row.availability_class),
        availability_rule=row.availability_rule,
        recorded_at=utc_instant(row.recorded_at),
    )


def _current_values(
    columns: Mapping[str, Column], names: set[str], revision: int
) -> dict[str, object]:
    values: dict[str, object] = {n: v for n, v in columns.items() if n in names}
    if "valid" in names:
        values["valid"] = Range(columns[VALID_FROM], columns[VALID_TO])
    return values | {"revision": revision}


class PostgresUnitOfWork:
    """One serialisable transaction. It is its own :class:`~qeq.data.facts.FactStore`."""

    def __init__(self, store: PostgresStore) -> None:
        self._store = store
        self._connection: Connection | None = store.engine.connect()
        self._wrote = False
        # The first statement fixes the snapshot that this unit reads.
        self.connection().execute(select(STORE_VERSION.c.version)).scalar_one()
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

    def connection(self) -> Connection:
        """The open transaction, for the other PostgreSQL adapters."""
        if self._connection is None:
            raise ConflictError("this unit of work is closed", details={"reason": "closed"})
        return self._connection

    def wrote(self) -> None:
        """Mark that the commit must compete with other writers."""
        self._wrote = True

    def append[T](self, kind: FactKind[T], record: T, times: FactTimes | None = None) -> int:
        return self.append_all(kind, ((record, times),))[0]

    def append_all[T](
        self, kind: FactKind[T], revisions: Sequence[tuple[T, FactTimes | None]]
    ) -> tuple[int, ...]:
        connection = self.connection()
        last = kind.one_key([record for record, _ in revisions])
        key = dict(zip(kind.key, kind.key_of(last), strict=True))
        first = 1 + len(self.history(kind, **key))
        new = numbered(kind, revisions, first, self._store.clock.now())
        if kind.exclusive:
            shared = self.history(kind, **{name: last[name] for name in kind.exclusive})
            check_exclusive(kind, (*shared, *new))
        with conflicts():
            connection.execute(insert(table(kind.table)), [self._row(kind, item) for item in new])
            current = current_table(kind.table)
            if current is not None:
                values = _current_values(last, set(current.c.keys()), new[-1].revision)
                statement = insert(current).values(**values)
                connection.execute(
                    statement.on_conflict_do_update(
                        index_elements=[current.c[name] for name in kind.key],
                        set_={n: v for n, v in values.items() if n not in kind.key},
                    )
                )
        self.wrote()
        return tuple(item.revision for item in new)

    def append_many[T](
        self,
        kind: FactKind[T],
        records: Sequence[Sequence[tuple[T, FactTimes | None]]],
        **where: Column,
    ) -> int:
        if current_table(kind.table) is not None:
            raise ValueError(f"{kind.table} has a current-state table; use append_all")
        source = table(kind.table)
        keys = [source.c[name] for name in kind.key]
        statement = select(*keys, func.max(source.c.revision)).group_by(*keys)
        for name, value in where.items():
            statement = statement.where(source.c[name] == value)
        connection = self.connection()
        stored = {tuple(row[:-1]): row[-1] for row in connection.execute(statement)}
        new = many_numbered(kind, records, stored, where, self._store.clock.now())
        if new:
            with conflicts():
                connection.execute(insert(source), [self._row(kind, item) for item in new])
            self.wrote()
        return len(new)

    def _row[T](self, kind: FactKind[T], item: Revision[T]) -> dict[str, object]:
        data = self._store.registry.encode(kind.schema, kind.version, item.record).to_bytes()
        times, instant = item.times, isinstance(item.times.event, datetime)
        return {
            **kind.columns(item.record),
            "revision": item.revision,
            "canonical": data,
            "content_hash": sha256(data).hexdigest(),
            "event_date": None if instant else times.event,
            "event_at": times.event if instant else None,
            "available_at": times.available_at,
            "availability_class": times.availability_class.value,
            "availability_rule": times.availability_rule,
            "recorded_at": times.recorded_at,
        }

    def history[T](self, kind: FactKind[T], **where: Column) -> tuple[Revision[T], ...]:
        source = table(kind.table)
        statement = select(source).order_by(*(source.c[n] for n in (*kind.key, "revision")))
        for name, value in where.items():
            statement = statement.where(source.c[name] == value)
        decode = self._store.registry.decode
        # Only append() writes these bytes, under the kind's own schema.
        return tuple(
            Revision(cast(T, decode(bytes(row.canonical))), row.revision, _times(row))
            for row in self.connection().execute(statement)
        )

    def commit(self) -> None:
        connection = self.connection()
        try:
            with conflicts():
                if self._wrote:
                    connection.execute(
                        update(STORE_VERSION).values(version=STORE_VERSION.c.version + 1)
                    )
                connection.commit()
        finally:
            self._close()

    def rollback(self) -> None:
        if self._connection is not None:
            self._connection.rollback()
        self._close()

    def _close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._connection is None:
            return
        if exc_type is None:
            self.commit()
        else:
            self.rollback()


def fact_problems(unit: PostgresUnitOfWork, kind: FactKind[Any]) -> list[str]:
    """Compare what is stored twice (P2-D07): canonical bytes against hash and typed
    columns, and the current-state table against the history. An empty list means equal."""
    connection, source = unit.connection(), table(kind.table)
    problems: list[str] = []
    newest: dict[tuple[Column, ...], tuple[int, Mapping[str, Column]]] = {}
    for row in connection.execute(
        select(source).order_by(*(source.c[n] for n in (*kind.key, "revision")))
    ):
        label = f"{kind.table} {[str(getattr(row, n)) for n in kind.key]} r{row.revision}"
        data = bytes(row.canonical)
        columns = kind.columns(unit._store.registry.decode(data))
        if sha256(data).hexdigest() != row.content_hash:
            problems.append(f"{label}: the bytes do not match their hash")
        if any(getattr(row, name) != value for name, value in columns.items()):
            problems.append(f"{label}: a typed column differs from the bytes")
        key = kind.key_of(columns)
        if row.revision != newest.get(key, (0, {}))[0] + 1:
            problems.append(f"{label}: a revision is missing")
        newest[key] = (row.revision, columns)
    current = current_table(kind.table)
    if current is not None:
        names = set(current.c.keys())
        expected = {
            key: _current_values(columns, names, revision)
            for key, (revision, columns) in newest.items()
        }
        stored = {
            tuple(getattr(row, n) for n in kind.key): row._asdict()
            for row in connection.execute(select(current))
        }
        problems += [
            f"{kind.table}_current {[str(k) for k in key]}: differs from the history"
            for key in sorted(expected.keys() | stored.keys(), key=str)
            if expected.get(key) != stored.get(key)
        ]
    return problems
