"""DC-07: two operating-system processes ingest the same file at once (gate NG-3)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import crash
import pytest
import synthetic_market as market
from ingest_file import BAD, CLOCK, LOGIN, file, ingest, ingestion
from pg_stores import DATABASES, fresh_store

from qeq.data.curated import verify_files
from qeq.data.model.bar_table import logical_hash
from qeq.infra.db.facts import PostgresStore
from qeq.infra.store.curated import FileCuratedStore

ROUNDS = 20
SCRIPT = Path(crash.__file__).with_name("ingest_file.py")


def started(root: Path, login: str, first: int, name: str, other: str) -> subprocess.Popen[str]:
    environ = {
        **{k: v for k, v in os.environ.items() if not k.startswith("COV_")},
        "PYTHONPATH": os.pathsep.join(crash.PATHS),
        LOGIN: login,
    }
    command = [sys.executable, str(SCRIPT), str(root), "rounds", f"{first}+{ROUNDS}", name, other]
    return subprocess.Popen(  # noqa: S603 - a script of this repository
        command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", env=environ
    )


def together(root: Path, login: str, first: int = 0) -> list[tuple[list[Any], list[Any]]]:
    """What both processes report for each round."""
    (root / "meeting").mkdir()
    processes = [started(root, login, first, *names) for names in (("a", "b"), ("b", "a"))]
    try:
        # Both at once: if one stops, the other waits for it and then stops too, and the
        # message of the first one is what matters.
        with ThreadPoolExecutor(2) as pool:
            said = list(pool.map(lambda p: p.communicate(timeout=300), processes))
    finally:
        for process in processes:
            process.kill()
            process.wait()
    errors = [f"process {n}:\n{err}" for n, (_, err) in zip("ab", said, strict=True)]
    assert [p.returncode for p in processes] == [0, 0], "\n".join(errors)
    outputs = [[json.loads(line) for line in out.splitlines()] for out, _ in said]
    return list(zip(*outputs, strict=True))


@pytest.mark.parametrize("database", ["postgresql"])
def test_two_processes_give_one_batch_and_one_set_of_rows(database: str, tmp_path: Path) -> None:
    store: PostgresStore = fresh_store(CLOCK)
    market.open_markets(store, CLOCK)
    pairs = together(tmp_path, DATABASES.login(store))

    files = FileCuratedStore(tmp_path)
    with store.unit_of_work() as unit:
        batches = unit.batches.of_dataset("syn-bars")
        registered = unit.curated.all()
        states = {unit.batches.state(b.batch_id).value for b in batches}
        assert len(unit.batches.commits("syn-bars")) == ROUNDS
    assert (len(batches), len(registered), states) == (ROUNDS, ROUNDS, {"committed"})
    assert len(pairs) == ROUNDS
    for one, two in pairs:
        assert one[0] == two[0]  # the same batch
        assert (one[1], two[1]) == ("committed", "committed")
        assert sorted([one[2], two[2]]) == [False, True]  # exactly one did the work
    table = files.read(registered)  # raises if a row identity occurs twice
    assert len(table) == 5 * ROUNDS
    assert verify_files(registered, files) == []

    # The same content as one process working alone.
    alone = fresh_store(CLOCK)
    market.open_markets(alone, CLOCK)
    folder = tmp_path / "alone"
    folder.mkdir()
    work, other = ingestion(DATABASES.login(alone), folder, lambda name: None)
    for number in range(ROUNDS):
        ingest(work, number)
    with other.unit_of_work() as unit:
        expected = logical_hash(FileCuratedStore(folder).read(unit.curated.all()))
    other.engine.dispose()
    assert logical_hash(table) == expected
    assert file(0) != file(1)


@pytest.mark.parametrize("database", ["postgresql"])
def test_two_processes_may_set_the_same_file_aside(database: str, tmp_path: Path) -> None:
    """Both come to the same verdict; neither fails, and nothing is stored."""
    store: PostgresStore = fresh_store(CLOCK)
    market.open_markets(store, CLOCK)
    for one, two in together(tmp_path, DATABASES.login(store), BAD):
        assert (one[0], one[1]) == (two[0], two[1])
        assert one[1] == "quarantined"
    with store.unit_of_work() as unit:
        assert unit.curated.all() == ()
        assert len(unit.batches.of_dataset("syn-bars")) == ROUNDS
