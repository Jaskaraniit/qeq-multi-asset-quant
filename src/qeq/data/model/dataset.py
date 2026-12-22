"""What a provider's dataset is, and whether QEQ may rely on it (P2-I05; P2-D11, D12, D15).

* :class:`DatasetDeclaration`: the meaning of a dataset, stated **per field**. A label for
  the whole dataset ("unadjusted") proves nothing about a field and is kept only as a claim.
* :class:`AvailabilityRule`: when a value of a session can have been public.
* :class:`DatasetAssessment`: the implementer's draft about revision risk, gaps and limits.
  It has no status of its own.
* :class:`ApprovalDecision`: a decision of the owner about one assessment. QEQ stores and
  checks these records and never makes one: nothing in this package builds them (a static
  test proves it).

The status of an assessment is worked out from both, by :func:`assessment_status`.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, fields
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Final

from qeq.core.calendar import ExchangeRef
from qeq.core.enums import AssetClass, AvailabilityClass, RevisionBasis
from qeq.core.errors import DataValidationError
from qeq.core.serialization import SchemaRegistry
from qeq.data.model._codec import register_record
from qeq.data.model._common import fail
from qeq.data.model.knowledge import rule_id
from qeq.data.model.reference import date_range, slug

__all__ = [
    "APPROVAL_SCHEMA",
    "ASSESSMENT_SCHEMA",
    "AVAILABILITY_RULE_SCHEMA",
    "BAR_FIELDS",
    "DECLARATION_SCHEMA",
    "PROVIDER_SCHEMA",
    "AdjustmentBasis",
    "ApprovalDecision",
    "AssessmentStatus",
    "AvailabilityRule",
    "AvailabilityTerm",
    "Coverage",
    "DatasetAssessment",
    "DatasetDeclaration",
    "DatasetKind",
    "DatasetSubject",
    "Decision",
    "Delisted",
    "FieldDeclaration",
    "FieldOrigin",
    "ProviderCapabilities",
    "RiskCategory",
    "SessionScope",
    "assessment_status",
    "check_declaration",
    "gaps",
    "material_changes",
    "register_dataset_types",
]


class DatasetKind(StrEnum):
    BAR_DAILY = "bar_daily"
    #: Values that the provider adjusted. Never an input of authoritative results.
    ADJUSTED_BY_PROVIDER = "adjusted_by_provider"
    FX_FIXING = "fx_fixing"
    RATE_SERIES = "rate_series"
    CORPORATE_ACTION = "corporate_action"
    UNIVERSE = "universe"


class AdjustmentBasis(StrEnum):
    RAW = "raw"
    SPLIT = "split"
    SPLIT_AND_DIVIDEND = "split_and_dividend"
    UNSPECIFIED = "unspecified"


class SessionScope(StrEnum):
    REGULAR = "regular"
    ALL = "all"
    UNSPECIFIED = "unspecified"


class FieldOrigin(StrEnum):
    REPORTED = "reported"
    DERIVED = "derived"
    UNSPECIFIED = "unspecified"


class Delisted(StrEnum):
    INCLUDED = "included"
    EXCLUDED = "excluded"
    UNSPECIFIED = "unspecified"


class RiskCategory(StrEnum):
    """Revision risk (DATA §5.2.3)."""

    LOW = "low"
    HIGH = "high"


class Decision(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class AssessmentStatus(StrEnum):
    PROPOSED = "proposed"
    OWNER_APPROVED = "owner_approved"
    REASSESSMENT_REQUIRED = "reassessment_required"
    REJECTED = "rejected"


#: The fields of a daily bar. Each needs its own declaration.
BAR_FIELDS: Final = ("open", "high", "low", "close", "volume")

_NAME: Final = re.compile(r"[a-z][a-z0-9_]{0,63}", re.ASCII)
_CLOCK: Final = re.compile(r"([01]\d|2[0-3]):[0-5]\d", re.ASCII)
#: An entry of the decision register, for example ``P2-A001``.
_REGISTER: Final = re.compile(r"P\d-[AD]\d{2,3}", re.ASCII)
_HASH: Final = re.compile(r"[0-9a-f]{64}", re.ASCII)


def _text(value: object, path: str) -> None:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise fail(path, "a text without outer spaces", "invalid_text")


def _match(pattern: re.Pattern[str], value: object, path: str, message: str, reason: str) -> None:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise fail(path, message, reason)


def _member(value: object, enum: type[StrEnum], path: str) -> None:
    if not isinstance(value, enum):
        raise fail(path, f"a member of {enum.__name__}", "invalid_member")


def _version(value: object, path: str) -> None:
    if type(value) is not int or value < 1:
        raise fail(path, "a version is an int of at least 1", "invalid_version")


def _unique(values: tuple[object, ...], path: str) -> None:
    if not values or len(set(values)) != len(values):
        raise fail(path, "at least one entry, each once", "not_unique")


@dataclass(frozen=True, slots=True)
class FieldDeclaration:
    """What one field of the provider's data means, and which document says so."""

    name: str
    basis: AdjustmentBasis
    #: ``currency`` for a price in the listing's quote currency, ``shares``, ``rate`` ...
    unit: str
    #: One unit of the provider is this many units: 0.01 for a price in cents.
    scale: Decimal
    session_scope: SessionScope
    #: How the value came about, for example ``closing auction``; ``None`` if not stated.
    price_source: str | None
    origin: FieldOrigin
    #: The document that states the basis. ``None`` means that nobody found one.
    source: str | None

    def __post_init__(self) -> None:
        path = "field"
        _match(_NAME, self.name, f"{path}.name", "a field name", "invalid_name")
        path = f"field.{self.name}"
        _member(self.basis, AdjustmentBasis, f"{path}.basis")
        _member(self.session_scope, SessionScope, f"{path}.session_scope")
        _member(self.origin, FieldOrigin, f"{path}.origin")
        slug(self.unit, f"{path}.unit")
        scale: object = self.scale
        if not isinstance(scale, Decimal) or not scale.is_finite() or scale <= 0:
            raise fail(f"{path}.scale", "scale is a positive Decimal", "invalid_scale")
        for name in ("price_source", "source"):
            if getattr(self, name) is not None:
                _text(getattr(self, name), f"{path}.{name}")


