"""DC-09: a registered file is altered or deleted on disk (gate NG-2)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
import synthetic_bars as syn
from pg_stores import DATABASES, fresh_store
from store_bars import PARTITION, store_bars

from qeq import bootstrap
from qeq.core.errors import DataIntegrityError
from qeq.core.time import FixedClock
from qeq.data.model.curated import CuratedFile
from qeq.infra.store.curated import FileCuratedStore
from qeq.infra.store.files import no_step


def flip_one_byte(path: Path) -> None:
    content = bytearray(path.read_bytes())
    content[len(content) // 2] ^= 1
    path.chmod(0o644)
    path.write_bytes(content)


def delete(path: Path) -> None:
    path.chmod(0o644)
    path.unlink()


@pytest.mark.parametrize("database", ["postgresql"])
@pytest.mark.parametrize("damage", [flip_one_byte, delete])
def test_a_damaged_file_stops_the_read_and_fails_verify(
    database: str,
    damage: Callable[[Path], None],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    store = fresh_store(FixedClock(syn.RECORDED))
    file = store_bars(store, tmp_path, syn.table(), no_step)
    sound = syn.table(listings=1, count=1)
    other = store_bars(
        store,
        tmp_path,
        type(sound).from_rows([syn.bar(8, day) for day in syn.days(2)]),
        no_step,
        "b-" + "2" * 32,
    )
    environ = {
        "QEQ_DATABASE__URL": DATABASES.login(store),
        "QEQ_DATA_ROOT": str(tmp_path),
    }
    assert bootstrap.main(["data", "verify"], environ) == 0
    assert capsys.readouterr().out == "0 problem(s)\n"

    damage(tmp_path / file.path)
    with store.unit_of_work() as unit:
        registered = unit.curated.of_partition(PARTITION)
    assert set(registered) == {file, other}
    # The whole read fails and names the file, although another file is sound.
    with pytest.raises(DataIntegrityError) as caught:
        FileCuratedStore(tmp_path).read(registered)
    assert caught.value.details["file"] == file.path
    assert bootstrap.main(["data", "verify"], environ) == 1
    out = capsys.readouterr().out
    assert file.path in out
    assert other.path not in out
    assert out.endswith("1 problem(s)\n")


def test_the_canary_catches_a_reader_without_checksums(tmp_path: Path) -> None:
    """A wrong variant that only parses the file misses a change of the registered bytes."""
    files = FileCuratedStore(tmp_path)
    file = files.publish(files.stage(PARTITION, syn.BATCH, syn.table()))
    replacement = files.publish(files.stage(PARTITION, "b-" + "3" * 32, syn.table(count=2)))
    path = tmp_path / file.path
    path.chmod(0o644)
    path.write_bytes((tmp_path / replacement.path).read_bytes())

    def unchecked(record: CuratedFile) -> int:
        return len(FileCuratedStore(path.parent)._parse(record, path.read_bytes()))

    assert unchecked(file) == 6  # reads six rows without a complaint
    with pytest.raises(DataIntegrityError):
        files.read([file])
