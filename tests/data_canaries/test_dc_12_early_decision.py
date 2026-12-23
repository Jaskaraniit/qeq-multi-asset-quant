"""DC-12: a decision at 16:30 on data that is published at 20:00 New York time."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest
from pg_stores import fresh_store
from pipeline import Pipeline, memory_store, utc
from synthetic_market import GAMMA, row

from qeq.data.model.dataset import AvailabilityRule
from qeq.data.pit import reader as product
from qeq.data.pit.panel import Cell, SessionRange

STORES = {"memory": memory_store, "postgresql": fresh_store}
#: Session, 16:30 and 20:00 in New York as UTC: five hours behind in winter, four in summer.
CASES = [
    (date(2024, 1, 17), utc("2024-01-17T21:30:00"), utc("2024-01-18T01:00:00")),
    (date(2024, 7, 17), utc("2024-07-17T20:30:00"), utc("2024-07-18T00:00:00")),
]


def seen(root: Path, make: Callable[..., object], stored: bool) -> list[tuple[Cell, Cell]]:
    pipeline = Pipeline(root, utc("2026-12-22T09:00:00"), make, companies=(GAMMA,))
    if stored:
        pipeline.ingest([row(GAMMA, day) for day, _, _ in CASES])
    found = []
    with pipeline.reader() as reader:
        for day, early, late in CASES:
            cells = [
                reader.bars([GAMMA.listing_id], SessionRange(day, day), as_of=k).status[0, 0]
                for k in (early, late)
            ]
            found.append((Cell(int(cells[0])), Cell(int(cells[1]))))
    return found


@pytest.mark.parametrize("store", sorted(STORES))
def test_nothing_before_publication_and_no_hint(store: str, tmp_path: Path) -> None:
    make = STORES[store]
    assert seen(tmp_path / "a", make, stored=True) == [(Cell.NOT_YET_AVAILABLE, Cell.PRESENT)] * 2
    # Without a value the early answer is the same, so it says nothing about the value.
    without = seen(tmp_path / "b", make, stored=False)
    assert without == [(Cell.NOT_YET_AVAILABLE, Cell.NO_OBSERVATION)] * 2


def test_the_canary_catches_half_an_hour_after_the_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Wrong variant: the general lag of 30 minutes instead of the dataset's own rule."""

    def general(rule: AvailabilityRule, session: object, calendar: object) -> object:
        return utc("2024-01-01T00:00:00")

    monkeypatch.setattr(product, "available_at", general)
    assert seen(tmp_path, memory_store, stored=False)[0][0] is Cell.NO_OBSERVATION
