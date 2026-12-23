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

__all__ = ["by_listing", "column", "floats", "latest_vintage"]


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


def latest_vintage(table: BarTable, as_of: datetime) -> BarTable:
    """For each bar the row that counts at ``as_of``, by listing and session date. A bar
    without a visible row is absent. Withdrawn rows are kept."""
    limit = pa.scalar(utc_instant(as_of, field_path="as_of"), pa.timestamp("us", tz="UTC"))
    known = BarTable(table.arrow.filter(pc.less_equal(table.arrow["available_at"], limit)))
    if not len(known):
        return known
    names = column(known, "listing_id").dictionary_encode()
    rank = pc.rank(names.dictionary).to_numpy(zero_copy_only=False)
    listing = rank[names.indices.to_numpy(zero_copy_only=False)]
    day = _integers(column(known, "session_date"), pa.int32())
    known_since = _integers(column(known, "available_at"), pa.int64())
    revision = column(known, "revision").to_numpy(zero_copy_only=False)
    order = np.lexsort((revision, known_since, day, listing))
    listing, day = listing[order], day[order]
    last = np.ones(len(order), np.bool_)
    last[:-1] = (listing[1:] != listing[:-1]) | (day[1:] != day[:-1])
    return BarTable(known.arrow.take(pa.array(order[last])))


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
