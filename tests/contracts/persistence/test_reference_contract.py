"""Contract of the reference repositories with times (P2-I03; P2-D04, P2-D05, P2-D07).

Runs against every adapter of ``FACTORIES``, like the Phase 1 suite beside it.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
import synthetic_specs
from pg_stores import fresh_store

from qeq.assets.instrument import IdentifierScheme, Instrument, InstrumentIdentifier, Listing
from qeq.core.calendar import ExchangeRef
from qeq.core.enums import AssetClass, AvailabilityClass
from qeq.core.errors import ConflictError, DomainValidationError, NotFoundError
from qeq.core.ids import InstrumentId, ListingId
from qeq.core.ports import Clock
from qeq.core.time import FixedClock
from qeq.data.model.knowledge import FactTimes, Recorder, start_of_day
from qeq.data.model.reference import ProviderSymbol
from qeq.data.ports import ListingRepository, ProviderSymbolRepository
from qeq.data.reference import IDENTIFIER, LISTING
from qeq.infra.memory import MemoryStore
from qeq.schema_catalog import build_schema_registry

FACTORIES: dict[str, Callable[[Clock], Any]] = {
    "memory": lambda clock: MemoryStore(build_schema_registry(), clock),
    "postgresql": fresh_store,
}
NOW = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
CLOCK = FixedClock(NOW)
RECORDER = Recorder(CLOCK)
A, B = (InstrumentId(UUID(f"019b76da-a800-7000-8000-0000000000{n}")) for n in ("0a", "0b"))
LA, LB = (ListingId(UUID(f"019b76da-a800-7000-8000-0000000000{n}")) for n in ("1a", "1b"))
SPEC = synthetic_specs.equity()


@pytest.fixture(params=sorted(FACTORIES))
def store(request: pytest.FixtureRequest) -> Any:
    made = FACTORIES[request.param](CLOCK)
    with made.unit_of_work() as unit:
        unit.instruments.put(Instrument(A, AssetClass.EQUITY, "Company A"))
        unit.instruments.put(Instrument(B, AssetClass.EQUITY, "Company B"))
    return made


def day(value: date) -> FactTimes:
    """Known from the start of the day itself, the rule for an undocumented change."""
    return RECORDER.modelled(value, start_of_day(value, "Asia/Kolkata"), "day-start/1")


def listing(
    listing_id: ListingId, instrument: InstrumentId, start: date, end: date | None = None
) -> Listing:
    return Listing(listing_id, instrument, ExchangeRef("XNSE"), "ABC", SPEC, start, end)


FIRST = listing(LA, A, date(2015, 1, 1), date(2021, 7, 1))
SECOND = listing(LB, B, date(2022, 1, 3))


def test_units_satisfy_the_ports(store: Any) -> None:
    with store.unit_of_work() as unit:
        assert isinstance(unit.listings, ListingRepository)
        assert isinstance(unit.symbols, ProviderSymbolRepository)


def test_a_reused_ticker_belongs_to_one_listing_at_a_time(store: Any) -> None:
    with store.unit_of_work() as unit:
        assert unit.listings.record(
            FIRST, start=day(date(2015, 1, 1)), end=day(date(2021, 7, 1))
        ) == (1, 2)
        assert unit.listings.record(SECOND, start=day(date(2022, 1, 3))) == (1,)
    with store.unit_of_work() as unit:
        found = unit.listings
        assert found.resolve("XNSE", "ABC", on=date(2021, 6, 30)) == LA
        assert found.resolve("XNSE", "ABC", on=date(2022, 1, 3)) == LB
        for unowned in (date(2014, 12, 31), date(2021, 7, 1), date(2022, 1, 2)):
            with pytest.raises(NotFoundError):
                found.resolve("XNSE", "ABC", on=unowned)
        with pytest.raises(NotFoundError):
            found.resolve("XBOM", "ABC", on=date(2021, 6, 30))
        assert (found.get(LA), found.find(LB)) == (FIRST, SECOND)
        assert found.for_instrument(A) == (FIRST,)


def test_the_end_of_a_listing_is_hidden_until_it_was_known(store: Any) -> None:
    announced = datetime(2021, 5, 14, 12, 0, tzinfo=UTC)
    with store.unit_of_work() as unit:
        end = RECORDER.reported(date(2021, 7, 1), announced)
        unit.listings.record(FIRST, start=day(date(2015, 1, 1)), end=end)
    start = start_of_day(date(2015, 1, 1), "Asia/Kolkata")
    instant = timedelta(microseconds=1)
    with store.unit_of_work() as unit:
        assert unit.listings.as_of(LA, start - instant) is None
        assert unit.listings.as_of(LA, start) == dataclasses.replace(FIRST, valid_to=None)
        assert unit.listings.as_of(LA, announced - instant).valid_to is None
        assert unit.listings.as_of(LA, announced) == FIRST
        # recorded_at is today for both, and it decided nothing.
        history = unit.listings.history(LA)
        assert [r.times.recorded_at for r in history] == [NOW, NOW]
        assert [r.times.available_at for r in history] == [start, announced]


def test_the_store_sets_recorded_at(store: Any) -> None:
    claimed = FactTimes(date(2015, 1, 1), NOW, AvailabilityClass.PROVIDER_REPORTED, None, NOW)
    earlier = dataclasses.replace(claimed, recorded_at=NOW - timedelta(days=9))
    with store.unit_of_work() as unit:
        unit.listings.put(SECOND, earlier)
        assert unit.listings.history(LB)[0].times.recorded_at == NOW


def test_overlapping_owners_are_refused_now_and_in_the_past(store: Any) -> None:
    with store.unit_of_work() as unit:
        unit.listings.record(SECOND, start=day(date(2022, 1, 3)))
        with pytest.raises(ConflictError):  # no end: it would still own the ticker in 2022
            unit.listings.put(listing(LA, A, date(2015, 1, 1)), day(date(2015, 1, 1)))
        unit.rollback()
    late = RECORDER.reported(date(2021, 7, 1), datetime(2023, 1, 1, tzinfo=UTC))
    with store.unit_of_work() as unit:
        unit.listings.record(FIRST, start=day(date(2015, 1, 1)), end=late)
        # Today the ranges do not overlap, but during 2022 both were known to be open.
        with pytest.raises(ConflictError) as caught:
            unit.listings.record(SECOND, start=day(date(2022, 1, 3)))
        assert str(caught.value.details["known_at"]).startswith("2022-01-02T18:30")
        unit.rollback()


def test_an_isin_change_keeps_the_instrument(store: Any) -> None:
    old = InstrumentIdentifier(
        A, IdentifierScheme.ISIN, "XX0000000001", date(2015, 1, 1), date(2019, 4, 1)
    )
    new = InstrumentIdentifier(A, IdentifierScheme.ISIN, "XX0000000002", date(2019, 4, 1))
    with store.unit_of_work() as unit:
        unit.instruments.record_identifier(old, start=day(old.valid_from), end=day(new.valid_from))
        unit.instruments.record_identifier(new, start=day(new.valid_from))
    with store.unit_of_work() as unit:
        resolve = unit.instruments.resolve
        assert resolve(IdentifierScheme.ISIN, "XX0000000001", on=date(2019, 3, 31)) == A
        assert resolve(IdentifierScheme.ISIN, "XX0000000002", on=date(2019, 4, 1)) == A
        with pytest.raises(NotFoundError):
            resolve(IdentifierScheme.ISIN, "XX0000000001", on=date(2019, 4, 1))
        assert unit.instruments.identifiers(A) == (old, new)


def test_provider_codes_resolve_by_date_and_never_guess(store: Any) -> None:
    first = ProviderSymbol("nse-eod", "ABC", LA, date(2015, 1, 1), date(2021, 7, 1))
    with store.unit_of_work() as unit:
        with pytest.raises(NotFoundError):
            unit.symbols.record(first, start=day(date(2015, 1, 1)), end=day(date(2021, 7, 1)))
        unit.listings.record(FIRST, start=day(date(2015, 1, 1)), end=day(date(2021, 7, 1)))
        unit.symbols.record(first, start=day(date(2015, 1, 1)), end=day(date(2021, 7, 1)))
    with store.unit_of_work() as unit:
        assert unit.symbols.resolve("nse-eod", "ABC", on=date(2020, 1, 1)) == LA
        for provider, code, on in (
            ("nse-eod", "abc", date(2020, 1, 1)),
            ("nse-eod", "ABC", date(2021, 7, 1)),
            ("other", "ABC", date(2020, 1, 1)),
        ):
            with pytest.raises(NotFoundError):
                unit.symbols.resolve(provider, code, on=on)


def test_a_specification_changes_on_its_effective_date(store: Any) -> None:
    v1 = dataclasses.replace(SPEC, effective_to=date(2026, 7, 1))
    v2 = dataclasses.replace(SPEC, effective_from=date(2026, 7, 1), lot_size=SPEC.lot_size * 5)
    with store.unit_of_work() as unit:
        unit.specs.record(LA, v1, start=day(v1.effective_from), end=day(date(2026, 7, 1)))
        unit.specs.record(LA, v2, start=day(date(2026, 7, 1)))
        assert unit.specs.versions(LA) == (v1, v2)


def test_a_listing_needs_its_instrument_and_keeps_it(store: Any) -> None:
    unknown = InstrumentId(UUID("019b76da-a800-7000-8000-0000000000ff"))
    with store.unit_of_work() as unit:
        with pytest.raises(NotFoundError):
            unit.listings.put(listing(LA, unknown, date(2015, 1, 1)))
        with pytest.raises(NotFoundError):
            unit.listings.record(listing(LA, unknown, date(2015, 1, 1)), start=day(NOW.date()))
        unit.listings.put(FIRST)
        with pytest.raises(ConflictError):
            unit.listings.put(listing(LA, B, date(2015, 1, 1), date(2021, 7, 1)))
        with pytest.raises(NotFoundError):
            unit.listings.get(LB)


def test_the_times_of_an_end_are_given_exactly_for_a_closed_range(store: Any) -> None:
    start = day(date(2015, 1, 1))
    with store.unit_of_work() as unit:
        with pytest.raises(DomainValidationError):
            unit.listings.record(FIRST, start=start)
        with pytest.raises(DomainValidationError):
            unit.listings.record(SECOND, start=start, end=start)


def test_history_is_ordered_and_complete(store: Any) -> None:
    with store.unit_of_work() as unit:
        unit.listings.record(SECOND, start=day(date(2022, 1, 3)))
        unit.listings.record(FIRST, start=day(date(2015, 1, 1)), end=day(date(2021, 7, 1)))
        found = unit.history(LISTING)
        assert [(r.record.listing_id, r.revision) for r in found] == [(LA, 1), (LA, 2), (LB, 1)]
        assert unit.history(IDENTIFIER) == ()
