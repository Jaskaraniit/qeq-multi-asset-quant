"""Which curated files count, and how new ones are added (P2-I07; P2-D05, P2-D09)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Final

from qeq.core.errors import ConflictError, DataIntegrityError, QeqError
from qeq.data.facts import FactKind, FactStore
from qeq.data.model.bar_table import BarTable
from qeq.data.model.curated import CURATED_FILE_SCHEMA, CuratedFile, Partition
from qeq.data.ports import CuratedStore

__all__ = ["CURATED_KINDS", "CuratedFiles", "verify_files"]

CURATED_FILE: Final = FactKind[CuratedFile](
    table="curated_file",
    schema=CURATED_FILE_SCHEMA,
    version=1,
    record_type=CuratedFile,
    columns=lambda r: {
        "path": r.path,
        "dataset_id": r.partition.dataset_id,
        "venue": r.partition.venue,
        "year": r.partition.year,
        "batch_id": r.batch_id,
        "row_count": r.rows,
        "sha256": r.sha256,
        "logical_hash": r.logical_hash,
    },
    key=("path",),
)
CURATED_KINDS: Final = (CURATED_FILE,)


class CuratedFiles:
    """The registered files. A file that is not here does not exist for a reader."""

    def __init__(self, store: FactStore) -> None:
        self._store = store

    def of_dataset(self, dataset_id: str) -> tuple[CuratedFile, ...]:
        return tuple(r.record for r in self._store.history(CURATED_FILE, dataset_id=dataset_id))

    def of_partition(self, partition: Partition) -> tuple[CuratedFile, ...]:
        found = self._store.history(
            CURATED_FILE,
            dataset_id=partition.dataset_id,
            venue=partition.venue,
            year=partition.year,
        )
        return tuple(r.record for r in found)

    def all(self) -> tuple[CuratedFile, ...]:
        return tuple(r.record for r in self._store.history(CURATED_FILE))

    def register(self, files: Iterable[CuratedFile], store: CuratedStore) -> None:
        """Make published files count, in the caller's transaction.

        Every row identity is checked against the files already registered for the same
        partition. Two transactions that register files never both commit, so the check
        holds at commit too.
        """
        for new in files:
            registered = self.of_partition(new.partition)
            if any(old.path == new.path for old in registered):
                raise ConflictError(f"{new.path} is registered already", details={"path": new.path})
            try:
                store.read([*registered, new])
            except DataIntegrityError as error:
                if error.details.get("reason") != "duplicate_row":
                    raise
                raise ConflictError(
                    f"{new.path} repeats rows that are stored", details=error.details
                ) from None
            self._store.append(CURATED_FILE, new)


def verify_files(files: Sequence[CuratedFile], store: CuratedStore) -> list[str]:
    """Read every registered file completely; one line per problem, none repaired."""
    problems: list[str] = []
    partitions: dict[Partition, list[CuratedFile]] = {}
    for file in files:
        partitions.setdefault(file.partition, []).append(file)
    for partition in sorted(partitions):
        sound: list[CuratedFile] = []
        for file in partitions[partition]:
            try:
                store.verify(file)
                sound.append(file)
            except QeqError as error:
                problems.append(f"{file.path}: {error.message}")
        try:
            table: BarTable = store.read(sound)
        except QeqError as error:
            problems.append(f"{partition}: {error.message}")
        else:
            del table
    return problems
