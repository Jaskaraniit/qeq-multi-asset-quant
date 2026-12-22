"""DC-08: the process dies between publishing a file and registering it (gate NG-2)."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import synthetic_bars as syn
from crash import DIED, run
from pg_stores import DATABASES, fresh_store
from store_bars import LOGIN, PARTITION, store_bars

from qeq.core.time import FixedClock
from qeq.data.model.bar_table import BarTable, logical_hash
from qeq.infra.db.facts import PostgresStore
from qeq.infra.store.curated import FileCuratedStore
from qeq.infra.store.files import no_step

BEFORE = BarTable.from_rows([syn.bar(9, syn.days(1)[0], batch_id="b-" + "1" * 32)])


def visible(store: PostgresStore, root: Path) -> BarTable:
    """What a reader sees: the registered files and nothing else."""
    with store.unit_of_work() as unit:
        return FileCuratedStore(root).read(unit.curated.of_partition(PARTITION))


@pytest.mark.parametrize("database", ["postgresql"])
def test_a_killed_process_changes_nothing_that_is_visible(database: str, tmp_path: Path) -> None:
    store = fresh_store(FixedClock(syn.RECORDED))
    store_bars(store, tmp_path, BEFORE, no_step, "b-" + "1" * 32)
    old = logical_hash(visible(store, tmp_path))
    environ = {LOGIN: DATABASES.login(store)}
    assert run("store_bars", str(tmp_path), "published", environ=environ) == DIED

    # A read returns the old state, and recovery lists exactly the one file.
    assert logical_hash(visible(store, tmp_path)) == old
    files = FileCuratedStore(tmp_path)
    with store.unit_of_work() as unit:
        registered = unit.curated.all()
    later = datetime.now(UTC) + timedelta(hours=25)
    (left,) = files.leftovers(registered, later)
    assert left.name == f"part-{syn.BATCH}-0.parquet"
    assert files.leftovers(registered, datetime.now(UTC)) == ()  # may still be in use

    # A second run gives the logical content of an uninterrupted run.
    assert run("store_bars", str(tmp_path), "never", environ=environ) == 0
    whole = BarTable.concat([BEFORE, syn.table()])
    assert logical_hash(visible(store, tmp_path)) == logical_hash(whole)
    with store.unit_of_work() as unit:
        registered = unit.curated.all()
    assert files.discard(registered, later) == (left,)
    assert files.leftovers(registered, later) == ()
    assert logical_hash(visible(store, tmp_path)) == logical_hash(whole)


@pytest.mark.parametrize("database", ["postgresql"])
def test_the_canary_catches_a_reader_of_folders(database: str, tmp_path: Path) -> None:
    """A wrong variant that reads what lies in the folder would show uncommitted rows."""
    store = fresh_store(FixedClock(syn.RECORDED))
    environ = {LOGIN: DATABASES.login(store)}
    assert run("store_bars", str(tmp_path), "published", environ=environ) == DIED
    in_folder = [p for p in tmp_path.rglob("*.parquet") if os.path.getsize(p)]
    assert len(in_folder) == 1
    assert len(visible(store, tmp_path)) == 0
