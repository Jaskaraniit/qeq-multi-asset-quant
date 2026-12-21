"""Instruments, listings and external identifiers (P1-I10; ADR-0014, P1-D15).

* An :class:`Instrument` has an internal, never-reused :class:`InstrumentId`, an
  :class:`~qeq.core.enums.AssetClass` and a name.
* A :class:`Listing` is the instrument on one venue under one symbol, with the
  :class:`~qeq.assets.base.ContractSpec` that applies there, valid over a date range.
* An :class:`InstrumentIdentifier` is an external code (ISIN, FIGI, ticker ...) valid
  over a date range.

Validity ranges are ``valid_from`` (inclusive) to ``valid_to`` (exclusive, or ``None``
for open-ended). Resolving a symbol or identifier as of a date is reference-data logic
(P2); these are value types only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Final

from qeq.assets.base import ContractSpec, contract_spec_data, contract_spec_from
from qeq.core.calendar import ExchangeRef
from qeq.core.enums import AssetClass
from qeq.core.errors import DomainValidationError
from qeq.core.ids import InstrumentId, ListingId
from qeq.core.serialization import Reader, SchemaRegistry

__all__ = [
    "IDENTIFIER_SCHEMA",
    "INSTRUMENT_SCHEMA",
    "LISTING_SCHEMA",
    "IdentifierScheme",
    "Instrument",
    "InstrumentIdentifier",
    "Listing",
    "register_instrument_types",
]

_TEXT: Final = re.compile(r"[\x21-\x7e](?:[\x20-\x7e]{0,126}[\x21-\x7e])?", re.ASCII)


def _fail(path: str, message: str, reason: str) -> DomainValidationError:
    return DomainValidationError(path, message, details={"reason": reason})


def _text(value: object, path: str) -> str:
    if not isinstance(value, str) or not _TEXT.fullmatch(value):
        raise _fail(
            path, "1-128 printable ASCII characters without surrounding spaces", "invalid_text"
        )
    return value


def _validity(valid_from: object, valid_to: object, path: str) -> None:
    if type(valid_from) is not date:
        raise _fail(f"{path}.valid_from", "valid_from is a date", "not_date")
    if valid_to is not None:
        if type(valid_to) is not date:
            raise _fail(f"{path}.valid_to", "valid_to is a date or None", "not_date")
        if valid_to <= valid_from:
            raise _fail(f"{path}.valid_to", "valid_to is after valid_from", "invalid_validity")


def _covers(valid_from: date, valid_to: date | None, day: date) -> bool:
    return valid_from <= day and (valid_to is None or day < valid_to)


class IdentifierScheme(StrEnum):
    """External identifier schemes (ADR-0014)."""

    ISIN = "isin"
    FIGI = "figi"
    TICKER = "ticker"
    PROVIDER = "provider"


@dataclass(frozen=True, slots=True)
class Instrument:
    """An instrument: internal ID, asset class and display name."""

    instrument_id: InstrumentId
    asset_class: AssetClass
    name: str

    def __post_init__(self) -> None:
        if not isinstance(self.instrument_id, InstrumentId):
            raise _fail(
                "instrument.instrument_id", "instrument_id is an InstrumentId", "not_instrument_id"
            )
        if not isinstance(self.asset_class, AssetClass):
            raise _fail(
                "instrument.asset_class",
                "asset_class is an AssetClass member",
                "invalid_asset_class",
            )
        _text(self.name, "instrument.name")


@dataclass(frozen=True, slots=True)
class Listing:
    """An instrument traded on one venue under one symbol, with its contract spec."""

    listing_id: ListingId
    instrument_id: InstrumentId
    exchange: ExchangeRef
    symbol: str
    spec: ContractSpec
    valid_from: date
    valid_to: date | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.listing_id, ListingId):
            raise _fail("listing.listing_id", "listing_id is a ListingId", "not_listing_id")
        if not isinstance(self.instrument_id, InstrumentId):
            raise _fail(
                "listing.instrument_id", "instrument_id is an InstrumentId", "not_instrument_id"
            )
        if not isinstance(self.exchange, ExchangeRef):
            raise _fail("listing.exchange", "exchange is an ExchangeRef", "not_exchange")
        _text(self.symbol, "listing.symbol")
        if not isinstance(self.spec, ContractSpec):
            raise _fail("listing.spec", "spec is a ContractSpec", "not_contract_spec")
        _validity(self.valid_from, self.valid_to, "listing")

    def is_valid_on(self, day: date) -> bool:
        return _covers(self.valid_from, self.valid_to, day)


@dataclass(frozen=True, slots=True)
class InstrumentIdentifier:
    """An external identifier of an instrument, valid over a date range."""

    instrument_id: InstrumentId
    scheme: IdentifierScheme
    value: str
    valid_from: date
    valid_to: date | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.instrument_id, InstrumentId):
            raise _fail(
                "identifier.instrument_id", "instrument_id is an InstrumentId", "not_instrument_id"
            )
        if not isinstance(self.scheme, IdentifierScheme):
            raise _fail(
                "identifier.scheme", "scheme is an IdentifierScheme member", "invalid_scheme"
            )
        _text(self.value, "identifier.value")
        _validity(self.valid_from, self.valid_to, "identifier")

    def is_valid_on(self, day: date) -> bool:
        return _covers(self.valid_from, self.valid_to, day)


# --------------------------------------------------------------------------- serialization

INSTRUMENT_SCHEMA: Final = "qeq.assets.instrument"
LISTING_SCHEMA: Final = "qeq.assets.listing"
IDENTIFIER_SCHEMA: Final = "qeq.assets.instrument_identifier"


def _encode_instrument(obj: object) -> dict[str, object]:
    if not isinstance(obj, Instrument):
        raise _fail("value", "expected an Instrument", "wrong_type")
    return {
        "asset_class": obj.asset_class,
        "instrument_id": str(obj.instrument_id),
        "name": obj.name,
    }


def _decode_instrument(reader: Reader) -> Instrument:
    f = reader.fields("asset_class", "instrument_id", "name")
    return Instrument(
        InstrumentId.from_str(f["instrument_id"].as_str()),
        f["asset_class"].as_enum(AssetClass),
        f["name"].as_str(),
    )


def _encode_listing(obj: object) -> dict[str, object]:
    if not isinstance(obj, Listing):
        raise _fail("value", "expected a Listing", "wrong_type")
    return {
        "exchange": obj.exchange.mic,
        "instrument_id": str(obj.instrument_id),
        "listing_id": str(obj.listing_id),
        "spec": contract_spec_data(obj.spec),
        "symbol": obj.symbol,
        "valid_from": obj.valid_from,
        "valid_to": obj.valid_to,
    }


def _decode_listing(reader: Reader) -> Listing:
    f = reader.fields(
        "exchange", "instrument_id", "listing_id", "spec", "symbol", "valid_from", "valid_to"
    )
    return Listing(
        ListingId.from_str(f["listing_id"].as_str()),
        InstrumentId.from_str(f["instrument_id"].as_str()),
        ExchangeRef(f["exchange"].as_str()),
        f["symbol"].as_str(),
        contract_spec_from(f["spec"]),
        f["valid_from"].as_date(),
        None if f["valid_to"].is_null() else f["valid_to"].as_date(),
    )


def _encode_identifier(obj: object) -> dict[str, object]:
    if not isinstance(obj, InstrumentIdentifier):
        raise _fail("value", "expected an InstrumentIdentifier", "wrong_type")
    return {
        "instrument_id": str(obj.instrument_id),
        "scheme": obj.scheme,
        "valid_from": obj.valid_from,
        "valid_to": obj.valid_to,
        "value": obj.value,
    }


def _decode_identifier(reader: Reader) -> InstrumentIdentifier:
    f = reader.fields("instrument_id", "scheme", "valid_from", "valid_to", "value")
    return InstrumentIdentifier(
        InstrumentId.from_str(f["instrument_id"].as_str()),
        f["scheme"].as_enum(IdentifierScheme),
        f["value"].as_str(),
        f["valid_from"].as_date(),
        None if f["valid_to"].is_null() else f["valid_to"].as_date(),
    )


def register_instrument_types(registry: SchemaRegistry) -> None:
    """Register ``qeq.assets.instrument``, ``qeq.assets.listing`` and
    ``qeq.assets.instrument_identifier`` (version 1)."""
    registry.register(INSTRUMENT_SCHEMA, 1, _encode_instrument, _decode_instrument)
    registry.register(LISTING_SCHEMA, 1, _encode_listing, _decode_listing)
    registry.register(IDENTIFIER_SCHEMA, 1, _encode_identifier, _decode_identifier)
