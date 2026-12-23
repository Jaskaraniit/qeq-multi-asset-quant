"""V06 to V12 find exactly the planted defects (P2-I11; AC-P2-08)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from pg_stores import fresh_store
from pipeline import Pipeline, memory_store, utc
from planted import BANDS, COMPANIES, PLANTED, planted_market, with_actions
from synthetic_market import ALPHA, GAMMA, row

from qeq.app.market_data.quality import QualityReport
from qeq.core.errors import DataValidationError
from qeq.data.validate.statistics import STATISTICS, THRESHOLDS

STORES: dict[str, Callable[..., Any]] = {"memory": memory_store, "postgresql": fresh_store}


def check(pipeline: Pipeline, dataset: str = "syn-bars", **options: Any) -> QualityReport:
    return pipeline.data.check_quality(dataset, **options)


@pytest.mark.parametrize("store", sorted(STORES))
def test_findings_equal_the_planted_defects(store: str, tmp_path: Path) -> None:
    pipeline = planted_market(tmp_path, STORES[store])
    before = pipeline.content()
    report = check(pipeline, other_dataset="syn-other", bands=BANDS)
    names = {company.listing_id: name for name, company in COMPANIES.items()}
    found: dict[str, list[tuple[str, date]]] = {name: [] for name in PLANTED}
    for issue in report.issues:
        assert issue.listing_id is not None
        assert issue.session_date is not None
        found[names[issue.listing_id]].append((issue.finding.rule, issue.session_date))
    assert {n: sorted(f) for n, f in found.items()} == {
        n: sorted(expected) for n, (_, _, expected) in PLANTED.items()
    }
    # Every rule ran, and has at least one defect to find.
    assert not report.not_run
    assert set(report.counts) == {rule.name for rule in STATISTICS}
    assert all(report.counts.values())
    assert report.thresholds == THRESHOLDS
    coverage = {names[c.listing_id]: c.expected - c.bars for c in report.coverage}
    assert (coverage["three sessions missing"], coverage["delisted"]) == (3, 0)
    assert report.missing == sum(coverage.values())
    # Nothing changed the bars, and a second run finds nothing new.
    assert pipeline.content() == before
    with pipeline.store.unit_of_work() as unit:
        stored = unit.quality.issues("syn-bars")
    assert len(stored) == len(report.issues)
    check(pipeline, other_dataset="syn-other", bands=BANDS)
    with pipeline.store.unit_of_work() as unit:
        assert unit.quality.issues("syn-bars") == stored


def test_a_rule_that_did_not_run_is_named(tmp_path: Path) -> None:
    pipeline = Pipeline(tmp_path, utc("2026-12-22T09:00:00"), companies=(ALPHA, GAMMA))
    pipeline.ingest([row(ALPHA, "2024-04-01"), row(GAMMA, "2024-04-01")])
    report = check(pipeline, last=date(2025, 1, 15))
    assert set(report.not_run) == {"V10", "V12"}
    assert set(report.counts) == {"V06/1", "V07/1", "V08/1", "V09/1", "V11/1"}
    assert report.limits == (
        "xnse@1 covers 2024-01-01 to 2024-12-31",
        "xnys@1 covers 2024-01-01 to 2024-12-31",
    )
    assert report.counts["V06/1"] == 2  # both end after the first session


def test_a_rejected_row_is_named_in_the_gap(tmp_path: Path) -> None:
    pipeline = Pipeline(tmp_path, utc("2026-12-22T09:00:00"), companies=(ALPHA,))
    days = [date(2024, 4, n) for n in (1, 2, 3, 4, 5, 8, 9, 10, 12, 15)]
    rows = [row(ALPHA, d) for d in days]
    rows[4] = row(ALPHA, days[4], volume="-1")
    pipeline.ingest(rows)
    assert pipeline.rows() == []  # one of ten is more than one percent
    kept = [r for r in rows if r["session_date"] != days[4].isoformat()]
    pipeline.ingest(kept)
    (issue,) = [i for i in check(pipeline).issues if i.finding.rule == "V06/1"]
    assert issue.finding.reason == "no bar; 1 rejected"


@pytest.mark.parametrize(("dataset", "reason"), [("syn-bars", "no_bars"), ("syn-actions", "kind")])
def test_datasets_that_cannot_be_checked(tmp_path: Path, dataset: str, reason: str) -> None:
    pipeline = with_actions(Pipeline(tmp_path, utc("2026-12-22T09:00:00")))
    with pytest.raises(DataValidationError) as caught:
        check(pipeline, dataset)
    assert caught.value.details["reason"] == reason
