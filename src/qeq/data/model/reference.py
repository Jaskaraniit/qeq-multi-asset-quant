"""Reference records that Phase 2 adds to Phase 1's instruments and listings (P2-I03).

* :class:`ProviderSymbol`: the code under which one provider lists one listing, over a
  date range. A provider can reuse a code, so a lookup always needs a date.
* :class:`ListingSpec`: a contract specification together with the listing it belongs to.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Final

from qeq.assets.base import ContractSpec, contract_spec_data, contract_spec_from
from qeq.core.ids import CorporateActionId, ListingId
from qeq.core.serialization import Reader, SchemaRegistry
from qeq.data.model._codec import register_record
from qeq.data.model._common import fail

__all__ = [
    "ACTION_REFERENCE_SCHEMA",
    "LISTING_SPEC_SCHEMA",
    "PROVIDER_SYMBOL_SCHEMA",
    "ActionReference",
    "ListingSpec",
    "ProviderSymbol",
    "date_range",
    "register_reference_types",
    "slug",
]

_SLUG: Final = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}", re.ASCII)


def slug(value: object, path: str) -> str:
    """A short lowercase name used as an ID, such as ``nse-eod``."""
    if not isinstance(value, str) or not _SLUG.fullmatch(value):
        raise fail(path, "1-64 of a-z 0-9 _ -, starting with a letter or digit", "invalid_id")
    return value


def date_range(start: object, end: object, path: str) -> None:
    """Check a half-open range of plain dates."""
    if type(start) is not date:
        raise fail(f"{path}.valid_from", "valid_from is a date", "not_date")
    if end is not None and (type(end) is not date or end <= start):
        raise fail(f"{path}.valid_to", "valid_to is a date after valid_from", "invalid_validity")


@dataclass(frozen=True, slots=True)
class ProviderSymbol:
    """``provider`` calls ``listing_id`` by ``code`` from ``valid_from`` to ``valid_to``."""

    provider: str
    code: str
    listing_id: ListingId
    valid_from: date
    valid_to: date | None = None

    def __post_init__(self) -> None:
        path = "provider_symbol"
        slug(self.provider, f"{path}.provider")
        code: object = self.code
        if not isinstance(code, str) or not code or code != code.strip() or len(code) > 128:
            raise fail(
                f"{path}.code", "a code has 1-128 characters, no outer spaces", "invalid_code"
            )
        if not isinstance(self.listing_id, ListingId):
            raise fail(f"{path}.listing_id", "listing_id is a ListingId", "not_listing_id")
        date_range(self.valid_from, self.valid_to, path)


@dataclass(frozen=True, slots=True)
class ListingSpec:
    """The contract specification of a listing over the spec's effective range."""

    listing_id: ListingId
    spec: ContractSpec

    def __post_init__(self) -> None:
        if not isinstance(self.listing_id, ListingId):
            raise fail("listing_spec.listing_id", "listing_id is a ListingId", "not_listing_id")
        if not isinstance(self.spec, ContractSpec):
            raise fail("listing_spec.spec", "spec is a ContractSpec", "not_contract_spec")


@dataclass(frozen=True, slots=True)
class ActionReference:
    """What a dataset calls a corporate action (P2-I11)."""

    dataset_id: str
    reference: str
    ca_id: CorporateActionId

    def __post_init__(self) -> None:
        slug(self.dataset_id, "action_reference.dataset_id")
        text: object = self.reference
        if not isinstance(text, str) or not text or text != text.strip() or len(text) > 128:
            raise fail(
                "action_reference.reference", "1-128 characters, no outer spaces", "invalid_text"
            )
        if not isinstance(self.ca_id, CorporateActionId):
            raise fail("action_reference.ca_id", "a CorporateActionId", "not_corporate_action_id")


# --------------------------------------------------------------------------- serialization

PROVIDER_SYMBOL_SCHEMA: Final = "qeq.data.provider_symbol"
LISTING_SPEC_SCHEMA: Final = "qeq.data.listing_spec"
ACTION_REFERENCE_SCHEMA: Final = "qeq.data.action_reference"


def _encode_symbol(obj: object) -> dict[str, object]:
    if not isinstance(obj, ProviderSymbol):
        raise fail("value", "expected a ProviderSymbol", "wrong_type")
    return {
        "code": obj.code,
        "listing_id": str(obj.listing_id),
        "provider": obj.provider,
        "valid_from": obj.valid_from,
        "valid_to": obj.valid_to,
    }


def _decode_symbol(reader: Reader) -> ProviderSymbol:
    f = reader.fields("code", "listing_id", "provider", "valid_from", "valid_to")
    return ProviderSymbol(
        f["provider"].as_str(),
        f["code"].as_str(),
        ListingId.from_str(f["listing_id"].as_str()),
        f["valid_from"].as_date(),
        None if f["valid_to"].is_null() else f["valid_to"].as_date(),
    )


def _encode_spec(obj: object) -> dict[str, object]:
    if not isinstance(obj, ListingSpec):
        raise fail("value", "expected a ListingSpec", "wrong_type")
    return {"listing_id": str(obj.listing_id), "spec": contract_spec_data(obj.spec)}


def _decode_spec(reader: Reader) -> ListingSpec:
    f = reader.fields("listing_id", "spec")
    return ListingSpec(ListingId.from_str(f["listing_id"].as_str()), contract_spec_from(f["spec"]))


def register_reference_types(registry: SchemaRegistry) -> None:
    registry.register(PROVIDER_SYMBOL_SCHEMA, 1, _encode_symbol, _decode_symbol)
    registry.register(LISTING_SPEC_SCHEMA, 1, _encode_spec, _decode_spec)
    register_record(registry, ACTION_REFERENCE_SCHEMA, 1, ActionReference)
