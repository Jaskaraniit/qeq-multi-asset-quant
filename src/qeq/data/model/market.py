"""Bar and quote observations, and field-availability metadata (P1-I12; DATA §4.5).

Each record checks only its own invariants (V02 OHLC consistency and V03 positivity
as construction invariants, DATA §7). Cross-record rules (duplicates, gaps, jumps)
belong to P2 validation. ``available_at`` is carried as data: it is present unless the
availability class is ``UNKNOWN``, and no method compares it with anything
(``tests/static/test_no_pit_logic.py``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import Final

from qeq.core.enums import AvailabilityClass
from qeq.core.ids import ListingId
from qeq.core.money import Money
from qeq.core.quantity import Price, Quantity
from qeq.core.serialization import Reader, SchemaRegistry
from qeq.data.model._common import (
    availability,
    batch_id,
    fail,
    instant,
    money_data,
    money_from,
    price_data,
    price_from,
    quantity_data,
    quantity_from,
    required,
    revision,
)

__all__ = [
    "BAR_SCHEMA",
    "FIELD_AVAILABILITY_SCHEMA",
    "QUOTE_SCHEMA",
    "AvailabilityReference",
    "BarObservation",
    "FieldAvailability",
    "FieldKind",
    "QuoteObservation",
    "register_market_types",
]

_FIELD: Final = re.compile(r"[a-z][a-z0-9_]{0,63}", re.ASCII)


def _same_terms(
    prices: dict[str, Price | None], path: str, required: tuple[str, ...] = ()
) -> Price:
    for name in required:
        if prices[name] is None:
            raise fail(f"{path}.{name}", f"{name} is a Price", "not_price")
    present = [(name, p) for name, p in prices.items() if p is not None]
    for name, value in present:
        if not isinstance(value, Price):
            raise fail(f"{path}.{name}", f"{name} is a Price", "not_price")
    first_name, first = present[0]
    for name, value in present[1:]:
        if value.currency != first.currency or value.convention is not first.convention:
            raise fail(
                f"{path}.{name}",
                f"{name} must use the currency and convention of {first_name}",
                "price_terms_mismatch",
            )
    return first


def _non_negative(value: Quantity | None, path: str) -> None:
    if value is None:
        return
    if not isinstance(value, Quantity):
        raise fail(path, "a Quantity", "not_quantity")
    if value.value < 0:
        raise fail(path, "must not be negative", "negative")


@dataclass(frozen=True, slots=True)
class BarObservation:
    """A daily bar of one listing, unadjusted, in its trading currency (DATA §4.5).

    ``allows_non_positive_prices`` must be set explicitly for instruments whose prices
    can be zero or negative (some spreads and futures); otherwise prices are positive.
    """

    listing_id: ListingId
    session_date: date
    open: Price
    high: Price
    low: Price
    close: Price
    volume: Quantity
    event_time: datetime
    available_at: datetime | None
    availability_class: AvailabilityClass
    revision: int
    batch_id: str
    turnover: Money | None = None
    vwap: Price | None = None
    open_interest: Quantity | None = None
    allows_non_positive_prices: bool = False

    def __post_init__(self) -> None:
        path = "bar"
        if not isinstance(self.listing_id, ListingId):
            raise fail(f"{path}.listing_id", "listing_id is a ListingId", "not_listing_id")
        if type(self.session_date) is not date:
            raise fail(f"{path}.session_date", "session_date is a date", "not_date")
        flag: object = self.allows_non_positive_prices
        if type(flag) is not bool:
            raise fail(f"{path}.allows_non_positive_prices", "a bool", "not_bool")
        terms = _same_terms(
            {
                "open": self.open,
                "high": self.high,
                "low": self.low,
                "close": self.close,
                "vwap": self.vwap,
            },
            path,
            ("open", "high", "low", "close"),
        )
        o, h, lo, c = self.open.value, self.high.value, self.low.value, self.close.value
        # V02: OHLC consistency.
        if lo > min(o, c):
            raise fail(
                f"{path}.low", "low must not exceed open or close (V02)", "ohlc_inconsistent"
            )
        if h < max(o, c):
            raise fail(
                f"{path}.high", "high must not be below open or close (V02)", "ohlc_inconsistent"
            )
        # V03: positivity, unless the instrument allows non-positive prices.
        if not flag:
            for name in ("open", "high", "low", "close", "vwap"):
                value: Price | None = getattr(self, name)
                if value is not None and value.value <= 0:
                    raise fail(f"{path}.{name}", f"{name} must be positive (V03)", "not_positive")
        if self.volume is None:
            raise fail(f"{path}.volume", "volume is required", "not_quantity")
        _non_negative(self.volume, f"{path}.volume")
        _non_negative(self.open_interest, f"{path}.open_interest")
        turnover: object = self.turnover
        if turnover is not None:
            if not isinstance(turnover, Money) or turnover.currency != terms.currency:
                raise fail(
                    f"{path}.turnover",
                    "turnover is Money in the price currency",
                    "turnover_mismatch",
                )
            if turnover.amount < 0:
                raise fail(f"{path}.turnover", "turnover must not be negative", "negative")
        object.__setattr__(self, "event_time", instant(self.event_time, f"{path}.event_time"))
        object.__setattr__(
            self, "available_at", availability(self.available_at, self.availability_class, path)
        )
        revision(self.revision, path)
        batch_id(self.batch_id, path)


@dataclass(frozen=True, slots=True)
class QuoteObservation:
    """A top-of-book quote. At least one side; crossed or locked quotes are a P2 check."""

    listing_id: ListingId
    event_time: datetime
    available_at: datetime | None
    availability_class: AvailabilityClass
    revision: int
    batch_id: str
    bid: Price | None = None
    ask: Price | None = None
    bid_size: Quantity | None = None
    ask_size: Quantity | None = None

    def __post_init__(self) -> None:
        path = "quote"
        if not isinstance(self.listing_id, ListingId):
            raise fail(f"{path}.listing_id", "listing_id is a ListingId", "not_listing_id")
        if self.bid is None and self.ask is None:
            raise fail(f"{path}.bid", "a quote has a bid, an ask or both", "empty_quote")
        _same_terms({"bid": self.bid, "ask": self.ask}, path)
        if self.bid is None and self.bid_size is not None:
            raise fail(f"{path}.bid_size", "a bid size needs a bid", "size_without_price")
        if self.ask is None and self.ask_size is not None:
            raise fail(f"{path}.ask_size", "an ask size needs an ask", "size_without_price")
        _non_negative(self.bid_size, f"{path}.bid_size")
        _non_negative(self.ask_size, f"{path}.ask_size")
        object.__setattr__(self, "event_time", instant(self.event_time, f"{path}.event_time"))
        object.__setattr__(
            self, "available_at", availability(self.available_at, self.availability_class, path)
        )
        revision(self.revision, path)
        batch_id(self.batch_id, path)


class FieldKind(StrEnum):
    """What kind of value a field is (BACKTESTING_SPEC §4.1)."""

    EXECUTABLE_OBSERVATION = "executable_observation"
    EX_POST_RANGE = "ex_post_range"
    EX_POST_AGGREGATE = "ex_post_aggregate"
    EX_POST_ESTIMATE = "ex_post_estimate"
    DERIVED_EX_POST_PROXY = "derived_ex_post_proxy"
    END_OF_DAY_PUBLICATION = "end_of_day_publication"


class AvailabilityReference(StrEnum):
    """The session event a field's availability is measured from."""

    SESSION_OPEN = "session_open"
    SESSION_CLOSE = "session_close"


