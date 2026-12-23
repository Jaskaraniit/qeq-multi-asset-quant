"""Stored daily bars as an Arrow table, schema version 1 (P2-I07; P2-D03, D05, D10).

A row is one revision of one bar. Its identity is ``(listing_id, session_date, revision)``;
the dataset, venue and year are those of the file. Prices, volume and turnover are exact:
``decimal128(38, 9)``. A value with more than nine decimals is refused, never rounded.

:func:`logical_hash` depends on what the rows say, not on their order, the file they are in,
or the library that wrote it. It leaves out the batch and ``recorded_at``, which say how a
row came here (P2-D10).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, fields
from datetime import date, datetime
from decimal import Decimal
from enum import IntEnum
from typing import Any, Final

import pyarrow as pa

from qeq.core.enums import AvailabilityClass
from qeq.core.errors import DataValidationError
from qeq.core.ids import ListingId
from qeq.core.serialization import canonical_bytes
from qeq.core.time import utc_instant
from qeq.data.model.knowledge import FactTimes, require_after_event
from qeq.data.model.stored_table import LINEAGE, StoredTable, logical_hash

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


class BarTable(StoredTable):
    """Daily bars whose rows keep the row rules."""

    __slots__ = ()
    SCHEMA = BAR_TABLE
    KIND = "bar_daily"
    VERSION = BAR_SCHEMA_VERSION
    KEY = KEY
    DAY = "session_date"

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


def canonical_row(row: StoredBar) -> bytes:
    """The canonical JSON of what a row says (ADR-0019), written by the general encoder."""
    said = {name: getattr(row, name) for name in _NAMES if name not in LINEAGE}
    said["listing_id"] = str(row.listing_id)
    said["availability_class"] = AVAILABILITY_CODES[row.availability_class]
    said["status"], said["cause"] = int(row.status), int(row.cause)
    return canonical_bytes(said)
