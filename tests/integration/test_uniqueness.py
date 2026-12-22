"""No row identity is ever stored twice (P2-I07, P2-I10; AC-P2-09)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
import synthetic_bars as syn
from pg_stores import fresh_store
from store_bars import PARTITION, store_bars

from qeq.core.errors import ConflictError, DataIntegrityError
from qeq.core.time import FixedClock
from qeq.data.curated import CURATED_FILE, verify_files
from qeq.data.model.bar_table import BarTable
from qeq.infra.db.facts import PostgresStore, fact_problems
from qeq.infra.store.curated import FileCuratedStore
from qeq.infra.store.files import no_step

OTHER = "b-" + "2" * 32


@pytest.fixture
def store() -> PostgresStore:
    return fresh_store(FixedClock(syn.RECORDED))


def test_twice_in_one_file(tmp_path: Path) -> None:
    row = syn.bar(1, syn.days(1)[0])
    with pytest.raises(DataIntegrityError, match="more than once"):
        FileCuratedStore(tmp_path).stage(PARTITION, syn.BATCH, BarTable.from_rows([row, row]))


def test_twice_in_two_batches(store: PostgresStore, tmp_path: Path) -> None:
    store_bars(store, tmp_path, syn.table(), no_step)
    with pytest.raises(ConflictError, match="repeats rows that are stored"):
        store_bars(store, tmp_path, syn.table(count=1), no_step, OTHER)
    with store.unit_of_work() as unit:
        assert len(unit.curated.of_partition(PARTITION)) == 1


def test_twice_in_two_files_of_one_commit(store: PostgresStore, tmp_path: Path) -> None:
    files = FileCuratedStore(tmp_path)
    one, two = (files.publish(files.stage(PARTITION, b, syn.table())) for b in (syn.BATCH, OTHER))
    with pytest.raises(ConflictError), store.unit_of_work() as unit:
        unit.curated.register([one, two], files)
    with pytest.raises(ConflictError, match="registered already"), store.unit_of_work() as unit:
        unit.curated.register([one, one], files)
    with store.unit_of_work() as unit:
        assert unit.curated.all() == ()


def test_two_transactions_at_once(store: PostgresStore, tmp_path: Path) -> None:
    """Both see no registered file; only the first commit succeeds."""
    files = FileCuratedStore(tmp_path)
    one, two = (files.publish(files.stage(PARTITION, b, syn.table())) for b in (syn.BATCH, OTHER))
    first, second = store.unit_of_work(), store.unit_of_work()
    first.curated.register([one], files)
    second.curated.register([two], files)
    first.commit()
    with pytest.raises(ConflictError, match="retry"):
        second.commit()
    with store.unit_of_work() as unit:
        assert unit.curated.all() == (one,)
        assert fact_problems(unit, CURATED_FILE) == []


def test_a_duplicate_planted_past_the_checks(store: PostgresStore, tmp_path: Path) -> None:
    """The reader raises and never picks one row; ``verify`` reports it."""
    files = FileCuratedStore(tmp_path)
    one, two = (files.publish(files.stage(PARTITION, b, syn.table())) for b in (syn.BATCH, OTHER))
    with store.unit_of_work() as unit:
        for file in (one, two):
            unit.append(CURATED_FILE, file)
    with store.unit_of_work() as unit:
        registered = unit.curated.all()
    with pytest.raises(DataIntegrityError, match="more than once"):
        files.read(registered)
    (problem,) = verify_files(registered, files)
    assert "more than once" in problem


def test_verify_finds_a_record_that_does_not_match(tmp_path: Path) -> None:
    files = FileCuratedStore(tmp_path)
    file = files.publish(files.stage(PARTITION, syn.BATCH, syn.table()))
    assert verify_files([file], files) == []
    for change in ({"logical_hash": "0" * 64}, {"rows": 3}, {"sha256": "0" * 64}, {"size": 1}):
        (problem,) = verify_files([replace(file, **change)], files)
        assert problem.startswith(file.path)
