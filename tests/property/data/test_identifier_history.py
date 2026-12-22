"""No identifier ever has two owners, now or at any earlier knowledge time (AC-P2-04)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from hypothesis import given
from hypothesis import strategies as st

from qeq.assets.instrument import IdentifierScheme, InstrumentIdentifier
from qeq.core.errors import ConflictError
from qeq.core.ids import InstrumentId
from qeq.core.time import FixedClock
from qeq.data.model.knowledge import Recorder
from qeq.data.pit.selection import Revision, known_at
from qeq.data.reference import IDENTIFIER
from qeq.infra.memory import MemoryStore
from qeq.schema_catalog import build_schema_registry

BASE = date(2020, 1, 1)
RECORDER = Recorder(FixedClock(datetime(2026, 12, 22, tzinfo=UTC)))
OWNERS = [InstrumentId(UUID(f"019b76da-a800-7000-8000-00000000000{n}")) for n in "abc"]
DAYS = st.integers(0, 40)


@st.composite
def ranges(draw: st.DrawFn) -> tuple[int, int, int | None, int, int]:
    """Owner, start, end, and the days on which start and end became known."""
    start = draw(DAYS)
    end = draw(st.one_of(st.none(), st.integers(start + 1, 45)))
    return draw(st.integers(0, 2)), start, end, draw(DAYS), draw(DAYS)


def at(day: int) -> datetime:
    return datetime.combine(BASE + timedelta(days=day), datetime.min.time(), UTC)


@given(st.lists(ranges(), max_size=8))
def test_at_most_one_owner_on_every_day_at_every_knowledge_time(
    items: list[tuple[int, int, int | None, int, int]],
) -> None:
    unit = MemoryStore(build_schema_registry()).unit_of_work()
    refused = 0
    for owner, start, end, known, closed in items:
        first = BASE + timedelta(days=start)
        last = None if end is None else BASE + timedelta(days=end)
        record = InstrumentIdentifier(OWNERS[owner], IdentifierScheme.TICKER, "ABC", first, last)
        times = RECORDER.modelled(first, at(known), "day-start/1")
        ending = None if last is None else RECORDER.modelled(last, at(closed), "day-start/1")
        try:
            unit.instruments.record_identifier(record, start=times, end=ending)
        except ConflictError:
            refused += 1
    history = unit.history(IDENTIFIER)
    records: dict[tuple[object, date], list[Revision[InstrumentIdentifier]]] = {}
    for item in history:
        key = (item.record.instrument_id, item.record.valid_from)
        records.setdefault(key, []).append(item)
    for knowledge in range(42):
        visible = [known_at(group, at(knowledge)) for group in records.values()]
        for offset in range(46):
            day = BASE + timedelta(days=offset)
            owners = [r for r in visible if r is not None and r.record.is_valid_on(day)]
            assert len(owners) <= 1
    assert refused <= len(items)
