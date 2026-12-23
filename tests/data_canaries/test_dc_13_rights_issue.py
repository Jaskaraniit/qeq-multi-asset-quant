"""DC-13: a rights issue lies inside the adjustment range, or outside it."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from pg_stores import fresh_store
from pipeline import Pipeline, memory_store, utc
from planted import import_actions, with_actions
from synthetic_market import ALPHA, row

from qeq.core.errors import DataValidationError
from qeq.data.corporate_actions import adjust as product
from qeq.data.corporate_actions.adjust import _COMPLEX, ADJ_NONE, ADJ_SPLIT, ADJ_SPLIT_DIVIDEND
from qeq.data.pit.panel import SessionRange

STORES = {"memory": memory_store, "postgresql": fresh_store}
LATE = utc("2026-12-30T00:00:00")
RIGHTS = {
    "reference": "R",
    "code": "ALPHA",
    "venue": "XNSE",
    "type": "rights",
    "announcement_date": "2024-06-03",
    "ex_date": "2024-06-12",
    "shares_after": "1",
    "shares_before": "5",
}
INSIDE = SessionRange(date(2024, 6, 10), date(2024, 6, 14))
OUTSIDE = [
    SessionRange(date(2024, 6, 12), date(2024, 6, 14)),  # begins with the ex-date
    SessionRange(date(2024, 6, 10), date(2024, 6, 11)),  # ends before it
]


def market(root: Path, store: str) -> Pipeline:
    pipeline = with_actions(Pipeline(root, utc("2026-12-22T09:00:00"), STORES[store]))
    pipeline.ingest([row(ALPHA, date(2024, 6, d), "100") for d in range(10, 15)])
    assert import_actions(pipeline, RIGHTS).commit is not None
    return pipeline


@pytest.mark.parametrize("store", sorted(STORES))
def test_inside_is_refused_and_outside_is_normal(store: str, tmp_path: Path) -> None:
    pipeline = market(tmp_path, store)
    with pipeline.reader() as reader:
        (rights,) = reader.corporate_actions(ALPHA.instrument_id, as_of=LATE)
        inside = reader.bars([ALPHA.listing_id], INSIDE, as_of=LATE)
        for method in (ADJ_SPLIT, ADJ_SPLIT_DIVIDEND):
            with pytest.raises(DataValidationError) as caught:
                reader.adjusted(inside, method=method)
            assert str(rights.ca_id) in caught.value.message  # the error names the action
            assert caught.value.details["reason"] == "unsupported_action"
        assert reader.adjusted(inside, method=ADJ_NONE).factors == ((),)
        for sessions in OUTSIDE:
            panel = reader.bars([ALPHA.listing_id], sessions, as_of=LATE)
            found = reader.adjusted(panel, method=ADJ_SPLIT_DIVIDEND)
            assert set(found.cells("close")[0][0].tolist()) == {100.0}


def test_the_canary_catches_a_method_that_skips_what_it_does_not_know(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Wrong variant: the rights issue is passed over, and a series comes back."""
    pipeline = market(tmp_path, "memory")
    careless = product.AdjustmentMethod(
        "adj_split", 1, "Split-adjusted price", ADJ_SPLIT.applied, frozenset()
    )
    assert ADJ_SPLIT.refused == _COMPLEX
    with pipeline.reader() as reader:
        inside = reader.bars([ALPHA.listing_id], INSIDE, as_of=LATE)
        assert reader.adjusted(inside, method=careless).factors == ((),)
