"""Persistence ports for reference data (P1-I15; P1-D06, ADR-0004, DATA §4).

Semantics every adapter must keep (the contract suite ``tests/contracts/persistence``
checks them against each adapter):

* ``get`` returns the record or raises :class:`~qeq.core.errors.NotFoundError`; it
  never returns ``None``. ``find`` returns the record or ``None``.
* Writes append. A new record gets revision 1; writing a record under an existing key
  appends a new revision (DATA D1: nothing is overwritten); revisions can be read back.
  A write that would contradict a stored record (an identifier already held by another
  instrument over an overlapping period, or overlapping contract-spec versions) raises
  :class:`~qeq.core.errors.ConflictError`.
* Validity-range queries take an explicit date.
* Records are stored in their canonical encoding (ADR-0019), so what is read back is
  decoded from bytes, as a database adapter would.
"""

from __future__ import annotations

from datetime import date
from typing import Protocol, runtime_checkable

from qeq.assets.base import ContractSpec
from qeq.assets.instrument import IdentifierScheme, Instrument, InstrumentIdentifier
from qeq.core.ids import InstrumentId, ListingId

__all__ = [
    "ContractSpec",
    "ContractSpecRepository",
    "IdentifierScheme",
    "Instrument",
    "InstrumentIdentifier",
    "InstrumentRepository",
]


@runtime_checkable
class InstrumentRepository(Protocol):
    """Instruments by internal ID, with time-ranged external identifiers."""

    def put(self, instrument: Instrument) -> int:
        """Store ``instrument`` as a new revision of its ID; return the revision (1, 2 ...)."""
        ...

    def get(self, instrument_id: InstrumentId) -> Instrument:
        """The latest revision; ``NotFoundError`` if the ID is unknown."""
        ...

    def find(self, instrument_id: InstrumentId) -> Instrument | None:
        """The latest revision, or ``None``."""
        ...

    def get_revision(self, instrument_id: InstrumentId, revision: int) -> Instrument:
        """One stored revision; ``NotFoundError`` if it does not exist."""
        ...

    def add_identifier(self, identifier: InstrumentIdentifier) -> None:
        """Append an identifier. ``ConflictError`` if the same scheme and value belong to
        another instrument over an overlapping period; adding an identical identifier
        again is a no-op."""
        ...

    def resolve(self, scheme: IdentifierScheme, value: str, *, on: date) -> InstrumentId:
        """The instrument that held the identifier on ``on``; ``NotFoundError`` if none."""
        ...

    def identifiers(self, instrument_id: InstrumentId) -> tuple[InstrumentIdentifier, ...]:
        """Every identifier of the instrument, ordered by scheme, value and start date."""
        ...


@runtime_checkable
class ContractSpecRepository(Protocol):
    """Contract-specification versions of a listing, by effective dates."""

    def put(self, listing_id: ListingId, spec: ContractSpec) -> None:
        """Append a version. ``ConflictError`` if its effective range overlaps a stored
        version of the same listing (versions never overwrite each other)."""
        ...

    def get(self, listing_id: ListingId, *, on: date) -> ContractSpec:
        """The version effective on ``on``; ``NotFoundError`` if none."""
        ...

    def find(self, listing_id: ListingId, *, on: date) -> ContractSpec | None:
        """The version effective on ``on``, or ``None``."""
        ...

    def versions(self, listing_id: ListingId) -> tuple[ContractSpec, ...]:
        """Every stored version, ordered by ``effective_from``."""
        ...
