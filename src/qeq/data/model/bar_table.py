"""Stored daily bars as an Arrow table, schema version 1 (P2-I07; P2-D03, D05, D10).

A row is one revision of one bar. Its identity is ``(listing_id, session_date, revision)``;
the dataset, venue and year are those of the file. Prices, volume and turnover are exact:
``decimal128(38, 9)``. A value with more than nine decimals is refused, never rounded.

:func:`logical_hash` depends on what the rows say, not on their order, the file they are in,
or the library that wrote it. It leaves out the batch and ``recorded_at``, which say how a
row came here (P2-D10).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, fields
from datetime import date, datetime
from decimal import Decimal
from enum import IntEnum
from hashlib import sha256
from typing import Any, Final

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from qeq.core.enums import AvailabilityClass
from qeq.core.errors import DataIntegrityError, DataValidationError
from qeq.core.ids import ListingId
from qeq.core.serialization import canonical_bytes
from qeq.core.time import utc_instant
from qeq.data.model.knowledge import FactTimes, require_after_event

__all__ = [
    "AVAILABILITY_CODES",
    "BAR_SCHEMA_VERSION",
    "BAR_TABLE",
    "KEY",
    "PRICES",
    "VALUES",
    "BarTable",
    "Cause",
    "RowStatus",
    "StoredBar",
    "logical_hash",
]

BAR_SCHEMA_VERSION: Final = 1
_NUMBER: Final = pa.decimal128(38, 9)
_INSTANT: Final = pa.timestamp("us", tz="UTC")

PRICES: Final = ("open", "high", "low", "close")
VALUES: Final = (*PRICES, "volume", "turnover", "vwap")
KEY: Final = ("listing_id", "session_date", "revision")
#: Lineage: how the row came here. Not part of what it says.
LINEAGE: Final = ("batch_id", "recorded_at")


class RowStatus(IntEnum):
    ACTIVE = 0
    #: The provider stopped serving the bar. The row has no values.
    WITHDRAWN = 1


class Cause(IntEnum):
    """Why a revision exists (P2-D06)."""

    FIRST = 0
    PROVIDER_CORRECTION = 1
    MAPPING_CORRECTION = 2
    MANUAL_CORRECTION = 3
    WITHDRAWAL = 4


AVAILABILITY_CODES: Final = {
    AvailabilityClass.OBSERVED: 0,
    AvailabilityClass.PROVIDER_REPORTED: 1,
    AvailabilityClass.MODELLED: 2,
    AvailabilityClass.UNKNOWN: 3,
}
_CLASSES: Final = {code: member for member, code in AVAILABILITY_CODES.items()}

#: Arrow schema of a curated file of daily bars.
BAR_TABLE: Final = pa.schema(
    [
        pa.field("listing_id", pa.string(), nullable=False),
        pa.field("session_date", pa.date32(), nullable=False),
        pa.field("revision", pa.int32(), nullable=False),
        pa.field("status", pa.int8(), nullable=False),
        pa.field("cause", pa.int8(), nullable=False),
        pa.field("currency", pa.string(), nullable=False),
        *(pa.field(name, _NUMBER) for name in VALUES),
        pa.field("event_time", _INSTANT, nullable=False),
        pa.field("available_at", _INSTANT),
        pa.field("availability_class", pa.int8(), nullable=False),
        pa.field("availability_rule", pa.string()),
        pa.field("quality_flags", pa.int32(), nullable=False),
        pa.field("batch_id", pa.string(), nullable=False),
        pa.field("recorded_at", _INSTANT, nullable=False),
    ],
    metadata={"qeq_schema": "bar_daily", "qeq_schema_version": str(BAR_SCHEMA_VERSION)},
)


@dataclass(frozen=True, slots=True)
class StoredBar:
    """One row as Python values, for ingestion and tests. Reads use the columns."""

    listing_id: ListingId
    session_date: date
    revision: int
    status: RowStatus
    cause: Cause
    currency: str
    open: Decimal | None
    high: Decimal | None
    low: Decimal | None
    close: Decimal | None
    volume: Decimal | None
    turnover: Decimal | None
    vwap: Decimal | None
    event_time: datetime
    available_at: datetime | None
    availability_class: AvailabilityClass
    availability_rule: str | None
    quality_flags: int
    batch_id: str
    recorded_at: datetime

    def values(self) -> tuple[Decimal | None, ...]:
        return tuple(getattr(self, name) for name in VALUES)


_NAMES: Final = tuple(f.name for f in fields(StoredBar))


def _bad(message: str, reason: str) -> DataValidationError:
    return DataValidationError(f"bar table: {message}", details={"reason": reason})


def _column(name: str, values: list[Any]) -> Any:
    kind = BAR_TABLE.field(name).type
    if name in VALUES and any(type(v) is not Decimal for v in values if v is not None):
        raise _bad(f"{name} is not a Decimal", "not_decimal")
    try:
        return pa.array(values, kind)
    except (pa.ArrowInvalid, pa.ArrowTypeError, OverflowError) as error:
        raise _bad(f"{name} does not fit {kind}: {error}", "does_not_fit") from None


class BarTable:
    """An Arrow table of schema :data:`BAR_TABLE` whose rows keep the row rules."""

    __slots__ = ("arrow",)

    def __init__(self, arrow: Any) -> None:
        if not arrow.schema.equals(BAR_TABLE):
            raise DataIntegrityError(
                "a bar table has other columns than schema version 1",
                details={"reason": "other_schema"},
            )
        self.arrow = arrow.combine_chunks()

    @classmethod
    def from_rows(cls, rows: Iterable[StoredBar]) -> BarTable:
        """Build a table; refuses values that do not fit and rows that break a rule."""
        held = list(rows)
        for row in held:
            _check_row(row)
        columns = {name: [getattr(row, name) for row in held] for name in _NAMES}
        columns["listing_id"] = [str(value) for value in columns["listing_id"]]
        columns["availability_class"] = [
            AVAILABILITY_CODES[value] for value in columns["availability_class"]
        ]
        for name in ("status", "cause"):
            columns[name] = [int(value) for value in columns[name]]
        arrays = [_column(name, columns[name]) for name in BAR_TABLE.names]
        return cls(pa.Table.from_arrays(arrays, schema=BAR_TABLE))

    @classmethod
    def concat(cls, tables: Sequence[BarTable]) -> BarTable:
        if not tables:
            return cls(BAR_TABLE.empty_table())
        return cls(pa.concat_tables([t.arrow for t in tables]))

    def __len__(self) -> int:
        return int(self.arrow.num_rows)

    def sorted(self) -> BarTable:
        """The same rows in key order."""
        return BarTable(self.arrow.sort_by([(name, "ascending") for name in KEY]))

    def on_days(self, days: Iterable[date]) -> BarTable:
        """The rows of these session dates."""
        wanted = pa.array(sorted(days), pa.date32())
        return BarTable(self.arrow.filter(pc.is_in(self.arrow["session_date"], wanted)))

    def between(self, first: date, last: date) -> BarTable:
        """The rows from ``first`` to ``last``, both included."""
        day = self.arrow["session_date"]
        return BarTable(
            self.arrow.filter(pc.and_(pc.greater_equal(day, first), pc.less_equal(day, last)))
        )

    def rows(self) -> list[StoredBar]:
        found = []
        for item in self.arrow.to_pylist():
            item["listing_id"] = ListingId.from_str(item["listing_id"])
            item["status"] = RowStatus(item["status"])
            item["cause"] = Cause(item["cause"])
            item["availability_class"] = _CLASSES[item["availability_class"]]
            for name in ("event_time", "available_at", "recorded_at"):
                if item[name] is not None:
                    item[name] = utc_instant(item[name])
            found.append(StoredBar(**item))
        return found

    def require_unique(self) -> BarTable:
        """Raise if a row identity occurs twice. Never picks one of them (P2-D05)."""
        if _surely_unique(self.arrow):
            return self
        counts = self.arrow.group_by(list(KEY)).aggregate([([], "count_all")])
        repeated = counts.filter(pc.greater(counts["count_all"], 1))
        if repeated.num_rows:
            first = repeated.sort_by([(name, "ascending") for name in KEY]).slice(0, 1).to_pylist()
            raise DataIntegrityError(
                f"{repeated.num_rows} row identities are stored more than once",
                details={
                    "reason": "duplicate_row",
                    "listing_id": first[0]["listing_id"],
                    "day": first[0]["session_date"].isoformat(),
                    "revision": first[0]["revision"],
                },
            )
        return self


def _surely_unique(arrow: Any) -> bool:
    """Whether every row identity, packed into one integer, occurs once. ``False`` also if
    the numbers do not fit; then the columns themselves are compared."""
    if not arrow.num_rows:
        return True
    codes = arrow["listing_id"].combine_chunks().dictionary_encode()
    if isinstance(codes, pa.ChunkedArray):
        codes = codes.combine_chunks()
    parts = [
        codes.indices.to_numpy(zero_copy_only=False).astype(np.int64),
        arrow["session_date"].cast(pa.int32()).to_numpy().astype(np.int64),
        arrow["revision"].to_numpy().astype(np.int64),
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


def _check_row(row: StoredBar) -> None:
    needed = (*PRICES, "volume")
    if row.status is RowStatus.WITHDRAWN:
        if any(value is not None for value in row.values()) or row.cause is not Cause.WITHDRAWAL:
            raise _bad("a withdrawn row has no values", "withdrawn_values")
    elif any(getattr(row, name) is None for name in needed) or row.cause is Cause.WITHDRAWAL:
        raise _bad("an active row has open, high, low, close and volume", "missing_values")
    if row.revision < 0 or (row.revision == 0) != (row.cause is Cause.FIRST):
        raise _bad("revision 0 is the first one, and only that", "revision_cause")
    require_after_event(
        FactTimes(
            row.event_time,
            row.available_at,
            row.availability_class,
            row.availability_rule,
            row.recorded_at,
        )
    )


def _instant_text(value: datetime | None) -> str:
    if value is None:
        return "null"
    return f'"{value:%Y-%m-%dT%H:%M:%S}.{value.microsecond:06d}Z"'


def _text(value: object) -> str:
    return "null" if value is None else f'"{value}"'


def canonical_row(row: StoredBar) -> bytes:
    """The canonical JSON of what a row says (ADR-0019), written by the general encoder."""
    said = {name: getattr(row, name) for name in _NAMES if name not in LINEAGE}
    said["listing_id"] = str(row.listing_id)
    said["availability_class"] = AVAILABILITY_CODES[row.availability_class]
    said["status"], said["cause"] = int(row.status), int(row.cause)
    return canonical_bytes(said)


def logical_hash(table: BarTable) -> str:
    """SHA-256 over the canonical rows in key order, each ended by a newline.

    The bytes are those of :func:`canonical_row`; a test compares the two. They are written
    here directly because a snapshot hashes millions of rows.
    """
    digest = sha256()
    names = [name for name in sorted(BAR_TABLE.names) if name not in LINEAGE]
    ordered = table.sorted().arrow.select(names)
    for batch in ordered.to_batches(max_chunksize=50_000):
        columns = []
        for name in names:
            values = batch.column(name).to_pylist()
            kind = BAR_TABLE.field(name).type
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
