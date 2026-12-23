"""The curated store: Parquet files of bars, fixings and rates (P2-I07, P2-I15; P2-D02, P2-D09).

``curated/<kind>/<dataset>/venue=<mic>/year=<yyyy>/part-<batch>-<n>.parquet``. A file is
written to ``staging/``, read back, and then given a name that was never used. It counts
for readers only when the catalog has registered it.
"""

from __future__ import annotations

import io
import os
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path, PurePosixPath
from typing import Any, Final

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from qeq.core.errors import DataIntegrityError, StorageError
from qeq.core.time import utc_instant
from qeq.data.model.bar_table import BarTable
from qeq.data.model.curated import CuratedFile, Partition
from qeq.data.model.rates import ValueTable
from qeq.data.model.stored_table import StoredTable, logical_hash
from qeq.infra.store.files import Step, build_path, no_step, publish, remove, temporary

__all__ = ["LEFTOVER_AGE", "FileCuratedStore", "FileTableStore", "FileValueStore", "StagedFile"]

#: A file without a record may belong to a running process until it is this old.
LEFTOVER_AGE: Final = timedelta(hours=24)


@dataclass(frozen=True, slots=True)
class StagedFile:
    """A complete, checked file that is not published yet."""

    location: Path
    #: The record it will have; its ``path`` is only set by publishing.
    record: CuratedFile


def _damaged(file: CuratedFile, message: str) -> DataIntegrityError:
    return DataIntegrityError(
        f"{file.path}: {message}", details={"file": file.path, "reason": "damaged_file"}
    )


class FileTableStore[T: StoredTable]:
    """Files of one kind of table in a folder."""

    #: The class of the tables; set by each store.
    table: type[T]

    def __init__(self, root: Path, step: Step = no_step) -> None:
        self._root = root
        self._step = step

    def _folder(self, partition: Partition) -> tuple[str, ...]:
        return (
            "curated",
            self.table.KIND,
            partition.dataset_id,
            f"venue={partition.venue.lower()}",
            f"year={partition.year}",
        )

    def stage(self, partition: Partition, batch_id: str, rows: T) -> StagedFile:
        """Write the rows to a temporary file, flush it, read it back and compare."""
        if not len(rows):
            raise StorageError("a curated file has at least one row", details={"reason": "empty"})
        table = rows.sorted().require_unique()
        days = pc.min_max(table.arrow[table.DAY]).as_py()
        staged = temporary(build_path(self._root, "staging", f"{batch_id}-{partition.year}"))
        buffer = io.BytesIO()
        pq.write_table(table.arrow, buffer, compression="zstd", version="2.6", store_schema=True)
        content = buffer.getvalue()
        try:
            staged.parent.mkdir(parents=True, exist_ok=True)
            with staged.open("wb") as file:
                file.write(content[: len(content) // 2])
                self._step("staging")
                file.write(content[len(content) // 2 :])
                file.flush()
                os.fsync(file.fileno())
            back = staged.read_bytes()
        except OSError as error:
            remove(staged)
            raise StorageError(
                f"cannot write to the data folder: {error.strerror}",
                details={"reason": "os_error", "errno": error.errno},
            ) from error
        record = CuratedFile(
            path="staged",
            partition=partition,
            schema_version=self.table.VERSION,
            batch_id=batch_id,
            rows=len(table),
            first_session=days["min"],
            last_session=days["max"],
            size=len(content),
            sha256=sha256(content).hexdigest(),
            logical_hash=logical_hash(table),
        )
        if sha256(back).hexdigest() != record.sha256 or (
            logical_hash(self._parse(record, back)) != record.logical_hash
        ):
            remove(staged)
            raise StorageError("the disk returned other bytes", details={"reason": "read_back"})
        self._step("staged")
        return StagedFile(staged, record)

    def publish(self, staged: StagedFile) -> CuratedFile:
        """Move a staged file to a name never used before."""
        folder = self._folder(staged.record.partition)
        try:
            build_path(self._root, *folder).mkdir(parents=True, exist_ok=True)
            number = 0
            while True:
                name = f"part-{staged.record.batch_id}-{number}.parquet"
                if publish(staged.location, build_path(self._root, *folder, name)):
                    break
                number += 1
        except OSError as error:
            raise StorageError(
                f"cannot publish a curated file: {error.strerror}",
                details={"reason": "os_error", "errno": error.errno},
            ) from error
        self._step("published")
        return replace(staged.record, path=PurePosixPath(*folder, name).as_posix())

    def write(self, partition: Partition, batch_id: str, rows: T) -> CuratedFile:
        return self.publish(self.stage(partition, batch_id, rows))

    def _bytes(self, file: CuratedFile) -> bytes:
        path = build_path(self._root, *PurePosixPath(file.path).parts)
        try:
            content = path.read_bytes()
        except FileNotFoundError:
            raise _damaged(file, "the registered file is missing") from None
        if len(content) != file.size or sha256(content).hexdigest() != file.sha256:
            raise _damaged(file, "the registered file was changed on disk")
        return content

    def read(self, files: Sequence[CuratedFile]) -> T:
        """All rows of the given registered files. A file that is missing or altered, or a
        row identity that occurs twice, stops the read: there is no partial result."""
        tables = [self._parse(file, self._bytes(file)) for file in files]
        for file, table in zip(files, tables, strict=True):
            if len(table) != file.rows:
                raise _damaged(file, "another number of rows than registered")
        return self.table.concat(tables).require_unique()

    def verify(self, file: CuratedFile) -> None:
        """Check one file completely, its logical hash included."""
        table = self.read([file])
        if logical_hash(table) != file.logical_hash:
            raise _damaged(file, "the rows do not match the registered logical hash")

    def leftovers(self, registered: Iterable[CuratedFile], now: datetime) -> tuple[Path, ...]:
        """Files without a record that are older than a day: staging files, and published
        files whose registration never happened. Nothing is removed."""
        known = {file.path for file in registered}
        limit = now - LEFTOVER_AGE
        found = []
        for area in ("staging", "curated"):
            for path in sorted((self._root / area).rglob("*")):
                if not path.is_file() or path.relative_to(self._root).as_posix() in known:
                    continue
                written = datetime.fromtimestamp(path.stat().st_mtime, tz=now.tzinfo)
                if utc_instant(written) <= limit:
                    found.append(path)
        return tuple(found)

    def discard(self, registered: Iterable[CuratedFile], now: datetime) -> tuple[Path, ...]:
        """Remove what :meth:`leftovers` finds. Only an explicit command calls this."""
        found = self.leftovers(registered, now)
        for path in found:
            path.chmod(0o644)  # published files are read-only
            remove(path)
        return found

    def _parse(self, file: CuratedFile, content: bytes) -> T:
        try:
            arrow: Any = pq.read_table(io.BytesIO(content), partitioning=None)
            return self.table(arrow.replace_schema_metadata(arrow.schema.metadata))
        except (pa.ArrowInvalid, OSError):
            raise _damaged(file, "it is not a readable Parquet file") from None


class FileCuratedStore(FileTableStore[BarTable]):
    """Implements :class:`~qeq.data.ports.CuratedStore` for daily bars."""

    table = BarTable


class FileValueStore(FileTableStore[ValueTable]):
    """Implements :class:`~qeq.data.ports.ValueStore` for fixings and rates (P2-I15)."""

    table = ValueTable