@dataclass(frozen=True, slots=True)
class DatasetDeclaration:
    """One version of what a dataset contains."""

    dataset_id: str
    version: int
    provider: str
    #: The product or feed, as the provider names it.
    product: str
    #: How the data arrive, for example ``file import``.
    delivery: str
    kind: DatasetKind
    frequency: str
    asset_classes: tuple[AssetClass, ...]
    venues: tuple[str, ...]
    declared: tuple[FieldDeclaration, ...]
    availability_rule: str
    revision_basis: RevisionBasis
    #: A receipt counts as contemporaneous up to this many sessions after the event.
    contemporaneity_sessions: int
    #: A batch with a larger share of rejected rows is set aside (P2-D16).
    rejection_threshold: Decimal
    #: What the provider says about the dataset as a whole. Never evidence for a field.
    claim: str | None
    licence: str

    def __post_init__(self) -> None:
        slug(self.dataset_id, "dataset.dataset_id")
        _version(self.version, "dataset.version")
        slug(self.provider, "dataset.provider")
        for name in ("product", "delivery", "licence"):
            _text(getattr(self, name), f"dataset.{name}")
        _member(self.kind, DatasetKind, "dataset.kind")
        if self.frequency != "daily":
            raise fail("dataset.frequency", "Phase 2 stores daily data only", "not_daily")
        _unique(self.asset_classes, "dataset.asset_classes")
        for asset_class in self.asset_classes:
            _member(asset_class, AssetClass, "dataset.asset_classes")
        _unique(self.venues, "dataset.venues")
        for mic in self.venues:
            ExchangeRef(mic)
        _unique(tuple(f.name for f in self.declared), "dataset.declared")
        rule_id(self.availability_rule, "dataset.availability_rule")
        _member(self.revision_basis, RevisionBasis, "dataset.revision_basis")
        if type(self.contemporaneity_sessions) is not int or self.contemporaneity_sessions < 1:
            raise fail("dataset.contemporaneity_sessions", "an int of at least 1", "invalid_window")
        limit: object = self.rejection_threshold
        if not isinstance(limit, Decimal) or not limit.is_finite() or not 0 <= limit < 1:
            raise fail("dataset.rejection_threshold", "from 0 to below 1", "invalid_threshold")
        if self.claim is not None:
            _text(self.claim, "dataset.claim")

    def declaration(self, name: str) -> FieldDeclaration | None:
        return next((f for f in self.declared if f.name == name), None)


