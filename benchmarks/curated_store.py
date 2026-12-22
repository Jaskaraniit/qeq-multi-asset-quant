"""Write, hash, read and convert a large curated file (P2-I07, evidence only).

Usage::

    python benchmarks/curated_store.py [--listings 500] [--sessions 2520]

Prints one line per step. The figures belong to the machine they were taken on.
"""

from __future__ import annotations

import argparse
import platform
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import UUID

import numpy as np
import pyarrow as pa

from qeq.core.analytics import decimal_column_to_float64
from qeq.data.model.bar_table import BAR_TABLE, PRICES, BarTable, logical_hash
from qeq.data.model.curated import Partition
from qeq.infra.store.curated import FileCuratedStore


@contextmanager
def timed(label: str) -> Iterator[None]:
    start = time.perf_counter()
    yield
    print(f"{label:40s} {time.perf_counter() - start:8.2f} s")


def made(listings: int, sessions: int) -> BarTable:
    """Random-looking prices, built as columns. All sessions lie in one year's partition,
    so days repeat with rising revisions; only the size matters here."""
    count = listings * sessions
    rng = np.random.default_rng(1)
    ids = [str(UUID(f"019b76da-a800-7000-8000-{n:012x}")) for n in range(listings)]
    days = np.array(date(2024, 1, 1).toordinal() - date(1970, 1, 1).toordinal() + 0)
    offsets, revisions = (
        np.tile(np.arange(sessions), listings) % 366,
        (np.tile(np.arange(sessions), listings) // 366),
    )
    cents = rng.integers(1_000, 5_000_000, (len(PRICES) + 1, count))
    words = [np.stack([c * 10**7, np.zeros(count, np.int64)], axis=1) for c in cents]
    numbers = [
        pa.Array.from_buffers(pa.decimal128(38, 9), count, [None, pa.py_buffer(w.tobytes())])
        for w in words
    ]
    at = pa.array([datetime(2024, 12, 31, 10, tzinfo=UTC)] * count, pa.timestamp("us", tz="UTC"))
    none = pa.nulls(count, pa.decimal128(38, 9))
    columns = {
        "listing_id": pa.array(np.repeat(ids, sessions).tolist()),
        "session_date": pa.array((days + offsets).astype(np.int32)).cast(pa.date32()),
        "revision": pa.array(revisions.astype(np.int32)),
        "status": pa.array(np.zeros(count, np.int8)),
        "cause": pa.array(np.zeros(count, np.int8)),
        "currency": pa.array(["INR"] * count),
        **dict(zip((*PRICES, "volume"), numbers, strict=True)),
        "turnover": none,
        "vwap": none,
        "event_time": at,
        "available_at": at,
        "availability_class": pa.array(np.full(count, 2, np.int8)),
        "availability_rule": pa.array(["syn-eod/1"] * count),
        "quality_flags": pa.array(np.zeros(count, np.int32)),
        "batch_id": pa.array(["b-" + "0" * 32] * count),
        "recorded_at": at,
    }
    return BarTable(pa.Table.from_arrays([columns[n] for n in BAR_TABLE.names], schema=BAR_TABLE))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--listings", type=int, default=500)
    parser.add_argument("--sessions", type=int, default=2520)
    options = parser.parse_args()
    table = made(options.listings, options.sessions)
    print(f"{len(table):,} rows; {platform.platform()}; {platform.processor() or 'cpu'}")
    with tempfile.TemporaryDirectory() as folder:
        store = FileCuratedStore(Path(folder))
        with timed("logical hash"):
            logical_hash(table)
        with timed("stage (write, read back, two hashes)"):
            staged = store.stage(Partition("bench", "XNSE", 2024), "b-" + "0" * 32, table)
        with timed("publish"):
            file = store.publish(staged)
        print(f"{'file size':40s} {file.size / 1e6:8.1f} MB")
        with timed("read (checksum, unique rows)"):
            back = store.read([file])
        with timed("convert five columns to float64"):
            for name in (*PRICES, "volume"):
                column = back.arrow[name].chunk(0)
                words = np.frombuffer(column.buffers()[1], np.int64).reshape(-1, 2)
                decimal_column_to_float64(words, 9, purpose="benchmark")


if __name__ == "__main__":
    main()
