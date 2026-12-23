"""DC-01: facts that become public after K are added or changed."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
import synthetic_market as market
from pg_stores import fresh_store
from pipeline import Pipeline, memory_store, utc
from planted import import_actions, with_actions
from synthetic_market import ALPHA, BETA, row

from qeq.data.model.bar_table import BarTable
from qeq.data.model.knowledge import Recorder
from qeq.data.pit import reader as product
from qeq.data.pit.bars import visible_rows
from qeq.data.pit.panel import SessionRange

STORES = {"memory": memory_store, "postgresql": fresh_store}
#: Friday, 7 June 2024, after the close in India and before the publication at 14:30 UTC.
K = utc("2024-06-07T12:00:00")
RANGE = SessionRange(utc("2024-05-31T00:00:00").date(), utc("2024-06-07T00:00:00").date())
SPLIT = {
    "reference": "S",
    "code": "ALPHA",
    "venue": "XNSE",
    "type": "split",
    "ex_date": "2024-06-12",
    "shares_after": "2",
    "shares_before": "1",
}


def answers(pipeline: Pipeline, k: datetime) -> tuple[Any, ...]:
    """Everything that a decision at ``k`` can ask about ALPHA and BETA."""
    with pipeline.reader() as reader:
        panel = reader.bars([ALPHA.listing_id, BETA.listing_id], RANGE, as_of=k)
        return (
            panel.days,
            panel.currencies,
            panel.status.tobytes(),
            panel.availability.tobytes(),
            *(panel.words[name].tobytes() for name in sorted(panel.words)),
            reader.listing(BETA.listing_id, as_of=k),
            reader.corporate_actions(ALPHA.instrument_id, as_of=k),
            reader.identifiers(ALPHA.instrument_id, as_of=k),
        )


def before(pipeline: Pipeline) -> None:
    pipeline.ingest([row(c, f"2024-06-{d:02d}") for c in (ALPHA, BETA) for d in (3, 4, 5, 6)])


def later(pipeline: Pipeline) -> None:
    """A correction, the bar of 7 June, a split and the end of a listing."""
    pipeline.ingest(
        [row(ALPHA, "2024-06-04", "7.5"), row(BETA, "2024-06-07")], utc("2026-12-23T09:00:00")
    )
    import_actions(pipeline, SPLIT | {"announcement_date": "2024-06-07"})
    recorder = Recorder(pipeline.clock)
    end = utc("2024-06-13T00:00:00").date()
    closed = market.Company(BETA.number, BETA.code, BETA.venue, BETA.start, end).listing
    with pipeline.store.unit_of_work() as unit:
        times = recorder.modelled(end, utc("2024-06-09T18:30:00"), "announcement-day-end/1")
        unit.listings.put(closed, times)


@contextmanager
def by_recording(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Wrong: whatever is stored counts, whenever it became public."""

    def everything(table: BarTable, as_of: datetime, wanted: Any = None) -> Any:
        return visible_rows(table, utc("2027-01-01T00:00:00"), wanted)

    with monkeypatch.context() as patch:
        patch.setattr(product, "visible_rows", everything)
        yield


@pytest.mark.parametrize("store", sorted(STORES))
def test_later_facts_change_nothing_at_k(
    store: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pipeline = with_actions(Pipeline(tmp_path, utc("2026-12-22T09:00:00"), STORES[store]))
    before(pipeline)
    first = answers(pipeline, K)
    with by_recording(monkeypatch):
        careless = answers(pipeline, K)
    later(pipeline)
    assert answers(pipeline, K) == first
    # The facts are there: a later K sees all of them.
    now = answers(pipeline, utc("2026-12-30T00:00:00"))
    assert now[2] != first[2]  # the bar of 7 June
    assert now[4] != first[4]  # the corrected close
    assert now[-3] != first[-3]  # the end of BETA
    assert len(now[-2]) == 1  # the split
    # A reader that goes by what is stored is caught.
    with by_recording(monkeypatch):
        assert answers(pipeline, K) != careless
