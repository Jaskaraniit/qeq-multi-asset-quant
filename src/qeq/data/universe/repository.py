"""Stored definitions, members and completeness records (P2-I14; P2-D18)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime
from typing import Final

from qeq.core.errors import ConflictError, NotFoundError
from qeq.core.ids import ListingId
from qeq.data.facts import FactKind, FactStore, by_key, latest, put_range
from qeq.data.model.knowledge import FactTimes
from qeq.data.model.universe import (
    COMPLETENESS_SCHEMA,
    MEMBER_SCHEMA,
    UNIVERSE_SCHEMA,
    CompletenessRecord,
    Membership,
    UniverseDefinition,
)
from qeq.data.pit.selection import Revision, known_at

__all__ = ["UNIVERSE_KINDS", "Universes"]

UNIVERSE: Final = FactKind[UniverseDefinition](
    table="universe",
    schema=UNIVERSE_SCHEMA,
    version=1,
    record_type=UniverseDefinition,
    columns=lambda r: {
        "universe_id": r.universe_id,
        "version": r.version,
        "kind": r.kind.value,
        "dataset_id": r.dataset_id,
    },
    key=("universe_id", "version"),
)
MEMBER: Final = FactKind[Membership](
    table="universe_member",
    schema=MEMBER_SCHEMA,
    version=1,
    record_type=Membership,
    columns=lambda r: {
        "universe_id": r.universe_id,
        "listing_id": r.listing_id.value,
        "valid_from": r.valid_from,
        "valid_to": r.valid_to,
    },
    key=("universe_id", "listing_id", "valid_from"),
    exclusive=("universe_id", "listing_id"),
    without_end=lambda r: replace(r, valid_to=None),
)
COMPLETENESS: Final = FactKind[CompletenessRecord](
    table="universe_completeness",
    schema=COMPLETENESS_SCHEMA,
    version=1,
    record_type=CompletenessRecord,
    columns=lambda r: {
        "universe_id": r.universe_id,
        "venue": r.venue,
        "year": r.year,
        "value": r.value.value,
    },
    key=("universe_id", "venue", "year"),
)
UNIVERSE_KINDS: Final = (UNIVERSE, MEMBER, COMPLETENESS)


class Universes:
    """Universes of one unit of work."""

    def __init__(self, store: FactStore) -> None:
        self._store = store

    # -- definitions
    def define(self, definition: UniverseDefinition) -> None:
        """Store the next version of a universe."""
        UNIVERSE.check_type(definition)
        known = len(self._store.history(UNIVERSE, universe_id=definition.universe_id))
        if definition.version != known + 1:
            raise ConflictError(
                f"the next version of {definition.universe_id} is {known + 1}",
                details={"reason": "version_order"},
            )
        self._store.append(UNIVERSE, definition)

    def definition(self, universe_id: str) -> UniverseDefinition:
        """The newest version; ``NotFoundError`` if there is none."""
        found = self._store.history(UNIVERSE, universe_id=universe_id)
        if not found:
            raise NotFoundError(f"no universe {universe_id}", details={"universe_id": universe_id})
        return max((r.record for r in found), key=lambda d: d.version)

    # -- members
    def record(
        self, member: Membership, *, start: FactTimes, end: FactTimes | None = None
    ) -> tuple[int, ...]:
        """Store a membership; a closed range becomes two revisions."""
        self.definition(member.universe_id)
        return put_range(self._store, MEMBER, member, start=start, end=end)

    def change(self, member: Membership, times: FactTimes) -> int:
        """Store another end for a membership that is stored already."""
        return self._store.append(MEMBER, member, times)

    def memberships(
        self, universe_id: str, listing_id: ListingId | None = None
    ) -> tuple[Revision[Membership], ...]:
        """Every revision, optionally of one listing."""
        where = {} if listing_id is None else {"listing_id": listing_id.value}
        return self._store.history(MEMBER, universe_id=universe_id, **where)

    def latest(self, universe_id: str) -> tuple[Membership, ...]:
        """The memberships with everything that is stored."""
        return tuple(r.record for r in latest(MEMBER, self.memberships(universe_id)))

    def members(self, universe_id: str, on: date, as_of: datetime) -> tuple[ListingId, ...]:
        """The members on ``on`` as publicly known at ``as_of``. An end that was not known
        then does not count."""
        groups = by_key(MEMBER, self.memberships(universe_id)).values()
        known = (known_at(revisions, as_of) for revisions in groups)
        return tuple(
            sorted(r.record.listing_id for r in known if r is not None and r.record.is_valid_on(on))
        )

    # -- completeness
    def record_completeness(self, record: CompletenessRecord) -> int:
        """Store what was found out about one venue and year."""
        self.definition(record.universe_id)
        return self._store.append(COMPLETENESS, record)

    def recorded_completeness(
        self, universe_id: str, venue: str, year: int
    ) -> CompletenessRecord | None:
        found = self._store.history(COMPLETENESS, universe_id=universe_id, venue=venue, year=year)
        return found[-1].record if found else None
