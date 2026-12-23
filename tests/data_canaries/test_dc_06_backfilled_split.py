"""DC-06: a split of 2015 is loaded in December 2026."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest
import synthetic_market as market
from pg_stores import fresh_store
from pipeline import Pipeline, memory_store, utc
from planted import import_actions, with_actions
from synthetic_market import ALPHA

from qeq.app.market_data.snapshot import CreateSnapshot, SnapshotRequest, Snapshots
from qeq.data.corporate_actions.repository import CORPORATE_ACTION
from qeq.data.model.corporate_actions import CorporateAction

STORES = {"memory": memory_store, "postgresql": fresh_store}
#: 20 May 2015 ends at 18:30 UTC in India.
PUBLIC = utc("2015-05-20T18:30:00")
SPLIT = {
    "reference": "S",
    "code": "ALPHA",
    "venue": "XNSE",
    "type": "split",
    "announcement_date": "2015-05-20",
    "ex_date": "2015-06-10",
    "shares_after": "2",
    "shares_before": "1",
}


def backfilled(root: Path, store: str) -> Pipeline:
    calendars = (market.calendar("xnse", date(2015, 1, 1), date(2015, 12, 31)),)
    now = utc("2026-12-22T09:00:00")
    pipeline = with_actions(Pipeline(root, now, STORES[store], calendars=calendars))
    assert import_actions(pipeline, SPLIT).commit is not None
    return pipeline


@pytest.mark.parametrize("store", sorted(STORES))
def test_it_was_public_in_2015(store: str, tmp_path: Path) -> None:
    pipeline = backfilled(tmp_path, store)
    with pipeline.reader() as reader:

        def seen(offset: timedelta) -> tuple[CorporateAction, ...]:
            return reader.corporate_actions(ALPHA.instrument_id, as_of=PUBLIC + offset)

        assert seen(timedelta(microseconds=-1)) == ()
        (split,) = seen(timedelta())
        assert (split.ex_date, split.available_at) == (date(2015, 6, 10), PUBLIC)
        assert split.recorded_at.year == 2026
        assert seen(timedelta(days=4000)) == (split,)


def test_the_canary_catches_a_filter_on_the_time_of_recording(tmp_path: Path) -> None:
    """Wrong variant, and the defect that P2-D04 corrects: the split appears in 2026."""
    pipeline = backfilled(tmp_path, "memory")
    with pipeline.store.unit_of_work() as unit:
        history = unit.history(CORPORATE_ACTION, instrument_id=ALPHA.instrument_id.value)
    after_the_split = utc("2015-07-01T00:00:00")
    assert [r for r in history if r.times.recorded_at <= after_the_split] == []


@pytest.mark.parametrize("store", sorted(STORES))
def test_an_older_snapshot_does_not_contain_it(store: str, tmp_path: Path) -> None:
    """QEQ did not have the record when the snapshot was made. A new one has it."""
    calendars = (market.calendar("xnse", date(2015, 1, 1), date(2015, 12, 31)),)
    pipeline = with_actions(
        Pipeline(tmp_path, utc("2026-12-21T09:00:00"), STORES[store], calendars=calendars)
    )
    day_before, later = utc("2026-12-21T00:00:00"), utc("2026-12-22T09:00:00")
    request = SnapshotRequest(("syn-actions", "syn-bars"), day_before)

    def seen(snapshot_id: str) -> tuple[CorporateAction, ...]:
        with Snapshots(pipeline.data).open(snapshot_id) as view:
            return view.bars("syn-bars").corporate_actions(ALPHA.instrument_id, as_of=day_before)

    older = CreateSnapshot(pipeline.data).run(request)
    assert import_actions(pipeline, SPLIT, at=later).commit is not None
    newer = CreateSnapshot(pipeline.data).run(request)
    assert newer != older
    assert seen(older) == ()
    assert [a.ex_date for a in seen(newer)] == [date(2015, 6, 10)]
