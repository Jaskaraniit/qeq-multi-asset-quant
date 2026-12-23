"""Stored definitions of fixings and rate series (P2-I15)."""

from __future__ import annotations

from typing import Final

from qeq.core.errors import ConflictError, NotFoundError
from qeq.data.facts import FactKind, FactStore
from qeq.data.model.rates import SERIES_SCHEMA, SeriesDefinition

__all__ = ["SERIES_KINDS", "SeriesCatalog"]

SERIES: Final = FactKind[SeriesDefinition](
    table="series",
    schema=SERIES_SCHEMA,
    version=1,
    record_type=SeriesDefinition,
    columns=lambda r: {
        "series_id": r.series_id,
        "version": r.version,
        "dataset_id": r.dataset_id,
        "kind": r.kind.value,
    },
    key=("series_id", "version"),
)
SERIES_KINDS: Final = (SERIES,)
#: What the stored numbers mean. A change of one of these is another series.
_MEANING: Final = (
    "dataset_id",
    "kind",
    "unit",
    "base",
    "quote",
    "currency",
    "day_count",
    "compounded",
    "tenor_days",
)


class SeriesCatalog:
    def __init__(self, store: FactStore) -> None:
        self._store = store

    def define(self, series: SeriesDefinition) -> None:
        """Store the next version. The meaning of the numbers cannot change with it."""
        SERIES.check_type(series)
        known = [r.record for r in self._store.history(SERIES, series_id=series.series_id)]
        if series.version != len(known) + 1:
            raise ConflictError(
                f"the next version of {series.series_id} is {len(known) + 1}",
                details={"reason": "version_order"},
            )
        changed = [n for n in _MEANING if known and getattr(known[-1], n) != getattr(series, n)]
        if changed:
            raise ConflictError(
                f"{series.series_id}: {changed[0]} cannot change; define another series",
                details={"reason": "other_meaning", "field": changed[0]},
            )
        self._store.append(SERIES, series)

    def get(self, series_id: str) -> SeriesDefinition:
        """The newest version; ``NotFoundError`` if there is none."""
        found = [r.record for r in self._store.history(SERIES, series_id=series_id)]
        if not found:
            raise NotFoundError(f"no series {series_id}", details={"series_id": series_id})
        return max(found, key=lambda s: s.version)

    def of_dataset(self, dataset_id: str) -> tuple[SeriesDefinition, ...]:
        """The newest version of each series of a dataset."""
        names = {r.record.series_id for r in self._store.history(SERIES, dataset_id=dataset_id)}
        return tuple(self.get(name) for name in sorted(names))
