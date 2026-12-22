"""The curated store on real files (P2-I07; P2-D09)."""

from __future__ import annotations

import errno
import os
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import synthetic_bars as syn
from crash import DIED, run
from pg_stores import DATABASES, fresh_store
from store_bars import LOGIN, PARTITION

from qeq.core.errors import DataIntegrityError, StorageError
from qeq.core.time import FixedClock
from qeq.data.model.bar_table import BarTable, logical_hash
from qeq.infra.store.curated import FileCuratedStore


def test_rows_survive_the_disk(tmp_path: Path) -> None:
    store = FileCuratedStore(tmp_path)
    table = syn.table()
    file = store.publish(store.stage(PARTITION, syn.BATCH, table))
    assert file.path == (
        f"curated/bar_daily/syn-bars/venue=xnse/year=2024/part-{syn.BATCH}-0.parquet"
    )
    assert store.read([file]).rows() == table.sorted().rows()
    assert (file.rows, file.first_session, file.last_session) == (12, *syn.days(4)[::3])
    assert file.logical_hash == logical_hash(table)
    store.verify(file)
    assert list((tmp_path / "staging").iterdir()) == []


def test_a_name_is_never_used_twice(tmp_path: Path) -> None:
    store = FileCuratedStore(tmp_path)
    one, two = (store.publish(store.stage(PARTITION, syn.BATCH, syn.table())) for _ in range(2))
    assert one.path != two.path
    assert one.logical_hash == two.logical_hash


def test_files_may_be_read_in_any_order(tmp_path: Path) -> None:
    store = FileCuratedStore(tmp_path)
    rows = syn.table().rows()
    files = [
        store.publish(store.stage(PARTITION, f"b-{n:032x}", BarTable.from_rows(rows[n::3])))
        for n in range(3)
    ]
    assert logical_hash(store.read(files)) == logical_hash(store.read(files[::-1]))
    assert logical_hash(store.read(files)) == logical_hash(syn.table())
    assert len(store.read([])) == 0


def test_refusals(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = FileCuratedStore(tmp_path)
    with pytest.raises(StorageError, match="at least one row"):
        store.stage(PARTITION, syn.BATCH, BarTable.concat([]))

    def full(descriptor: int) -> None:
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))

    monkeypatch.setattr("os.fsync", full)
    with pytest.raises(StorageError) as caught:
        store.stage(PARTITION, syn.BATCH, syn.table())
    assert caught.value.details["errno"] == errno.ENOSPC
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


def test_a_disk_that_changes_the_file_is_noticed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = FileCuratedStore(tmp_path)
    real = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda self: real(self)[:-1])
    with pytest.raises(StorageError, match="other bytes"):
        store.stage(PARTITION, syn.BATCH, syn.table())
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


def test_the_folder_of_curated_files_cannot_be_made(tmp_path: Path) -> None:
    store = FileCuratedStore(tmp_path)
    staged = store.stage(PARTITION, syn.BATCH, syn.table())
    (tmp_path / "curated").write_text("a file", encoding="utf-8")
    with pytest.raises(StorageError, match="cannot publish"):
        store.publish(staged)


@pytest.mark.parametrize("content", [b"no parquet at all", None])
def test_a_file_of_another_kind_is_an_error(tmp_path: Path, content: bytes | None) -> None:
    from hashlib import sha256

    from qeq.data.model.curated import CuratedFile

    folder = tmp_path / "curated"
    folder.mkdir()
    path = folder / "x.parquet"
    if content is None:
        pq.write_table(pa.table({"a": [1]}), path)
    else:
        path.write_bytes(content)
    data = path.read_bytes()
    day = syn.days(1)[0]
    digest = sha256(data).hexdigest()
    file = CuratedFile(
        "curated/x.parquet", PARTITION, 1, syn.BATCH, 1, day, day, len(data), digest, "0" * 64
    )
    with pytest.raises(DataIntegrityError):
        FileCuratedStore(tmp_path).read([file])


@pytest.mark.parametrize(
    ("step", "rows", "left"),
    [
        ("staging", 0, 1),  # half a file in staging
        ("staged", 0, 1),
        ("published", 0, 1),  # point 6
        ("registering", 0, 1),  # point 7: transaction open, not committed
        ("committed", 12, 0),  # point 8: committed, response lost
        ("never", 12, 0),
    ],
)
def test_the_crash_matrix(tmp_path: Path, step: str, rows: int, left: int) -> None:
    store = fresh_store(FixedClock(syn.RECORDED))
    environ = {LOGIN: DATABASES.login(store)}
    assert run("store_bars", str(tmp_path), step, environ=environ) == (
        0 if step == "never" else DIED
    )
    files = FileCuratedStore(tmp_path)
    with store.unit_of_work() as unit:
        registered = unit.curated.all()
    assert len(files.read(registered)) == rows
    known = {file.path for file in registered}
    unknown = [
        p
        for p in tmp_path.rglob("*")
        if p.is_file() and p.relative_to(tmp_path).as_posix() not in known
    ]
    assert len(unknown) == left
    if not rows:
        assert run("store_bars", str(tmp_path), "never", environ=environ) == 0
        with store.unit_of_work() as unit:
            assert logical_hash(files.read(unit.curated.all())) == logical_hash(syn.table())
