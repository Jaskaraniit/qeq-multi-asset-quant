"""Every stored row leads to raw bytes, a mapping and a rule set (P2-I10; AC-P2-06)."""

from __future__ import annotations

from datetime import date
from hashlib import sha256
from pathlib import Path

import pytest
import synthetic_market as market
from pg_stores import fresh_store
from pipeline import Pipeline, utc
from synthetic_market import ALPHA, BETA, GAMMA, row

from qeq.core.errors import DataIntegrityError
from qeq.data.lineage import lineage

NOW = utc("2024-07-01T06:00:00")


@pytest.mark.parametrize("database", ["postgresql"])
def test_every_row_has_a_complete_origin(database: str, tmp_path: Path) -> None:
    pipeline = Pipeline(tmp_path, NOW, fresh_store)
    files = [
        market.csv_file(row(c, date(2024, 4, d)) for c in (ALPHA, BETA, GAMMA)) for d in (1, 2, 3)
    ]
    files.append(market.csv_file([row(ALPHA, "2024-04-01", "7.5")]))  # a correction
    for content in files:
        pipeline.ingest(content)
    rows = pipeline.rows()
    assert len(rows) == 10
    with pipeline.store.unit_of_work() as unit:
        found = lineage((r.batch_id for r in rows), unit.batches, unit.quality)
        digests = {sha256(content).hexdigest() for content in files}
        for stored in rows:
            origin = found[stored.batch_id]
            (digest,) = origin.raw
            assert digest in digests
            assert (origin.mapping, origin.rule_set) == ("syn/1", "blocking/1")
            assert origin.calendars == ("xnse@1", "xnys@1")
            # And the bytes really hold the value.
            content = pipeline.raw.open(unit.batches.raw("syn-bars", digest))
            assert str(stored.close).rstrip("0").rstrip(".").encode() in content


def test_rows_without_an_origin_are_an_error(tmp_path: Path) -> None:
    pipeline = Pipeline(tmp_path, NOW)
    aside = pipeline.ingest([row(ALPHA, "2024-04-01", volume="-1")])
    with pipeline.store.unit_of_work() as unit, pytest.raises(DataIntegrityError):
        lineage([aside.batch_id], unit.batches, unit.quality)
