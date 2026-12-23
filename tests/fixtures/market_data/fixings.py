"""Synthetic fixings and rate series (P2-I15). No published value is used."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime
from typing import Any

import synthetic_datasets as syn
from pipeline import Pipeline

from qeq.app.market_data.batch_run import IngestFile, IngestResult
from qeq.app.market_data.ingest import IngestRequest
from qeq.data.fx.reader import FxReader, RateSeriesReader
from qeq.data.ingest.values import VALUES_LAYOUT
from qeq.data.model.dataset import DatasetKind
from qeq.data.model.rates import DayCount, SeriesDefinition, SeriesKind, SeriesUnit

FX_SET = replace(syn.declaration(), dataset_id="syn-fx", kind=DatasetKind.FX_FIXING)
RATE_SET = replace(syn.declaration(), dataset_id="syn-rates", kind=DatasetKind.RATE_SERIES)
#: Fixed at 13:00 and published at 13:30 in India: 07:30 and 08:00 UTC.
USDINR = SeriesDefinition(
    series_id="syn-usdinr",
    version=1,
    dataset_id="syn-fx",
    kind=SeriesKind.FX_FIXING,
    unit=SeriesUnit.QUOTE_PER_BASE,
    base="USD",
    quote="INR",
    currency=None,
    day_count=None,
    compounded=None,
    tenor_days=None,
    zone="Asia/Kolkata",
    fixed_at="13:00",
    published_at="13:30",
    published_days_after=0,
    source="Synthetic fixing",
)
#: No document says when it is published.
BILL = replace(
    USDINR,
    series_id="syn-bill",
    dataset_id="syn-rates",
    kind=SeriesKind.INTEREST_RATE,
    unit=SeriesUnit.PERCENT,
    base=None,
    quote=None,
    currency="INR",
    day_count=DayCount.ACT_365,
    compounded=True,
    tenor_days=91,
    published_at=None,
)


def with_series(pipeline: Pipeline, *series: SeriesDefinition) -> Pipeline:
    with pipeline.store.unit_of_work() as unit:
        for made in (FX_SET, RATE_SET):
            unit.datasets.register(made, syn.assessment(unit.datasets, made))
        for definition in series or (USDINR, BILL):
            unit.series.define(definition)
    return pipeline


def value(day: str, text: str, series: str = "syn-usdinr", **more: str) -> dict[str, str]:
    return {"series": series, "day": day, "value": text} | more


def import_values(
    pipeline: Pipeline,
    *rows: Mapping[str, str],
    dataset: str = "syn-fx",
    at: datetime | None = None,
) -> IngestResult:
    if at is not None:
        pipeline.clock.set(at)
    lines = [",".join(VALUES_LAYOUT.columns)]
    lines += [",".join(row.get(name, "") for name in VALUES_LAYOUT.columns) for row in rows]
    files = (IngestFile("values.csv", ("\n".join(lines) + "\n").encode()),)
    return pipeline.data.ingest(IngestRequest(dataset, None, files))


def fixing(pipeline: Pipeline, **question: Any) -> Any:
    with pipeline.store.unit_of_work() as unit:
        reader = FxReader(unit, pipeline.values, "syn-fx")
        return reader.fixing(question.pop("base", "USD"), question.pop("quote", "INR"), **question)


def rate(pipeline: Pipeline, series: str = "syn-bill", **question: Any) -> Any:
    with pipeline.store.unit_of_work() as unit:
        return RateSeriesReader(unit, pipeline.values, "syn-rates").rate(series, **question)
