"""Append-only facts with history (P2-I03; P2-D04, P2-D05, P2-D07).

A :class:`FactKind` describes one kind of reference record: its table, its schema, the typed
columns derived from it, its key, and what its validity ranges may not share. A
:class:`FactStore` keeps every revision of every record as canonical bytes (ADR-0019) next
to its three times. There are two stores, one in memory and one in PostgreSQL; the rules
below are the same code for both, and PostgreSQL enforces them a second time.

Rules on writing:

* Nothing is changed or deleted. A write under an existing key is a new revision.
* Ranges that share an *exclusive* value may not overlap: one ticker of one venue has one
  owner on each day. This holds for the latest revisions, and also for the revisions that
  were known at every earlier moment.
* The store sets ``recorded_at`` from its own clock.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from itertools import pairwise
from typing import Any, Protocol
from uuid import UUID

from qeq.core.enums import AvailabilityClass
from qeq.core.errors import ConflictError, DomainValidationError
from qeq.data.model.knowledge import FactTimes
from qeq.data.pit.selection import Revision, known_at

__all__ = [
    "Column",
    "FactKind",
    "FactStore",
    "by_key",
    "check_exclusive",
    "latest",
    "many_numbered",
    "numbered",
    "overlap",
    "put_range",
    "unknown_times",
]

type Column = UUID | str | int | bool | date | datetime | None

#: The columns of a validity range: from the first day, up to but not including the last.
VALID_FROM = "valid_from"
VALID_TO = "valid_to"


@dataclass(frozen=True, slots=True)
class FactKind[T]:
    """One kind of reference record."""

    table: str
    schema: str
    version: int
    record_type: type[T]
    columns: Callable[[T], Mapping[str, Column]]
    key: tuple[str, ...]
    #: Two different records with equal values here may not have overlapping ranges.
    exclusive: tuple[str, ...] = ()
    #: For records with a validity range: the same record without an end.
    without_end: Callable[[T], T] | None = None

    def check_type(self, record: object) -> T:
        if not isinstance(record, self.record_type):
            raise DomainValidationError(
                "record",
                f"expected a {self.record_type.__name__}",
                details={"reason": "wrong_type"},
            )
        return record

    def one_key(self, records: Sequence[T]) -> Mapping[str, Column]:
        """The columns of the last record, after checking that all have the same key."""
        found = [self.columns(self.check_type(record)) for record in records]
        if len({self.key_of(columns) for columns in found}) != 1:
            raise ValueError("append_all takes revisions of one record")
        return found[-1]

    def key_of(self, columns: Mapping[str, Column]) -> tuple[Column, ...]:
        return tuple(columns[name] for name in self.key)


class FactStore(Protocol):
    """One transaction's view of the stored facts."""

    def append[T](self, kind: FactKind[T], record: T, times: FactTimes | None = None) -> int:
        """Store a new revision and return its number (1, 2 ...). Without ``times`` the
        availability is ``unknown``. ``ConflictError`` if a range would overlap."""
        ...

    def append_all[T](
        self, kind: FactKind[T], revisions: Sequence[tuple[T, FactTimes | None]]
    ) -> tuple[int, ...]:
        """Store several revisions of **one** record. Overlaps are checked once, after the
        last: an open range that the next revision closes is no conflict by itself."""
        ...

    def append_many[T](
        self,
        kind: FactKind[T],
        records: Sequence[Sequence[tuple[T, FactTimes | None]]],
        **where: Column,
    ) -> int:
        """Store the new revisions of many different records at once and return how many
        revisions were stored. ``where`` holds column values that all of them share. Not
        for kinds whose ranges may not overlap."""
        ...

    def history[T](self, kind: FactKind[T], **where: Column) -> tuple[Revision[T], ...]:
        """Every revision whose columns equal ``where``, ordered by key and revision."""
        ...


def many_numbered[T](
    kind: FactKind[T],
    records: Sequence[Sequence[tuple[T, FactTimes | None]]],
    stored: Mapping[tuple[Column, ...], int],
    where: Mapping[str, Column],
    now: datetime,
) -> list[Revision[T]]:
    """The new revisions for ``append_many``. ``stored`` has each key's last revision."""
    if kind.exclusive:
        raise ValueError(f"{kind.table} needs its overlaps checked; use append_all")
    new: dict[tuple[Column, ...], tuple[Revision[T], ...]] = {}
    for revisions in records:
        columns = kind.one_key([record for record, _ in revisions])
        key = kind.key_of(columns)
        if key in new or any(columns[name] != value for name, value in where.items()):
            raise ValueError("append_many takes each record once, all with the shared values")
        new[key] = numbered(kind, revisions, 1 + stored.get(key, 0), now)
    return [item for group in new.values() for item in group]


