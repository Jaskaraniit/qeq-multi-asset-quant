"""Points 1 to 8 of the failure matrix for the whole pipeline (P2-I10; gate NG-3, AC-P2-11).

A process is killed at each point. A read then shows the old state or the new one, ``verify``
finds nothing wrong, and running the same command again gives the content of an
uninterrupted run.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import synthetic_market as market
from crash import DIED, run
from ingest_file import CLOCK, LOGIN, ingest, ingestion
from pg_stores import DATABASES, fresh_store

from qeq import bootstrap
from qeq.data.curated import verify_files
from qeq.data.model.bar_table import BarTable, logical_hash
from qeq.data.model.batch import BatchState
from qeq.infra.db.facts import PostgresStore
from qeq.infra.store.curated import FileCuratedStore

#: Point of the matrix, step at which the process dies, rows visible afterwards.
POINTS = [
    (1, "half written", 0),
    (2, "raw stored", 0),
    (3, "landed", 0),
    (4, "validated", 0),
    (5, "staging", 0),
    (6, "published", 0),
    (7, "registering", 0),
    (8, "committed", 5),
]


def visible(store: PostgresStore, root: Path) -> BarTable:
    files = FileCuratedStore(root)
    with store.unit_of_work() as unit:
        registered = unit.curated.all()
    assert verify_files(registered, files) == []
    return files.read(registered)


@pytest.fixture
def expected(tmp_path: Path) -> str:
    """The logical hash after one uninterrupted run, in a store of its own."""
    store = fresh_store(CLOCK)
    market.open_markets(store, CLOCK)
    folder = tmp_path / "expected"
    folder.mkdir()
    work, other = ingestion(DATABASES.login(store), folder, lambda name: None)
    ingest(work)
    other.engine.dispose()
    table = visible(store, folder)
    assert len(table) == 5
    return logical_hash(table)


@pytest.mark.parametrize(("point", "step", "rows"), POINTS)
def test_killed_at_a_point(tmp_path: Path, expected: str, point: int, step: str, rows: int) -> None:
    store = fresh_store(CLOCK)
    market.open_markets(store, CLOCK)
    root = tmp_path / "data"
    root.mkdir()
    environ = {LOGIN: DATABASES.login(store)}
    assert run("ingest_file", str(root), step, environ=environ) == DIED
    assert len(visible(store, root)) == rows, f"point {point}"
    assert run("ingest_file", str(root), "never", environ=environ) == 0
    assert logical_hash(visible(store, root)) == expected
    with store.unit_of_work() as unit:
        (batch,) = unit.batches.of_dataset("syn-bars")
        assert unit.batches.state(batch.batch_id) is BatchState.COMMITTED
        assert len(unit.batches.commits("syn-bars")) == 1


def test_the_command_line_repeats_safely(
    tmp_path: Path, expected: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """The same through ``qeq data ingest`` and ``qeq data verify``."""
    import json

    from ingest_file import file

    store = fresh_store(CLOCK)
    market.open_markets(store, CLOCK)
    root = tmp_path / "data"
    root.mkdir()
    bars = tmp_path / "bars.csv"
    bars.write_bytes(file())
    environ = {LOGIN: DATABASES.login(store), "QEQ_DATA_ROOT": str(root)}
    command = ["data", "ingest", str(bars), "--dataset", "syn-bars", "--mapping", "syn/1"]
    seen = []
    for _ in range(2):
        assert bootstrap.main(command, environ) == 0
        seen.append(json.loads(capsys.readouterr().out))
    assert [s["already_done"] for s in seen] == [False, True]
    assert {s["batch_id"] for s in seen} == {seen[0]["batch_id"]}
    assert (seen[0]["first"], seen[0]["records"], seen[0]["state"]) == (5, 5, "committed")
    assert logical_hash(visible(store, root)) == expected
    assert bootstrap.main(["data", "verify"], environ) == 0
    bars.write_text("nothing useful\n", encoding="utf-8")
    capsys.readouterr()
    assert bootstrap.main(command, environ) == 1
    assert json.loads(capsys.readouterr().out)["state"] == "quarantined"
    document = ["--correction", "manual", "--document", "x", "--document-date", "2024-04-02"]
    bars.write_bytes(file().replace(b"100.00", b"100.10", 1).replace(b"99.00", b"99.05", 1))
    assert bootstrap.main([*command, *document], environ) == 0
    assert json.loads(capsys.readouterr().out)["corrected"] == 1
