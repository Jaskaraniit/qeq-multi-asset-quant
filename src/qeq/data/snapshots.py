"""Stored snapshots and the files that they need (P2-I16; P2-D10)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Final

from qeq.core.errors import NotFoundError
from qeq.data.facts import FactKind, FactStore
from qeq.data.model.snapshot import SNAPSHOT_FILE_SCHEMA, SNAPSHOT_SCHEMA, Snapshot, SnapshotFile

__all__ = ["SNAPSHOT_KINDS", "Snapshots"]

SNAPSHOT: Final = FactKind[Snapshot](
    table="snapshot",
    schema=SNAPSHOT_SCHEMA,
    version=1,
    record_type=Snapshot,
    columns=lambda r: {
        "snapshot_id": r.snapshot_id,
        "knowledge_ceiling": r.manifest.knowledge_ceiling,
        "recorded_ceiling": r.recorded_ceiling,
        "completeness": r.manifest.completeness.value,
    },
    key=("snapshot_id",),
)
SNAPSHOT_FILE: Final = FactKind[SnapshotFile](
    table="snapshot_file",
    schema=SNAPSHOT_FILE_SCHEMA,
    version=1,
    record_type=SnapshotFile,
    columns=lambda r: {"snapshot_id": r.snapshot_id, "path": r.path, "sha256": r.sha256},
    key=("snapshot_id", "path"),
)
SNAPSHOT_KINDS: Final = (SNAPSHOT, SNAPSHOT_FILE)


class Snapshots:
    """A snapshot is written once and never changes."""

    def __init__(self, store: FactStore) -> None:
        self._store = store

    def add(self, snapshot: Snapshot, files: Iterable[SnapshotFile]) -> None:
        self._store.append(SNAPSHOT, snapshot)
        self._store.append_many(
            SNAPSHOT_FILE, [[(file, None)] for file in files], snapshot_id=snapshot.snapshot_id
        )

    def find(self, snapshot_id: str) -> Snapshot | None:
        found = self._store.history(SNAPSHOT, snapshot_id=snapshot_id)
        return found[0].record if found else None

    def get(self, snapshot_id: str) -> Snapshot:
        found = self.find(snapshot_id)
        if found is None:
            raise NotFoundError(f"no snapshot {snapshot_id}", details={"snapshot_id": snapshot_id})
        return found

    def files(self, snapshot_id: str) -> tuple[SnapshotFile, ...]:
        found = self._store.history(SNAPSHOT_FILE, snapshot_id=snapshot_id)
        return tuple(r.record for r in found)

    def paths_in_use(self) -> frozenset[str]:
        """Every curated file that some snapshot reads. No clean-up may remove one."""
        return frozenset(r.record.path for r in self._store.history(SNAPSHOT_FILE))
