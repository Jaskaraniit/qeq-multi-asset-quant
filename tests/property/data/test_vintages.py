"""Vintage selection on whole tables equals the definition for one record (P2-I11, I12)."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from hypothesis import given
from hypothesis import strategies as st

from qeq.core.analytics import to_analytics_float
from qeq.core.enums import AvailabilityClass
from qeq.core.ids import ListingId
from qeq.data.model.bar_table import BarTable, Cause, RowStatus, StoredBar
from qeq.data.model.knowledge import FactTimes
from qeq.data.pit.bars import by_listing, floats, latest_vintage
from qeq.data.pit.selection import Revision, known_at

START = datetime(2024, 3, 1, 10, tzinfo=UTC)
LISTINGS = [ListingId(UUID(f"019b76da-a800-7000-8000-{n:012x}")) for n in (7, 3, 11)]


def bar(listing: int, day: int, revision: int, hours: int | None) -> StoredBar:
    at = START + timedelta(days=day)
    known = None if hours is None else at + timedelta(hours=hours)
    price = Decimal(100 * day + revision + 1)
    return StoredBar(
        listing_id=LISTINGS[listing],
        session_date=date(2024, 3, 1) + timedelta(days=day),
        revision=revision,
        status=RowStatus.ACTIVE,
        cause=Cause.FIRST if revision == 0 else Cause.PROVIDER_CORRECTION,
        currency="INR",
        open=price,
        high=price,
        low=price,
        close=price,
        volume=Decimal(1),
        turnover=None,
        vwap=None,
        event_time=at,
        available_at=known,
        availability_class=AvailabilityClass.UNKNOWN
        if known is None
        else AvailabilityClass.MODELLED,
        availability_rule=None if known is None else "receipt/1",
        quality_flags=0,
        batch_id="b-1",
        recorded_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


keys = st.tuples(st.integers(0, 2), st.integers(0, 3), st.integers(0, 3))
stored = st.dictionaries(keys, st.one_of(st.none(), st.integers(0, 60)), max_size=30)


@given(stored, st.integers(-5, 140))
def test_a_table_and_a_record_agree(
    made: dict[tuple[int, int, int], int | None], hours: int
) -> None:
    as_of = START + timedelta(hours=hours)
    rows = [bar(*key, known) for key, known in made.items()]
    records: dict[tuple[ListingId, date], list[Revision[StoredBar]]] = defaultdict(list)
    for r in rows:
        times = FactTimes(
            r.event_time, r.available_at, r.availability_class, r.availability_rule, r.recorded_at
        )
        records[(r.listing_id, r.session_date)].append(Revision(r, r.revision, times))
    known = [known_at(revisions, as_of) for revisions in records.values()]
    expected = sorted(
        (r.record for r in known if r is not None),
        key=lambda r: (str(r.listing_id), r.session_date),
    )
    found = latest_vintage(BarTable.from_rows(rows), as_of)
    assert found.rows() == expected
    # Splitting by listing and converting to floats loses nothing.
    parts = by_listing(found)
    assert [r for part in parts.values() for r in part.rows()] == expected
    for part in parts.values():
        closes = [r.close for r in part.rows()]
        assert floats(part, "close", purpose="test").tolist() == [
            to_analytics_float(c, purpose="test") for c in closes if c is not None
        ]
