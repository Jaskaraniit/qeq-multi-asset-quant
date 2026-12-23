"""Which stored bar counts at a knowledge time, for whole tables (P2-I11, P2-I12).

The same definition as :func:`qeq.data.pit.selection.known_at`, on columns. A test compares
the two on generated tables.
"""

from __future__ import annotations

from datetime import datetime
from itertools import pairwise
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

from qeq.core.analytics import Float64Array, decimal_column_to_float64
from qeq.core.time import utc_instant
from qeq.data.model.bar_table import BarTable

__all__ = ["by_listing", "column", "floats", "latest_vintage", "visible_rows"]


def column(table: BarTable, name: str) -> Any:
    """A column as one array."""
    chunked = table.arrow[name]
    return chunked.chunk(0) if chunked.num_chunks else pa.array([], chunked.type)


def floats(table: BarTable, name: str, *, purpose: str) -> Float64Array:
    """A price or volume column as ``float64``, NaN where there is no value (P2-D03)."""
    held = column(table, name)
    if not len(held):
        return decimal_column_to_float64(np.zeros((0, 2), np.int64), 9, purpose=purpose)
    words = np.frombuffer(held.buffers()[1], np.int64, 2 * len(held), 16 * held.offset)
    valid = held.is_valid().to_numpy(zero_copy_only=False)
    return decimal_column_to_float64(words.reshape(-1, 2), 9, purpose=purpose, valid=valid)


def _integers(held: Any, kind: Any) -> Any:
    return held.cast(kind).to_numpy(zero_copy_only=False)


def visible_rows(table: BarTable, as_of: datetime, wanted: Any = None) -> Any:
    """The numbers of the rows that count at ``as_of``, one for each bar, by listing and
    session date. ``wanted`` marks the rows that are considered at all."""
    limit = pa.scalar(utc_instant(as_of, field_path="as_of"), pa.timestamp("us", tz="UTC")).value
    held = column(table, "available_at")
    if not len(held):
        return np.zeros(0, np.int64)
    # The stored microseconds. Where there is none, the number says nothing, so a row of
    # unknown availability is left out by its missing value and is never visible.
    known_since = np.frombuffer(held.buffers()[1], np.int64, len(held), 8 * held.offset)
    chosen = held.is_valid().to_numpy(zero_copy_only=False) & (known_since <= limit)
    if wanted is not None:
        chosen &= wanted
    rows = np.flatnonzero(chosen)
    if not len(rows):
        return rows
    names = column(table, "listing_id").dictionary_encode()
    rank = pc.rank(names.dictionary).to_numpy(zero_copy_only=False).astype(np.int64)
    listing = rank[names.indices.to_numpy(zero_copy_only=False)[rows]]
    day = _integers(column(table, "session_date"), pa.int32())[rows]
    # One number for each bar, in the order of listing and day. Files are sorted, so this is
    # nearly in order, and only the few bars with several revisions need the full rule.
    first = int(day.min())
    bar = listing * (int(day.max()) - first + 1) + (day - first)
    order = np.argsort(bar, kind="stable")
    ordered = bar[order]
    differs = ordered[1:] != ordered[:-1]
    if not differs.all():
        shared = np.zeros(len(order), np.bool_)
        shared[1:] |= ~differs
        shared[:-1] |= ~differs
        some = order[shared]
        revision = column(table, "revision").to_numpy(zero_copy_only=False)
        keys = (revision[rows[some]], known_since[rows[some]], bar[some])
        order[shared] = some[np.lexsort(keys)]
    return rows[order[np.append(differs, True)]]


def latest_vintage(table: BarTable, as_of: datetime) -> BarTable:
    """For each bar the row that counts at ``as_of``, by listing and session date. A bar
    without a visible row is absent. Withdrawn rows are kept."""
    return BarTable(table.arrow.take(pa.array(visible_rows(table, as_of), pa.int64())))


def by_listing(table: BarTable) -> dict[str, BarTable]:
    """The parts of a table that is ordered by listing."""
    names = column(table, "listing_id").dictionary_encode()
    codes = names.indices.to_numpy(zero_copy_only=False)
    starts = [0, *(np.flatnonzero(codes[1:] != codes[:-1]) + 1).tolist(), len(codes)]
    return {
        names.dictionary[int(codes[start])].as_py(): BarTable(table.arrow.slice(start, end - start))
        for start, end in pairwise(starts)
        if end > start
    }
