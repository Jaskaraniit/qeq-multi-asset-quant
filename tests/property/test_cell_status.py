"""Every cell has exactly one outcome, and each outcome occurs (P2-I12; AC-P2-14)."""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pytest
import synthetic_market as market
from hypothesis import given, settings
from pipeline import Pipeline, utc
from synthetic_market import ALPHA, BETA, GAMMA, row
from worlds import FIRST, LAST, World, instants, listing_id, reader, worlds

from qeq.core.enums import AvailabilityClass
from qeq.core.errors import NotFoundError
from qeq.data.model.commit import Scope
from qeq.data.pit.panel import Cell, SessionRange

LATE = utc("2026-12-30T00:00:00")
GONE = market.Company(8, "GONE", "XNSE", end=date(2024, 4, 4))
WEEK = SessionRange(date(2024, 4, 1), date(2024, 4, 5))


@settings(max_examples=300, deadline=None)
@given(worlds(), instants)
def test_values_and_reasons_never_mix(world: World, k: datetime) -> None:
    listings = [listing_id(n) for n in range(len(world.lives))]
    panel = reader(world).bars(listings, SessionRange(FIRST, LAST), as_of=k)
    assert panel.status.shape == (len(listings), len(panel.days))
    present = panel.status == Cell.PRESENT
    assert set(np.unique(panel.status).tolist()) <= {int(c) for c in Cell}
    for field in ("open", "high", "low", "close", "volume"):
        values, status = panel.cells(field)
        assert status is panel.status
        assert np.array_equal(np.isfinite(values), present)
        assert not panel.words[field][~present].any()  # nothing is left where nothing is
    assert np.array_equal(panel.availability >= 0, present)
    assert sum(panel.profile.values()) == int(present.sum())


def test_each_reason_occurs_where_it_should(tmp_path: Path) -> None:
    """One week of April 2024. Every cell is worked out by hand."""
    pipeline = Pipeline(tmp_path, utc("2026-12-22T09:00:00"), companies=(ALPHA, BETA, GAMMA, GONE))
    pipeline.ingest([row(ALPHA, f"2024-04-0{d}") for d in (1, 2, 3)] + [row(GONE, "2024-04-01")])
    # The provider's complete file of 2 April no longer has ALPHA; one row of BETA is broken,
    # and 100 good rows of another venue keep the file below the limit.
    others = [row(GAMMA, d) for d in market.calendar("xnys").days if d.weekday() < 5]
    calendar = market.calendar("xnys").days
    others = [
        r for r in others if calendar[date.fromisoformat(r["session_date"])][-1].record.is_open
    ]
    complete = (Scope("XNSE", date(2024, 4, 2), date(2024, 4, 2)),)
    broken = [row(BETA, "2024-04-03", volume="-1")]
    assert pipeline.ingest([*others, *broken], complete=complete).commit is not None

    names = {ALPHA: "ALPHA", BETA: "BETA", GONE: "GONE"}
    with pipeline.reader() as reader_:
        panel = reader_.bars([c.listing_id for c in names], WEEK, as_of=LATE)
        early = reader_.bars([ALPHA.listing_id], WEEK, as_of=utc("2024-04-05T12:00:00"))
        both = SessionRange(date(2024, 3, 29), date(2024, 5, 1))
        mixed = reader_.bars([ALPHA.listing_id, GAMMA.listing_id], both, as_of=LATE)
        assert reader_.reads[AvailabilityClass.MODELLED] == sum(
            p.profile[AvailabilityClass.MODELLED] for p in (panel, early, mixed)
        )
    gap = Cell.NO_OBSERVATION
    found = {
        name: [Cell(int(s)) for s in panel.status[at]] for at, name in enumerate(names.values())
    }
    assert found == {
        "ALPHA": [Cell.PRESENT, Cell.WITHDRAWN, Cell.PRESENT, gap, gap],
        "BETA": [gap, gap, Cell.REJECTED, *[gap] * 2],
        "GONE": [Cell.PRESENT, *[gap] * 2, *[Cell.NOT_LISTED] * 2],
    }
    assert Cell(int(early.status[0, -1])) is Cell.NOT_YET_AVAILABLE
    # The withdrawal came in 2026: until then the bar of 2 April counts.
    assert Cell(int(early.status[0, 1])) is Cell.PRESENT
    # 1 May: a holiday in India, a session in New York.
    assert mixed.days[-1] == date(2024, 5, 1)
    assert [Cell(int(s)) for s in mixed.status[:, -1]] == [Cell.NOT_A_SESSION, Cell.PRESENT]


def test_a_value_is_never_given_out_for_a_gap(tmp_path: Path) -> None:
    pipeline = Pipeline(tmp_path, utc("2026-12-22T09:00:00"))
    pipeline.ingest([row(ALPHA, "2024-04-01", "101.50")])
    with pipeline.reader() as reader_:
        panel = reader_.bars([ALPHA.listing_id, BETA.listing_id], WEEK, as_of=LATE)
        with pytest.raises(ValueError, match="once"):
            reader_.bars([ALPHA.listing_id] * 2, WEEK, as_of=LATE)
        with pytest.raises(NotFoundError):
            reader_.bars([market.Company(99, "X", "XNSE").listing_id], WEEK, as_of=LATE)
    assert str(panel.exact("close", 0, 0)) == "101.500000000"
    assert panel.currencies == ("INR", None)
    for place, reason in (((0, 1), "no_observation"), ((1, 0), "no_observation")):
        with pytest.raises(NotFoundError) as caught:
            panel.exact("close", *place)
        assert caught.value.details["reason"] == reason
    with pytest.raises(NotFoundError) as caught:
        panel.cells("vwap")  # not asked for
    assert caught.value.details["reason"] == "field"
    with pytest.raises(ValueError, match="read-only"):
        panel.status[0, 0] = 0
    assert Counter(panel.status.reshape(-1).tolist())[Cell.PRESENT] == 1
