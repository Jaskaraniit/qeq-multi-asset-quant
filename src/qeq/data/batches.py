"""The catalog of raw objects and ingestion batches (P2-I06; P2-D09, DATA §6.1)."""

from __future__ import annotations

from datetime import datetime
from typing import Final

from qeq.core.errors import ConflictError, NotFoundError
from qeq.core.ports import Clock
from qeq.data.facts import FactKind, FactStore
from qeq.data.model.batch import (
    BATCH_EVENT_SCHEMA,
    BATCH_SCHEMA,
    RAW_OBJECT_SCHEMA,
    TRANSITIONS,
    BatchEvent,
    BatchState,
    IngestBatch,
    RawObject,
)
from qeq.data.model.commit import COMMIT_SCHEMA, BatchCommit

__all__ = ["BATCH_KINDS", "Batches"]

RAW_OBJECT: Final = FactKind[RawObject](
    table="raw_object",
    schema=RAW_OBJECT_SCHEMA,
    version=1,
    record_type=RawObject,
    columns=lambda r: {"dataset_id": r.dataset_id, "sha256": r.sha256, "size": r.size},
    key=("dataset_id", "sha256"),
)
BATCH: Final = FactKind[IngestBatch](
    table="ingest_batch",
    schema=BATCH_SCHEMA,
    version=1,
    record_type=IngestBatch,
    columns=lambda r: {
        "batch_id": r.batch_id,
        "dataset_id": r.dataset_id,
        "mapping": r.mapping,
        "generation": r.generation,
    },
    key=("batch_id",),
)
BATCH_EVENT: Final = FactKind[BatchEvent](
    table="batch_event",
    schema=BATCH_EVENT_SCHEMA,
    version=1,
    record_type=BatchEvent,
    columns=lambda r: {"batch_id": r.batch_id, "sequence": r.sequence, "state": r.state.value},
    key=("batch_id", "sequence"),
)
BATCH_COMMIT: Final = FactKind[BatchCommit](
    table="batch_commit",
    schema=COMMIT_SCHEMA,
    version=1,
    record_type=BatchCommit,
    columns=lambda r: {"batch_id": r.batch_id, "dataset_id": r.dataset_id},
    key=("batch_id",),
)
BATCH_KINDS: Final = (RAW_OBJECT, BATCH, BATCH_EVENT, BATCH_COMMIT)


class Batches:
    """Which bytes were received, and what happened to each batch."""

    def __init__(self, store: FactStore, clock: Clock) -> None:
        self._store = store
        self._clock = clock

    def add_raw(self, raw: RawObject) -> bool:
        """Record a landed file. ``False`` if the dataset already has these bytes."""
        if self._store.history(RAW_OBJECT, dataset_id=raw.dataset_id, sha256=raw.sha256):
            return False
        self._store.append(RAW_OBJECT, raw)
        return True

    def raw(self, dataset_id: str, sha256: str) -> RawObject:
        found = self._store.history(RAW_OBJECT, dataset_id=dataset_id, sha256=sha256)
        if not found:
            raise NotFoundError(
                f"{dataset_id} has no raw file {sha256}", details={"sha256": sha256}
            )
        return found[0].record

    def raw_objects(self, dataset_id: str) -> tuple[RawObject, ...]:
        return tuple(r.record for r in self._store.history(RAW_OBJECT, dataset_id=dataset_id))

    def start(self, batch: IngestBatch) -> bool:
        """Store a batch whose files have landed. ``False`` if it exists already."""
        if self._store.history(BATCH, batch_id=batch.batch_id):
            return False
        for sha256 in batch.inputs:
            self.raw(batch.dataset_id, sha256)
        self._store.append(BATCH, batch)
        self._store.append(
            BATCH_EVENT, BatchEvent(batch.batch_id, 1, BatchState.LANDED, self._clock.now(), None)
        )
        return True

    def get(self, batch_id: str) -> IngestBatch:
        found = self._store.history(BATCH, batch_id=batch_id)
        if not found:
            raise NotFoundError(f"no batch {batch_id}", details={"batch_id": batch_id})
        return found[0].record

    def of_dataset(self, dataset_id: str) -> tuple[IngestBatch, ...]:
        return tuple(r.record for r in self._store.history(BATCH, dataset_id=dataset_id))

    def events(self, batch_id: str) -> tuple[BatchEvent, ...]:
        return tuple(r.record for r in self._store.history(BATCH_EVENT, batch_id=batch_id))

    def state(self, batch_id: str) -> BatchState:
        self.get(batch_id)
        return self.events(batch_id)[-1].state

    def received_at(self, batch: IngestBatch) -> datetime:
        """When QEQ first had the last of the batch's files."""
        return max(self.raw(batch.dataset_id, digest).received_at for digest in batch.inputs)

    def commit(self, commit: BatchCommit) -> None:
        """Record what the batch did, and that it is committed."""
        self._store.append(BATCH_COMMIT, commit)
        self.advance(commit.batch_id, BatchState.COMMITTED)

    def commits(self, dataset_id: str) -> tuple[BatchCommit, ...]:
        """The committed batches of a dataset, in the order of their receipt."""
        found = (r.record for r in self._store.history(BATCH_COMMIT, dataset_id=dataset_id))
        return tuple(sorted(found, key=lambda c: (c.received_at, c.batch_id)))

    def advance(self, batch_id: str, state: BatchState, detail: str | None = None) -> None:
        """Add an event. A step that may not follow the present state is refused."""
        now = self.state(batch_id)
        if state not in TRANSITIONS[now]:
            raise ConflictError(
                f"batch {batch_id} is {now.value} and cannot become {state.value}",
                details={"batch_id": batch_id, "from": now.value, "to": state.value},
            )
        sequence = len(self.events(batch_id)) + 1
        self._store.append(
            BATCH_EVENT, BatchEvent(batch_id, sequence, state, self._clock.now(), detail)
        )
