"""FX fixings and interest-rate series (P2-I15; P2-D02, P2-D21, DATA §10).

A :class:`SeriesDefinition` says what the numbers of a series are; without it a number means
nothing. An observation is one published value for one day. It is stored exactly as published:
a yield of 7.12 per cent stays 7.12, and its unit says ``percent``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, fields
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Final
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pyarrow as pa
import pyarrow.compute as pc

from qeq.core.enums import AvailabilityClass
from qeq.core.errors import DataValidationError
from qeq.core.serialization import SchemaRegistry
from qeq.core.time import utc_instant
from qeq.data.model._codec import register_record
from qeq.data.model._common import fail
from qeq.data.model.bar_table import AVAILABILITY_CODES, Cause, RowStatus
from qeq.data.model.knowledge import FactTimes, require_after_event
from qeq.data.model.reference import slug
from qeq.data.model.stored_table import StoredTable

__all__ = [
    "NO_VENUE",
    "SERIES_SCHEMA",
    "DayCount",
    "SeriesDefinition",
    "SeriesKind",
    "SeriesUnit",
    "StoredValue",
    "ValueTable",
    "register_series_types",
]

#: ISO 10383 code for "no market": fixings and rates belong to no venue.
NO_VENUE: Final = "XXXX"


class SeriesKind(StrEnum):
    FX_FIXING = "fx_fixing"
    INTEREST_RATE = "interest_rate"


class SeriesUnit(StrEnum):
    #: Units of the quote currency for one unit of the base currency.
    QUOTE_PER_BASE = "quote_per_base"
    #: 7.12 means 7.12 per cent a year.
    PERCENT = "percent"
    #: 0.0712 means 7.12 per cent a year.
    FRACTION = "fraction"


class DayCount(StrEnum):
    ACT_360 = "act_360"
    ACT_365 = "act_365"


_CODE: Final = re.compile(r"[A-Z]{3}", re.ASCII)
_CLOCK: Final = re.compile(r"([01]\d|2[0-3]):[0-5]\d", re.ASCII)


@dataclass(frozen=True, slots=True)
class SeriesDefinition:
    """One version of what a series is. Clock times are those of ``zone``."""

    series_id: str
    version: int
    dataset_id: str
    kind: SeriesKind
    unit: SeriesUnit
    #: Fixing: one unit of ``base`` costs ``value`` units of ``quote``.
    base: str | None
    quote: str | None
    #: Rate: the currency, day count, whether the yield is compounded, and the term.
    currency: str | None
    day_count: DayCount | None
    compounded: bool | None
    tenor_days: int | None
    zone: str
    #: When the value is fixed on its day.
    fixed_at: str
    #: When it is published, and how many days after; ``None`` if no document says so.
    published_at: str | None
    published_days_after: int
    #: Who publishes it, and the document that describes it.
    source: str

    def __post_init__(self) -> None:
        path = "series"
        slug(self.series_id, f"{path}.series_id")
        slug(self.dataset_id, f"{path}.dataset_id")
        if type(self.version) is not int or self.version < 1:
            raise fail(f"{path}.version", "an int of at least 1", "invalid_version")
        kind: object = self.kind
        unit: object = self.unit
        if not (isinstance(kind, SeriesKind) and isinstance(unit, SeriesUnit)):
            raise fail(f"{path}.kind", "a SeriesKind and a SeriesUnit", "invalid_kind")
        fixing = (self.base, self.quote)
        rate = (self.currency, self.day_count, self.compounded, self.tenor_days)
        is_fixing = self.kind is SeriesKind.FX_FIXING
        needed, others = (fixing, rate) if is_fixing else (rate, fixing)
        if any(v is None for v in needed) or any(v is not None for v in others):
            raise fail(f"{path}.kind", f"exactly the terms of a {self.kind.value}", "terms")
        if is_fixing != (self.unit is SeriesUnit.QUOTE_PER_BASE):
            raise fail(f"{path}.unit", f"a unit of a {self.kind.value}", "invalid_unit")
        for code in (self.base, self.quote, self.currency):
            if code is not None and not _CODE.fullmatch(code):
                raise fail(f"{path}.currency", "a code of three letters", "invalid_currency")
        if is_fixing and self.base == self.quote:
            raise fail(f"{path}.quote", "base and quote differ", "same_currency")
        if not is_fixing:
            if not isinstance(self.day_count, DayCount) or type(self.compounded) is not bool:
                raise fail(f"{path}.day_count", "a DayCount and a bool", "invalid_day_count")
            if type(self.tenor_days) is not int or self.tenor_days < 1:
                raise fail(f"{path}.tenor_days", "an int of at least 1", "invalid_tenor")
        try:
            ZoneInfo(self.zone)
        except (ZoneInfoNotFoundError, ValueError, TypeError):
            raise fail(f"{path}.zone", "an IANA time zone", "invalid_zone") from None
        for clock in (self.fixed_at, self.published_at):
            if clock is not None and not _CLOCK.fullmatch(clock):
                raise fail(f"{path}.fixed_at", "a clock time such as 13:30", "invalid_clock")
        days: object = self.published_days_after
        if type(days) is not int or not 0 <= days <= 31 or (days and self.published_at is None):
            raise fail(f"{path}.published_days_after", "from 0 to 31", "invalid_days")
        if self.published_at is not None and (days, self.published_at) < (0, self.fixed_at):
            raise fail(f"{path}.published_at", "not before the fixing", "published_before")
        if not self.source.strip():
            raise fail(f"{path}.source", "who publishes the series", "no_source")


@dataclass(frozen=True, slots=True)
class StoredValue:
    """One revision of one observation."""

    series_id: str
    day: date
    revision: int
    status: RowStatus
    cause: Cause
    value: Decimal | None
    event_time: datetime
    available_at: datetime | None
    availability_class: AvailabilityClass
    availability_rule: str | None
    quality_flags: int
    batch_id: str
    recorded_at: datetime


_INSTANT: Final = pa.timestamp("us", tz="UTC")
_CLASSES: Final = {code: member for member, code in AVAILABILITY_CODES.items()}
_NAMES: Final = tuple(f.name for f in fields(StoredValue))


def _bad(message: str, reason: str) -> DataValidationError:
    return DataValidationError(f"value table: {message}", details={"reason": reason})


class ValueTable(StoredTable):
    """Observations of series. Twelve decimals, because a currency can be worth little."""

    __slots__ = ()
    SCHEMA = pa.schema(
        [
            pa.field("series_id", pa.string(), nullable=False),
            pa.field("day", pa.date32(), nullable=False),
            pa.field("revision", pa.int32(), nullable=False),
            pa.field("status", pa.int8(), nullable=False),
            pa.field("cause", pa.int8(), nullable=False),
            pa.field("value", pa.decimal128(38, 12)),
            pa.field("event_time", _INSTANT, nullable=False),
            pa.field("available_at", _INSTANT),
            pa.field("availability_class", pa.int8(), nullable=False),
            pa.field("availability_rule", pa.string()),
            pa.field("quality_flags", pa.int32(), nullable=False),
            pa.field("batch_id", pa.string(), nullable=False),
            pa.field("recorded_at", _INSTANT, nullable=False),
        ],
        metadata={"qeq_schema": "observation", "qeq_schema_version": "1"},
    )
    KIND = "observation"
    VERSION = 1
    KEY = ("series_id", "day", "revision")
    DAY = "day"

    @classmethod
    def from_rows(cls, rows: Iterable[StoredValue]) -> ValueTable:
        held = list(rows)
        for row in held:
            _check(row)
        columns = {name: [getattr(row, name) for row in held] for name in _NAMES}
        columns["availability_class"] = [
            AVAILABILITY_CODES[value] for value in columns["availability_class"]
        ]
        for name in ("status", "cause"):
            columns[name] = [int(value) for value in columns[name]]
        try:
            arrays = [pa.array(columns[f.name], f.type) for f in cls.SCHEMA]
        except (pa.ArrowInvalid, pa.ArrowTypeError, OverflowError) as error:
            raise _bad(f"a value does not fit: {error}", "does_not_fit") from None
        return cls(pa.Table.from_arrays(arrays, schema=cls.SCHEMA))

    def of_series(self, series_id: str) -> ValueTable:
        return ValueTable(self.arrow.filter(pc.equal(self.arrow["series_id"], series_id)))

    def rows(self) -> list[StoredValue]:
        found = []
        for item in self.arrow.to_pylist():
            item["status"], item["cause"] = RowStatus(item["status"]), Cause(item["cause"])
            item["availability_class"] = _CLASSES[item["availability_class"]]
            for name in ("event_time", "available_at", "recorded_at"):
                if item[name] is not None:
                    item[name] = utc_instant(item[name])
            found.append(StoredValue(**item))
        return found


def _check(row: StoredValue) -> None:
    value: object = row.value
    if value is not None and type(value) is not Decimal:
        raise _bad("a value is a Decimal", "not_decimal")
    withdrawn = row.status is RowStatus.WITHDRAWN
    if withdrawn != (value is None) or withdrawn != (row.cause is Cause.WITHDRAWAL):
        raise _bad("a withdrawn row, and only that, has no value", "withdrawn_value")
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


SERIES_SCHEMA: Final = "qeq.data.series"


def register_series_types(registry: SchemaRegistry) -> None:
    register_record(registry, SERIES_SCHEMA, 1, SeriesDefinition)