def check_declaration(dataset: DatasetDeclaration) -> None:
    """Rule 2 of P2-D11: ``bar_daily`` takes a field only if its own entry is raw, with a
    source. The error names the first field that fails and why."""
    if dataset.kind is not DatasetKind.BAR_DAILY:
        return
    for name in BAR_FIELDS:
        entry = dataset.declaration(name)
        if entry is None:
            reason = "undeclared"
        elif entry.basis is not AdjustmentBasis.RAW:
            reason = entry.basis.value
        elif entry.source is None:
            reason = "no_source"
        else:
            continue
        raise DataValidationError(
            f"{dataset.dataset_id}: the field {name!r} cannot enter bar_daily: {reason}",
            details={"dataset": dataset.dataset_id, "field": name, "reason": reason},
        )


def gaps(dataset: DatasetDeclaration) -> tuple[str, ...]:
    """What the documents leave open. It belongs in the assessment (rule 3 of P2-D11)."""
    found: list[str] = []
    for entry in dataset.declared:
        if entry.basis is AdjustmentBasis.UNSPECIFIED:
            found.append(f"{entry.name}: adjustment basis")
        if entry.source is None:
            found.append(f"{entry.name}: source")
        if entry.session_scope is SessionScope.UNSPECIFIED:
            found.append(f"{entry.name}: session scope")
        if entry.origin is FieldOrigin.UNSPECIFIED:
            found.append(f"{entry.name}: reported or derived")
        if entry.price_source is None:
            found.append(f"{entry.name}: price source")
    return tuple(found)


@dataclass(frozen=True, slots=True)
class ProviderCapabilities:
    """What a provider offers, as far as its documents say."""

    provider: str
    version: int
    venues: tuple[str, ...]
    #: First session of its history; ``None`` if not stated.
    history_from: date | None
    delisted: Delisted
    corporate_actions: bool
    licence_notes: str
    limits: str

    def __post_init__(self) -> None:
        slug(self.provider, "provider.provider")
        _version(self.version, "provider.version")
        for mic in self.venues:
            ExchangeRef(mic)
        _member(self.delisted, Delisted, "provider.delisted")
        _text(self.licence_notes, "provider.licence_notes")
        _text(self.limits, "provider.limits")


@dataclass(frozen=True, slots=True)
class AvailabilityTerm:
    """What holds from ``valid_from`` on. Clock times are those of the venue."""

    valid_from: date
    valid_to: date | None
    #: From when the provider publishes the values of a session; ``None`` if not documented.
    published_at: str | None
    #: Until when it may still correct them on the same day.
    corrections_until: str | None
    #: 0 = on the session's date, 1 = on the next calendar day.
    days_after: int
    source: str | None

    def __post_init__(self) -> None:
        path = "availability_term"
        date_range(self.valid_from, self.valid_to, path)
        for name in ("published_at", "corrections_until"):
            value = getattr(self, name)
            if value is not None:
                _match(_CLOCK, value, f"{path}.{name}", "a clock time: 17:30", "invalid_clock")
        if type(self.days_after) is not int or not 0 <= self.days_after <= 7:
            raise fail(f"{path}.days_after", "from 0 to 7", "invalid_days")
        if self.published_at is None and (self.corrections_until or self.days_after):
            raise fail(path, "no correction window without a publication time", "no_publication")
        if (self.published_at is None) != (self.source is None):
            raise fail(f"{path}.source", "a documented time names its document", "no_source")


