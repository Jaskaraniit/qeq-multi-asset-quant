"""Sessions, calendar versions, closing-price rules and trading groups (P2-I04; P2-D13).

* :class:`Session`: one day of one calendar, open or closed. Its phases hold UTC instants
  that were computed once, when the calendar version was built.
* :class:`CalendarVersion`: what one version covers, and how well each year is sourced.
* :class:`ClosingRule`: how a venue sets its official close, over an effective range.
* :class:`GroupMembership`: whether a listing was in a trading group, over a range. "Not a
  member" is a fact of its own; without a record the answer is unknown.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import Final

from qeq.core.calendar import CalendarRef, ExchangeRef
from qeq.core.ids import ListingId
from qeq.core.serialization import SchemaRegistry
from qeq.core.time import SessionDate
from qeq.data.model._codec import register_record
from qeq.data.model._common import fail, instant
from qeq.data.model.reference import date_range, slug

__all__ = [
    "CALENDAR_SCHEMA",
    "CLOSING_RULE_SCHEMA",
    "GROUP_SCHEMA",
    "SESSION_SCHEMA",
    "CalendarVersion",
    "ClosingMethod",
    "ClosingRule",
    "Document",
    "GroupMembership",
    "Phase",
    "PhaseName",
    "RuleScope",
    "Session",
    "SessionKind",
    "SourceStatus",
    "YearStatus",
    "register_session_types",
]


class SessionKind(StrEnum):
    CLOSED = "closed"
    REGULAR = "regular"
    HALF_DAY = "half_day"
    #: On a weekend or holiday, or with hours of its own.
    SPECIAL = "special"


class PhaseName(StrEnum):
    OVERNIGHT = "overnight"
    PRE_MARKET = "pre_market"
    PRE_OPEN = "pre_open"
    CONTINUOUS = "continuous"
    CLOSING_AUCTION = "closing_auction"
    POST_CLOSE = "post_close"
    AFTER_HOURS = "after_hours"


class SourceStatus(StrEnum):
    """How well an entry is documented. Only a document that was read counts."""

    VERIFIED = "verified"
    #: The day is documented, its hours are not.
    DAY_VERIFIED = "day_verified"
    UNVERIFIED = "unverified"


class ClosingMethod(StrEnum):
    AVERAGE_LAST_30_MINUTES = "average_last_30_minutes"
    CLOSING_AUCTION = "closing_auction"
    UNSPECIFIED = "unspecified"


class RuleScope(StrEnum):
    ALL = "all"
    MEMBERS = "members"
    NON_MEMBERS = "non_members"


def _status(value: object, path: str) -> None:
    if not isinstance(value, SourceStatus):
        raise fail(f"{path}.status", "status is a SourceStatus", "invalid_status")


@dataclass(frozen=True, slots=True)
class Phase:
    """A named part of a session, from ``opens`` up to ``closes``."""

    name: PhaseName
    opens: datetime
    closes: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.name, PhaseName):
            raise fail("phase.name", "name is a PhaseName", "invalid_phase")
        object.__setattr__(self, "opens", instant(self.opens, "phase.opens"))
        object.__setattr__(self, "closes", instant(self.closes, "phase.closes"))
        if self.closes <= self.opens:
            raise fail("phase.closes", "a phase closes after it opens", "invalid_phase")


@dataclass(frozen=True, slots=True)
class Session:
    """What one calendar version says about one day (the venue's trade date)."""

    calendar_id: str
    calendar_version: int
    day: SessionDate
    kind: SessionKind
    phases: tuple[Phase, ...]
    name: str | None
    source: str | None
    status: SourceStatus

    def __post_init__(self) -> None:
        CalendarRef(self.calendar_id, self.calendar_version)
        if not isinstance(self.day, SessionDate):
            raise fail("session.day", "day is a SessionDate", "not_session_date")
        if not isinstance(self.kind, SessionKind):
            raise fail("session.kind", "kind is a SessionKind", "invalid_kind")
        _status(self.status, "session")
        if (self.source is None) != (self.status is SourceStatus.UNVERIFIED):
            raise fail("session.source", "a source is named unless unverified", "source_status")
        starts = [phase.opens for phase in self.phases]
        if starts != sorted(starts):
            raise fail("session.phases", "phases are in order of opening", "phase_order")
        trades = any(phase.name is PhaseName.CONTINUOUS for phase in self.phases)
        if trades == (self.kind is SessionKind.CLOSED) or (self.phases and not trades):
            raise fail(
                "session.phases",
                "an open day has continuous trading, a closed day has no phase",
                "phases_kind",
            )

    @property
    def is_open(self) -> bool:
        return self.kind is not SessionKind.CLOSED

    @property
    def opens(self) -> datetime:
        """Start of continuous trading."""
        return min(p.opens for p in self.phases if p.name is PhaseName.CONTINUOUS)

    @property
    def closes(self) -> datetime:
        """When the official closing price is fixed at the latest: the end of continuous
        trading or of the closing auction, whichever is later."""
        ending = (PhaseName.CONTINUOUS, PhaseName.CLOSING_AUCTION)
        return max(p.closes for p in self.phases if p.name in ending)


@dataclass(frozen=True, slots=True)
class YearStatus:
    year: int
    status: SourceStatus

    def __post_init__(self) -> None:
        _status(self.status, "year")


@dataclass(frozen=True, slots=True)
class Document:
    """A publication that an entry cites."""

    document_id: str
    title: str
    url: str
    published: date | None

    def __post_init__(self) -> None:
        slug(self.document_id, "document.document_id")
        if not self.title or not self.url.startswith("https://"):
            raise fail(
                "document", "a document has a title and an https address", "invalid_document"
            )


@dataclass(frozen=True, slots=True)
class CalendarVersion:
    """What one version of a calendar covers: every day from ``first_day`` to ``last_day``."""

    calendar_id: str
    version: int
    mic: str
    zone: str
    first_day: date
    last_day: date
    #: The time zone database that turned local hours into instants.
    tzdata: str
    years: tuple[YearStatus, ...]
    documents: tuple[Document, ...]
    #: SHA-256 of the seed file.
    seed_hash: str

    def __post_init__(self) -> None:
        CalendarRef(self.calendar_id, self.version)
        ExchangeRef(self.mic)
        if (
            type(self.first_day) is not date
            or type(self.last_day) is not date
            or self.last_day < self.first_day
        ):
            raise fail("calendar.last_day", "a first and a last day, in order", "invalid_range")
        expected = list(range(self.first_day.year, self.last_day.year + 1))
        if [entry.year for entry in self.years] != expected:
            raise fail("calendar.years", "one status for each covered year", "years")

    @property
    def ref(self) -> CalendarRef:
        return CalendarRef(self.calendar_id, self.version)


@dataclass(frozen=True, slots=True)
class ClosingRule:
    """How ``mic`` sets the official close of the listings in ``scope``."""

    mic: str
    scope: RuleScope
    group: str
    valid_from: date
    valid_to: date | None
    method: ClosingMethod
    source: str | None
    status: SourceStatus

    def __post_init__(self) -> None:
        ExchangeRef(self.mic)
        date_range(self.valid_from, self.valid_to, "closing_rule")
        if not isinstance(self.scope, RuleScope):
            raise fail("closing_rule.scope", "scope is a RuleScope", "invalid_scope")
        if self.scope is RuleScope.ALL:
            if self.group != "":
                raise fail("closing_rule.group", "a rule for all names no group", "group_scope")
        else:
            slug(self.group, "closing_rule.group")
        if not isinstance(self.method, ClosingMethod):
            raise fail("closing_rule.method", "method is a ClosingMethod", "invalid_method")
        _status(self.status, "closing_rule")
        if (self.source is None) != (self.status is SourceStatus.UNVERIFIED):
            raise fail("closing_rule.source", "a source unless unverified", "source_status")


@dataclass(frozen=True, slots=True)
class GroupMembership:
    """Whether ``listing_id`` was in ``group`` from ``valid_from`` to ``valid_to``."""

    listing_id: ListingId
    group: str
    member: bool
    valid_from: date
    valid_to: date | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.listing_id, ListingId):
            raise fail("membership.listing_id", "listing_id is a ListingId", "not_listing_id")
        slug(self.group, "membership.group")
        if type(self.member) is not bool:
            raise fail("membership.member", "member is a bool", "not_bool")
        date_range(self.valid_from, self.valid_to, "membership")


CALENDAR_SCHEMA: Final = "qeq.data.calendar_version"
SESSION_SCHEMA: Final = "qeq.data.session"
CLOSING_RULE_SCHEMA: Final = "qeq.data.closing_rule"
GROUP_SCHEMA: Final = "qeq.data.group_membership"


def register_session_types(registry: SchemaRegistry) -> None:
    register_record(registry, CALENDAR_SCHEMA, 1, CalendarVersion)
    register_record(registry, SESSION_SCHEMA, 1, Session)
    register_record(registry, CLOSING_RULE_SCHEMA, 1, ClosingRule)
    register_record(registry, GROUP_SCHEMA, 1, GroupMembership)
