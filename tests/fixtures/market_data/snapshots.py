"""A small complete store, its snapshot, and empty stores to rebuild it in (P2-I16)."""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Iterable, Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any

from fixings import import_values, value, with_series
from pipeline import Pipeline, memory_store, utc
from planted import import_actions, with_actions
from synthetic_market import ALPHA, BETA, GAMMA, csv_file, row
from universes import import_members, member, with_universes

from qeq.app.market_data import MarketData
from qeq.app.market_data.ingest import IngestFile, IngestRequest
from qeq.app.market_data.snapshot import CreateSnapshot, SnapshotRequest, Snapshots
from qeq.core.ids import DeterministicIdGenerator
from qeq.core.ports import Clock
from qeq.data.model.commit import Correction, Document
from qeq.infra.store.curated import FileCuratedStore, FileValueStore
from qeq.infra.store.raw import FileRawStore
from qeq.schema_catalog import build_schema_registry

NOW = utc("2026-12-22T09:00:00")
#: The end of the day on which the snapshot is made.
K = utc("2026-12-24T00:00:00")
DATASETS = ("syn-actions", "syn-bars", "syn-fx", "syn-members", "syn-rates")
UNIVERSES = ("syn-market", "syn-top")
REQUEST = SnapshotRequest(DATASETS, K, UNIVERSES)
JUNE = [f"2024-06-{day:02d}" for day in (3, 4, 5, 6, 7, 10, 11, 12, 13)]
SPLIT = {
    "reference": "S",
    "code": "ALPHA",
    "venue": "XNSE",
    "type": "split",
    "announcement_date": "2024-06-06",
    "ex_date": "2024-06-12",
    "shares_after": "2",
    "shares_before": "1",
}
#: Two raw files. The second also corrects a close of the first.
FIRST = csv_file(row(c, day, "100") for c in (ALPHA, BETA) for day in JUNE[:5])
SECOND = csv_file(row(c, day, "50") for c in (ALPHA, BETA, GAMMA) for day in JUNE[5:])
CORRECTION = csv_file([row(ALPHA, JUNE[1], "100.5")])


def full_store(
    root: Path,
    make: Callable[[Clock], Any] = memory_store,
    batches: Iterable[tuple[bytes, ...]] = ((FIRST,), (SECOND,)),
    **options: Any,
) -> Pipeline:
    """Every kind of data that Phase 2 stores, brought in as files."""
    pipeline = with_universes(with_series(with_actions(Pipeline(root, NOW, make, **options))))
    land(pipeline, FIRST, SECOND)
    for contents in batches:
        ingest(pipeline, contents)
    ingest(pipeline, (CORRECTION,), at=utc("2026-12-23T09:00:00"))
    import_actions(pipeline, SPLIT)
    import_members(pipeline, member("ALPHA", "2015-01-01"), member("BETA", "2015-01-01"))
    import_values(pipeline, value("2024-06-06", "83.25"), value("2024-06-07", "83.50"))
    import_values(pipeline, value("2024-06-06", "7.12", "syn-bill"), dataset="syn-rates")
    # A file that is set aside: it leaves nothing but a refused day.
    pipeline.ingest([row(BETA, "2024-06-14", "50", low="60")])
    pipeline.clock.set(utc("2026-12-24T09:00:00"))
    return pipeline


def land(pipeline: Pipeline, *contents: bytes) -> None:
    """The files arrive now, whichever batch takes them later."""
    from qeq.data.model.batch import RawPayload

    for number, content in enumerate(contents, start=1):
        name, received = f"bars-{number}.csv", NOW
        pipeline.raw.land(
            RawPayload("synthetic", "syn-bars", content, name, "file import", received)
        )


def ingest(pipeline: Pipeline, contents: Iterable[bytes], at: datetime | None = None) -> None:
    if at is not None:
        pipeline.clock.set(at)
    files = tuple(IngestFile(f"bars-{n}.csv", c) for n, c in enumerate(contents, start=1))
    done = pipeline.data.ingest(IngestRequest("syn-bars", "syn/1", files))
    assert done.commit is not None


def correct_by_hand(pipeline: Pipeline) -> None:
    pipeline.ingest(
        [row(BETA, JUNE[2], "99")],
        utc("2026-12-24T10:00:00"),
        correction=Correction.MANUAL,
        document=Document("Circular 7", date(2024, 6, 20)),
    )
    pipeline.clock.set(utc("2026-12-24T11:00:00"))


def create(pipeline: Pipeline, request: SnapshotRequest = REQUEST) -> str:
    return CreateSnapshot(pipeline.data).run(request)


def manifest(pipeline: Pipeline, snapshot_id: str) -> Any:
    with pipeline.store.unit_of_work() as unit:
        return unit.snapshots.get(snapshot_id).manifest


def empty(
    make: Callable[[Clock], Any] = memory_store,
) -> Callable[[Clock], AbstractContextManager[MarketData]]:
    """Opens the use cases over nothing at all."""

    @contextmanager
    def opened(clock: Clock) -> Iterator[MarketData]:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            root = Path(folder)
            yield MarketData(
                make(clock).unit_of_work,
                FileRawStore(root, build_schema_registry()),
                FileCuratedStore(root),
                FileValueStore(root),
                clock,
                DeterministicIdGenerator(99, start=NOW),
            )

    return opened


def everything(pipeline: Pipeline, snapshot_id: str, k: datetime = K) -> tuple[Any, ...]:
    """What each reader of the snapshot answers at ``k``."""
    from datetime import timedelta

    from qeq.data.pit.panel import SessionRange

    span, week = SessionRange(date(2024, 6, 3), date(2024, 6, 14)), timedelta(days=5000)
    listings = [c.listing_id for c in (ALPHA, BETA, GAMMA)]
    with Snapshots(pipeline.data).open(snapshot_id) as view:
        bars = view.bars("syn-bars")
        panel = bars.bars(listings, span, as_of=k)
        execution = bars.execution(listings, span)
        return (
            panel.snapshot_id,
            panel.days,
            panel.status.tobytes(),
            *(panel.words[name].tobytes() for name in sorted(panel.words)),
            bars.corporate_actions(ALPHA.instrument_id, as_of=k),
            bars.listing(BETA.listing_id, as_of=k),
            bars.identifiers(ALPHA.instrument_id, as_of=k),
            execution.field(ALPHA.listing_id, date(2024, 6, 4), "close", at=k),
            view.universes().members("syn-market", date(2024, 6, 7), as_of=k),
            view.universes().members("syn-top", date(2024, 6, 7), as_of=k),
            view.fixings("syn-fx").fixing("USD", "INR", as_of=k, max_age=week),
            view.rates("syn-rates").rate("syn-bill", as_of=k, max_age=week),
        )
