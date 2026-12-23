"""Fill models read each field from the moment it existed (P2-I12; BT §4.1)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from pipeline import Pipeline, utc
from synthetic_market import ALPHA, BETA, GAMMA, row

from qeq.core.errors import LookAheadError, NotFoundError
from qeq.data.pit.panel import Cell, SessionRange

DAY = date(2024, 4, 1)
OPEN, CLOSE = utc("2024-04-01T03:45:00"), utc("2024-04-01T10:00:00")
TICK = timedelta(microseconds=1)


@pytest.fixture
def pipeline(tmp_path: Path) -> Pipeline:
    made = Pipeline(tmp_path, utc("2026-12-22T09:00:00"))
    made.ingest([row(ALPHA, DAY, "101.50", open="101")])
    return made


def test_the_open_exists_at_the_open_and_the_rest_at_the_close(pipeline: Pipeline) -> None:
    with pipeline.reader() as reader:
        view = reader.execution([ALPHA.listing_id], SessionRange(DAY, DAY))
        assert view.field(ALPHA.listing_id, DAY, "open", at=OPEN) == Decimal(101)
        for name in ("high", "low", "close", "volume", "turnover", "vwap"):
            for early in (OPEN, CLOSE - TICK):
                with pytest.raises(LookAheadError):
                    view.field(ALPHA.listing_id, DAY, name, at=early)
        with pytest.raises(LookAheadError) as caught:
            view.field(ALPHA.listing_id, DAY, "open", at=OPEN - TICK)
        assert caught.value.details["field"] == "open"
        assert view.field(ALPHA.listing_id, DAY, "close", at=CLOSE) == Decimal("101.50")
        # The provider gave no average price, and the view does not make one up.
        assert view.field(ALPHA.listing_id, DAY, "vwap", at=CLOSE) is Cell.NO_OBSERVATION
        # Fills are no decisions: they do not count as reads of a decision view.
        assert not reader.reads


def test_reasons_instead_of_prices(pipeline: Pipeline) -> None:
    late = utc("2024-06-01T00:00:00")
    days = SessionRange(DAY, date(2024, 5, 1))
    with pipeline.reader() as reader:
        view = reader.execution([ALPHA.listing_id, BETA.listing_id, GAMMA.listing_id], days)
        assert view.field(BETA.listing_id, DAY, "close", at=late) is Cell.NO_OBSERVATION
        # Sunday; and 1 May, when only New York trades.
        for day in (date(2024, 4, 7), date(2024, 5, 1)):
            assert view.field(ALPHA.listing_id, day, "open", at=late) is Cell.NOT_A_SESSION
        alone = reader.execution([ALPHA.listing_id], days)
        with pytest.raises(NotFoundError):
            alone.field(BETA.listing_id, DAY, "open", at=late)


def test_a_fill_uses_the_corrected_price(pipeline: Pipeline) -> None:
    """The trade happened at the price that was right, not at the one first reported."""
    pipeline.ingest([row(ALPHA, DAY, "7.5")], utc("2026-12-23T09:00:00"))
    with pipeline.reader() as reader:
        view = reader.execution([ALPHA.listing_id], SessionRange(DAY, DAY))
        assert view.field(ALPHA.listing_id, DAY, "close", at=CLOSE) == Decimal("7.5")