@dataclass(frozen=True, slots=True)
class AvailabilityRule:
    """A named, versioned rule with effective ranges (P2-D12)."""

    rule_id: str
    terms: tuple[AvailabilityTerm, ...]

    def __post_init__(self) -> None:
        rule_id(self.rule_id, "availability_rule.rule_id")
        if not self.terms:
            raise fail("availability_rule.terms", "at least one term", "no_term")
        for one, two in zip(self.terms, self.terms[1:], strict=False):
            if one.valid_to != two.valid_from:
                raise fail("availability_rule.terms", "terms follow without gap", "term_gap")


@dataclass(frozen=True, slots=True)
class Coverage:
    venues: tuple[str, ...]
    asset_classes: tuple[AssetClass, ...]
    first_session: date
    #: ``None``: new sessions are covered as they come.
    last_session: date | None
    delisted: Delisted

    def __post_init__(self) -> None:
        _unique(self.venues, "coverage.venues")
        _unique(self.asset_classes, "coverage.asset_classes")
        if type(self.first_session) is not date:
            raise fail("coverage.first_session", "a date", "not_date")
        last: object = self.last_session
        if last is not None and (type(last) is not date or last < self.first_session):
            raise fail("coverage.last_session", "a date after the first", "invalid_range")
        _member(self.delisted, Delisted, "coverage.delisted")


@dataclass(frozen=True, slots=True)
class DatasetSubject:
    """Exactly what an approval is about: identity, coverage and methodology (P2-D15)."""

    provider: str
    product: str
    delivery: str
    dataset_id: str
    coverage: Coverage
    declaration_version: int
    declaration_hash: str
    mapping: str
    availability_rule: str
    availability_rule_hash: str
    revision_basis: RevisionBasis
    licence: str

    def __post_init__(self) -> None:
        slug(self.provider, "subject.provider")
        slug(self.dataset_id, "subject.dataset_id")
        for name in ("product", "delivery", "licence"):
            _text(getattr(self, name), f"subject.{name}")
        _version(self.declaration_version, "subject.declaration_version")
        rule_id(self.mapping, "subject.mapping")
        rule_id(self.availability_rule, "subject.availability_rule")
        for name in ("declaration_hash", "availability_rule_hash"):
            _hash(getattr(self, name), f"subject.{name}")


def _hash(value: object, path: str) -> None:
    _match(_HASH, value, path, "a SHA-256 in lowercase hex", "invalid_hash")


@dataclass(frozen=True, slots=True)
class DatasetAssessment:
    """One version of the revision-risk assessment of a dataset."""

    dataset_id: str
    version: int
    subject: DatasetSubject
    availability_class: AvailabilityClass
    risk: RiskCategory
    risk_reason: str
    #: What the documents leave open; see :func:`gaps`.
    gaps: tuple[str, ...]
    corporate_actions: str
    evidence: tuple[str, ...]
    known_defects: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.dataset_id != self.subject.dataset_id:
            raise fail("assessment.dataset_id", "the subject's dataset", "other_dataset")
        _version(self.version, "assessment.version")
        _member(self.availability_class, AvailabilityClass, "assessment.availability_class")
        _member(self.risk, RiskCategory, "assessment.risk")
        _text(self.risk_reason, "assessment.risk_reason")
        _text(self.corporate_actions, "assessment.corporate_actions")


