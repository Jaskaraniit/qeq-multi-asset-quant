"""Ingests one synthetic file; run by :mod:`crash` or DC-07 in its own process (P2-I10).

``ingest_file.py ROOT STEP``: ingest :func:`file` once and die at ``STEP``.
``ingest_file.py ROOT rounds N NAME OTHER``: ingest the file of each round at the same time
as the process ``OTHER``, and print one JSON line per round. Rounds from :data:`BAD` on hold
a file that is set aside.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import synthetic_market as market
from crash import dies_at
from pydantic import SecretStr

from qeq.app.market_data.ingest import IngestFile, Ingestion, IngestRequest, IngestResult
from qeq.core.time import FixedClock
from qeq.infra.config import DatabaseConfig
from qeq.infra.db.engine import create_engine_from
from qeq.infra.db.facts import PostgresStore
from qeq.infra.store.curated import FileCuratedStore
from qeq.infra.store.files import Step, no_step
from qeq.infra.store.raw import FileRawStore
from qeq.schema_catalog import build_schema_registry

LOGIN = "QEQ_DATABASE__URL"
CLOCK = FixedClock(datetime(2026, 12, 22, 9, tzinfo=UTC))


#: Rounds from this number on are about files that are set aside.
BAD = 1000


def file(number: int = 0) -> bytes:
    """One listing on five sessions, with values that depend on ``number``."""
    if number >= BAD:
        return market.csv_file([market.row(market.GAMMA, "2024-04-01", volume=f"-{number}")])
    made = market.calendar("xnys")
    days = [d for d, states in made.days.items() if states[-1].record.is_open]
    return market.csv_file(
        market.row(market.GAMMA, day, f"{100 + number}.{index:02d}")
        for index, day in enumerate(days[5 * number : 5 * number + 5])
    )


def ingestion(login: str, root: Path, step: Step) -> tuple[Ingestion, PostgresStore]:
    engine = create_engine_from(DatabaseConfig(url=SecretStr(login)))
    registry = build_schema_registry()
    store = PostgresStore(engine, registry, CLOCK)
    raw = FileRawStore(root, registry, step)
    curated = FileCuratedStore(root, step)
    return Ingestion(store.unit_of_work, raw, CLOCK, step, curated=curated), store


def ingest(work: Ingestion, number: int = 0) -> IngestResult:
    name = f"bars-{number}.csv"
    return work.run(IngestRequest("syn-bars", "syn/1", (IngestFile(name, file(number)),)))


def rounds(work: Ingestion, meeting: Path, numbers: range, name: str, other: str) -> None:
    for number in numbers:
        (meeting / f"{number}-{name}").touch()
        limit = time.monotonic() + 60
        while not (meeting / f"{number}-{other}").exists():
            if time.monotonic() > limit:
                raise TimeoutError(f"{other} did not come to round {number}")
        result = ingest(work, number)
        print(json.dumps([result.batch_id, result.state.value, result.already_done]), flush=True)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    if sys.argv[2] == "rounds":
        made, store = ingestion(os.environ[LOGIN], root, no_step)
        first, count = (int(n) for n in sys.argv[3].split("+"))
        numbers = range(first, first + count)
        rounds(made, root / "meeting", numbers, sys.argv[4], sys.argv[5])
    else:
        made, store = ingestion(os.environ[LOGIN], root, dies_at(sys.argv[2]))
        ingest(made)
    store.engine.dispose()
