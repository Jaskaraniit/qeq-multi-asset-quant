"""DC-02: the provider changes a closing price months later."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
import synthetic_market as market
from pipeline import Pipeline, utc
from synthetic_market import row

from qeq.data.model.bar_table import Cause, StoredBar
from qeq.data.model.knowledge import FactTimes
from qeq.data.pit.selection import Revision, known_at

DAY = "2026-03-03"
SEEN = utc("2026-03-03T14:00:00")
CHANGED = utc("2026-07-01T06:00:00")


def stored(root: Path) -> list[StoredBar]:
    calendars = tuple(
        market.calendar(n, utc("2026-01-01T00:00:00").date(), utc("2026-12-31T00:00:00").date())
        for n in ("xnse", "xnys")
    )
    pipeline = Pipeline(root, SEEN, calendars=calendars)
    # 3 March 2026 is a holiday in India, so the New York listing carries this canary.
    pipeline.ingest([row(market.GAMMA, DAY, "101.50")], utc("2026-03-03T22:00:00"))
    pipeline.ingest([row(market.GAMMA, DAY, "101.05")], CHANGED)
    return pipeline.revisions(market.GAMMA.listing_id, DAY)


def close_at(rows: list[StoredBar], as_of: datetime) -> Decimal | None:
    """The close known at ``as_of``, by the one definition of "known at K"."""
    found = known_at(
        [
            Revision(
                r,
                r.revision,
                FactTimes(
                    r.event_time,
                    r.available_at,
                    r.availability_class,
                    r.availability_rule,
                    r.recorded_at,
                ),
            )
            for r in rows
        ],
        as_of,
    )
    return None if found is None else found.record.close


def test_the_old_value_stays_known_until_the_correction_arrives(tmp_path: Path) -> None:
    rows = stored(tmp_path)
    first, second = rows
    assert second.available_at is not None
    assert (second.revision, second.cause) == (1, Cause.PROVIDER_CORRECTION)
    assert first.session_date == second.session_date
    assert abs(second.available_at - CHANGED) < timedelta(seconds=1)
    just_before = second.available_at - timedelta(microseconds=1)
    assert close_at(rows, utc("2026-03-04T12:00:00")) == Decimal("101.50")
    assert close_at(rows, just_before) == Decimal("101.50")
    assert close_at(rows, second.available_at) == Decimal("101.05")


def test_the_canary_catches_an_overwriting_store(tmp_path: Path) -> None:
    """Wrong variant: a store that keeps only the last value has forgotten the old one."""
    rows = stored(tmp_path)[-1:]
    with pytest.raises(AssertionError):
        assert close_at(rows, utc("2026-03-04T12:00:00")) == Decimal("101.50")
