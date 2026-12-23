"""DC-03: a history of 2015 is ingested today."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
import synthetic_market as market
from pipeline import Pipeline, utc
from synthetic_market import ALPHA, GAMMA, row

from qeq.core.enums import AvailabilityClass
from qeq.data.ingest import revisions
from qeq.data.model.bar_table import StoredBar

DAYS = [date(2015, 6, day) for day in range(8, 13)]
TODAY = utc("2026-12-22T09:00:00")


def backfill(root: Path) -> list[StoredBar]:
    calendars = tuple(
        market.calendar(n, date(2015, 1, 1), date(2015, 12, 31)) for n in ("xnse", "xnys")
    )
    pipeline = Pipeline(root, TODAY, calendars=calendars)
    pipeline.ingest([row(c, day) for c in (ALPHA, GAMMA) for day in DAYS])
    return pipeline.rows()


def caught(rows: list[StoredBar]) -> None:
    assert len(rows) == 10
    assert {r.availability_class for r in rows} == {AvailabilityClass.MODELLED}
    assert {r.availability_rule for r in rows} == {"syn-eod/1"}
    assert {r.recorded_at.year for r in rows} == {2026}
    assert {r.available_at.year for r in rows if r.available_at is not None} == {2015}
    assert all(r.available_at is not None and r.available_at > r.event_time for r in rows)


def test_nothing_of_a_backfill_is_observed(tmp_path: Path) -> None:
    caught(backfill(tmp_path))


def test_the_canary_catches_the_receipt_as_public_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Wrong variant: every receipt counts as an observation."""
    monkeypatch.setattr(revisions, "_contemporaneous", lambda *arguments: True)
    with pytest.raises(AssertionError):
        caught(backfill(tmp_path))
