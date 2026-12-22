"""Raw objects, ingestion batches and their states (P2-I06; P2-D09, DATA §6).

A batch is one attempt to turn a set of raw files into stored rows, with one mapping. Its
ID follows from its content, so the same files with the same mapping are the same batch and
running it twice changes nothing. Its state is the last of its events; events are only
added.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final

from qeq.core.serialization import SchemaRegistry, content_hash
from qeq.data.model._codec import register_record
from qeq.data.model._common import fail, instant
from qeq.data.model.knowledge import rule_id
from qeq.data.model.reference import slug

__all__ = [
    "BATCH_EVENT_SCHEMA",
    "BATCH_SCHEMA",
    "RAW_OBJECT_SCHEMA",
    "TRANSITIONS",
    "BatchEvent",
    "BatchState",
    "IngestBatch",
    "RawObject",
    "RawPayload",
    "batch_for",
    "register_batch_types",
    "sha256_text",
]

_HASH: Final = re.compile(r"[0-9a-f]{64}", re.ASCII)
_BATCH_ID: Final = re.compile(r"b-[0-9a-f]{32}", re.ASCII)
#: What would leak a credential or a query into the metadata of a file.
_UNSAFE_ORIGIN: Final = re.compile(r"[?#@]|[\x00-\x1f]")


def sha256_text(value: object, path: str) -> str:
    if not isinstance(value, str) or not _HASH.fullmatch(value):
        raise fail(path, "a SHA-256 in lowercase hex", "invalid_hash")
    return value


def _name(value: object, path: str) -> None:
    """A file's original name: recorded as text, never used to build a path."""
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 255
        or value in (".", "..")
        or any(c in '/\\:*?"<>|' or ord(c) < 32 for c in value)
    ):
        raise fail(path, "a plain file name without a folder", "invalid_name")


@dataclass(frozen=True, slots=True)
class RawPayload:
    """Bytes as received, and what is known about their arrival."""

    provider: str
    dataset_id: str
    content: bytes
    original_name: str
    #: Where they came from, without query, fragment or credentials.
    origin: str
    received_at: datetime

    def __post_init__(self) -> None:
        slug(self.provider, "raw.provider")
        slug(self.dataset_id, "raw.dataset_id")
        if type(self.content) is not bytes:
            raise fail("raw.content", "content is bytes", "not_bytes")
        _name(self.original_name, "raw.original_name")
        _origin(self.origin)
        object.__setattr__(self, "received_at", instant(self.received_at, "raw.received_at"))


def _origin(value: object) -> None:
    if not isinstance(value, str) or not value or _UNSAFE_ORIGIN.search(value):
        raise fail(
            "raw.origin",
            "a place without query, fragment, credentials or control characters",
            "unsafe_origin",
        )


@dataclass(frozen=True, slots=True)
class RawObject:
    """The stored form of a payload: everything but the bytes."""

    provider: str
    dataset_id: str
    sha256: str
    size: int
    original_name: str
    origin: str
    received_at: datetime

    def __post_init__(self) -> None:
        slug(self.provider, "raw.provider")
        slug(self.dataset_id, "raw.dataset_id")
        sha256_text(self.sha256, "raw.sha256")
        if type(self.size) is not int or self.size < 0:
            raise fail("raw.size", "size is an int of at least 0", "invalid_size")
        _name(self.original_name, "raw.original_name")
        _origin(self.origin)
        object.__setattr__(self, "received_at", instant(self.received_at, "raw.received_at"))


class BatchState(StrEnum):
    LANDED = "landed"
    NORMALISED = "normalised"
    VALIDATED = "validated"
    COMMITTED = "committed"
    QUARANTINED = "quarantined"
    ABANDONED = "abandoned"


#: What may follow a state. An interrupted run starts again at ``normalised``.
TRANSITIONS: Final[Mapping[BatchState, frozenset[BatchState]]] = {
    BatchState.LANDED: frozenset({BatchState.NORMALISED, BatchState.QUARANTINED}),
    BatchState.NORMALISED: frozenset(
        {BatchState.NORMALISED, BatchState.VALIDATED, BatchState.QUARANTINED}
    ),
    BatchState.VALIDATED: frozenset(
        {BatchState.NORMALISED, BatchState.COMMITTED, BatchState.QUARANTINED}
    ),
    BatchState.QUARANTINED: frozenset({BatchState.NORMALISED, BatchState.ABANDONED}),
    BatchState.COMMITTED: frozenset(),
    BatchState.ABANDONED: frozenset(),
}


@dataclass(frozen=True, slots=True)
class IngestBatch:
    batch_id: str
    dataset_id: str
    #: Checksums of the raw files, sorted.
    inputs: tuple[str, ...]
    mapping: str
    #: 1, or higher when the same files are processed again on purpose, for example after
    #: missing reference data were added.
    generation: int

    def __post_init__(self) -> None:
        slug(self.dataset_id, "batch.dataset_id")
        if not self.inputs or list(self.inputs) != sorted(set(self.inputs)):
            raise fail("batch.inputs", "sorted checksums, each once", "invalid_inputs")
        for value in self.inputs:
            sha256_text(value, "batch.inputs")
        rule_id(self.mapping, "batch.mapping")
        if type(self.generation) is not int or self.generation < 1:
            raise fail("batch.generation", "an int of at least 1", "invalid_generation")
        expected = _batch_id(self.dataset_id, self.inputs, self.mapping, self.generation)
        if self.batch_id != expected:
            raise fail("batch.batch_id", "the ID follows from the content", "invalid_batch_id")


def _batch_id(dataset_id: str, inputs: tuple[str, ...], mapping: str, generation: int) -> str:
    content = {
        "dataset_id": dataset_id,
        "generation": generation,
        "inputs": list(inputs),
        "mapping": mapping,
    }
    return f"b-{content_hash(content)[:32]}"


def batch_for(
    dataset_id: str, inputs: Iterable[str], mapping: str, generation: int = 1
) -> IngestBatch:
    """The batch of these files, whatever their order."""
    ordered = tuple(sorted(set(inputs)))
    return IngestBatch(
        _batch_id(dataset_id, ordered, mapping, generation),
        dataset_id,
        ordered,
        mapping,
        generation,
    )


@dataclass(frozen=True, slots=True)
class BatchEvent:
    batch_id: str
    #: 1, 2, 3 ... within the batch.
    sequence: int
    state: BatchState
    at: datetime
    detail: str | None

    def __post_init__(self) -> None:
        batch_id: object = self.batch_id
        if not isinstance(batch_id, str) or not _BATCH_ID.fullmatch(batch_id):
            raise fail("event.batch_id", "a batch ID", "invalid_batch_id")
        if type(self.sequence) is not int or self.sequence < 1:
            raise fail("event.sequence", "an int of at least 1", "invalid_sequence")
        if not isinstance(self.state, BatchState):
            raise fail("event.state", "state is a BatchState", "invalid_state")
        object.__setattr__(self, "at", instant(self.at, "event.at"))


RAW_OBJECT_SCHEMA: Final = "qeq.data.raw_object"
BATCH_SCHEMA: Final = "qeq.data.ingest_batch"
BATCH_EVENT_SCHEMA: Final = "qeq.data.batch_event"


def register_batch_types(registry: SchemaRegistry) -> None:
    register_record(registry, RAW_OBJECT_SCHEMA, 1, RawObject)
    register_record(registry, BATCH_SCHEMA, 1, IngestBatch)
    register_record(registry, BATCH_EVENT_SCHEMA, 1, BatchEvent)
