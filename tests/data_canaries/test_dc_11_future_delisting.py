"""DC-11: a listing ended in 2021, and all of it is loaded today."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest
import synthetic_market as market
from pg_stores import fresh_store
from pipeline import Pipeline, memory_store, utc

STORES = {"memory": memory_store, "postgresql": fresh_store}
ENDED = market.Company(7, "ENDED", "XNSE", date(2015, 1, 1), date(2021, 7, 1), date(2021, 5, 14))
#: The announcement counts from the start of its day, the choice of the test's loader.
PUBLIC = utc("2021-05-13T18:30:00")


@pytest.mark.parametrize("store", sorted(STORES))
def test_a_decision_in_2018_does_not_see_the_end(store: str, tmp_path: Path) -> None:
    pipeline = Pipeline(tmp_path, utc("2026-12-22T09:00:00"), STORES[store], companies=(ENDED,))
    with pipeline.reader() as reader:
        for as_of, end in (
            (utc("2018-06-01T00:00:00"), None),
            (PUBLIC - timedelta(microseconds=1), None),
            (PUBLIC, date(2021, 7, 1)),
            (utc("2026-12-22T00:00:00"), date(2021, 7, 1)),
        ):
            listing = reader.listing(ENDED.listing_id, as_of=as_of)
            assert listing is not None
            assert listing.valid_to == end
            # On the days after the end it looks active until the end is known.
            assert listing.is_valid_on(date(2022, 1, 3)) is (end is None)
        assert reader.listing(ENDED.listing_id, as_of=utc("2014-06-01T00:00:00")) is None


def test_the_canary_catches_a_reader_of_the_latest_record(tmp_path: Path) -> None:
    """Wrong variant: the latest record knows in 2018 that the company disappears."""
    pipeline = Pipeline(tmp_path, utc("2026-12-22T09:00:00"), companies=(ENDED,))
    with pipeline.store.unit_of_work() as unit:
        assert unit.listings.get(ENDED.listing_id).valid_to == date(2021, 7, 1)
