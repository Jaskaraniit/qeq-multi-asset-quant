"""The catalog of providers, datasets, assessments and owner decisions (P2-I05; P2-D15)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Final

from qeq.core.errors import ConflictError, DataValidationError, NotFoundError
from qeq.core.serialization import SchemaRegistry
from qeq.data.facts import Column, FactKind, FactStore
from qeq.data.model.dataset import (
    APPROVAL_SCHEMA,
    ASSESSMENT_SCHEMA,
    AVAILABILITY_RULE_SCHEMA,
    DECLARATION_SCHEMA,
    PROVIDER_SCHEMA,
    ApprovalDecision,
    AssessmentStatus,
    AvailabilityRule,
    Coverage,
    DatasetAssessment,
    DatasetDeclaration,
    DatasetSubject,
    ProviderCapabilities,
    assessment_status,
    check_declaration,
    gaps,
)
from qeq.data.model.rows import MAPPING_SCHEMA, FileMapping

__all__ = ["DATASET_KINDS", "Datasets"]


def _versioned[T](
    table: str, schema: str, record_type: type[T], owner: str, version: Callable[[T], int]
) -> FactKind[T]:
    """A kind whose records are written once under an ID and a version."""
    return FactKind[T](
        table=table,
        schema=schema,
        version=1,
        record_type=record_type,
        columns=lambda r: {owner: getattr(r, owner), "version": version(r)},
        key=(owner, "version"),
    )


PROVIDER: Final = _versioned(
    "provider", PROVIDER_SCHEMA, ProviderCapabilities, "provider", lambda r: r.version
)
DECLARATION: Final = _versioned(
    "dataset_declaration", DECLARATION_SCHEMA, DatasetDeclaration, "dataset_id", lambda r: r.version
)
AVAILABILITY_RULE: Final = FactKind[AvailabilityRule](
    table="availability_rule",
    schema=AVAILABILITY_RULE_SCHEMA,
    version=1,
    record_type=AvailabilityRule,
    columns=lambda r: {"rule_id": r.rule_id},
    key=("rule_id",),
)
MAPPING: Final = FactKind[FileMapping](
    table="file_mapping",
    schema=MAPPING_SCHEMA,
    version=1,
    record_type=FileMapping,
    columns=lambda r: {"mapping_id": r.mapping_id},
    key=("mapping_id",),
)
ASSESSMENT: Final = _versioned(
    "dataset_assessment", ASSESSMENT_SCHEMA, DatasetAssessment, "dataset_id", lambda r: r.version
)
APPROVAL: Final = _versioned(
    "dataset_approval", APPROVAL_SCHEMA, ApprovalDecision, "dataset_id", lambda r: r.version
)
DATASET_KINDS: Final = (PROVIDER, DECLARATION, AVAILABILITY_RULE, MAPPING, ASSESSMENT, APPROVAL)


def _refused(message: str, reason: str, **details: str) -> DataValidationError:
    return DataValidationError(message, details={"reason": reason, **details})


class Datasets:
    """Implements the catalog part of a unit of work that says what QEQ may rely on."""

    def __init__(self, store: FactStore, registry: SchemaRegistry) -> None:
        self._store = store
        self._registry = registry

    # -- written once
    def _next[T](self, kind: FactKind[T], record: T, **owner: Column) -> None:
        stored = self._store.history(kind, **owner)
        version = kind.columns(record)["version"]
        if version != len(stored) + 1:
            raise ConflictError(
                f"the next version in {kind.table} is {len(stored) + 1}, not {version}",
                details={"reason": "version_order"},
            )
        self._store.append(kind, record)

    def add_provider(self, provider: ProviderCapabilities) -> None:
        self._next(PROVIDER, provider, provider=provider.provider)

    def add_rule(self, rule: AvailabilityRule) -> None:
        """A rule never changes under its name; a change needs a new version."""
        self._once(AVAILABILITY_RULE, rule, rule_id=rule.rule_id)

    def add_mapping(self, mapping: FileMapping) -> None:
        """The same holds for a mapping."""
        self._once(MAPPING, mapping, mapping_id=mapping.mapping_id)

    def _once[T](self, kind: FactKind[T], record: T, **key: Column) -> None:
        stored = self._store.history(kind, **key)
        if not stored:
            self._store.append(kind, record)
        elif stored[0].record != record:
            name = next(iter(key.values()))
            raise ConflictError(
                f"{name} is stored with other terms", details={"reason": "changed_terms"}
            )

    def register(self, declaration: DatasetDeclaration, assessment: DatasetAssessment) -> None:
        """Store a dataset version with its draft assessment.

        Refused: a field that may not enter ``bar_daily`` (P2-D11), a provider or rule that
        is not stored, and an assessment of other terms or without the known gaps.
        """
        check_declaration(declaration)
        if not self._store.history(PROVIDER, provider=declaration.provider):
            raise _refused(f"unknown provider {declaration.provider}", "unknown_provider")
        self._next(DECLARATION, declaration, dataset_id=declaration.dataset_id)
        self.assess(assessment)

    def assess(self, assessment: DatasetAssessment) -> None:
        """Store a new version of an assessment. It starts without any decision."""
        declaration = self.declaration(assessment.dataset_id)
        expected = self.subject(
            declaration, assessment.subject.coverage, assessment.subject.mapping
        )
        if assessment.subject != expected:
            raise _refused("the assessment is about other terms than the dataset", "other_terms")
        missing = sorted(set(gaps(declaration)) - set(assessment.gaps))
        if missing:
            raise _refused(f"the assessment omits: {', '.join(missing)}", "gaps_omitted")
        self._next(ASSESSMENT, assessment, dataset_id=assessment.dataset_id)

    def record_decision(self, decision: ApprovalDecision) -> None:
        """Store a decision that the owner made. It must be about a stored assessment."""
        for item in self._store.history(ASSESSMENT, dataset_id=decision.dataset_id):
            if item.record.version == decision.assessment_version:
                if (self.hash_of(ASSESSMENT, item.record), item.record.subject) != (
                    decision.assessment_hash,
                    decision.subject,
                ):
                    raise _refused("the decision is about another assessment", "other_assessment")
                self._next(APPROVAL, decision, dataset_id=decision.dataset_id)
                return
        raise _refused("the decision names an unknown assessment", "unknown_assessment")

    # -- reading
    def hash_of(self, kind: FactKind[Any], record: object) -> str:
        """SHA-256 of a record's canonical bytes."""
        return self._registry.encode(kind.schema, kind.version, record).content_hash()

    def _latest[T](self, kind: FactKind[T], name: str, **owner: Column) -> T:
        stored = self._store.history(kind, **owner)
        if not stored:
            raise NotFoundError(
                f"no {name} of {next(iter(owner.values()))}", details={"kind": name}
            )
        return stored[-1].record

    def provider(self, provider: str) -> ProviderCapabilities:
        return self._latest(PROVIDER, "capabilities", provider=provider)

    def declaration(self, dataset_id: str, version: int | None = None) -> DatasetDeclaration:
        if version is None:
            return self._latest(DECLARATION, "declaration", dataset_id=dataset_id)
        return self._latest(DECLARATION, "declaration", dataset_id=dataset_id, version=version)

    def rule(self, rule_id: str) -> AvailabilityRule:
        return self._latest(AVAILABILITY_RULE, "availability rule", rule_id=rule_id)

    def mapping(self, mapping_id: str) -> FileMapping:
        return self._latest(MAPPING, "mapping", mapping_id=mapping_id)

    def assessment(self, dataset_id: str) -> DatasetAssessment:
        return self._latest(ASSESSMENT, "assessment", dataset_id=dataset_id)

    def decisions(self, dataset_id: str) -> tuple[ApprovalDecision, ...]:
        return tuple(r.record for r in self._store.history(APPROVAL, dataset_id=dataset_id))

    def subject(
        self, declaration: DatasetDeclaration, coverage: Coverage, mapping: str
    ) -> DatasetSubject:
        """The present terms of a dataset, in the form that an approval names."""
        rule = self.rule(declaration.availability_rule)
        return DatasetSubject(
            provider=declaration.provider,
            product=declaration.product,
            delivery=declaration.delivery,
            dataset_id=declaration.dataset_id,
            coverage=coverage,
            declaration_version=declaration.version,
            declaration_hash=self.hash_of(DECLARATION, declaration),
            mapping=mapping,
            availability_rule=rule.rule_id,
            availability_rule_hash=self.hash_of(AVAILABILITY_RULE, rule),
            revision_basis=declaration.revision_basis,
            licence=declaration.licence,
        )

    def status(self, dataset_id: str) -> AssessmentStatus:
        """The status of the newest assessment, measured against the present declaration."""
        assessment = self.assessment(dataset_id)
        found = assessment_status(
            assessment, self.hash_of(ASSESSMENT, assessment), self.decisions(dataset_id)
        )
        current = self.subject(
            self.declaration(dataset_id), assessment.subject.coverage, assessment.subject.mapping
        )
        if found is AssessmentStatus.OWNER_APPROVED and current != assessment.subject:
            return AssessmentStatus.REASSESSMENT_REQUIRED
        return found
