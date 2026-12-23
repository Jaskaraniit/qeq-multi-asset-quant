"""Stored facts up to a moment of recording (P2-I12; P2-D10).

Two times limit a read. ``as_of`` is the public knowledge time K and belongs to every
question. The *ceiling* belongs to a whole view: facts that QEQ recorded later do not exist
in it, so a snapshot keeps its answers when data are added.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import NoReturn

from qeq.core.errors import NotSupportedError
from qeq.core.time import utc_instant
from qeq.data.facts import Column, FactKind, FactStore
from qeq.data.model.knowledge import FactTimes
from qeq.data.pit.selection import Revision

__all__ = ["RecordedFacts"]


class RecordedFacts:
    """A read-only :class:`~qeq.data.facts.FactStore` without what came after ``ceiling``."""

    def __init__(self, store: FactStore, ceiling: datetime | None = None) -> None:
        self._store = store
        self.ceiling = None if ceiling is None else utc_instant(ceiling, field_path="ceiling")

    def history[T](self, kind: FactKind[T], **where: Column) -> tuple[Revision[T], ...]:
        found = self._store.history(kind, **where)
        if self.ceiling is None:
            return found
        limit = self.ceiling
        return tuple(r for r in found if r.times.recorded_at <= limit)

    def _refuse(self) -> NoReturn:
        raise NotSupportedError("a view of stored facts cannot be written to")

    def append[T](self, kind: FactKind[T], record: T, times: FactTimes | None = None) -> int:
        self._refuse()

    def append_all[T](
        self, kind: FactKind[T], revisions: Sequence[tuple[T, FactTimes | None]]
    ) -> tuple[int, ...]:
        self._refuse()

    def append_many[T](
        self,
        kind: FactKind[T],
        records: Sequence[Sequence[tuple[T, FactTimes | None]]],
        **where: Column,
    ) -> int:
        self._refuse()
