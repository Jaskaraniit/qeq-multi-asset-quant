"""A year of invented prices with a published list of planted defects (P2-I11).

:data:`PLANTED` was written before the rules were run. Each entry is one company: what is done
to its clean year, the corporate actions that are recorded, and what the rules must find.
An entry without findings is the clean twin of the one before it.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import synthetic_datasets as syn
import synthetic_market as market
from pipeline import Pipeline, memory_store, utc

from qeq.app.market_data.batch_run import IngestFile, IngestResult
from qeq.app.market_data.ingest import IngestRequest
from qeq.data.ingest.actions import ACTIONS
from qeq.data.model.dataset import DatasetKind
from qeq.data.validate.statistics import PriceBand

ACTION_SET = replace(syn.declaration(), dataset_id="syn-actions", kind=DatasetKind.CORPORATE_ACTION)
OTHER_SET = replace(syn.declaration(), dataset_id="syn-other")
SESSIONS = [d for d, s in market.calendar("xnse").days.items() if s[-1].record.is_open]
#: The planted day, with a long history before it.
AT = 100
DAY = SESSIONS[AT]


@dataclass
class Year:
    """Close and volume of each session. The closes swing by at most one percent."""

    close: dict[date, Decimal]
    volume: dict[date, Decimal]
    high: dict[date, Decimal]
    #: The second source's close, as a multiple.
    other: dict[date, Decimal]

    @classmethod
    def clean(cls) -> Year:
        swing = [Decimal(x) for x in ("100", "100.6", "100.2", "101", "100.4", "99.8", "100.3")]
        close = {d: swing[i % 7] for i, d in enumerate(SESSIONS)}
        volume = {d: Decimal(1000 + 50 * (i % 5)) for i, d in enumerate(SESSIONS)}
        return cls(close, volume, {}, {})

    def times(self, factor: str, since: date = DAY) -> None:
        for day in SESSIONS:
            if day >= since:
                self.close[day] = (self.close[day] * Decimal(factor)).quantize(Decimal("0.0001"))

    def drop(self, *days: date) -> None:
        for day in days:
            del self.close[day]


type Change = Callable[[Year], object]
type Action = Mapping[str, str]


def action(kind: str, **values: str) -> dict[str, str]:
    return {"type": kind, "ex_date": DAY.isoformat()} | values


def split(after: int, before: int, kind: str = "split", **values: str) -> dict[str, str]:
    return action(kind, shares_after=str(after), shares_before=str(before), **values)


def _quiet(count: int, volume: str = "0") -> Change:
    def change(year: Year) -> None:
        for day in SESSIONS[AT : AT + count]:
            year.close[day] = year.close[SESSIONS[AT - 1]]
            year.volume[day] = Decimal(volume)

    return change


def _volume(count: str, since_split: int = 1) -> Change:
    def change(year: Year) -> None:
        for day in SESSIONS[AT:]:
            year.volume[day] *= since_split
        median = sorted(year.volume[d] for d in SESSIONS[AT - 60 : AT])[30]
        year.volume[DAY] = median * since_split * Decimal(count)

    return change


def _set(name: str, day: date, value: str) -> Change:
    return lambda year: getattr(year, name).__setitem__(day, Decimal(value))


def _both(*changes: Change) -> Change:
    return lambda year: [change(year) for change in changes]


def _nothing(year: Year) -> None:
    """The clean year."""


W, X = SESSIONS[50], SESSIONS[AT + 1]
SATURDAY = date(2024, 3, 2)
BASE = Year.clean().close[SESSIONS[AT - 1]]

#: ``name: (change, recorded actions, findings as (rule, day))``.
PLANTED: Mapping[str, tuple[Change, tuple[Action, ...], tuple[tuple[str, date], ...]]] = {
    "clean year": (_nothing, (), ()),
    "never a bar": (lambda y: y.drop(*SESSIONS), (), (("V06/1", SESSIONS[0]),)),
    # V06: sessions without a bar.
    "one session missing": (lambda y: y.drop(W), (), (("V06/1", W),)),
    "three sessions missing": (lambda y: y.drop(*SESSIONS[50:53]), (), (("V06/1", W),)),
    "special saturday missing": (lambda y: y.drop(SATURDAY), (), (("V06/1", SATURDAY),)),
    "bars end early": (lambda y: y.drop(*SESSIONS[-4:]), (), (("V06/1", SESSIONS[-4]),)),
    "delisted": (lambda y: y.drop(*SESSIONS[AT:]), (), ()),
    # V07: a price that nobody trades at.
    "five quiet sessions": (_quiet(5), (), (("V07/1", DAY),)),
    "four quiet sessions": (_quiet(4), (), ()),
    "same close with trades": (_quiet(9, "10"), (), ()),
    # V08: a return far outside the recent range.
    "rise of 30 percent": (lambda y: y.times("1.3"), (), (("V08/1", DAY),)),
    "rise of 4 percent": (lambda y: y.times("1.04"), (), ()),
    "dividend not recorded": (lambda y: y.times("0.9"), (), (("V08/1", DAY),)),
    "dividend recorded": (
        lambda y: y.times("0.9"),
        (action("special_dividend", cash_amount="10", cash_currency="INR"),),
        (),
    ),
    "spin-off recorded": (
        lambda y: y.times("0.8"),
        (split(1, 1, "spin_off", new_code="P1"),),
        (),
    ),
    # V09: price and recorded split do not agree.
    "split not recorded": (lambda y: y.times("0.5"), (), (("V08/1", DAY), ("V09/1", DAY))),
    "split recorded": (lambda y: y.times("0.5"), (split(2, 1),), ()),
    "split absent in the price": (
        _nothing,
        (split(2, 1),),
        (("V08/1", DAY), ("V09/1", DAY)),
    ),
    "split cancelled": (_nothing, (split(2, 1, cancelled="yes"),), ()),
    "split of the wrong ratio": (
        lambda y: y.times("0.5"),
        (split(5, 1),),
        (("V08/1", DAY), ("V09/1", DAY)),
    ),
    "reverse split recorded": (lambda y: y.times("10"), (split(1, 10, "reverse_split"),), ()),
    "bonus of one for one": (lambda y: y.times("0.5"), (split(2, 1, "bonus"),), ()),
    "ex-date without a bar": (
        _both(lambda y: y.times("0.5"), lambda y: y.drop(DAY)),
        (split(2, 1),),
        (("V06/1", DAY),),
    ),
    # V10: a documented band of 5 percent around the previous close.
    "above the band": (
        _set("high", DAY, str(BASE * Decimal("1.05") + Decimal("0.0001"))),
        (),
        (("V10/1", DAY),),
    ),
    "at the band": (_set("high", DAY, str(BASE * Decimal("1.05"))), (), ()),
    # V11: volume against the recent median.
    "volume times 51": (_volume("51"), (), (("V11/1", DAY),)),
    "volume times 50": (_volume("50"), (), ()),
    "volume after a split": (
        _both(_volume("1", 100), lambda y: y.times("0.01")),
        (split(100, 1),),
        (),
    ),
    # V12: a second dataset.
    "second source differs": (_set("other", X, "0.994"), (), (("V12/1", X),)),
    "second source nearly equal": (_set("other", X, "0.996"), (), ()),
}
COMPANIES = {
    name: market.Company(
        100 + number,
        f"P{number}",
        "XNSE",
        end=DAY if name == "delisted" else None,
    )
    for number, name in enumerate(PLANTED)
}
BANDS = [
    PriceBand(COMPANIES[name].listing_id, date(2024, 1, 1), None, Decimal("0.05"), "invented")
    for name in ("above the band", "at the band")
]


def action_file(rows: Iterable[Action]) -> bytes:
    lines = [",".join(ACTIONS.columns)]
    lines += [",".join(row.get(name, "") for name in ACTIONS.columns) for row in rows]
    return ("\n".join(lines) + "\n").encode()


def import_actions(pipeline: Pipeline, *rows: Action, **options: Any) -> IngestResult:
    """Bring in one file of actions, received at ``at``."""
    at = options.pop("at", None)
    if at is not None:
        pipeline.clock.set(at)
    settings: dict[str, Any] = {"dataset_id": "syn-actions", "mapping": None} | options
    files = (IngestFile("actions.csv", action_file(rows)),)
    return pipeline.data.ingest(IngestRequest(files=files, **settings))


def with_actions(pipeline: Pipeline, *more: Any) -> Pipeline:
    with pipeline.store.unit_of_work() as unit:
        for made in (ACTION_SET, *more):
            unit.datasets.register(made, syn.assessment(unit.datasets, made))
    return pipeline


def planted_market(root: Path, make: Callable[[Any], Any] = memory_store) -> Pipeline:
    """All companies of :data:`PLANTED` with their bars, actions and second source."""
    pipeline = Pipeline(root, utc("2026-12-22T09:00:00"), make, companies=COMPANIES.values())
    with_actions(pipeline, OTHER_SET)
    bars, others, actions = [], [], []
    for name, (change, recorded, _) in PLANTED.items():
        year, company = Year.clean(), COMPANIES[name]
        change(year)
        for day, close in year.close.items():
            made = market.row(company, day, str(close), volume=str(year.volume[day]))
            made |= {"high": str(close), "low": str(close)}
            if day in year.high:
                made["high"] = str(year.high[day])
            bars.append(made)
            if day in year.other:
                others.append(market.row(company, day, str(close * year.other[day])))
        for number, item in enumerate(recorded):
            names = {"reference": f"{company.code}-{number}", "code": company.code, "venue": "XNSE"}
            actions.append(names | dict(item))
    assert pipeline.ingest(bars).commit is not None
    assert pipeline.ingest(others, dataset_id="syn-other").commit is not None
    assert import_actions(pipeline, *actions).commit is not None
    return pipeline
