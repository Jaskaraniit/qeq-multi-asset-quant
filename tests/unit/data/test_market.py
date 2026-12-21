"""Tests for qeq.data.model.market (P1-I12; DATA §4.5, §5.2.1, §7 V02/V03; BT §4.1)."""

from __future__ import annotations

import dataclasses
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from qeq.core.enums import AvailabilityClass
from qeq.core.errors import DomainValidationError
from qeq.core.ids import ListingId
from qeq.core.money import INR, USD, Money
from qeq.core.quantity import Price, PriceConvention, Quantity, QuantityUnit
from qeq.core.serialization import SchemaRegistry
from qeq.data.model.market import (
    AvailabilityReference,
    BarObservation,
    FieldAvailability,
    FieldKind,
    QuoteObservation,
    register_market_types,
)

LID = ListingId(UUID("019b76da-a801-7408-bb0e-ab1a2631a880"))
CLOSE = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
AVAILABLE = CLOSE + timedelta(minutes=30)


def px(
    value: str, currency: object = INR, convention: PriceConvention = PriceConvention.PER_UNIT
) -> Price:
    return Price(value, currency, convention)  # type: ignore[arg-type]


def bar(**changes: object) -> BarObservation:
    base = BarObservation(
        listing_id=LID,
        session_date=date(2026, 12, 18),
        open=px("100.00"),
        high=px("105.50"),
        low=px("99.25"),
        close=px("104.00"),
        volume=Quantity(120000, QuantityUnit.SHARES),
        event_time=CLOSE,
        available_at=AVAILABLE,
        availability_class=AvailabilityClass.MODELLED,
        revision=0,
        batch_id="batch-2026-12-18",
    )
    return dataclasses.replace(base, **changes)  # type: ignore[arg-type]


def reason(info: pytest.ExceptionInfo[DomainValidationError]) -> object:
    return info.value.details["reason"]


def test_a_valid_bar() -> None:
    b = bar(
        turnover=Money("12345678.90", INR),
        vwap=px("102.10"),
        open_interest=Quantity(0, QuantityUnit.CONTRACTS),
    )
    assert b.close.value == Decimal("104.00")
    ist = timezone(timedelta(hours=5, minutes=30))
    assert bar(event_time=datetime(2026, 12, 18, 15, 30, tzinfo=ist)).event_time == CLOSE
    assert bar(high=px("104.00"), low=px("100.00")).low.value == Decimal(
        "100.00"
    )  # high = close, low = open


@pytest.mark.parametrize(
    ("changes", "path", "why"),
    [
        ({"low": px("100.50")}, "bar.low", "ohlc_inconsistent"),  # low above open
        ({"low": px("104.50"), "high": px("110")}, "bar.low", "ohlc_inconsistent"),
        ({"high": px("103.00")}, "bar.high", "ohlc_inconsistent"),  # high below close
        ({"high": px("99.00"), "low": px("98")}, "bar.high", "ohlc_inconsistent"),
        ({"open": px("0"), "low": px("0")}, "bar.open", "not_positive"),
        ({"open": px("-1"), "low": px("-1")}, "bar.open", "not_positive"),
        ({"vwap": px("0")}, "bar.vwap", "not_positive"),
        ({"close": px("104.00", USD)}, "bar.close", "price_terms_mismatch"),
        (
            {"high": px("105.50", INR, PriceConvention.INDEX_POINTS)},
            "bar.high",
            "price_terms_mismatch",
        ),
        ({"open": None}, "bar.open", "not_price"),
        ({"open": Decimal(100)}, "bar.open", "not_price"),
        ({"volume": Quantity(-1, QuantityUnit.SHARES)}, "bar.volume", "negative"),
        ({"volume": None}, "bar.volume", "not_quantity"),
        ({"volume": Decimal(5)}, "bar.volume", "not_quantity"),
        ({"open_interest": Quantity(-1, QuantityUnit.CONTRACTS)}, "bar.open_interest", "negative"),
        ({"turnover": Money(1, USD)}, "bar.turnover", "turnover_mismatch"),
        ({"turnover": Money(-1, INR)}, "bar.turnover", "negative"),
        ({"listing_id": "x"}, "bar.listing_id", "not_listing_id"),
        ({"session_date": CLOSE}, "bar.session_date", "not_date"),
        ({"allows_non_positive_prices": 1}, "bar.allows_non_positive_prices", "not_bool"),
        ({"event_time": "2026-12-18"}, "bar.event_time", "not_datetime"),
        ({"revision": -1}, "bar.revision", "invalid_revision"),
        ({"revision": True}, "bar.revision", "invalid_revision"),
        ({"batch_id": ""}, "bar.batch_id", "invalid_batch_id"),
        ({"batch_id": "a b"}, "bar.batch_id", "invalid_batch_id"),
    ],
)
def test_bar_invariants(changes: dict[str, object], path: str, why: str) -> None:
    with pytest.raises(DomainValidationError) as info:
        bar(**changes)
    assert (info.value.field_path, reason(info)) == (path, why)


