"""What every table in a curated file has in common (P2-I07, P2-I15; P2-D05, P2-D10)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date, datetime
from hashlib import sha256
from typing import Any, ClassVar, Final, Self

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from qeq.core.errors import DataIntegrityError

__all__ = ["LINEAGE", "StoredTable", "logical_hash"]

#: Lineage: how the row came here. Not part of what it says.
LINEAGE: Final = ("batch_id", "recorded_at")


class StoredTable:
    """An Arrow table of one fixed schema. A row is one revision of one observation."""

    __slots__ = ("arrow",)

    SCHEMA: ClassVar[Any]
    #: Name of the folder that holds its files.
    KIND: ClassVar[str]
    VERSION: ClassVar[int]
    #: The identity of a row: what it is about, its day and its revision.
    KEY: ClassVar[tuple[str, str, str]]
    DAY: ClassVar[str]

    def __init__(self, arrow: Any) -> None:
        if not arrow.schema.equals(self.SCHEMA):
            raise DataIntegrityError(
                f"a table of {self.KIND} has other columns than schema version {self.VERSION}",
                details={"reason": "other_schema"},
            )
        self.arrow = arrow.combine_chunks()

    @classmethod
    def concat(cls, tables: Sequence[Self]) -> Self:
        if not tables:
            return cls(cls.SCHEMA.empty_table())
        return cls(pa.concat_tables([t.arrow for t in tables]))

    def __len__(self) -> int:
        return int(self.arrow.num_rows)

    def sorted(self) -> Self:
        """The same rows in key order."""
        return type(self)(self.arrow.sort_by([(name, "ascending") for name in self.KEY]))

    def on_days(self, days: Iterable[date]) -> Self:
        """The rows of these days."""
        wanted = pa.array(sorted(days), pa.date32())
        return type(self)(self.arrow.filter(pc.is_in(self.arrow[self.DAY], wanted)))

    def between(self, first: date, last: date) -> Self:
        """The rows from ``first`` to ``last``, both included."""
        day = self.arrow[self.DAY]
        return type(self)(
            self.arrow.filter(pc.and_(pc.greater_equal(day, first), pc.less_equal(day, last)))
        )

    def require_unique(self) -> Self:
        """Raise if a row identity occurs twice. Never picks one of them (P2-D05)."""
        if _surely_unique(self.arrow, self.KEY):
            return self
        order = [(name, "ascending") for name in self.KEY]
        counts = self.arrow.group_by(list(self.KEY)).aggregate([([], "count_all")])
        repeated = counts.filter(pc.greater(counts["count_all"], 1))
        if repeated.num_rows:
            subject, day, revision = self.KEY
            first = repeated.sort_by(order).slice(0, 1).to_pylist()[0]
            raise DataIntegrityError(
                f"{repeated.num_rows} row identities are stored more than once",
                details={
                    "reason": "duplicate_row",
                    subject: first[subject],
                    "day": first[day].isoformat(),
                    "revision": first[revision],
                },
            )
        return self


def _surely_unique(arrow: Any, key: tuple[str, str, str]) -> bool:
    """Whether every row identity, packed into one integer, occurs once. ``False`` also if
    the numbers do not fit; then the columns themselves are compared."""
    if not arrow.num_rows:
        return True
    subject, day, revision = key
    codes = arrow[subject].combine_chunks().dictionary_encode()
    if isinstance(codes, pa.ChunkedArray):
        codes = codes.combine_chunks()
    parts = [
        codes.indices.to_numpy(zero_copy_only=False).astype(np.int64),
        arrow[day].cast(pa.int32()).to_numpy().astype(np.int64),
        arrow[revision].to_numpy().astype(np.int64),
    ]
    packed, size = np.zeros(arrow.num_rows, np.int64), 1
    for part in parts:
        low, high = int(part.min()), int(part.max())
        size *= high - low + 1
        if size >= 2**63:
            return False
        packed = packed * (high - low + 1) + (part - low)
    packed.sort()
    return bool((packed[1:] != packed[:-1]).all())


def _instant_text(value: datetime | None) -> str:
    if value is None:
        return "null"
    return f'"{value:%Y-%m-%dT%H:%M:%S}.{value.microsecond:06d}Z"'


def _text(value: object) -> str:
    return "null" if value is None else f'"{value}"'


def logical_hash(table: StoredTable) -> str:
    """SHA-256 over the canonical rows in key order, each ended by a newline.

    The bytes are those of the general encoder (ADR-0019); a test compares the two. They are
    written here directly because a snapshot hashes millions of rows.
    """
    digest, schema = sha256(), table.SCHEMA
    names = [name for name in sorted(schema.names) if name not in LINEAGE]
    ordered = table.sorted().arrow.select(names)
    for batch in ordered.to_batches(max_chunksize=50_000):
        columns = []
        for name in names:
            values = batch.column(name).to_pylist()
            kind = schema.field(name).type
            if pa.types.is_timestamp(kind):
                texts = [_instant_text(v) for v in values]
            elif pa.types.is_integer(kind):
                texts = [str(v) for v in values]
            else:  # decimals, dates and IDs: their text needs no escaping
                texts = [_text(v) for v in values]
            columns.append([f'"{name}":{text}' for text in texts])
        lines = ["{" + ",".join(parts) + "}\n" for parts in zip(*columns, strict=True)]
        digest.update("".join(lines).encode("utf-8"))
    return digest.hexdigest()
