"""ProviderSymbol and ListingSpec: what they refuse, and how they are stored (P2-I03)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import pytest

from qeq.core.errors import DomainValidationError
from qeq.core.ids import ListingId
from qeq.core.serialization import SchemaRegistry
from qeq.data.model.reference import ListingSpec, ProviderSymbol, register_reference_types
from qeq.schema_catalog import instances

LISTING = ListingId.from_str("019b76da-a800-7000-8000-00000000001a")
GOOD: dict[str, Any] = {
    "provider": "nse-eod",
    "code": "ALPHA",
    "listing_id": LISTING,
    "valid_from": date(2020, 1, 1),
    "valid_to": None,
}


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("provider", "NSE EOD", "invalid_id"),
        ("provider", "", "invalid_id"),
        ("provider", "x" * 65, "invalid_id"),
        ("provider", 7, "invalid_id"),
        ("code", "", "invalid_code"),
        ("code", " ALPHA", "invalid_code"),
        ("code", "A" * 129, "invalid_code"),
        ("code", None, "invalid_code"),
        ("listing_id", str(LISTING), "not_listing_id"),
        ("valid_from", datetime(2020, 1, 1), "not_date"),  # noqa: DTZ001 - refused on purpose
        ("valid_from", "2020-01-01", "not_date"),
        ("valid_to", date(2020, 1, 1), "invalid_validity"),
        ("valid_to", "2021-01-01", "invalid_validity"),
    ],
)
def test_a_provider_symbol_refuses_bad_values(field: str, value: object, reason: str) -> None:
    values: dict[str, Any] = GOOD | {field: value}
    with pytest.raises(DomainValidationError) as caught:
        ProviderSymbol(**values)
    assert caught.value.details["reason"] == reason


def test_a_listing_spec_needs_its_types() -> None:
    _, rich = instances()[("qeq.data.listing_spec", 1)]
    assert isinstance(rich, ListingSpec)
    with pytest.raises(DomainValidationError, match="ListingId"):
        ListingSpec("x", rich.spec)  # type: ignore[arg-type]
    with pytest.raises(DomainValidationError, match="ContractSpec"):
        ListingSpec(rich.listing_id, "x")  # type: ignore[arg-type]


@pytest.mark.parametrize("schema", ["qeq.data.provider_symbol", "qeq.data.listing_spec"])
def test_stored_forms(schema: str) -> None:
    registry = SchemaRegistry()
    register_reference_types(registry)
    for instance in instances()[(schema, 1)]:
        assert registry.decode(registry.encode(schema, 1, instance).to_bytes()) == instance
    with pytest.raises(DomainValidationError):
        registry.encode(schema, 1, "not a record")
