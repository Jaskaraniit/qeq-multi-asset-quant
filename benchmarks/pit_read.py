"""Read 500 listings x 10 years as known at K (P2-I12; AC-P2-20).

Usage::

    python benchmarks/pit_read.py [--listings 500] [--years 10] [--runs 5]

Builds curated files once, then reads them in new processes and prints every time and the
median. One bar in a hundred has a later correction. The files are real Parquet with real
checksums; the catalog is in memory. The time covers the whole read: opening and checking
the files, choosing the visible revision, the reason for every empty cell, and the
conversion of the closes to ``float64``. It does not cover starting Python.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tests" / "fixtures" / name) for name in ("market_data", "specs")]
SCRIPT = str(Path(__file__).resolve())
LAST_YEAR = 2024
NOW = datetime(2026, 12, 22, tzinfo=UTC)
LIMIT = 2.0


def companies(count: int) -> list[Any]:
    import synthetic_market as market

    return [market.Company(n, f"C{n}", "XNSE", date(2010, 1, 1)) for n in range(1, count + 1)]


def sessions(first: int) -> dict[int, list[date]]:
    import synthetic_market as market

    made = market.calendar("xnse", date(first, 1, 1), date(LAST_YEAR, 12, 31))
    years: dict[int, list[date]] = {}
    for day, states in made.days.items():
        if states[-1].record.is_open:
            years.setdefault(day.year, []).append(day)
    return years


def year_table(ids: Sequence[str], days: Sequence[date], seed: int) -> Any:
    """Prices for one year, built as columns. Every hundredth bar gets a second revision."""
    from qeq.data.model.bar_table import BAR_TABLE, PRICES, BarTable

    rng = np.random.default_rng(seed)
    count = len(ids) * len(days)
    again = np.flatnonzero(rng.random(count) < 0.01)
    index = np.concatenate([np.arange(count), again])
    revision = np.concatenate([np.zeros(count, np.int32), np.ones(len(again), np.int32)])
    cents = rng.integers(1_000, 5_000_000, len(index))
    number = pa.Array.from_buffers(
        pa.decimal128(38, 9),
        len(index),
        [None, pa.py_buffer(np.stack([cents * 10**7, 0 * cents], axis=1).tobytes())],
    )
    ordinals = np.array([d.toordinal() - date(1970, 1, 1).toordinal() for d in days], np.int64)
    closes = ordinals[index % len(days)] * 86_400_000_000 + 10 * 3_600_000_000
    known = closes + np.where(revision == 0, 4.5, 24 * 40).astype(np.int64) * 3_600_000_000
    stamp = pa.timestamp("us", tz="UTC")
    none = pa.nulls(len(index), pa.decimal128(38, 9))
    names = pa.array(ids)
    columns = {
        "listing_id": names.take(pa.array(index // len(days))),
        "session_date": pa.array(ordinals[index % len(days)].astype(np.int32)).cast(pa.date32()),
        "revision": pa.array(revision),
        "status": pa.array(np.zeros(len(index), np.int8)),
        "cause": pa.array(revision.astype(np.int8)),
        "currency": pa.repeat("INR", len(index)),
        **dict.fromkeys((*PRICES, "volume"), number),
        "turnover": none,
        "vwap": none,
        "event_time": pa.array(closes).cast(stamp),
        "available_at": pa.array(known).cast(stamp),
        "availability_class": pa.array(np.full(len(index), 2, np.int8)),
        "availability_rule": pa.repeat("syn-eod/1", len(index)),
        "quality_flags": pa.array(np.zeros(len(index), np.int32)),
        "batch_id": pa.repeat("b-1", len(index)),
        "recorded_at": pa.repeat(pa.scalar(NOW, stamp), len(index)),
    }
    return BarTable(pa.Table.from_arrays([columns[n] for n in BAR_TABLE.names], schema=BAR_TABLE))


def build(folder: Path, listings: int, first: int) -> int:
    """Write one file for each year and note what the catalog would hold."""
    from qeq.data.model.curated import Partition
    from qeq.infra.store.curated import FileCuratedStore

    store, notes, rows = FileCuratedStore(folder), [], 0
    ids = [str(c.listing_id) for c in companies(listings)]
    for year, days in sessions(first).items():
        table = year_table(ids, days, year)
        file = store.write(Partition("syn-bars", "XNSE", year), f"b-{year}", table)
        rows += len(table)
        values = {
            name: str(getattr(file, name)) if name.endswith("session") else getattr(file, name)
            for name in file.__slots__
            if name != "partition"
        }
        notes.append(values | {"year": year})
    (folder / "files.json").write_text(json.dumps(notes), encoding="utf-8")
    return rows


def read(folder: Path, listings: int, first: int) -> dict[str, Any]:
    """One timed read in this process."""
    import synthetic_market as market

    from qeq.core.time import FixedClock
    from qeq.data.model.curated import CuratedFile, Partition
    from qeq.data.pit.panel import Cell, SessionRange
    from qeq.data.pit.reader import DatasetReader
    from qeq.infra.memory import MemoryStore
    from qeq.infra.store.curated import FileCuratedStore
    from qeq.schema_catalog import build_schema_registry

    clock = FixedClock(NOW)
    store = MemoryStore(build_schema_registry(), clock)
    made = companies(listings)
    calendar = market.calendar("xnse", date(first, 1, 1), date(LAST_YEAR, 12, 31))
    market.open_markets(store, clock, made, (calendar,))
    files = []
    for note in json.loads((folder / "files.json").read_text(encoding="utf-8")):
        partition = Partition("syn-bars", "XNSE", note.pop("year"))
        for name in ("first_session", "last_session"):
            note[name] = date.fromisoformat(note[name])
        files.append(CuratedFile(partition=partition, **note))
    ids = [c.listing_id for c in made]
    span = SessionRange(date(first, 1, 1), date(LAST_YEAR, 12, 31))
    with store.unit_of_work() as unit:
        reader = DatasetReader(unit, FileCuratedStore(folder), "syn-bars", files)
        start = time.perf_counter()
        panel = reader.bars(ids, span, as_of=datetime(LAST_YEAR + 1, 1, 2, tzinfo=UTC))
        panel.cells("close")
        seconds = time.perf_counter() - start
    return {"seconds": seconds, "bars": int((panel.status == Cell.PRESENT).sum())}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--listings", type=int, default=500)
    parser.add_argument("--years", type=int, default=10)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--record", action="store_true", help="report a miss, but do not fail")
    parser.add_argument("--read", type=Path, help="internal: read this folder once")
    options = parser.parse_args()
    first = LAST_YEAR - options.years + 1
    if options.read is not None:
        print(json.dumps(read(options.read, options.listings, first)))
        return 0
    with tempfile.TemporaryDirectory() as folder:
        rows = build(Path(folder), options.listings, first)
        command = [sys.executable, SCRIPT, "--read", folder]
        command += ["--listings", str(options.listings), "--years", str(options.years)]
        found = [
            json.loads(subprocess.run(command, check=True, capture_output=True, text=True).stdout)  # noqa: S603
            for _ in range(options.runs)
        ]
    times = [run["seconds"] for run in found]
    median = statistics.median(times)
    print(f"{platform.platform()}, Python {platform.python_version()}")
    print(f"{rows:,} rows, {found[0]['bars']:,} bars returned")
    print("seconds: " + ", ".join(f"{t:.2f}" for t in times))
    met = median <= LIMIT
    print(f"median {median:.2f} s, limit {LIMIT} s: {'met' if met else 'NOT MET'}")
    return 0 if met or options.record else 1


if __name__ == "__main__":
    sys.exit(main())
