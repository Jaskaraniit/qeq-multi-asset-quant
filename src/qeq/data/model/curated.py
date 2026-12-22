"""Where curated rows are stored, and the record of each file (P2-I07; P2-D02, P2-D09)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Final

from qeq.core.calendar import ExchangeRef
from qeq.core.serialization import SchemaRegistry
from qeq.data.model._codec import register_record
from qeq.data.model._common import fail
from qeq.data.model.batch import sha256_text
from qeq.data.model.reference import slug

__all__ = ["CURATED_FILE_SCHEMA", "CuratedFile", "Partition", "register_curated_types"]


@dataclass(frozen=True, slots=True, order=True)
class Partition:
    """The rows of one dataset, venue and calendar year of the session date."""

    dataset_id: str
    venue: str
    year: int

    def __post_init__(self) -> None:
        slug(self.dataset_id, "partition.dataset_id")
        ExchangeRef(self.venue)
        if type(self.year) is not int or not 1900 <= self.year <= 2200:
            raise fail("partition.year", "a year", "invalid_year")


@dataclass(frozen=True, slots=True)
class CuratedFile:
    """A published file. It counts only once the catalog holds this record."""

    #: Below the data folder, with ``/`` on every platform.
    path: str
    partition: Partition
    schema_version: int
    batch_id: str
    rows: int
    first_session: date
    last_session: date
    size: int
    #: Of the file's bytes: finds damage.
    sha256: str
    #: Of what the rows say: the same for the same data (P2-D10).
    logical_hash: str

    def __post_init__(self) -> None:
        if not isinstance(self.partition, Partition):
            raise fail("curated.partition", "a Partition", "invalid_partition")
        for name in ("rows", "size", "schema_version"):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise fail(f"curated.{name}", "an int of at least 1", "invalid_number")
        if self.last_session < self.first_session or not (
            self.first_session.year == self.last_session.year == self.partition.year
        ):
            raise fail("curated.last_session", "sessions of the partition's year", "invalid_range")
        sha256_text(self.sha256, "curated.sha256")
        sha256_text(self.logical_hash, "curated.logical_hash")


CURATED_FILE_SCHEMA: Final = "qeq.data.curated_file"


def register_curated_types(registry: SchemaRegistry) -> None:
    register_record(registry, CURATED_FILE_SCHEMA, 1, CuratedFile)