@dataclass(frozen=True, slots=True)
class ApprovalDecision:
    """A decision that the owner recorded in the decision register."""

    dataset_id: str
    #: 1, 2, 3 ... for one dataset. A renewed approval or a withdrawal is a new version.
    version: int
    decision: Decision
    subject: DatasetSubject
    assessment_version: int
    assessment_hash: str
    decided_on: date
    #: The entry of ``docs/OPEN_DECISIONS.md``.
    register_entry: str

    def __post_init__(self) -> None:
        if self.dataset_id != self.subject.dataset_id:
            raise fail("approval.dataset_id", "the subject's dataset", "other_dataset")
        _version(self.version, "approval.version")
        _version(self.assessment_version, "approval.assessment_version")
        _member(self.decision, Decision, "approval.decision")
        _hash(self.assessment_hash, "approval.assessment_hash")
        if type(self.decided_on) is not date:
            raise fail("approval.decided_on", "a date", "not_date")
        _match(
            _REGISTER,
            self.register_entry,
            "approval.register_entry",
            "a decision names its entry in the register, such as P2-A001",
            "no_reference",
        )


def material_changes(approved: DatasetSubject, current: DatasetSubject) -> tuple[str, ...]:
    """The names of what differs. Every difference counts except coverage that shrank or
    that only grew by new sessions inside an open end. If in doubt, a change is material."""
    changed = [
        f.name
        for f in fields(DatasetSubject)
        if f.name != "coverage" and getattr(approved, f.name) != getattr(current, f.name)
    ]
    old, new = approved.coverage, current.coverage
    if not set(new.venues) <= set(old.venues):
        changed.append("coverage.venues")
    if not set(new.asset_classes) <= set(old.asset_classes):
        changed.append("coverage.asset_classes")
    if new.first_session < old.first_session:
        changed.append("coverage.first_session")
    if old.last_session is not None and (
        new.last_session is None or new.last_session > old.last_session
    ):
        changed.append("coverage.last_session")
    if new.delisted is not old.delisted:
        changed.append("coverage.delisted")
    return tuple(changed)


def assessment_status(
    assessment: DatasetAssessment, assessment_hash: str, decisions: Iterable[ApprovalDecision]
) -> AssessmentStatus:
    """The status that follows from the owner's latest decision.

    An approval holds only for the very assessment it names. A new version of the
    assessment needs a new decision, whatever changed in it.
    """
    latest = max(decisions, key=lambda d: d.version, default=None)
    if latest is None:
        return AssessmentStatus.PROPOSED
    same = (latest.assessment_version, latest.assessment_hash) == (
        assessment.version,
        assessment_hash,
    )
    if latest.decision is Decision.REJECTED:
        return AssessmentStatus.REJECTED if same else AssessmentStatus.PROPOSED
    if (
        latest.decision is Decision.APPROVED
        and same
        and not material_changes(latest.subject, assessment.subject)
    ):
        return AssessmentStatus.OWNER_APPROVED
    return AssessmentStatus.REASSESSMENT_REQUIRED


PROVIDER_SCHEMA: Final = "qeq.data.provider"
DECLARATION_SCHEMA: Final = "qeq.data.dataset_declaration"
AVAILABILITY_RULE_SCHEMA: Final = "qeq.data.availability_rule"
ASSESSMENT_SCHEMA: Final = "qeq.data.dataset_assessment"
APPROVAL_SCHEMA: Final = "qeq.data.approval_decision"


def register_dataset_types(registry: SchemaRegistry) -> None:
    register_record(registry, PROVIDER_SCHEMA, 1, ProviderCapabilities)
    register_record(registry, DECLARATION_SCHEMA, 1, DatasetDeclaration)
    register_record(registry, AVAILABILITY_RULE_SCHEMA, 1, AvailabilityRule)
    register_record(registry, ASSESSMENT_SCHEMA, 1, DatasetAssessment)
    register_record(registry, APPROVAL_SCHEMA, 1, ApprovalDecision)
