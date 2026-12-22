"""Each rule finds its planted defects and nothing else (P2-I09; AC-P2-08).

:data:`MANIFEST` was written before the rules were run. For every rule it holds rows that
break it and a clean twin that nearly does. The comparison goes in both directions.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

import examined
import pytest
import synthetic_datasets as syn
import synthetic_market as market
from pg_stores import fresh_store
from synthetic_market import ALPHA, BETA, GAMMA, row

from qeq.core.time import SessionDate
from qeq.data.model.rows import MappedColumn
from qeq.data.quality import QUALITY_KINDS
from qeq.infra.db.facts import fact_problems

YEAR = (SessionDate(date(2024, 1, 1)), SessionDate(date(2024, 12, 31)))
DAY, HOLIDAY, SATURDAY = "2024-03-15", "2024-03-25", "2024-03-02"

#: ``name: (row, rules that must reject it)``.
MANIFEST: Mapping[str, tuple[market.Row, tuple[str, ...]]] = {
    # V01: required values present, digits that fit, readable cells.
    "no close": (row(ALPHA, "2024-04-01", close="5") | {"close": ""}, ("V01/1",)),
    "no volume": (row(ALPHA, "2024-04-02", volume=""), ("V01/1",)),
    "ten decimals": (row(ALPHA, "2024-04-03", vwap="101.0000000001"), ("V01/1",)),
    "nine decimals": (row(ALPHA, "2024-04-04", vwap="101.000000001"), ()),
    "zeros after nine decimals": (row(ALPHA, "2024-04-05", vwap="101.0000000010"), ()),
    "text in a price": (row(ALPHA, "2024-04-08", open="n/a"), ("V01/1",)),
    "broken date": (row(ALPHA, "2024-13-01"), ("V01/1",)),
    # V02: the high is the highest, the low the lowest price.
    "close above high": (row(BETA, "2024-04-01", high="101.49"), ("V02/1",)),
    "close equals high": (row(BETA, "2024-04-02", high="101.50"), ()),
    "open below low": (row(BETA, "2024-04-03", open="100.4", low="100.41"), ("V02/1",)),
    "open equals low": (row(BETA, "2024-04-04", open="100.41", low="100.41"), ()),
    "high below low": (row(BETA, "2024-04-05", high="90", low="110"), ("V02/1",)),
    # V03: prices positive, volume and turnover not negative.
    "low of zero": (row(GAMMA, "2024-04-01", low="0"), ("V03/1",)),
    "smallest low": (row(GAMMA, "2024-04-02", low="0.000000001"), ()),
    "negative volume": (row(GAMMA, "2024-04-03", volume="-1"), ("V03/1",)),
    "volume of zero": (row(GAMMA, "2024-04-04", volume="0"), ()),
    "negative turnover": (row(GAMMA, "2024-04-05", turnover="-0.01"), ("V03/1",)),
    "all prices zero": (
        row(GAMMA, "2024-04-08", open="0", high="0", low="0") | {"close": "0"},
        ("V03/1", "V03/1", "V03/1", "V03/1"),
    ),
    # V04: only sessions of the venue.
    "holiday": (row(ALPHA, HOLIDAY), ("V04/1",)),
    "same day in New York": (row(GAMMA, HOLIDAY), ()),
    "sunday": (row(ALPHA, "2024-03-03"), ("V04/1",)),
    "special saturday": (row(ALPHA, SATURDAY), ()),
    "not covered": (row(GAMMA, "2025-01-02"), ("V04/1",)),
    # V05: one row for one bar.
    "first of two equal rows": (row(BETA, "2024-05-02"), ()),
    "second of two equal rows": (row(BETA, "2024-05-02"), ("V05/1",)),
    "one of two different rows": (row(BETA, "2024-05-03", volume="1"), ("V05/1",)),
    "other of two different rows": (row(BETA, "2024-05-03", volume="2"), ("V05/1",)),
    # N01 and N02: whose bar it is, and in what currency.
    "unknown code": (row(ALPHA, DAY, code="NOBODY"), ("N01/1",)),
    "wrong venue": (row(ALPHA, DAY) | {"venue": "XNYS"}, ("N01/1",)),
    "wrong currency": (row(ALPHA, DAY, currency="USD"), ("N02/1",)),
    "right currency": (row(ALPHA, DAY), ()),
    # Two rules at once are both reported.
    "outside a session and high below low": (
        row(ALPHA, "2024-03-10", high="1", low="2"),
        ("V02/1", "V04/1"),
    ),
}


def test_findings_equal_the_manifest() -> None:
    store = examined.memory(declaration=syn.declaration(rejection_threshold=Decimal("0.99")))
    names = list(MANIFEST)
    found = examined.check(store, [MANIFEST[name][0] for name in names])
    expected = {index: rules for index, name in enumerate(names, 1) if (rules := MANIFEST[name][1])}
    assert {names[r - 1]: f for r, f in examined.broken(found).items()} == {
        names[r - 1]: f for r, f in expected.items()
    }
    report = found.report
    assert (report.records, report.rejected) == (len(names), len(expected))
    assert report.accepted == len(found.accepted) == len(names) - len(expected)
    assert report.quarantined is None
    assert all(found_row.raw for found_row in found.rejections)


def test_accepted_values_equal_the_input_after_the_mapping() -> None:
    """Prices in minor units: the declared factor is the only change."""
    paise = {"open", "high", "low", "close"}
    mapping = replace(
        market.MAPPING,
        columns=tuple(
            MappedColumn(c.source, c.target, Decimal("0.01") if c.target in paise else Decimal(1))
            for c in market.MAPPING.columns
        ),
    )
    found = examined.check(examined.memory(), [row(ALPHA, DAY, "10150")], mapping=mapping)
    (accepted,) = found.accepted
    assert accepted.values["close"] == Decimal("101.50")
    assert accepted.values["high"] == Decimal("101.51")
    assert accepted.values["volume"] == Decimal(1000)


def test_an_isin_of_another_company() -> None:
    mapping = replace(
        market.MAPPING,
        columns=(*market.MAPPING.columns, MappedColumn("isin", "isin", Decimal(1))),
        ignored=(),
    )
    rows = [
        row(ALPHA, "2024-03-14"),
        row(ALPHA, "2024-03-15", isin="INE000000009"),
        row(BETA, "2024-03-15", isin="INE000000009"),  # no ISIN is recorded: nothing to compare
    ]
    store = examined.memory(declaration=syn.declaration(rejection_threshold=Decimal("0.5")))
    assert examined.broken(examined.check(store, rows, mapping=mapping)) == {2: ("N01/1",)}


@pytest.mark.parametrize(("bad", "quarantined"), [(0, False), (1, False), (2, True)])
def test_the_threshold_of_one_percent(bad: int, quarantined: bool) -> None:
    """Below, at and above: 0, 1 and 2 bad rows of 100."""
    store = examined.memory()
    with store.unit_of_work() as unit:
        calendar = unit.calendars.get("xnse")
    days = [s.value for s in calendar.sessions(*YEAR)][:100]
    rows = [row(ALPHA, day, volume="-1" if index < bad else "5") for index, day in enumerate(days)]
    report = examined.check(store, rows).report
    assert (report.records, report.rejected) == (100, bad)
    assert (report.quarantined is not None) is quarantined
    if quarantined:
        assert "2 of 100 rows rejected" in str(report.quarantined)


@pytest.mark.parametrize(
    ("files", "options", "why"),
    [
        ([b"code,close\nALPHA,5\n"], {}, "V01/1: the columns differ"),
        ([b""], {}, "V01/1: the file is empty"),
        ([[]], {}, "V01/1: the file holds no record"),
        ([[row(ALPHA, DAY)], b"\xff\xfe"], {}, "V01/1: the file is not utf-8"),
        (
            [[row(ALPHA, DAY), row(ALPHA, "2024-03-14")]],
            {"expected_day": date(2024, 3, 15)},
            "found 2024-03-14",
        ),
    ],
)
def test_file_scope_failures_set_the_batch_aside(
    files: list[Any], options: dict[str, Any], why: str
) -> None:
    report = examined.check(examined.memory(), *files, **options).report
    assert report.quarantined is not None
    assert why in report.quarantined


def test_a_venue_that_the_dataset_does_not_declare() -> None:
    store = examined.memory(declaration=syn.declaration(venues=("XNSE",)))
    report = examined.check(store, [row(GAMMA, DAY)]).report
    assert report.quarantined == "V01/1: the dataset does not declare the venue XNYS"


def test_a_venue_without_a_calendar() -> None:
    store = examined.memory(calendars=(market.calendar("xnse"),))
    assert examined.broken(examined.check(store, [row(GAMMA, DAY)])) == {1: ("V04/1",)}


def test_records_are_numbered_through_all_files() -> None:
    one, two = [row(ALPHA, DAY)], [row(BETA, DAY), row(BETA, DAY, volume="-1", code="ALPHA")]
    found = examined.check(examined.memory(), one, two)
    # The third row is about the same bar as the first, with another volume.
    assert examined.broken(found) == {1: ("V05/1",), 3: ("V03/1", "V05/1")}


def test_reports_rejections_and_issues_are_stored() -> None:
    store = fresh_store(examined.CLOCK)
    market.open_markets(store, examined.CLOCK)
    found = examined.check(
        store, [row(ALPHA, "2024-03-03"), row(BETA, "2024-03-03"), row(ALPHA, DAY, code="X")]
    )
    with store.unit_of_work() as unit:
        assert unit.quality.reports(examined.BATCH) == ()
        assert unit.quality.rejections(examined.BATCH) == ()
        unit.quality.add(found)
        assert unit.quality.add_issues(found.issues) == 0  # the same issue is known already
    with store.unit_of_work() as unit:
        assert unit.quality.reports(examined.BATCH) == (found.report,)
        assert unit.quality.rejections(examined.BATCH) == found.rejections
        assert unit.quality.issues("syn-bars") == found.issues
        assert len(found.issues) == 1
        assert [p for kind in QUALITY_KINDS for p in fact_problems(unit, kind)] == []