@dataclass(frozen=True, slots=True)
class FieldAvailability:
    """Declarative metadata: field ``name`` of kind ``kind`` is available to the
    execution view at ``reference + offset`` (BT §4.1). Nothing here applies the rule."""

    name: str
    kind: FieldKind
    reference: AvailabilityReference
    offset: timedelta = timedelta(0)

    def __post_init__(self) -> None:
        name: object = self.name
        if not isinstance(name, str) or not _FIELD.fullmatch(name):
            raise fail("field.name", "a field name is a lowercase identifier", "invalid_field_name")
        if not isinstance(self.kind, FieldKind):
            raise fail("field.kind", "kind is a FieldKind member", "invalid_field_kind")
        if not isinstance(self.reference, AvailabilityReference):
            raise fail(
                "field.reference",
                "reference is an AvailabilityReference member",
                "invalid_reference",
            )
        offset: object = self.offset
        if not isinstance(offset, timedelta) or offset < timedelta(0):
            raise fail("field.offset", "offset is a non-negative timedelta", "invalid_offset")


# --------------------------------------------------------------------------- serialization

BAR_SCHEMA: Final = "qeq.data.bar_observation"
QUOTE_SCHEMA: Final = "qeq.data.quote_observation"
FIELD_AVAILABILITY_SCHEMA: Final = "qeq.data.field_availability"


