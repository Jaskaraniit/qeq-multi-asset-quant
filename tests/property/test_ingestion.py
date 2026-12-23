"""Repeating and reordering files changes nothing (P2-I10; AC-P2-10)."""

from __future__ import annotations

import tempfile
from datetime import date
from pathlib import Path

import synthetic_market as market
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from pipeline import Pipeline, utc
from synthetic_market import ALPHA, BETA, GAMMA, row

from qeq.data.model.bar_table import StoredBar

NOW = utc("2026-12-22T09:00:00")
DAYS = [date(2024, 4, d) for d in (1, 2, 3, 4, 5)]
BARS = [(c, d) for c in (ALPHA, BETA, GAMMA) for d in DAYS]


def content(rows: list[StoredBar]) -> set[tuple[object, ...]]:
    """All that a reader can see, without the names of batches and QEQ's own times."""
    return {
        (r.listing_id, r.session_date, r.revision, r.cause, r.available_at, r.values())
        for r in rows
    }


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    owner=st.lists(st.integers(0, 3), min_size=len(BARS), max_size=len(BARS)),
    order=st.permutations(range(4)),
    repeated=st.lists(st.integers(0, 3), max_size=3),
)
def test_order_and_repetition_do_not_matter(
    owner: list[int], order: list[int], repeated: list[int]
) -> None:
    """Four files with different bars, in any order and some of them twice."""
    files = {
        n: market.csv_file(row(c, d) for (c, d), o in zip(BARS, owner, strict=True) if o == n)
        for n in range(4)
        if n in owner
    }
    seen = []
    for sequence in (range(4), [*order, *repeated]):
        with tempfile.TemporaryDirectory() as folder:
            pipeline = Pipeline(Path(folder), NOW)
            for number in sequence:
                if number in files:
                    pipeline.ingest(files[number])
            rows = pipeline.rows()
        assert len(rows) == len(BARS)
        seen.append(content(rows))
    assert seen[0] == seen[1]
