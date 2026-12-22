"""Synthetic datasets for tests: declarations, rules, assessments, decisions (P2-I05).

Nothing here describes a real provider. :func:`decision` builds what only the owner may
decide about a real dataset; here it concerns synthetic data in a test database.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

from qeq.core.enums import AssetClass, AvailabilityClass, RevisionBasis
from qeq.data.datasets import ASSESSMENT, Datasets
from qeq.data.model.dataset import (
    BAR_FIELDS,
    AdjustmentBasis,
    ApprovalDecision,
    AvailabilityRule,
    AvailabilityTerm,
    Coverage,
    DatasetAssessment,
    DatasetDeclaration,
    DatasetKind,
    Decision,
    Delisted,
    FieldDeclaration,
    FieldOrigin,
    ProviderCapabilities,
    RiskCategory,
    SessionScope,
    gaps,
)

DOCUMENT = "https://example.org/fields"
PROVIDER = ProviderCapabilities(
    "synthetic", 1, ("XNSE", "XNYS"), date(2015, 1, 1), Delisted.INCLUDED, True, "none", "none"
)


def field(name: str, **change: Any) -> FieldDeclaration:
    volume = name == "volume"
    entry = FieldDeclaration(
        name=name,
        basis=AdjustmentBasis.RAW,
        unit="shares" if volume else "currency",
        scale=Decimal(1),
        session_scope=SessionScope.REGULAR,
        price_source="regular trading",
        origin=FieldOrigin.REPORTED,
        source=DOCUMENT,
    )
    return replace(entry, **change)


def rule(
    rule_id: str = "syn-eod/1", published: str | None = "17:30", corrected: str | None = "20:00"
) -> AvailabilityRule:
    source = None if published is None else "https://example.org/times"
    term = AvailabilityTerm(date(2010, 1, 1), None, published, corrected, 0, source)
    return AvailabilityRule(rule_id, (term,))


def declaration(**change: Any) -> DatasetDeclaration:
    made = DatasetDeclaration(
        dataset_id="syn-bars",
        version=1,
        provider="synthetic",
        product="Synthetic daily bars",
        delivery="file import",
        kind=DatasetKind.BAR_DAILY,
        frequency="daily",
        asset_classes=(AssetClass.EQUITY,),
        venues=("XNSE", "XNYS"),
        declared=tuple(field(name) for name in BAR_FIELDS),
        availability_rule="syn-eod/1",
        revision_basis=RevisionBasis.LATEST_ONLY,
        contemporaneity_sessions=1,
        rejection_threshold=Decimal("0.01"),
        claim="unadjusted",
        licence="none: synthetic",
    )
    return replace(made, **change)


COVERAGE = Coverage(
    ("XNSE", "XNYS"), (AssetClass.EQUITY,), date(2015, 1, 1), None, Delisted.INCLUDED
)


def assessment(
    datasets: Datasets, made: DatasetDeclaration, version: int = 1, **change: Any
) -> DatasetAssessment:
    """A draft for ``made``. Its availability rule must be stored."""
    subject = datasets.subject(
        made, change.pop("coverage", COVERAGE), change.pop("mapping", "syn/1")
    )
    draft = DatasetAssessment(
        dataset_id=made.dataset_id,
        version=version,
        subject=subject,
        availability_class=AvailabilityClass.MODELLED,
        risk=RiskCategory.LOW,
        risk_reason="Synthetic data",
        gaps=gaps(made),
        corporate_actions="Separate synthetic list",
        evidence=(DOCUMENT,),
        known_defects=(),
    )
    return replace(draft, **change)


def register(datasets: Datasets, made: DatasetDeclaration | None = None) -> DatasetDeclaration:
    """Store the synthetic provider, its rule and one dataset with its draft assessment."""
    made = made or declaration()
    datasets.add_rule(rule())
    datasets.add_provider(PROVIDER)
    datasets.register(made, assessment(datasets, made))
    return made


def decision(
    datasets: Datasets, dataset_id: str = "syn-bars", version: int = 1, **change: Any
) -> ApprovalDecision:
    """A decision about the newest assessment, as the owner would record it."""
    current = datasets.assessment(dataset_id)
    made = ApprovalDecision(
        dataset_id=dataset_id,
        version=version,
        decision=Decision.APPROVED,
        subject=current.subject,
        assessment_version=current.version,
        assessment_hash=datasets.hash_of(ASSESSMENT, current),
        decided_on=date(2026, 12, 22),
        register_entry="P2-A900",
    )
    return replace(made, **change)
