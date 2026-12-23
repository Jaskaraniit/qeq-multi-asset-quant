"""What a committed batch did, and why (P2-I10; P2-D06)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import Final

from qeq.core.calendar import ExchangeRef
from qeq.core.serialization import SchemaRegistry
from qeq.data.model._codec import register_record
from qeq.data.model._common import fail, instant
from qeq.data.model.knowledge import rule_id

__all__ = [
    "COMMIT_SCHEMA",
    "BatchCommit",
    "Correction",
    "Document",
    "Scope",
    "register_commit_types",
]


class Correction(StrEnum):
    """Why a file is brought in. It decides from when a changed value counts."""

    #: The provider's present values: new bars, and corrections by the provider.
    PROVIDER = "provider"
    #: The same bytes, read with a corrected mapping.
    MAPPING = "mapping"
    #: Values that the owner took from a document.
    MANUAL = "manual"


@dataclass(frozen=True, slots=True)
class Document:
    """The source of a manual correction."""

    reference: str
    published: date

    def __post_init__(self) -> None:
        reference: object = self.reference
        if not isinstance(reference, str) or not reference.strip():
            raise fail("document.reference", "a reference", "no_reference")
        if type(self.published) is not date:
            raise fail("document.published", "the date of the document", "not_date")


@dataclass(frozen=True, slots=True, order=True)
class Scope:
    """A venue and a range of session dates for which a file is complete."""

    venue: str
    first: date
    last: date

    def __post_init__(self) -> None:
        ExchangeRef(self.venue)
        if type(self.first) is not date or type(self.last) is not date or self.last < self.first:
            raise fail("scope.last", "a first and a last day, in order", "invalid_range")

    def covers(self, venue: str, day: date) -> bool:
        return venue == self.venue and self.first <= day <= self.last


@dataclass(frozen=True, slots=True)
class BatchCommit:
    batch_id: str
    dataset_id: str
    received_at: datetime
    correction: Correction
    document: Document | None
    complete: tuple[Scope, ...]
    rule_set: str
    first: int
    corrected: int
    withdrawn: int
    unchanged: int
    outdated: int

    def __post_init__(self) -> None:
        object.__setattr__(self, "received_at", instant(self.received_at, "commit.received_at"))
        if not isinstance(self.correction, Correction):
            raise fail("commit.correction", "a Correction", "invalid_correction")
        if (self.document is None) == (self.correction is Correction.MANUAL):
            raise fail("commit.document", "a document exactly for a manual one", "document")
        rule_id(self.rule_set, "commit.rule_set")


COMMIT_SCHEMA: Final = "qeq.data.batch_commit"


def register_commit_types(registry: SchemaRegistry) -> None:
    register_record(registry, COMMIT_SCHEMA, 1, BatchCommit)
