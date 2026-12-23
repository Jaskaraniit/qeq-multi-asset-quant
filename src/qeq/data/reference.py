"""Repositories of reference data over a :class:`~qeq.data.facts.FactStore` (P2-I03).

One implementation serves the in-memory and the PostgreSQL store. The Phase 1 methods keep
their contract (``docs/phase1/PERSISTENCE_CONTRACT.md``); the methods with ``times`` are the
Phase 2 way to write, because they state when a fact became public (P2-D04).
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import replace
from datetime import date, datetime
from typing import Final

from qeq.assets.base import ContractSpec
from qeq.assets.instrument import (
    IDENTIFIER_SCHEMA,
    INSTRUMENT_SCHEMA,
    LISTING_SCHEMA,
    IdentifierScheme,
    Instrument,
    InstrumentIdentifier,
    Listing,
)
from qeq.core.calendar import ExchangeRef
from qeq.core.errors import ConflictError, DomainValidationError, NotFoundError
from qeq.core.ids import InstrumentId, ListingId
from qeq.data.facts import Column, FactKind, FactStore, by_key, latest, put_range
from qeq.data.model.knowledge import FactTimes
from qeq.data.model.reference import (
    LISTING_SPEC_SCHEMA,
    PROVIDER_SYMBOL_SCHEMA,
    ListingSpec,
    ProviderSymbol,
)
from qeq.data.pit.selection import Revision, known_at

__all__ = [
    "IDENTIFIER",
    "INSTRUMENT",
    "LISTING",
    "LISTING_SPEC",
    "PROVIDER_SYMBOL",
    "REFERENCE_KINDS",
    "ContractSpecs",
    "Instruments",
    "Listings",
    "ProviderSymbols",
]

INSTRUMENT: Final = FactKind[Instrument](
    table="instrument",
    schema=INSTRUMENT_SCHEMA,
    version=1,
    record_type=Instrument,
    columns=lambda r: {
        "instrument_id": r.instrument_id.value,
        "asset_class": r.asset_class.value,
        "name": r.name,
    },
    key=("instrument_id",),
)
LISTING: Final = FactKind[Listing](
    table="listing",
    schema=LISTING_SCHEMA,
    version=1,
    record_type=Listing,
    columns=lambda r: {
        "listing_id": r.listing_id.value,
        "instrument_id": r.instrument_id.value,
        "mic": r.exchange.mic,
        "symbol": r.symbol,
        "valid_from": r.valid_from,
        "valid_to": r.valid_to,
    },
    key=("listing_id",),
    exclusive=("mic", "symbol"),
    without_end=lambda r: replace(r, valid_to=None),
)
IDENTIFIER: Final = FactKind[InstrumentIdentifier](
    table="instrument_identifier",
    schema=IDENTIFIER_SCHEMA,
    version=1,
    record_type=InstrumentIdentifier,
    columns=lambda r: {
        "instrument_id": r.instrument_id.value,
        "scheme": r.scheme.value,
        "value": r.value,
        "valid_from": r.valid_from,
        "valid_to": r.valid_to,
    },
    key=("instrument_id", "scheme", "value", "valid_from"),
    exclusive=("scheme", "value"),
    without_end=lambda r: replace(r, valid_to=None),
)
PROVIDER_SYMBOL: Final = FactKind[ProviderSymbol](
    table="provider_symbol",
    schema=PROVIDER_SYMBOL_SCHEMA,
    version=1,
    record_type=ProviderSymbol,
    columns=lambda r: {
        "provider": r.provider,
        "code": r.code,
        "listing_id": r.listing_id.value,
        "valid_from": r.valid_from,
        "valid_to": r.valid_to,
    },
    key=("provider", "code", "listing_id", "valid_from"),
    exclusive=("provider", "code"),
    without_end=lambda r: replace(r, valid_to=None),
)
LISTING_SPEC: Final = FactKind[ListingSpec](
    table="contract_spec",
    schema=LISTING_SPEC_SCHEMA,
    version=1,
    record_type=ListingSpec,
    columns=lambda r: {
        "listing_id": r.listing_id.value,
        "valid_from": r.spec.effective_from,
        "valid_to": r.spec.effective_to,
    },
    key=("listing_id", "valid_from"),
    exclusive=("listing_id",),
    without_end=lambda r: ListingSpec(r.listing_id, replace(r.spec, effective_to=None)),
)
REFERENCE_KINDS: Final = (INSTRUMENT, LISTING, IDENTIFIER, PROVIDER_SYMBOL, LISTING_SPEC)


#: Up to this many listings are read one by one.
_FEW: Final = 20


def _newest[T](kind: FactKind[T], store: FactStore, **where: Column) -> Sequence[T]:
    return [r.record for r in latest(kind, store.history(kind, **where))]


def _missing(message: str, **details: object) -> NotFoundError:
    return NotFoundError(message, details={k: str(v) for k, v in details.items()})


class _Repository:
    def __init__(self, store: FactStore) -> None:
        self._store = store


class Instruments(_Repository):
    """Implements :class:`~qeq.data.ports.InstrumentRepository`."""

    def put(self, instrument: Instrument, times: FactTimes | None = None) -> int:
        return self._store.append(INSTRUMENT, instrument, times)

    def _history(self, instrument_id: InstrumentId) -> tuple[Revision[Instrument], ...]:
        return self._store.history(INSTRUMENT, instrument_id=instrument_id.value)

    def find(self, instrument_id: InstrumentId) -> Instrument | None:
        found = self._history(instrument_id)
        return found[-1].record if found else None

    def get(self, instrument_id: InstrumentId) -> Instrument:
        found = self.find(instrument_id)
        if found is None:
            raise _missing(f"no instrument {instrument_id}", instrument_id=instrument_id)
        return found

    def get_revision(self, instrument_id: InstrumentId, revision: int) -> Instrument:
        for item in self._history(instrument_id):
            if type(revision) is int and item.revision == revision:
                return item.record
        raise _missing(
            f"no revision {revision} of instrument {instrument_id}",
            instrument_id=instrument_id,
            revision=revision,
        )

    def add_identifier(self, identifier: InstrumentIdentifier) -> None:
        columns = IDENTIFIER.columns(IDENTIFIER.check_type(identifier))
        key = {name: columns[name] for name in IDENTIFIER.key}
        stored = self._store.history(IDENTIFIER, **key)
        if stored and stored[-1].record == identifier:
            return
        if stored:
            raise ConflictError(
                f"{identifier.scheme.value} {identifier.value} already held in that period",
                details={"scheme": identifier.scheme.value, "value": identifier.value},
            )
        self._store.append(IDENTIFIER, identifier)

    def record_identifier(
        self, identifier: InstrumentIdentifier, *, start: FactTimes, end: FactTimes | None = None
    ) -> tuple[int, ...]:
        """Store an identifier with its times; a closed range becomes two revisions."""
        return put_range(self._store, IDENTIFIER, identifier, start=start, end=end)

    def close_identifier(self, identifier: InstrumentIdentifier, times: FactTimes) -> int:
        """Store the end of a range that is open so far."""
        return self._store.append(IDENTIFIER, identifier, times)

    def resolve(self, scheme: IdentifierScheme, value: str, *, on: date) -> InstrumentId:
        for item in _newest(IDENTIFIER, self._store, scheme=scheme.value, value=value):
            if item.is_valid_on(on):
                return item.instrument_id
        raise _missing(
            f"no instrument held {scheme.value} {value} on {on.isoformat()}",
            scheme=scheme.value,
            value=value,
            on=on,
        )

    def identifiers(self, instrument_id: InstrumentId) -> tuple[InstrumentIdentifier, ...]:
        found = _newest(IDENTIFIER, self._store, instrument_id=instrument_id.value)
        return tuple(sorted(found, key=lambda i: (i.scheme.value, i.value, i.valid_from)))

    def identifiers_as_of(
        self, instrument_id: InstrumentId, as_of: datetime
    ) -> tuple[InstrumentIdentifier, ...]:
        """The identifiers as publicly known at ``as_of``."""
        history = self._store.history(IDENTIFIER, instrument_id=instrument_id.value)
        known = (known_at(group, as_of) for group in by_key(IDENTIFIER, history).values())
        found = [r.record for r in known if r is not None]
        return tuple(sorted(found, key=lambda i: (i.scheme.value, i.value, i.valid_from)))


class Listings(_Repository):
    """Implements :class:`~qeq.data.ports.ListingRepository`."""

    def put(self, listing: Listing, times: FactTimes | None = None) -> int:
        LISTING.check_type(listing)
        if not self._store.history(INSTRUMENT, instrument_id=listing.instrument_id.value):
            raise _missing("the listing's instrument is not stored", id=listing.instrument_id)
        for old in self._store.history(LISTING, listing_id=listing.listing_id.value):
            if (old.record.instrument_id, old.record.exchange) != (
                listing.instrument_id,
                listing.exchange,
            ):
                raise ConflictError("a listing never changes its instrument or venue")
        return self._store.append(LISTING, listing, times)

    def record(
        self, listing: Listing, *, start: FactTimes, end: FactTimes | None = None
    ) -> tuple[int, ...]:
        """Store a listing with its times; a closed range becomes two revisions."""
        if not self._store.history(INSTRUMENT, instrument_id=listing.instrument_id.value):
            raise _missing("the listing's instrument is not stored", id=listing.instrument_id)
        return put_range(self._store, LISTING, listing, start=start, end=end)

    def history(self, listing_id: ListingId) -> tuple[Revision[Listing], ...]:
        return self._store.history(LISTING, listing_id=listing_id.value)

    def histories(
        self, listing_ids: Collection[ListingId]
    ) -> dict[ListingId, tuple[Revision[Listing], ...]]:
        """The histories of several listings; ``NotFoundError`` if one is unknown. Many are
        read with one query instead of one each."""
        if len(listing_ids) <= _FEW:
            found = {i: self.history(i) for i in listing_ids}
        else:
            groups: dict[ListingId, list[Revision[Listing]]] = {i: [] for i in listing_ids}
            for revision in self._store.history(LISTING):
                if revision.record.listing_id in groups:
                    groups[revision.record.listing_id].append(revision)
            found = {i: tuple(group) for i, group in groups.items()}
        for listing_id, history in found.items():
            if not history:
                raise _missing(f"no listing {listing_id}", listing_id=listing_id)
        return found

    def find(self, listing_id: ListingId) -> Listing | None:
        found = self.history(listing_id)
        return found[-1].record if found else None

    def get(self, listing_id: ListingId) -> Listing:
        found = self.find(listing_id)
        if found is None:
            raise _missing(f"no listing {listing_id}", listing_id=listing_id)
        return found

    def as_of(self, listing_id: ListingId, as_of: datetime) -> Listing | None:
        """The listing as it was publicly known at ``as_of``; ``None`` if it was not."""
        found = known_at(self.history(listing_id), as_of)
        return None if found is None else found.record

    def resolve(self, mic: str, symbol: str, *, on: date) -> ListingId:
        for item in _newest(LISTING, self._store, mic=ExchangeRef(mic).mic, symbol=symbol):
            if item.is_valid_on(on):
                return item.listing_id
        raise _missing(
            f"no listing {symbol} on {mic} on {on.isoformat()}", mic=mic, symbol=symbol, on=on
        )

    def of_venue(self, mic: str) -> tuple[Listing, ...]:
        """Every listing of a venue, ended ones included."""
        found = _newest(LISTING, self._store, mic=ExchangeRef(mic).mic)
        return tuple(sorted(found, key=lambda i: (i.symbol, i.valid_from)))

    def for_instrument(self, instrument_id: InstrumentId) -> tuple[Listing, ...]:
        found = _newest(LISTING, self._store, instrument_id=instrument_id.value)
        return tuple(sorted(found, key=lambda i: (i.valid_from, str(i.listing_id))))


class ProviderSymbols(_Repository):
    """Implements :class:`~qeq.data.ports.ProviderSymbolRepository`."""

    def record(
        self, symbol: ProviderSymbol, *, start: FactTimes, end: FactTimes | None = None
    ) -> tuple[int, ...]:
        PROVIDER_SYMBOL.check_type(symbol)
        if not self._store.history(LISTING, listing_id=symbol.listing_id.value):
            raise _missing("the symbol's listing is not stored", id=symbol.listing_id)
        return put_range(self._store, PROVIDER_SYMBOL, symbol, start=start, end=end)

    def of_provider(self, provider: str) -> tuple[ProviderSymbol, ...]:
        """Every code of a provider with its latest range."""
        return tuple(_newest(PROVIDER_SYMBOL, self._store, provider=provider))

    def resolve(self, provider: str, code: str, *, on: date) -> ListingId:
        for item in _newest(PROVIDER_SYMBOL, self._store, provider=provider, code=code):
            if item.valid_from <= on and (item.valid_to is None or on < item.valid_to):
                return item.listing_id
        raise _missing(
            f"{provider} has no listing under {code!r} on {on.isoformat()}",
            provider=provider,
            code=code,
            on=on,
        )


class ContractSpecs(_Repository):
    """Implements :class:`~qeq.data.ports.ContractSpecRepository`."""

    def put(self, listing_id: ListingId, spec: ContractSpec) -> None:
        key: object = listing_id
        if not isinstance(key, ListingId) or not isinstance(spec, ContractSpec):
            raise DomainValidationError(
                "spec", "expected a ListingId and a ContractSpec", details={"reason": "wrong_type"}
            )
        if self._store.history(
            LISTING_SPEC, listing_id=listing_id.value, valid_from=spec.effective_from
        ):
            raise ConflictError(
                f"the version from {spec.effective_from.isoformat()} overlaps a stored version",
                details={"listing_id": str(listing_id)},
            )
        self._store.append(LISTING_SPEC, ListingSpec(listing_id, spec))

    def record(
        self,
        listing_id: ListingId,
        spec: ContractSpec,
        *,
        start: FactTimes,
        end: FactTimes | None = None,
    ) -> tuple[int, ...]:
        return put_range(
            self._store, LISTING_SPEC, ListingSpec(listing_id, spec), start=start, end=end
        )

    def versions(self, listing_id: ListingId) -> tuple[ContractSpec, ...]:
        found = _newest(LISTING_SPEC, self._store, listing_id=listing_id.value)
        return tuple(sorted((i.spec for i in found), key=lambda s: s.effective_from))

    def find(self, listing_id: ListingId, *, on: date) -> ContractSpec | None:
        return next((s for s in self.versions(listing_id) if s.is_effective_on(on)), None)

    def get(self, listing_id: ListingId, *, on: date) -> ContractSpec:
        found = self.find(listing_id, on=on)
        if found is None:
            raise _missing(
                f"no contract spec of listing {listing_id} on {on.isoformat()}",
                listing_id=listing_id,
                on=on,
            )
        return found
