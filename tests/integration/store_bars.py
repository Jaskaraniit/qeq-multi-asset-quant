"""Stores one table of synthetic bars; run by :mod:`crash` in its own process."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import synthetic_bars as syn
from crash import dies_at
from pydantic import SecretStr

from qeq.core.time import FixedClock
from qeq.data.model.bar_table import BarTable
from qeq.data.model.curated import CuratedFile, Partition
from qeq.infra.config import DatabaseConfig
from qeq.infra.db.engine import create_engine_from
from qeq.infra.db.facts import PostgresStore
from qeq.infra.store.curated import FileCuratedStore
from qeq.infra.store.files import Step
from qeq.schema_catalog import build_schema_registry

PARTITION = Partition("syn-bars", "XNSE", 2024)
#: The environment variable that carries the login to the other process.
LOGIN = "QEQ_DATABASE__URL"


def store_bars(
    store: PostgresStore, root: Path, table: BarTable, step: Step, batch_id: str = syn.BATCH
) -> CuratedFile:
    """Stage, publish and register, with a step before the commit and after it."""
    files = FileCuratedStore(root, step)
    published = files.publish(files.stage(PARTITION, batch_id, table))
    with store.unit_of_work() as unit:
        unit.curated.register([published], files)
        step("registering")
    step("committed")
    return published


if __name__ == "__main__":
    url = SecretStr(os.environ[LOGIN])
    engine = create_engine_from(DatabaseConfig(url=url))
    made = PostgresStore(engine, build_schema_registry(), FixedClock(syn.RECORDED))
    store_bars(made, Path(sys.argv[1]), syn.table(), dies_at(sys.argv[2]))
