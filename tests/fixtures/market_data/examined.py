"""Runs the blocking rules over synthetic files (P2-I09)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime
from typing import Any

import synthetic_datasets as syn
import synthetic_market as market

from qeq.core.time import FixedClock
from qeq.data.ingest.examine import examine
from qeq.data.ingest.normalise import Resolver
from qeq.data.providers import FileBarsAdapter
from qeq.data.validate import Validated
from qeq.infra.memory import MemoryStore
from qeq.schema_catalog import build_schema_registry

CLOCK = FixedClock(datetime(2026, 12, 22, 9, tzinfo=UTC))
BATCH = "b-" + "0" * 32


def memory(**options: Any) -> MemoryStore:
    store = MemoryStore(build_schema_registry(), CLOCK)
    market.open_markets(store, CLOCK, **options)
    return store


def check(
    store: Any,
    *files: Sequence[market.Row] | bytes,
    expected_day: date | None = None,
    **options: Any,
) -> Validated:
    """The verdict on each record of these files."""
    contents = [f if isinstance(f, bytes) else market.csv_file(f) for f in files]
    with store.unit_of_work() as unit:
        dataset = unit.datasets.declaration("syn-bars")
        resolver = Resolver("synthetic", unit.symbols, unit.listings, unit.instruments)
        calendars = {
            venue: unit.calendars.get(venue.lower())
            for venue in ("XNSE", "XNYS")
            if unit.calendars.versions(venue.lower())
        }
        adapter = FileBarsAdapter(syn.PROVIDER, options.pop("mapping", market.MAPPING))
        return examine(
            contents,
            adapter,
            dataset,
            resolver,
            calendars,
            batch_id=BATCH,
            expected_day=expected_day,
            **options,
        )


def broken(found: Validated) -> dict[int, tuple[str, ...]]:
    """For each rejected record, the rules it broke."""
    return {r.record: tuple(f.rule for f in r.findings) for r in found.rejections}


def rows_of(found: Iterable[Any]) -> list[tuple[Any, date]]:
    return [(c.listing_id, c.day) for c in found]
