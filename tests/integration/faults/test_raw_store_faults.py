"""The raw store under crashes and disk errors (P2-I06; failure points 1 and 2)."""

from __future__ import annotations

import errno
import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from crash import DIED, run
from land_raw import payload

from qeq.core.errors import StorageError
from qeq.infra.store import files
from qeq.infra.store.raw import FileRawStore
from qeq.schema_catalog import build_schema_registry


def store(root: Path, step: Callable[[str], None] = files.no_step) -> FileRawStore:
    return FileRawStore(root, build_schema_registry(), step)


def visible(root: Path) -> list[str]:
    return sorted(p.suffix for p in root.rglob("*") if p.is_file())


@pytest.mark.parametrize(
    ("step", "left"),
    [
        ("half written", [".part"]),  # point 1: raw bytes partly written
        ("written", [".part"]),
        ("raw stored", [".bin"]),  # point 2: complete, not described or in the catalog
        ("never", [".bin", ".json"]),
    ],
)
def test_a_killed_process_leaves_nothing_or_all(tmp_path: Path, step: str, left: list[str]) -> None:
    assert run("land_raw", str(tmp_path), step) == (0 if step == "never" else DIED)
    assert visible(tmp_path) == left
    # Nothing half written can be opened, and the same landing completes the work.
    raw = store(tmp_path).land(payload())
    assert store(tmp_path).open(raw) == payload().content
    assert [p for p in visible(tmp_path) if p != ".part"] == [".bin", ".json"]


@pytest.mark.parametrize("code", [errno.ENOSPC, errno.EROFS, errno.EACCES, errno.EIO])
def test_disk_errors_are_reported_and_leave_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    def fails(descriptor: int) -> None:
        raise OSError(code, os.strerror(code))

    monkeypatch.setattr("os.fsync", fails)
    with pytest.raises(StorageError) as caught:
        store(tmp_path).land(payload())
    assert caught.value.details["errno"] == code
    assert visible(tmp_path) == []
    monkeypatch.undo()
    assert store(tmp_path).open(store(tmp_path).land(payload())) == payload().content


def test_a_disk_that_returns_other_bytes_is_noticed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def damaged(name: str) -> None:
        if name == "written":
            (part,) = tmp_path.rglob("*.part")
            part.write_bytes(b"other")

    with pytest.raises(StorageError, match="other bytes"):
        store(tmp_path, damaged).land(payload())
    assert visible(tmp_path) == []


def test_the_folder_cannot_be_made(tmp_path: Path) -> None:
    (tmp_path / "raw").write_text("a file, not a folder", encoding="utf-8")
    with pytest.raises(StorageError):
        store(tmp_path).land(payload())


def test_another_writer_may_be_first(tmp_path: Path) -> None:
    """The name is taken between writing and publishing: the bytes are compared."""
    other: list[Any] = []

    def overtaken(name: str) -> None:
        if name == "written" and not other:
            other.append(None)
            with ThreadPoolExecutor(1) as pool:
                other.append(pool.submit(store(tmp_path).land, payload()).result())

    raw = store(tmp_path, overtaken).land(payload())
    assert raw == other[1]
    assert visible(tmp_path) == [".bin", ".json"]
