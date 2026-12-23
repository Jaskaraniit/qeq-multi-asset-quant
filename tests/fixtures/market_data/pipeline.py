"""The whole ingestion over a store and a folder, with a clock that the test moves (P2-I10)."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import synthetic_market as market

from qeq.app.market_data import MarketData
from qeq.app.market_data.ingest import (
    IngestFile,
    Ingestion,
    IngestRequest,
    IngestResult,
)
from qeq.core.ids import DeterministicIdGenerator, ListingId
from qeq.core.ports import Clock
from qeq.data.model.bar_table import BarTable, StoredBar, logical_hash
from qeq.data.pit.reader import DatasetReader
from qeq.infra.memory import MemoryStore
from qeq.infra.store.curated import FileCuratedStore, FileValueStore
from qeq.infra.store.files import Step, no_step
from qeq.infra.store.raw import FileRawStore
from qeq.schema_catalog import build_schema_registry

__all__ = ["MovingClock", "Pipeline", "memory_store"]


class MovingClock:
    """A clock set by the test. Each reading is a little later than the one before."""

    def __init__(self, now: datetime) -> None:
        self._now = now

    def set(self, now: datetime) -> None:
        self._now = now

    def now(self) -> datetime:
        self._now += timedelta(milliseconds=1)
        return self._now


def memory_store(clock: Clock) -> MemoryStore:
    return MemoryStore(build_schema_registry(), clock)


class Pipeline:
    def __init__(
        self,
        root: Path,
        now: datetime,
        make: Callable[[Clock], Any] = memory_store,
        step: Step = no_step,
        **options: Any,
    ) -> None:
        self.clock = MovingClock(now)
        self.store = make(self.clock)
        self.root = root
        market.open_markets(self.store, self.clock, **options)
        self.files = FileCuratedStore(root, step)
        self.raw = FileRawStore(root, build_schema_registry(), step)
        ids = DeterministicIdGenerator(1, start=now)
        self.values = FileValueStore(root, step)
        self.data = MarketData(
            self.store.unit_of_work, self.raw, self.files, self.values, self.clock, ids
        )
        self.step = step

    def ingest(
        self, rows: Iterable[market.Row] | bytes, at: datetime | None = None, **options: Any
    ) -> IngestResult:
        """Bring in one file, received at ``at``."""
        if at is not None:
            self.clock.set(at)
        content = rows if isinstance(rows, bytes) else market.csv_file(rows)
        settings: dict[str, Any] = {"dataset_id": "syn-bars", "mapping": "syn/1"} | options
        request = IngestRequest(files=(IngestFile("bars.csv", content),), **settings)
        run = Ingestion(
            self.store.unit_of_work, self.raw, self.clock, self.step, curated=self.files
        )
        return run.run(request)

    def table(self, dataset_id: str = "syn-bars") -> BarTable:
        """Every registered row of a dataset."""
        with self.store.unit_of_work() as unit:
            return self.files.read(unit.curated.of_dataset(dataset_id))

    def rows(self) -> list[StoredBar]:
        return self.table().sorted().rows()

    def revisions(self, listing_id: ListingId, day: date | str) -> list[StoredBar]:
        wanted = date.fromisoformat(day) if isinstance(day, str) else day
        return [r for r in self.rows() if (r.listing_id, r.session_date) == (listing_id, wanted)]

    @contextmanager
    def reader(self, dataset_id: str = "syn-bars") -> Iterator[DatasetReader]:
        with self.store.unit_of_work() as unit:
            yield DatasetReader(unit, self.files, dataset_id)

    def content(self) -> str:
        return logical_hash(self.table())


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)
