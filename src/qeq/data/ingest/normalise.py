"""From the provider's names to QEQ's listings (P2-I09; DATA §6.3, ADR-0014).

A code belongs to a listing only for a range of dates, so it is resolved **as of the
session**. A code without an owner on that day is not guessed: the row is set aside with
the reason (rule N01). The currency of the file must be the listing's (rule N02); nothing is
converted.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date

from qeq.assets.instrument import IdentifierScheme, InstrumentIdentifier, Listing
from qeq.core.ids import InstrumentId, ListingId
from qeq.data.model.quality import Finding
from qeq.data.model.reference import ProviderSymbol
from qeq.data.model.rows import DecodedRow
from qeq.data.reference import Instruments, Listings, ProviderSymbols
from qeq.data.validate.rules import Candidate
from qeq.data.validate.run import Unplaced

__all__ = ["Resolver", "normalise"]


class _RefusedError(Exception):
    """Why a row has no place, and the listing it named, if any."""

    def __init__(self, finding: Finding, listing_id: ListingId | None = None) -> None:
        super().__init__(finding.reason)
        self.finding = finding
        self.listing_id = listing_id


class Resolver:
    """Finds the listing behind a provider's code. Each code is looked up once."""

    def __init__(
        self, provider: str, symbols: ProviderSymbols, listings: Listings, instruments: Instruments
    ) -> None:
        self._codes: dict[str, list[ProviderSymbol]] = {}
        for symbol in symbols.of_provider(provider):
            self._codes.setdefault(symbol.code, []).append(symbol)
        self._listings = listings
        self._instruments = instruments
        self._found: dict[ListingId, Listing] = {}
        self._isins: dict[InstrumentId, tuple[InstrumentIdentifier, ...]] = {}

    def listing(self, code: str, on: date) -> Listing | None:
        for symbol in self._codes.get(code, ()):
            if symbol.valid_from <= on and (symbol.valid_to is None or on < symbol.valid_to):
                key = symbol.listing_id
                if key not in self._found:
                    self._found[key] = self._listings.get(key)
                return self._found[key]
        return None

    def isins(self, instrument_id: InstrumentId, on: date) -> set[str]:
        """The ISINs recorded for that day; empty if none is recorded."""
        if instrument_id not in self._isins:
            self._isins[instrument_id] = self._instruments.identifiers(instrument_id)
        return {
            item.value
            for item in self._isins[instrument_id]
            if item.scheme is IdentifierScheme.ISIN and item.is_valid_on(on)
        }


def _place(row: DecodedRow, resolver: Resolver) -> Candidate:
    listing = resolver.listing(row.code, row.session_date)
    if listing is None:
        raise _RefusedError(Finding("N01/1", f"no listing has the code {row.code!r} on this day"))
    if not listing.is_valid_on(row.session_date):
        raise _RefusedError(
            Finding("N01/1", "the listing did not exist on this day"), listing.listing_id
        )
    if listing.exchange.mic != row.venue:
        reason = f"the listing belongs to {listing.exchange.mic}, not to {row.venue}"
        raise _RefusedError(Finding("N01/1", reason), listing.listing_id)
    if row.isin is not None:
        known = resolver.isins(listing.instrument_id, row.session_date)
        if known and row.isin not in known:
            reason = f"the ISIN {row.isin} belongs to another instrument"
            raise _RefusedError(Finding("N01/1", reason), listing.listing_id)
    expected = listing.spec.quote_currency.code
    if row.currency != expected:
        reason = f"prices in {row.currency}, but the listing trades in {expected}"
        raise _RefusedError(Finding("N02/1", reason), listing.listing_id)
    return Candidate(
        row.record,
        row.raw,
        listing.listing_id,
        row.venue,
        row.session_date,
        row.currency,
        row.values,
    )


def normalise(
    rows: Iterable[DecodedRow], resolver: Resolver
) -> tuple[Sequence[Candidate], Sequence[Unplaced]]:
    """Every row, either with its listing or with the reason why it has none."""
    placed: list[Candidate] = []
    unplaced: list[Unplaced] = []
    for row in rows:
        try:
            placed.append(_place(row, resolver))
        except _RefusedError as refused:
            unplaced.append(
                Unplaced(row.record, row.raw, refused.finding, refused.listing_id, row.session_date)
            )
    return placed, unplaced