def unknown_times(columns: Mapping[str, Column], now: datetime) -> FactTimes:
    """Times for a record that came without any (the Phase 1 repository methods)."""
    start = columns.get(VALID_FROM)
    event = start if type(start) is date else now
    return FactTimes(event, None, AvailabilityClass.UNKNOWN, None, now)


def numbered[T](
    kind: FactKind[T],
    revisions: Sequence[tuple[T, FactTimes | None]],
    first: int,
    now: datetime,
) -> tuple[Revision[T], ...]:
    """The new revisions of one record, numbered from ``first`` and recorded ``now``."""
    return tuple(
        Revision(
            record,
            first + offset,
            unknown_times(kind.columns(record), now)
            if times is None
            else replace(times, recorded_at=now),
        )
        for offset, (record, times) in enumerate(revisions)
    )


def by_key[T](
    kind: FactKind[T], revisions: Sequence[Revision[T]]
) -> dict[tuple[Column, ...], list[Revision[T]]]:
    """Revisions grouped by record."""
    grouped: dict[tuple[Column, ...], list[Revision[T]]] = {}
    for item in revisions:
        grouped.setdefault(kind.key_of(kind.columns(item.record)), []).append(item)
    return grouped


def latest[T](kind: FactKind[T], revisions: Sequence[Revision[T]]) -> tuple[Revision[T], ...]:
    """The newest revision of each record."""
    return tuple(max(group, key=lambda r: r.revision) for group in by_key(kind, revisions).values())


def overlap(a_from: date, a_to: date | None, b_from: date, b_to: date | None) -> bool:
    """Whether two half-open ranges share a day; ``None`` means no end."""
    return (b_to is None or a_from < b_to) and (a_to is None or b_from < a_to)


def _range(kind: FactKind[Any], record: object) -> tuple[date, date | None]:
    columns = kind.columns(record)
    start, end = columns[VALID_FROM], columns[VALID_TO]
    if type(start) is not date or not (end is None or type(end) is date):
        raise TypeError(f"{kind.table} has no validity range")
    return start, end


def _first_overlap(kind: FactKind[Any], current: Sequence[Revision[Any]]) -> bool:
    ranges = sorted((_range(kind, r.record) for r in current), key=lambda r: r[0])
    return any(overlap(*first, *second) for first, second in pairwise(ranges))


def check_exclusive[T](kind: FactKind[T], revisions: Sequence[Revision[T]]) -> None:
    """Raise ``ConflictError`` if records that share an exclusive value overlap, now or at
    any earlier knowledge time. ``revisions`` are all those with one exclusive value."""
    moments = {r.times.available_at for r in revisions if r.times.available_at is not None}
    views = [("now", latest(kind, revisions))]
    for moment in sorted(moments):
        known = [known_at(group, moment) for group in by_key(kind, revisions).values()]
        views.append((moment.isoformat(), tuple(r for r in known if r is not None)))
    for label, view in views:
        if _first_overlap(kind, view):
            shared = kind.columns(revisions[0].record)
            raise ConflictError(
                f"overlapping ranges in {kind.table}",
                details={"known_at": label} | {n: str(shared[n]) for n in kind.exclusive},
            )


def put_range[T](
    store: FactStore, kind: FactKind[T], record: T, *, start: FactTimes, end: FactTimes | None
) -> tuple[int, ...]:
    """Store a range so that its end is not known before it was public (P2-D04).

    A closed range becomes two revisions: first without an end, known at ``start``, then
    with it, known at ``end``. An open range is one revision.
    """
    if kind.without_end is None:
        raise TypeError(f"{kind.table} has no validity range")
    closed = kind.columns(kind.check_type(record))[VALID_TO] is not None
    if closed != (end is not None):
        raise DomainValidationError(
            "end", "give the times of the end exactly for a closed range", details={"reason": "end"}
        )
    if end is None:
        return (store.append(kind, record, start),)
    return store.append_all(kind, ((kind.without_end(record), start), (record, end)))