def _encode_bar(obj: object) -> dict[str, object]:
    if not isinstance(obj, BarObservation):
        raise fail("value", "expected a BarObservation", "wrong_type")
    return {
        "allows_non_positive_prices": obj.allows_non_positive_prices,
        "availability_class": obj.availability_class,
        "available_at": obj.available_at,
        "batch_id": obj.batch_id,
        "close": price_data(obj.close),
        "event_time": obj.event_time,
        "high": price_data(obj.high),
        "listing_id": str(obj.listing_id),
        "low": price_data(obj.low),
        "open": price_data(obj.open),
        "open_interest": quantity_data(obj.open_interest),
        "revision": obj.revision,
        "session_date": obj.session_date,
        "turnover": money_data(obj.turnover),
        "volume": quantity_data(obj.volume),
        "vwap": price_data(obj.vwap),
    }


def _decode_bar(reader: Reader) -> BarObservation:
    f = reader.fields(
        "allows_non_positive_prices",
        "availability_class",
        "available_at",
        "batch_id",
        "close",
        "event_time",
        "high",
        "listing_id",
        "low",
        "open",
        "open_interest",
        "revision",
        "session_date",
        "turnover",
        "volume",
        "vwap",
    )
    return BarObservation(
        listing_id=ListingId.from_str(f["listing_id"].as_str()),
        session_date=f["session_date"].as_date(),
        open=required(price_from(f["open"]), "bar.open"),
        high=required(price_from(f["high"]), "bar.high"),
        low=required(price_from(f["low"]), "bar.low"),
        close=required(price_from(f["close"]), "bar.close"),
        volume=required(quantity_from(f["volume"]), "bar.volume"),
        event_time=f["event_time"].as_instant(),
        available_at=None if f["available_at"].is_null() else f["available_at"].as_instant(),
        availability_class=f["availability_class"].as_enum(AvailabilityClass),
        revision=f["revision"].as_int(),
        batch_id=f["batch_id"].as_str(),
        turnover=money_from(f["turnover"]),
        vwap=price_from(f["vwap"]),
        open_interest=quantity_from(f["open_interest"]),
        allows_non_positive_prices=f["allows_non_positive_prices"].as_bool(),
    )


def _encode_quote(obj: object) -> dict[str, object]:
    if not isinstance(obj, QuoteObservation):
        raise fail("value", "expected a QuoteObservation", "wrong_type")
    return {
        "ask": price_data(obj.ask),
        "ask_size": quantity_data(obj.ask_size),
        "availability_class": obj.availability_class,
        "available_at": obj.available_at,
        "batch_id": obj.batch_id,
        "bid": price_data(obj.bid),
        "bid_size": quantity_data(obj.bid_size),
        "event_time": obj.event_time,
        "listing_id": str(obj.listing_id),
        "revision": obj.revision,
    }


def _decode_quote(reader: Reader) -> QuoteObservation:
    f = reader.fields(
        "ask",
        "ask_size",
        "availability_class",
        "available_at",
        "batch_id",
        "bid",
        "bid_size",
        "event_time",
        "listing_id",
        "revision",
    )
    return QuoteObservation(
        listing_id=ListingId.from_str(f["listing_id"].as_str()),
        event_time=f["event_time"].as_instant(),
        available_at=None if f["available_at"].is_null() else f["available_at"].as_instant(),
        availability_class=f["availability_class"].as_enum(AvailabilityClass),
        revision=f["revision"].as_int(),
        batch_id=f["batch_id"].as_str(),
        bid=price_from(f["bid"]),
        ask=price_from(f["ask"]),
        bid_size=quantity_from(f["bid_size"]),
        ask_size=quantity_from(f["ask_size"]),
    )


def _encode_field(obj: object) -> dict[str, object]:
    if not isinstance(obj, FieldAvailability):
        raise fail("value", "expected a FieldAvailability", "wrong_type")
    # The offset is stored as whole microseconds (an int), so it is exact.
    micros = obj.offset // timedelta(microseconds=1)
    return {
        "kind": obj.kind,
        "name": obj.name,
        "offset_microseconds": micros,
        "reference": obj.reference,
    }


def _decode_field(reader: Reader) -> FieldAvailability:
    f = reader.fields("kind", "name", "offset_microseconds", "reference")
    return FieldAvailability(
        f["name"].as_str(),
        f["kind"].as_enum(FieldKind),
        f["reference"].as_enum(AvailabilityReference),
        timedelta(microseconds=f["offset_microseconds"].as_int()),
    )


def register_market_types(registry: SchemaRegistry) -> None:
    """Register the bar, quote and field-availability schemas (version 1)."""
    registry.register(BAR_SCHEMA, 1, _encode_bar, _decode_bar)
    registry.register(QUOTE_SCHEMA, 1, _encode_quote, _decode_quote)
    registry.register(FIELD_AVAILABILITY_SCHEMA, 1, _encode_field, _decode_field)
