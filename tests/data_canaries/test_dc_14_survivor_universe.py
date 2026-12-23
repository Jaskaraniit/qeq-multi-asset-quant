"""DC-14: a universe that is built only from today's listings."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
import synthetic_market as market
from pg_stores import fresh_store
from pipeline import Pipeline, memory_store, utc
from synthetic_market import ALPHA, BETA
from universes import import_members, member, members, with_universes

from qeq.data.model.universe import Completeness

STORES = {"memory": memory_store, "postgresql": fresh_store}
NOW = utc("2026-12-22T09:00:00")
#: Traded in 2018 and was delisted in 2021.
C = market.Company(7, "C", "XNSE", date(2015, 1, 1), date(2021, 7, 1), date(2021, 5, 14))
ALL = (ALPHA, BETA, C)


def universe(root: Path, store: str, companies: tuple[market.Company, ...]) -> Pipeline:
    pipeline = with_universes(Pipeline(root, NOW, STORES[store], companies=ALL))
    rows = [
        member(c.code, "2015-01-01", "" if c.end is None else c.end.isoformat()) for c in companies
    ]
    assert import_members(pipeline, *rows).commit is not None
    return pipeline


@pytest.mark.parametrize("store", sorted(STORES))
def test_the_survivors_lack_exactly_the_company_that_disappeared(
    store: str, tmp_path: Path
) -> None:
    in_2018 = utc("2018-06-01T00:00:00")
    whole = universe(tmp_path / "whole", store, ALL)
    survivors = universe(tmp_path / "survivors", store, tuple(c for c in ALL if c.end is None))
    full = members(whole, "syn-market", "2018-06-01", in_2018)
    today = members(survivors, "syn-market", "2018-06-01", in_2018)
    assert C.listing_id in full.members
    assert set(full.members) - set(today.members) == {C.listing_id}
    assert today.completeness is Completeness.INCOMPLETE
    assert today.reasons[0].endswith("no members: C")
    # The full list is not called complete either: nobody recorded evidence.
    assert full.completeness is Completeness.UNKNOWN