def test_non_positive_prices_need_the_explicit_flag() -> None:
    spread = bar(
        open=px("-1.50"),
        high=px("0.25"),
        low=px("-2.00"),
        close=px("0"),
        allows_non_positive_prices=True,
    )
    assert spread.low.value == Decimal("-2.00")
    with pytest.raises(DomainValidationError):  # V02 still applies
        bar(
            open=px("-1.50"),
            high=px("-1.60"),
            low=px("-2"),
            close=px("-1.55"),
            allows_non_positive_prices=True,
        )


@pytest.mark.parametrize("cls", list(AvailabilityClass))
def test_available_at_is_present_unless_unknown(cls: AvailabilityClass) -> None:
    if cls is AvailabilityClass.UNKNOWN:
        assert bar(availability_class=cls, available_at=None).available_at is None
        with pytest.raises(DomainValidationError) as info:
            bar(availability_class=cls)
        assert reason(info) == "unexpected_available_at"
    else:
        assert bar(availability_class=cls).available_at == AVAILABLE
        with pytest.raises(DomainValidationError) as info:
            bar(availability_class=cls, available_at=None)
        assert reason(info) == "missing_available_at"


def test_available_at_is_data_not_logic() -> None:
    # An available_at before the event time is accepted: deciding visibility is P2/P5.
    early = bar(available_at=CLOSE - timedelta(days=1))
    assert early.available_at == CLOSE - timedelta(days=1)
    with pytest.raises(DomainValidationError) as info:
        bar(availability_class="modelled")
    assert reason(info) == "invalid_availability_class"
    with pytest.raises(DomainValidationError) as info:
        bar(available_at=datetime(2026, 12, 18))  # noqa: DTZ001 - naive on purpose
    assert info.value.field_path == "bar.available_at"


def quote(**changes: object) -> QuoteObservation:
    base = QuoteObservation(
        listing_id=LID,
        event_time=CLOSE,
        available_at=CLOSE,
        availability_class=AvailabilityClass.OBSERVED,
        revision=0,
        batch_id="live-1",
        bid=px("103.95"),
        ask=px("104.05"),
        bid_size=Quantity(500, QuantityUnit.SHARES),
        ask_size=Quantity(300, QuantityUnit.SHARES),
    )
    return dataclasses.replace(base, **changes)  # type: ignore[arg-type]


def test_quotes() -> None:
    assert quote().bid == px("103.95")
    assert quote(ask=None, ask_size=None).ask is None
    assert quote(bid=None, bid_size=None, ask_size=None).ask == px("104.05")
    for changes, why in (
        ({"bid": None, "ask": None, "bid_size": None, "ask_size": None}, "empty_quote"),
        ({"bid": None}, "size_without_price"),
        ({"ask": None}, "size_without_price"),
        ({"ask": px("104.05", USD)}, "price_terms_mismatch"),
        ({"bid_size": Quantity(-1, QuantityUnit.SHARES)}, "negative"),
        ({"listing_id": None}, "not_listing_id"),
        ({"availability_class": AvailabilityClass.UNKNOWN}, "unexpected_available_at"),
    ):
        with pytest.raises(DomainValidationError) as info:
            quote(**changes)
        assert reason(info) == why


