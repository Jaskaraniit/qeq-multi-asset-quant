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
* Methods that take ``start`` and ``end`` times store when each fact became public
  (P2-I03, P2-D04). A closed range is stored as two revisions, so its end stays hidden
  until it was known. The methods without times leave the availability ``unknown``.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from qeq.assets.base import ContractSpec
from qeq.assets.instrument import IdentifierScheme, Instrument, InstrumentIdentifier, Listing
from qeq.core.calendar import Calendar
from qeq.core.ids import CorporateActionId, InstrumentId, ListingId
from qeq.data.corporate_actions.adjust import AdjustedPanel, AdjustmentMethod
from qeq.data.model.bar_table import BarTable
from qeq.data.model.batch import RawObject, RawPayload
from qeq.data.model.corporate_actions import CorporateAction
from qeq.data.model.curated import CuratedFile, Partition
from qeq.data.model.knowledge import FactTimes
from qeq.data.model.rates import ValueTable
from qeq.data.model.reference import ProviderSymbol
from qeq.data.model.universe import Universe
from qeq.data.pit.panel import BarPanel, SessionRange

if TYPE_CHECKING:  # the reader of fixings itself uses the store's port
    from qeq.data.fx.reader import Fixing, RateObservation

__all__ = [
    "ContractSpec",
    "ContractSpecRepository",
    "CorporateActionRepository",
    "CuratedStore",
    "FixingSource",
    "IdentifierScheme",
    "Instrument",
    "InstrumentIdentifier",
    "InstrumentRepository",
    "ListingRepository",
    "PitReader",
    "ProviderSymbolRepository",
    "RateSource",
    "RawStore",
    "TableStore",
    "UniverseSource",
    "ValueStore",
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


@runtime_checkable
class ListingRepository(Protocol):
    """Listings with their history (P2-I03). A lookup by symbol never guesses."""

    def put(self, listing: Listing, times: FactTimes | None = None) -> int:
        """Store a new revision. ``NotFoundError`` if its instrument is not stored;
        ``ConflictError`` if the symbol has another owner in that period."""
        ...

    def record(
        self, listing: Listing, *, start: FactTimes, end: FactTimes | None = None
    ) -> tuple[int, ...]:
        """Store a listing; a closed range becomes two revisions."""
        ...

    def get(self, listing_id: ListingId) -> Listing:
        """The latest revision; ``NotFoundError`` if the ID is unknown."""
        ...

    def as_of(self, listing_id: ListingId, as_of: datetime) -> Listing | None:
        """The revision that was publicly known at ``as_of``, or ``None``."""
        ...

    def resolve(self, mic: str, symbol: str, *, on: date) -> ListingId:
        """The listing that had ``symbol`` on ``mic`` on ``on``; ``NotFoundError`` if none."""
        ...


@runtime_checkable
class ProviderSymbolRepository(Protocol):
    """The codes that providers use for listings (P2-I03)."""

    def record(
        self, symbol: ProviderSymbol, *, start: FactTimes, end: FactTimes | None = None
    ) -> tuple[int, ...]:
        """Store a code; ``NotFoundError`` if its listing is not stored."""
        ...

    def resolve(self, provider: str, code: str, *, on: date) -> ListingId:
        """The listing behind ``code`` on ``on``; ``NotFoundError`` if none."""
        ...


@runtime_checkable
class CorporateActionRepository(Protocol):
    """Corporate actions with their history (P2-I11). Nothing is applied to a price."""

    def put(self, action: CorporateAction) -> int:
        """Store the next revision of ``action.ca_id`` and return its number."""
        ...

    def get_revision(self, ca_id: CorporateActionId, revision: int) -> CorporateAction:
        """One stored revision; ``NotFoundError`` if it does not exist."""
        ...

    def for_instrument(
        self, instrument_id: InstrumentId, as_of: datetime
    ) -> tuple[CorporateAction, ...]:
        """The actions publicly known at ``as_of``, by ex-date, without cancelled ones."""
        ...


@runtime_checkable
class PitReader(Protocol):
    """Stored bars and facts as known at K (P2-I12). Every question names its ``as_of``."""

    def bars(
        self,
        listings: Sequence[ListingId],
        sessions: SessionRange,
        *,
        as_of: datetime,
        fields: Sequence[str] = ...,
    ) -> BarPanel:
        """Unadjusted bars; every cell is a bar or one reason why there is none."""
        ...

    def adjusted(self, panel: BarPanel, *, method: AdjustmentMethod) -> AdjustedPanel:
        """The panel by a named method, with the actions known at its ``as_of``. There is
        no default method."""
        ...

    def listing(self, listing_id: ListingId, *, as_of: datetime) -> Listing | None: ...

    def corporate_actions(
        self, instrument_id: InstrumentId, *, as_of: datetime
    ) -> tuple[CorporateAction, ...]: ...

    def calendar(self, mic: str, *, as_of: datetime) -> Calendar: ...


@runtime_checkable
class UniverseSource(Protocol):
    """Members of universes as known at K (P2-I14)."""

    def members(self, universe_id: str, on: date, *, as_of: datetime) -> Universe:
        """The members on ``on``, always with the completeness of the list."""
        ...


@runtime_checkable
class RawStore(Protocol):
    """Provider bytes, kept exactly as received (P2-I06). Nothing replaces or deletes them."""

    def land(self, payload: RawPayload) -> RawObject:
        """Store the bytes once per dataset and return what describes them."""
        ...

    def open(self, raw: RawObject) -> bytes:
        """The bytes; ``DataIntegrityError`` if they are missing or no longer match."""
        ...


class TableStore[T](Protocol):
    """Reads the curated files that the catalog names (P2-I07)."""

    def read(self, files: Sequence[CuratedFile]) -> T:
        """All rows; ``DataIntegrityError`` if a file is missing or altered or a row
        identity occurs twice. Never a partial result."""
        ...

    def write(self, partition: Partition, batch_id: str, rows: T) -> CuratedFile:
        """Write and publish a complete file under a new name. It counts for readers only
        once the catalog has registered it."""
        ...

    def verify(self, file: CuratedFile) -> None:
        """Check one file completely; ``DataIntegrityError`` names what is wrong."""
        ...


@runtime_checkable
class CuratedStore(TableStore[BarTable], Protocol):
    """The store of daily bars."""


@runtime_checkable
class ValueStore(TableStore[ValueTable], Protocol):
    """The store of FX fixings and rates (P2-I15)."""


@runtime_checkable
class FixingSource(Protocol):
    """Published exchange rates as known at K (P2-I15). Nothing is converted here."""

    def fixing(self, base: str, quote: str, *, as_of: datetime, max_age: timedelta) -> Fixing:
        """The newest rate public at ``as_of``; an error if it is older than ``max_age``."""
        ...


@runtime_checkable
class RateSource(Protocol):
    """Published interest rates as known at K (P2-I15)."""

    def rate(self, series_id: str, *, as_of: datetime, max_age: timedelta) -> RateObservation: ...
