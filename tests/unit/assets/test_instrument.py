"""Tests for qeq.assets.instrument (P1-I10; ADR-0014)."""

from __future__ import annotations

from datetime import date
from uuid import UUID

import pytest
import synthetic_specs

from qeq.assets.instrument import (
    IdentifierScheme,
    Instrument,
    InstrumentIdentifier,
    Listing,
    register_instrument_types,
)
from qeq.core.calendar import ExchangeRef
from qeq.core.enums import AssetClass
from qeq.core.errors import DomainValidationError
from qeq.core.ids import InstrumentId, ListingId
from qeq.core.serialization import SchemaRegistry

IID = InstrumentId(UUID("019b76da-a800-705b-ba2f-68b196d243d2"))
LID = ListingId(UUID("019b76da-a801-7408-bb0e-ab1a2631a880"))
XNSE = ExchangeRef("XNSE")


def reason(info: pytest.ExceptionInfo[DomainValidationError]) -> object:
    return info.value.details["reason"]


def registry() -> SchemaRegistry:
    reg = SchemaRegistry()
    register_instrument_types(reg)
    return reg


def test_asset_classes() -> None:
    assert [a.value for a in AssetClass] == [
        "equity",
        "etf",
        "future",
        "option",
        "fx",
        "digital_asset",
    ]


def test_round_trips() -> None:
    values = [
        (
            "qeq.assets.instrument",
            Instrument(IID, AssetClass.FUTURE, "Synthetic Index Future Mar-2026"),
        ),
        (
            "qeq.assets.listing",
            Listing(
                LID,
                IID,
                XNSE,
                "SYNIDX26MAR",
                synthetic_specs.index_future(),
                date(2026, 1, 1),
                date(2026, 3, 27),
            ),
        ),
        (
            "qeq.assets.listing",
            Listing(LID, IID, XNSE, "SYNEQ", synthetic_specs.equity(), date(2026, 1, 1)),
        ),
        (
            "qeq.assets.instrument_identifier",
            InstrumentIdentifier(IID, IdentifierScheme.ISIN, "XX0000000001", date(2026, 1, 1)),
        ),
        (
            "qeq.assets.instrument_identifier",
            InstrumentIdentifier(
                IID, IdentifierScheme.TICKER, "SYN EQ", date(2026, 1, 1), date(2027, 1, 1)
            ),
        ),
    ]
    for schema, value in values:
        data = registry().encode(schema, 1, value).to_bytes()
        assert registry().decode(data) == value


def test_instrument_encoding_by_hand() -> None:
    data = (
        registry()
        .encode("qeq.assets.instrument", 1, Instrument(IID, AssetClass.FX, "Synthetic USD/INR"))
        .to_bytes()
    )
    assert data == (
        b'{"data":{"asset_class":"fx","instrument_id":"019b76da-a800-705b-ba2f-68b196d243d2",'
        b'"name":"Synthetic USD/INR"},"schema":"qeq.assets.instrument","schema_version":1}'
    )


@pytest.mark.parametrize(
    ("args", "path", "why"),
    [
        ((LID, AssetClass.EQUITY, "x"), "instrument.instrument_id", "not_instrument_id"),
        ((IID, "equity", "x"), "instrument.asset_class", "invalid_asset_class"),
        ((IID, AssetClass.EQUITY, ""), "instrument.name", "invalid_text"),
        ((IID, AssetClass.EQUITY, " x"), "instrument.name", "invalid_text"),
        ((IID, AssetClass.EQUITY, "x" * 129), "instrument.name", "invalid_text"),
        ((IID, AssetClass.EQUITY, "caf\u00e9"), "instrument.name", "invalid_text"),
        ((IID, AssetClass.EQUITY, None), "instrument.name", "invalid_text"),
    ],
)
def test_invalid_instrument(args: tuple[object, ...], path: str, why: str) -> None:
    with pytest.raises(DomainValidationError) as info:
        Instrument(*args)  # type: ignore[arg-type]
    assert (info.value.field_path, reason(info)) == (path, why)


@pytest.mark.parametrize(
    ("change", "path", "why"),
    [
        ({"listing_id": IID}, "listing.listing_id", "not_listing_id"),
        ({"instrument_id": LID}, "listing.instrument_id", "not_instrument_id"),
        ({"exchange": "XNSE"}, "listing.exchange", "not_exchange"),
        ({"symbol": ""}, "listing.symbol", "invalid_text"),
        ({"spec": None}, "listing.spec", "not_contract_spec"),
        ({"valid_from": "2026-01-01"}, "listing.valid_from", "not_date"),
        ({"valid_to": "2027-01-01"}, "listing.valid_to", "not_date"),
        ({"valid_to": date(2026, 1, 1)}, "listing.valid_to", "invalid_validity"),
    ],
)
def test_invalid_listing(change: dict[str, object], path: str, why: str) -> None:
    fields: dict[str, object] = {
        "listing_id": LID,
        "instrument_id": IID,
        "exchange": XNSE,
        "symbol": "SYNEQ",
        "spec": synthetic_specs.equity(),
        "valid_from": date(2026, 1, 1),
        "valid_to": None,
    }
    fields.update(change)
    with pytest.raises(DomainValidationError) as info:
        Listing(**fields)  # type: ignore[arg-type]
    assert (info.value.field_path, reason(info)) == (path, why)


@pytest.mark.parametrize(
    ("args", "path", "why"),
    [
        (
            (LID, IdentifierScheme.ISIN, "X", date(2026, 1, 1)),
            "identifier.instrument_id",
            "not_instrument_id",
        ),
        ((IID, "isin", "X", date(2026, 1, 1)), "identifier.scheme", "invalid_scheme"),
        ((IID, IdentifierScheme.ISIN, "", date(2026, 1, 1)), "identifier.value", "invalid_text"),
        (
            (IID, IdentifierScheme.ISIN, "X", date(2026, 1, 1), date(2025, 1, 1)),
            "identifier.valid_to",
            "invalid_validity",
        ),
    ],
)
def test_invalid_identifier(args: tuple[object, ...], path: str, why: str) -> None:
    with pytest.raises(DomainValidationError) as info:
        InstrumentIdentifier(*args)  # type: ignore[arg-type]
    assert (info.value.field_path, reason(info)) == (path, why)


def test_validity_ranges() -> None:
    listing = Listing(
        LID, IID, XNSE, "SYNEQ", synthetic_specs.equity(), date(2026, 1, 1), date(2026, 7, 1)
    )
    assert listing.is_valid_on(date(2026, 1, 1))
    assert listing.is_valid_on(date(2026, 6, 30))
    assert not listing.is_valid_on(date(2026, 7, 1))
    assert not listing.is_valid_on(date(2025, 12, 31))
    open_ended = InstrumentIdentifier(IID, IdentifierScheme.FIGI, "BBG000000001", date(2026, 1, 1))
    assert open_ended.is_valid_on(date(2099, 1, 1))
    assert not open_ended.is_valid_on(date(2025, 1, 1))


def test_encoders_reject_other_types() -> None:
    for schema in (
        "qeq.assets.instrument",
        "qeq.assets.listing",
        "qeq.assets.instrument_identifier",
    ):
        with pytest.raises(DomainValidationError) as info:
            registry().encode(schema, 1, object())
        assert reason(info) == "wrong_type"
