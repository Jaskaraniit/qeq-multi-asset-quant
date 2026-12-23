"""Adjusted series through the reader, before and after each action was known (P2-I13)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
from pipeline import Pipeline, utc
from planted import import_actions, with_actions
from synthetic_market import ALPHA, row

from qeq.core.errors import DataValidationError
from qeq.data.corporate_actions.adjust import ADJ_SPLIT, ADJ_SPLIT_DIVIDEND
from qeq.data.pit.panel import Cell, SessionRange

#: Announced on 5 June; ex-date Wednesday, 12 June 2024. Closes 100, 100, then 49.
SPLIT = {
    "reference": "S",
    "code": "ALPHA",
    "venue": "XNSE",
    "type": "split",
    "announcement_date": "2024-06-05",
    "ex_date": "2024-06-12",
    "shares_after": "2",
    "shares_before": "1",
}
WEEK = SessionRange(date(2024, 6, 10), date(2024, 6, 14))


@pytest.fixture
def pipeline(tmp_path: Path) -> Pipeline:
    made = with_actions(Pipeline(tmp_path, utc("2026-12-22T09:00:00")))
    closes = {10: "100", 11: "100", 12: "49", 13: "50", 14: "50"}
    made.ingest([row(ALPHA, date(2024, 6, d), c) for d, c in closes.items()])
    import_actions(made, SPLIT)
    return made


def closes(pipeline: Pipeline, as_of: str) -> list[Fraction | str]:
    with pipeline.reader() as reader:
        known = utc(as_of)
        last = min(WEEK.last, known.date())
        panel = reader.bars([ALPHA.listing_id], SessionRange(WEEK.first, last), as_of=known)
        found = reader.adjusted(panel, method=ADJ_SPLIT)
        assert found.as_of == known
        return [
            found.exact("close", 0, n)
            if panel.status[0, n] == Cell.PRESENT
            else Cell(int(panel.status[0, n])).name
            for n in range(len(panel.days))
        ]


def test_a_known_split_counts_once_its_session_is_in_the_data(pipeline: Pipeline) -> None:
    # During the ex-date the split is public, but its bar comes at 14:30 UTC.
    assert closes(pipeline, "2024-06-12T12:00:00") == [100, 100, "NOT_YET_AVAILABLE"]
    assert closes(pipeline, "2024-06-12T14:30:00") == [50, 50, 49]
    assert closes(pipeline, "2026-12-30T00:00:00") == [50, 50, 49, 50, 50]


def test_later_facts_change_no_earlier_series(pipeline: Pipeline) -> None:
    before = closes(pipeline, "2024-06-13T18:00:00")
    # A dividend and a change of the split, both announced later.
    dividend = SPLIT | {
        "reference": "D",
        "type": "cash_dividend",
        "announcement_date": "2024-06-14",
        "ex_date": "2024-06-14",
        "shares_after": "",
        "shares_before": "",
        "cash_amount": "1",
        "cash_currency": "INR",
    }
    changed = SPLIT | {"shares_after": "3", "changed_on": "2024-06-14"}
    import_actions(pipeline, dividend, changed, at=utc("2026-12-23T09:00:00"))
    assert closes(pipeline, "2024-06-13T18:00:00") == before
    assert closes(pipeline, "2026-12-30T00:00:00")[0] == Fraction(100, 3)


def test_the_raw_rows_are_untouched(pipeline: Pipeline) -> None:
    before = pipeline.content()
    with pipeline.reader() as reader:
        panel = reader.bars([ALPHA.listing_id], WEEK, as_of=utc("2026-12-30T00:00:00"))
        reader.adjusted(panel, method=ADJ_SPLIT_DIVIDEND).cells("close")
    assert pipeline.content() == before


def test_a_panel_of_other_data_is_refused(pipeline: Pipeline) -> None:
    with pipeline.reader() as reader:
        panel = reader.bars([ALPHA.listing_id], WEEK, as_of=utc("2026-12-30T00:00:00"))
        with pytest.raises(DataValidationError) as caught:
            reader.adjusted(replace(panel, dataset_id="other"), method=ADJ_SPLIT)
        assert caught.value.details["reason"] == "other_data"
        again: Any = reader.adjusted(panel, method=ADJ_SPLIT)
        with pytest.raises(DataValidationError) as caught:
            reader.adjusted(again, method=ADJ_SPLIT)
        assert caught.value.details["reason"] == "not_raw"