def test_field_availability_declarations() -> None:
    table = [
        FieldAvailability(
            "open", FieldKind.EXECUTABLE_OBSERVATION, AvailabilityReference.SESSION_OPEN
        ),
        FieldAvailability("high", FieldKind.EX_POST_RANGE, AvailabilityReference.SESSION_CLOSE),
        FieldAvailability(
            "volume", FieldKind.EX_POST_AGGREGATE, AvailabilityReference.SESSION_CLOSE
        ),
        FieldAvailability("vwap", FieldKind.EX_POST_ESTIMATE, AvailabilityReference.SESSION_CLOSE),
        FieldAvailability(
            "open_interest",
            FieldKind.END_OF_DAY_PUBLICATION,
            AvailabilityReference.SESSION_CLOSE,
            timedelta(hours=2),
        ),
    ]
    assert table[4].offset == timedelta(hours=2)
    for args, why in (
        (
            ("Open", FieldKind.EX_POST_RANGE, AvailabilityReference.SESSION_OPEN),
            "invalid_field_name",
        ),
        (("open", "ex_post_range", AvailabilityReference.SESSION_OPEN), "invalid_field_kind"),
        (("open", FieldKind.EX_POST_RANGE, "session_open"), "invalid_reference"),
        (
            (
                "open",
                FieldKind.EX_POST_RANGE,
                AvailabilityReference.SESSION_OPEN,
                timedelta(seconds=-1),
            ),
            "invalid_offset",
        ),
        (
            ("open", FieldKind.EX_POST_RANGE, AvailabilityReference.SESSION_OPEN, 5),
            "invalid_offset",
        ),
    ):
        with pytest.raises(DomainValidationError) as info:
            FieldAvailability(*args)
        assert reason(info) == why


def test_round_trips() -> None:
    reg = SchemaRegistry()
    register_market_types(reg)
    values: list[tuple[str, object]] = [
        ("qeq.data.bar_observation", bar()),
        (
            "qeq.data.bar_observation",
            bar(
                turnover=Money("1.50", INR),
                vwap=px("102.10"),
                open_interest=Quantity(7, QuantityUnit.CONTRACTS),
                availability_class=AvailabilityClass.UNKNOWN,
                available_at=None,
            ),
        ),
        ("qeq.data.quote_observation", quote()),
        ("qeq.data.quote_observation", quote(ask=None, ask_size=None)),
        (
            "qeq.data.field_availability",
            FieldAvailability(
                "open_interest",
                FieldKind.END_OF_DAY_PUBLICATION,
                AvailabilityReference.SESSION_CLOSE,
                timedelta(hours=2),
            ),
        ),
    ]
    for schema, value in values:
        data = reg.encode(schema, 1, value).to_bytes()
        assert reg.decode(data) == value
    for schema in (
        "qeq.data.bar_observation",
        "qeq.data.quote_observation",
        "qeq.data.field_availability",
    ):
        with pytest.raises(DomainValidationError):
            reg.encode(schema, 1, object())
    broken = (
        reg.encode("qeq.data.bar_observation", 1, bar())
        .to_bytes()
        .replace(b'"open":{', b'"open":null,"x":{')
    )
    with pytest.raises(DomainValidationError):
        reg.decode(broken)
    data = reg.encode("qeq.data.bar_observation", 1, bar()).to_bytes()
    start = data.index(b'"open":{')
    end = data.index(b"}", data.index(b'"value"', start)) + 1
    with pytest.raises(DomainValidationError) as info:
        reg.decode(data[:start] + b'"open":null' + data[end:])
    assert (info.value.field_path, reason(info)) == ("bar.open", "missing_value")
