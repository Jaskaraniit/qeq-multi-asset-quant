"""Universes over the synthetic markets (P2-I14)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import date, datetime
from typing import Any

import synthetic_datasets as syn
from pipeline import Pipeline

from qeq.app.market_data.batch_run import IngestFile, IngestResult
from qeq.app.market_data.ingest import IngestRequest
from qeq.data.ingest.members import MEMBERS
from qeq.data.model.dataset import DatasetKind
from qeq.data.model.universe import Universe, UniverseDefinition, UniverseKind
from qeq.data.pit.reader import DatasetReader
from qeq.data.universe.reader import UniverseReader

MEMBER_SET = replace(syn.declaration(), dataset_id="syn-members", kind=DatasetKind.UNIVERSE)
#: Every listing of the Indian venue, as a list of members.
MARKET = UniverseDefinition(
    "syn-market", 1, UniverseKind.IMPORTED, "syn-members", ("XNSE",), True, None, None, "All"
)
INDEX = replace(MARKET, universe_id="syn-index", whole_market=False, description="A selection")
TRADED = replace(MARKET, universe_id="syn-traded", kind=UniverseKind.TRADED, dataset_id="syn-bars")
TOP = replace(
    TRADED,
    universe_id="syn-top",
    kind=UniverseKind.TOP_TURNOVER,
    whole_market=False,
    size=2,
    window=3,
)


def with_universes(pipeline: Pipeline, *universes: UniverseDefinition) -> Pipeline:
    with pipeline.store.unit_of_work() as unit:
        unit.datasets.register(MEMBER_SET, syn.assessment(unit.datasets, MEMBER_SET))
        for universe in universes or (MARKET, INDEX, TRADED, TOP):
            unit.universes.define(universe)
    return pipeline


def member(code: str, first: str, last: str = "", **more: str) -> dict[str, str]:
    made = {"universe": "syn-market", "code": code, "venue": "XNSE", "valid_from": first}
    return made | {"valid_to": last} | more


def import_members(
    pipeline: Pipeline, *rows: Mapping[str, str], at: datetime | None = None
) -> IngestResult:
    if at is not None:
        pipeline.clock.set(at)
    lines = [",".join(MEMBERS.columns)]
    lines += [",".join(row.get(name, "") for name in MEMBERS.columns) for row in rows]
    files = (IngestFile("members.csv", ("\n".join(lines) + "\n").encode()),)
    return pipeline.data.ingest(IngestRequest("syn-members", None, files))


def members(pipeline: Pipeline, universe_id: str, on: date | str, as_of: datetime) -> Universe:
    day = date.fromisoformat(on) if isinstance(on, str) else on
    with pipeline.store.unit_of_work() as unit:

        def bars(dataset_id: str) -> DatasetReader:
            return DatasetReader(unit, pipeline.files, dataset_id)

        return UniverseReader(unit, bars).members(universe_id, day, as_of=as_of)


def codes(universe: Universe, companies: Any) -> list[str]:
    names = {c.listing_id: c.code for c in companies}
    return sorted(names[i] for i in universe.members)
