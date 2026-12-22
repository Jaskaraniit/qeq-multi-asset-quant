"""DC-10: a ticker is reused by another company."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import examined
import pytest
import synthetic_datasets as syn
import synthetic_market as market
from synthetic_market import Company, row

from qeq.data.ingest.normalise import Resolver
from qeq.data.model.reference import ProviderSymbol

FIRST = Company(1, "ABC", "XNSE", date(2015, 1, 1), date(2021, 7, 1), date(2021, 5, 14))
SECOND = Company(2, "ABC", "XNSE", date(2022, 1, 3))
DAYS = ("2021-06-29", "2021-06-30", "2021-07-01", "2021-12-31", "2022-01-03", "2022-01-04")
OWNERS = (FIRST, FIRST, None, None, SECOND, SECOND)


def owners() -> list[object]:
    """Who gets the bar of each day; ``None`` if it is rejected."""
    store = examined.memory(
        companies=(FIRST, SECOND),
        calendars=(market.calendar("xnse", date(2021, 1, 1), date(2022, 12, 31)),),
        declaration=syn.declaration(rejection_threshold=Decimal("0.5")),
    )
    found = examined.check(store, [row(FIRST, day) for day in DAYS])
    by_day = {c.day.isoformat(): c.listing_id for c in found.accepted}
    assert {f for rules in examined.broken(found).values() for f in rules} <= {"N01/1"}
    return [by_day.get(day) for day in DAYS]


EXPECTED = [None if owner is None else owner.listing_id for owner in OWNERS]


def test_each_bar_goes_to_the_owner_of_its_day() -> None:
    assert owners() == EXPECTED


def test_at_no_time_do_both_own_the_ticker_on_one_day() -> None:
    store = examined.memory(companies=(FIRST, SECOND))
    with store.unit_of_work() as unit:
        for offset in range(0, 4000, 7):
            at = datetime(2014, 12, 1, tzinfo=UTC) + timedelta(days=offset)
            known = [unit.listings.as_of(c.listing_id, at) for c in (FIRST, SECOND)]
            for day in map(date.fromisoformat, DAYS):
                holding = [k for k in known if k is not None and k.is_valid_on(day)]
                assert len(holding) <= 1


def test_the_canary_catches_a_lookup_without_a_date(monkeypatch: pytest.MonkeyPatch) -> None:
    """Wrong variant: the ticker's present owner gets every bar."""

    def latest(self: Resolver, code: str, on: date) -> object:
        symbols: list[ProviderSymbol] = self._codes[code]
        return self._listings.get(symbols[-1].listing_id)

    monkeypatch.setattr(Resolver, "listing", latest)
    assert owners() != EXPECTED
