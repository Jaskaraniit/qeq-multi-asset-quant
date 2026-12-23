"""A view of the facts recorded up to a moment (P2-I12; P2-D10)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
import synthetic_market as market
from pipeline import MovingClock, memory_store
from synthetic_market import ALPHA, BETA

from qeq.core.errors import DomainValidationError, NotFoundError, NotSupportedError
from qeq.data.pit.panel import SessionRange
from qeq.data.pit.view import RecordedFacts
from qeq.data.reference import LISTING, Listings

FIRST = datetime(2026, 12, 22, tzinfo=UTC)


def stored() -> tuple[Any, datetime]:
    """ALPHA is recorded on one day and BETA on the next; both were public in 2015."""
    clock = MovingClock(FIRST)
    store = memory_store(clock)
    with store.unit_of_work() as unit:
        market.list_company(unit, clock, ALPHA)
    between = FIRST + timedelta(days=1)
    clock.set(between + timedelta(hours=1))
    with store.unit_of_work() as unit:
        market.list_company(unit, clock, BETA)
    return store.unit_of_work(), between


def test_what_was_recorded_later_does_not_exist_in_the_view() -> None:
    unit, between = stored()
    view, everything = Listings(RecordedFacts(unit, between)), Listings(RecordedFacts(unit))
    assert view.get(ALPHA.listing_id) == ALPHA.listing
    with pytest.raises(NotFoundError):
        view.get(BETA.listing_id)
    assert everything.get(BETA.listing_id) == BETA.listing
    # The public time does not help: BETA was public long before the view was made.
    in_2020 = datetime(2020, 1, 1, tzinfo=UTC)
    assert view.as_of(BETA.listing_id, in_2020) is None
    assert everything.as_of(BETA.listing_id, in_2020) is not None


def test_the_ceiling_itself_belongs_to_the_view() -> None:
    unit, _ = stored()
    (revision,) = unit.history(LISTING, listing_id=ALPHA.listing_id.value)
    at = revision.times.recorded_at
    tick = timedelta(microseconds=1)
    assert len(RecordedFacts(unit, at).history(LISTING)) == 1
    assert RecordedFacts(unit, at - tick).history(LISTING) == ()


def test_a_view_cannot_be_written_to() -> None:
    unit, between = stored()
    view = RecordedFacts(unit, between)
    for write in (
        lambda: view.append(LISTING, ALPHA.listing),
        lambda: view.append_all(LISTING, [(ALPHA.listing, None)]),
        lambda: view.append_many(LISTING, [[(ALPHA.listing, None)]]),
    ):
        with pytest.raises(NotSupportedError):
            write()


@pytest.mark.parametrize(
    ("first", "last"),
    [
        (date(2024, 3, 2), date(2024, 3, 1)),
        ("2024-03-01", date(2024, 3, 1)),
        (date(2024, 3, 1), FIRST),
    ],
)
def test_a_range_has_two_dates_in_order(first: Any, last: Any) -> None:
    with pytest.raises(DomainValidationError):
        SessionRange(first, last)
