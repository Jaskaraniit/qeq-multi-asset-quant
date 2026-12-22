"""Ingest one large file and one daily file (P2-I10, evidence only).

Usage::

    python benchmarks/ingestion.py [--listings 200] [--sessions 200]

Uses the in-memory catalog and real files, so the figures show QEQ's own work, not the
database's. They belong to the machine they were taken on.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tests" / "fixtures" / name) for name in ("market_data", "specs")]


def main() -> None:
    import synthetic_market as market
    from pipeline import Pipeline, utc

    parser = argparse.ArgumentParser()
    parser.add_argument("--listings", type=int, default=200)
    parser.add_argument("--sessions", type=int, default=200)
    options = parser.parse_args()
    companies = [market.Company(n, f"C{n}", "XNSE") for n in range(1, options.listings + 1)]
    made = market.calendar("xnse")
    days = [d for d, states in made.days.items() if states[-1].record.is_open]
    history, last = days[: options.sessions], days[options.sessions]
    with tempfile.TemporaryDirectory() as folder:
        pipeline = Pipeline(Path(folder), utc("2026-12-22T09:00:00"), companies=companies)
        for label, wanted in (("history", history), ("one more session", [last])):
            rows = [market.row(c, day) for day in wanted for c in companies]
            start = time.perf_counter()
            result = pipeline.ingest(rows)
            seconds = time.perf_counter() - start
            if result.commit is None:
                raise SystemExit("the benchmark file was set aside")
            print(
                f"{label:20s} {len(rows):8,d} rows {seconds:7.2f} s {len(rows) / seconds:8,.0f}/s"
            )


if __name__ == "__main__":
    main()
