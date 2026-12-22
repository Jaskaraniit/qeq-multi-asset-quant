"""Contract of the dataset catalog on both stores (P2-I05; P2-D11, P2-D12, P2-D15)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
import synthetic_datasets as syn
from pg_stores import fresh_store

from qeq.core.enums import RevisionBasis
from qeq.core.errors import ConflictError, DataValidationError, NotFoundError
from qeq.core.ports import Clock
from qeq.core.time import FixedClock
from qeq.data.datasets import DATASET_KINDS
from qeq.data.model.dataset import (
    AssessmentStatus,
    DatasetKind,
    Decision,
    Delisted,
    SessionScope,
)
from qeq.infra.db.facts import fact_problems
from qeq.infra.memory import MemoryStore
from qeq.schema_catalog import build_schema_registry, instances

FACTORIES: dict[str, Callable[[Clock], Any]] = {
    "memory": lambda clock: MemoryStore(build_schema_registry(), clock),
    "postgresql": fresh_store,
}
PROPOSED, APPROVED, REASSESS, REJECTED = (
    AssessmentStatus.PROPOSED,
    AssessmentStatus.OWNER_APPROVED,
    AssessmentStatus.REASSESSMENT_REQUIRED,
    AssessmentStatus.REJECTED,
)


@pytest.fixture(params=sorted(FACTORIES))
def unit(request: pytest.FixtureRequest) -> Any:
    store = FACTORIES[request.param](FixedClock(datetime(2026, 12, 22, 9, tzinfo=UTC)))
    with store.unit_of_work() as made:
        syn.register(made.datasets)
    with store.unit_of_work() as made:
        yield made


def test_a_new_dataset_is_proposed_and_only_that(unit: Any) -> None:
    datasets = unit.datasets
    assert datasets.status("syn-bars") is PROPOSED
    assert datasets.decisions("syn-bars") == ()
    assert datasets.provider("synthetic") == syn.PROVIDER
    assert datasets.rule("syn-eod/1") == syn.rule()
    for missing in (datasets.assessment, datasets.declaration, datasets.status):
        with pytest.raises(NotFoundError):
            missing("nothing")


def test_versions_are_written_once_and_in_order(unit: Any) -> None:
    datasets = unit.datasets
    with pytest.raises(ConflictError, match="next version"):
        datasets.add_provider(syn.PROVIDER)
    again = syn.assessment(datasets, syn.declaration())
    with pytest.raises(ConflictError, match="next version"):
        datasets.register(syn.declaration(), again)
    datasets.add_rule(syn.rule())  # the same rule again changes nothing
    mapping: Any = instances()[("qeq.data.file_mapping", 1)][0]
    datasets.add_mapping(mapping)
    datasets.add_mapping(mapping)
    assert datasets.mapping("syn/1") == mapping
    with pytest.raises(ConflictError, match="other terms"):
        datasets.add_mapping(replace(mapping, delimiter=";"))
    with pytest.raises(ConflictError, match="other terms"):
        datasets.add_rule(syn.rule(corrected="21:00"))


def test_registration_needs_its_parts(unit: Any) -> None:
    datasets = unit.datasets
    other = syn.declaration(dataset_id="other-bars")
    draft = syn.assessment(datasets, other)
    unknown = replace(other, provider="nobody")
    with pytest.raises(DataValidationError, match="unknown provider"):
        datasets.register(unknown, draft)
    with pytest.raises(NotFoundError, match="availability rule"):
        syn.assessment(datasets, replace(other, availability_rule="none/1"))
    with pytest.raises(DataValidationError, match="other terms"):
        datasets.register(other, replace(draft, subject=replace(draft.subject, licence="x")))


def test_gaps_in_the_documents_must_be_in_the_assessment(unit: Any) -> None:
    datasets = unit.datasets
    made = syn.declaration(
        dataset_id="other-bars",
        declared=(
            *syn.declaration().declared[:4],
            syn.field("volume", session_scope=SessionScope.UNSPECIFIED, price_source=None),
        ),
    )
    draft = syn.assessment(datasets, made)
    assert draft.gaps == ("volume: session scope", "volume: price source")
    with pytest.raises(DataValidationError, match="omits: volume: session scope"):
        datasets.register(made, replace(draft, gaps=("volume: price source",)))


def test_other_kinds_need_no_raw_fields(unit: Any) -> None:
    made = syn.declaration(
        dataset_id="adjusted", kind=DatasetKind.ADJUSTED_BY_PROVIDER, declared=(syn.field("close"),)
    )
    unit.datasets.register(made, syn.assessment(unit.datasets, made))
    assert unit.datasets.declaration("adjusted", 1) == made


def test_the_status_follows_the_owners_decisions(unit: Any) -> None:
    datasets = unit.datasets
    datasets.record_decision(syn.decision(datasets))
    assert datasets.status("syn-bars") is APPROVED
    datasets.record_decision(
        syn.decision(datasets, version=2, decision=Decision.WITHDRAWN, register_entry="P2-A901")
    )
    assert datasets.status("syn-bars") is REASSESS
    datasets.record_decision(syn.decision(datasets, version=3, register_entry="P2-A902"))
    assert datasets.status("syn-bars") is APPROVED
    datasets.record_decision(syn.decision(datasets, version=4, decision=Decision.REJECTED))
    assert datasets.status("syn-bars") is REJECTED
    assert [d.version for d in datasets.decisions("syn-bars")] == [1, 2, 3, 4]
    # A new assessment after a rejection starts as a proposal again.
    datasets.assess(syn.assessment(datasets, syn.declaration(), 2, known_defects=("one",)))
    assert datasets.status("syn-bars") is PROPOSED


def test_a_new_assessment_or_declaration_ends_an_approval(unit: Any) -> None:
    datasets = unit.datasets
    datasets.record_decision(syn.decision(datasets))
    datasets.assess(syn.assessment(datasets, syn.declaration(), 2, known_defects=("new",)))
    assert datasets.status("syn-bars") is REASSESS
    datasets.record_decision(syn.decision(datasets, version=2))
    assert datasets.status("syn-bars") is APPROVED
    changed = syn.declaration(version=2, rejection_threshold=Decimal("0.02"))
    datasets.register(changed, syn.assessment(datasets, changed, 3))
    assert datasets.status("syn-bars") is REASSESS


def test_a_decision_must_be_about_a_stored_assessment(unit: Any) -> None:
    datasets = unit.datasets
    good = syn.decision(datasets)
    with pytest.raises(DataValidationError, match="unknown assessment"):
        datasets.record_decision(replace(good, assessment_version=2))
    with pytest.raises(DataValidationError, match="another assessment"):
        datasets.record_decision(replace(good, assessment_hash="0" * 64))
    narrower = replace(good.subject.coverage, delisted=Delisted.EXCLUDED)
    with pytest.raises(DataValidationError, match="another assessment"):
        datasets.record_decision(replace(good, subject=replace(good.subject, coverage=narrower)))
    with pytest.raises(ConflictError, match="next version"):
        datasets.record_decision(replace(good, version=2))
    assert datasets.status("syn-bars") is PROPOSED


@pytest.mark.parametrize("name", ["postgresql"])
def test_stored_bytes_and_columns_agree(name: str) -> None:
    store = FACTORIES[name](FixedClock(datetime(2026, 12, 22, 9, tzinfo=UTC)))
    with store.unit_of_work() as made:
        syn.register(made.datasets)
        made.datasets.record_decision(syn.decision(made.datasets))
    with store.unit_of_work() as made:
        assert [p for kind in DATASET_KINDS for p in fact_problems(made, kind)] == []
        assert (
            made.datasets.subject(
                syn.declaration(revision_basis=RevisionBasis.VINTAGED), syn.COVERAGE, "syn/1"
            )
            != made.datasets.assessment("syn-bars").subject
        )
        assert made.datasets.decisions("syn-bars")[0].decided_on == date(2026, 12, 22)
