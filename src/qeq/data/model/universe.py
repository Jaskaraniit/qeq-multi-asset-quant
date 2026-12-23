"""Universes: which listings a study looks at, and how complete that list is (P2-I14; P2-D18).

A universe is **imported**, as a list of members with dates, or follows a **rule** over the
bars that were public at K. :class:`Completeness` says whether the list is known to hold the
companies that disappeared later. ``complete`` always names its evidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import Final

from qeq.core.calendar import ExchangeRef
from qeq.core.ids import ListingId
from qeq.core.serialization import SchemaRegistry
from qeq.data.model._codec import register_record
from qeq.data.model._common import fail
from qeq.data.model.reference import date_range, slug

__all__ = [
    "COMPLETENESS_SCHEMA",
    "MEMBER_SCHEMA",
    "UNIVERSE_SCHEMA",
    "Completeness",
    "CompletenessRecord",
    "Membership",
    "Universe",
    "UniverseDefinition",
    "UniverseKind",
    "register_universe_types",
    "worst",
]


class UniverseKind(StrEnum):
    #: Members come from a file.
    IMPORTED = "imported"
    #: Every listing that traded on the day.
    TRADED = "traded"
    #: The listings with the largest traded value over the sessions before.
    TOP_TURNOVER = "top_turnover"


class Completeness(StrEnum):
    COMPLETE = "complete"
    UNKNOWN = "unknown"
    INCOMPLETE = "incomplete"


_ORDER: Final = (Completeness.COMPLETE, Completeness.UNKNOWN, Completeness.INCOMPLETE)


def worst(*values: Completeness) -> Completeness:
    """The value that holds for all of them together; ``unknown`` if there is none."""
    return max(values, key=_ORDER.index, default=Completeness.UNKNOWN)


@dataclass(frozen=True, slots=True)
class UniverseDefinition:
    """One version of what a universe is."""

    universe_id: str
    version: int
    kind: UniverseKind
    #: Where the members (imported) or the bars (rules) come from.
    dataset_id: str
    venues: tuple[str, ...]
    #: Whether it is meant to hold every listing of its venues. An index is not.
    whole_market: bool
    #: ``top_turnover``: number of members and of sessions.
    size: int | None
    window: int | None
    description: str

    def __post_init__(self) -> None:
        path = "universe"
        slug(self.universe_id, f"{path}.universe_id")
        slug(self.dataset_id, f"{path}.dataset_id")
        if type(self.version) is not int or self.version < 1:
            raise fail(f"{path}.version", "an int of at least 1", "invalid_version")
        if not isinstance(self.kind, UniverseKind):
            raise fail(f"{path}.kind", "a UniverseKind", "invalid_kind")
        if not self.venues or len(set(self.venues)) != len(self.venues):
            raise fail(f"{path}.venues", "at least one venue, each once", "not_unique")
        for mic in self.venues:
            ExchangeRef(mic)
        if type(self.whole_market) is not bool:
            raise fail(f"{path}.whole_market", "a bool", "not_bool")
        if self.whole_market and self.kind is UniverseKind.TOP_TURNOVER:
            raise fail(f"{path}.whole_market", "a selection is no whole market", "whole_market")
        for name in ("size", "window"):
            value = getattr(self, name)
            if self.kind is UniverseKind.TOP_TURNOVER:
                if type(value) is not int or value < 1:
                    raise fail(f"{path}.{name}", "an int of at least 1", "invalid_number")
            elif value is not None:
                raise fail(f"{path}.{name}", "only for top_turnover", "unexpected_number")
        if not self.description.strip():
            raise fail(f"{path}.description", "a description", "no_description")


@dataclass(frozen=True, slots=True)
class Membership:
    """``listing_id`` belongs to a universe from ``valid_from`` up to, not including,
    ``valid_to``."""

    universe_id: str
    listing_id: ListingId
    valid_from: date
    valid_to: date | None = None

    def __post_init__(self) -> None:
        slug(self.universe_id, "member.universe_id")
        if not isinstance(self.listing_id, ListingId):
            raise fail("member.listing_id", "listing_id is a ListingId", "not_listing_id")
        date_range(self.valid_from, self.valid_to, "member")

    def is_valid_on(self, day: date) -> bool:
        return self.valid_from <= day and (self.valid_to is None or day < self.valid_to)


@dataclass(frozen=True, slots=True)
class CompletenessRecord:
    """What somebody established about one venue and year of an imported universe."""

    universe_id: str
    venue: str
    year: int
    value: Completeness
    #: The document or check that shows it. ``complete`` is refused without.
    evidence: str | None

    def __post_init__(self) -> None:
        path = "completeness"
        slug(self.universe_id, f"{path}.universe_id")
        ExchangeRef(self.venue)
        if type(self.year) is not int or not 1900 <= self.year <= 2200:
            raise fail(f"{path}.year", "a year", "invalid_year")
        if not isinstance(self.value, Completeness):
            raise fail(f"{path}.value", "a Completeness", "invalid_value")
        evidence: object = self.evidence
        if evidence is not None and (not isinstance(evidence, str) or not evidence.strip()):
            raise fail(f"{path}.evidence", "a text", "invalid_text")
        if self.value is Completeness.COMPLETE and evidence is None:
            raise fail(f"{path}.evidence", "complete needs evidence", "no_evidence")


@dataclass(frozen=True, slots=True)
class Universe:
    """The members on one day. There is no way to get them without the completeness."""

    definition: UniverseDefinition
    on: date
    as_of: datetime
    members: tuple[ListingId, ...]
    #: The worst value of all venues and years that were looked at.
    completeness: Completeness
    #: ``venue year: value, why``.
    reasons: tuple[str, ...]


UNIVERSE_SCHEMA: Final = "qeq.data.universe"
MEMBER_SCHEMA: Final = "qeq.data.universe_member"
COMPLETENESS_SCHEMA: Final = "qeq.data.universe_completeness"


def register_universe_types(registry: SchemaRegistry) -> None:
    register_record(registry, UNIVERSE_SCHEMA, 1, UniverseDefinition)
    register_record(registry, MEMBER_SCHEMA, 1, Membership)
    register_record(registry, COMPLETENESS_SCHEMA, 1, CompletenessRecord)
