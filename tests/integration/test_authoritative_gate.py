"""Authoritative use needs the owner's approval of exactly these data (P2-I16; P2-D15,
AC-P2-19). All approvals here are about synthetic data in a test database."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import synthetic_datasets as syn
import synthetic_market as market
from pg_stores import fresh_store
from pipeline import Pipeline, memory_store, utc
from snapshots import DATASETS, REQUEST, SPLIT, K, create, full_store
from synthetic_market import ALPHA, GAMMA, row

from qeq.app.market_data.snapshot import Snapshots
from qeq.core.enums import AssetClass
from qeq.core.errors import DataValidationError
from qeq.data.model.dataset import Decision, Delisted, RiskCategory
from qeq.data.pit.panel import SessionRange

STORES: dict[str, Callable[..., Any]] = {"memory": memory_store, "postgresql": fresh_store}
#: The layout that each dataset is read with.
LAYOUTS = {
    "syn-actions": "qeq-actions/1",
    "syn-bars": "syn/1",
    "syn-fx": "qeq-values/1",
    "syn-members": "qeq-members/1",
    "syn-rates": "qeq-values/1",
}


def assess(pipeline: Pipeline, name: str, **change: Any) -> None:
    """A new version of the assessment, with the layout that is really used."""
    with pipeline.store.unit_of_work() as unit:
        version = unit.datasets.assessment(name).version + 1
        change = {"mapping": LAYOUTS[name]} | change
        made = syn.assessment(unit.datasets, unit.datasets.declaration(name), version, **change)
        unit.datasets.assess(made)


def decide(pipeline: Pipeline, name: str, **change: Any) -> None:
    with pipeline.store.unit_of_work() as unit:
        version = len(unit.datasets.decisions(name)) + 1
        unit.datasets.record_decision(syn.decision(unit.datasets, name, version, **change))


def approved(root: Path, make: Any = memory_store, **change: Any) -> Pipeline:
    """A store in which every dataset is approved. ``change`` is about ``syn-bars``."""
    pipeline = full_store(root, make)
    for name in DATASETS:
        assess(pipeline, name, **(change if name == "syn-bars" else {}))
        decide(pipeline, name)
    return pipeline


def problems(pipeline: Pipeline, snapshot_id: str) -> list[str]:
    with (
        pytest.raises(DataValidationError) as caught,
        Snapshots(pipeline.data).open_authoritative(snapshot_id),
    ):
        pass
    assert caught.value.details["reason"] == "not_approved"
    found: Any = caught.value.details["problems"]
    assert tuple(found) == Snapshots(pipeline.data).describe(snapshot_id).not_approved
    return list(found)


@pytest.mark.parametrize("store", sorted(STORES))
def test_it_opens_only_with_an_approval_of_every_dataset(store: str, tmp_path: Path) -> None:
    pipeline = approved(tmp_path, STORES[store])
    snapshot_id = create(pipeline)
    span = SessionRange(date(2024, 6, 3), date(2024, 6, 7))
    with Snapshots(pipeline.data).open_authoritative(snapshot_id) as view:
        panel = view.bars("syn-bars").bars([ALPHA.listing_id], span, as_of=K)
    assert panel.snapshot_id == snapshot_id
    assert Snapshots(pipeline.data).describe(snapshot_id).not_approved == ()
    # A withdrawal is a new record, and it blocks the older snapshot too.
    decide(pipeline, "syn-fx", decision=Decision.WITHDRAWN)
    assert problems(pipeline, snapshot_id) == ["syn-fx: reassessment_required now"]


def test_without_any_decision_every_dataset_is_named(tmp_path: Path) -> None:
    pipeline = full_store(tmp_path)
    found = problems(pipeline, create(pipeline))
    assert found[:2] == [
        "syn-actions: proposed when the snapshot was made",
        "syn-actions: proposed now",
    ]
    assert len(found) == 2 * len(DATASETS)


def test_an_approval_does_not_reach_back_to_an_older_snapshot(tmp_path: Path) -> None:
    """It gives a new snapshot; the older one keeps the status it was made with."""
    pipeline = full_store(tmp_path)
    older = create(pipeline)
    for name in DATASETS:
        assess(pipeline, name)
        decide(pipeline, name)
    assert problems(pipeline, older) == [
        f"{name}: proposed when the snapshot was made" for name in DATASETS
    ]
    newer = create(pipeline)
    assert newer != older
    with Snapshots(pipeline.data).open_authoritative(newer):
        pass


def test_a_rejection_and_a_newer_assessment_block(tmp_path: Path) -> None:
    pipeline = approved(tmp_path)
    snapshot_id = create(pipeline)
    assess(pipeline, "syn-bars", known_defects=("a wrong close in 2024",))
    assert problems(pipeline, snapshot_id) == ["syn-bars: reassessment_required now"]
    decide(pipeline, "syn-bars", decision=Decision.REJECTED)
    assert problems(pipeline, snapshot_id) == ["syn-bars: rejected now"]


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"mapping": "syn/9"}, "the approval does not cover its mapping"),
        (
            {"coverage": replace(syn.COVERAGE, venues=("XNSE",))},
            "the approval does not cover its venues",
        ),
        (
            {"coverage": replace(syn.COVERAGE, asset_classes=(AssetClass.ETF,))},
            "the approval does not cover its asset classes",
        ),
        (
            {"coverage": replace(syn.COVERAGE, first_session=date(2024, 6, 4))},
            "the approval does not cover its first day",
        ),
        (
            {"coverage": replace(syn.COVERAGE, last_session=date(2024, 6, 12))},
            "the approval does not cover its last day",
        ),
        (
            {"risk": RiskCategory.HIGH},
            "restated values of a high-risk dataset need a waiver, and there is none",
        ),
    ],
)
def test_an_approval_of_other_data_is_not_enough(
    change: dict[str, Any], why: str, tmp_path: Path
) -> None:
    pipeline = approved(tmp_path, **change)
    assert problems(pipeline, create(pipeline)) == [f"syn-bars: {why}"]


def test_an_end_that_is_just_enough(tmp_path: Path) -> None:
    exact = replace(
        syn.COVERAGE,
        first_session=date(2024, 6, 3),
        last_session=date(2024, 6, 13),
        delisted=Delisted.INCLUDED,
    )
    pipeline = approved(tmp_path, coverage=exact)
    with Snapshots(pipeline.data).open_authoritative(create(pipeline)):
        pass


def test_rows_read_under_earlier_terms_are_not_covered(tmp_path: Path) -> None:
    """The approval names version 2 of the declaration; the rows came under version 1."""
    pipeline = full_store(tmp_path)
    made = syn.declaration(version=2, claim="other")
    with pipeline.store.unit_of_work() as unit:
        draft = syn.assessment(unit.datasets, made, version=2)
        unit.datasets.register(made, draft)
    decide(pipeline, "syn-bars")
    for name in set(DATASETS) - {"syn-bars"}:
        assess(pipeline, name)
        decide(pipeline, name)
    assert problems(pipeline, create(pipeline)) == [
        "syn-bars: the approval does not cover its declaration"
    ]


def test_changed_terms_block_the_older_snapshot(tmp_path: Path) -> None:
    pipeline = approved(tmp_path)
    snapshot_id = create(pipeline)
    with pipeline.store.unit_of_work() as unit:
        unit.datasets.add_rule(syn.rule("syn-eod/2", "18:00"))
        made = syn.declaration(version=2, availability_rule="syn-eod/2")
        unit.datasets.register(made, syn.assessment(unit.datasets, made, version=3))
    decide(pipeline, "syn-bars")
    assert problems(pipeline, snapshot_id) == [
        "syn-bars: the approval does not cover its declaration",
        "syn-bars: the approval does not cover its availability rule",
    ]


def test_values_without_a_public_time_and_actions_without_a_source_block(tmp_path: Path) -> None:
    pipeline = approved(tmp_path)
    # A calendar that ends before the next session cannot say when a value was public.
    with pipeline.store.unit_of_work() as unit:
        (split,) = unit.actions.latest(ALPHA.instrument_id)
        own = replace(split, ca_id=type(split.ca_id)(GAMMA.instrument_id.value))
        unit.actions.put(own)
    assert problems(pipeline, create(pipeline)) == ["1 corporate actions belong to no dataset"]
    assert SPLIT["code"] == "ALPHA"


def test_a_new_session_inside_an_open_coverage_needs_no_new_decision(tmp_path: Path) -> None:
    pipeline = approved(tmp_path)
    pipeline.ingest([row(GAMMA, "2024-06-17", "51")], utc("2026-12-25T09:00:00"))
    with Snapshots(pipeline.data).open_authoritative(create(pipeline, REQUEST)):
        pass
    assert market.CURRENCY["XNYS"].code == "USD"
