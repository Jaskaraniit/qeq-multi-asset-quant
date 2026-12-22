"""Calendars and closing-price rules, in memory and in PostgreSQL (P2-I04; AC-P2-05).

The seeds are the real ones from ``configs/venues/``. Expected days and UTC times come from
the golden cases ``C001`` and ``C002`` or are typed here from the documents in the seeds.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
import synthetic_specs
from loader import GoldenCase, load_cases
from pg_stores import fresh_store

from qeq.assets.instrument import Instrument, Listing
from qeq.core.calendar import Calendar, CalendarRef, ExchangeRef
from qeq.core.enums import AssetClass
from qeq.core.errors import ConflictError, DomainValidationError, NotFoundError
from qeq.core.ids import InstrumentId, ListingId
from qeq.core.ports import Clock
from qeq.core.time import FixedClock, SessionDate
from qeq.data.calendars import VersionedCalendar
from qeq.data.calendars.repository import CALENDAR_KINDS
from qeq.data.calendars.seeds import compile_seed, parse_seed
from qeq.data.model.knowledge import Recorder, start_of_day
from qeq.data.model.sessions import (
    ClosingMethod,
    GroupMembership,
    PhaseName,
    SessionKind,
    SourceStatus,
)
from qeq.infra.db.facts import PostgresStore, fact_problems
from qeq.infra.memory import MemoryStore
from qeq.schema_catalog import build_schema_registry

VENUES = Path(__file__).resolve().parents[2] / "configs" / "venues"
CLOCK = FixedClock(datetime(2026, 12, 22, 9, 0, tzinfo=UTC))
RECORDER = Recorder(CLOCK)
FACTORIES: dict[str, Callable[[Clock], Any]] = {
    "memory": lambda clock: MemoryStore(build_schema_registry(), clock),
    "postgresql": fresh_store,
}
AUCTION = "closing-auction"
A = InstrumentId(UUID("019b76da-a800-7000-8000-00000000000a"))
IN_GROUP, NOT_IN_GROUP, UNKNOWN = (
    ListingId(UUID(f"019b76da-a800-7000-8000-0000000000{n}")) for n in ("1a", "1b", "1c")
)


def day(text: str) -> SessionDate:
    return SessionDate.from_iso(text)


def raw_seed(name: str, version: int = 1) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads((VENUES / f"{name}.json").read_text(encoding="utf-8"))
    loaded["version"] = version
    return loaded


def publish(store: Any, seed: dict[str, Any]) -> int:
    parsed, digest = parse_seed(json.dumps(seed).encode())
    with store.unit_of_work() as unit:
        changed: int = unit.calendars.publish(compile_seed(parsed, digest, "2026.6"))
    return changed


@pytest.fixture(params=sorted(FACTORIES))
def store(request: pytest.FixtureRequest) -> Any:
    """A store that holds the NSE calendar; :func:`calendar` adds the others when asked."""
    made = FACTORIES[request.param](CLOCK)
    publish(made, raw_seed("xnse"))
    return made


def calendar(store: Any, name: str, **which: Any) -> VersionedCalendar:
    with store.unit_of_work() as unit:
        stored = unit.calendars.versions(name)
    if not stored and (VENUES / f"{name}.json").exists():
        publish(store, raw_seed(name))
    with store.unit_of_work() as unit:
        found: VersionedCalendar = unit.calendars.get(name, **which)
    return found


@pytest.mark.parametrize("case", load_cases("calendar"), ids=lambda case: case.id)
def test_golden_days(store: Any, case: GoldenCase) -> None:
    found = calendar(store, str(case.inputs["calendar"]))
    expected: Any = case.expected["days"]
    for text, want in expected.items():
        if want["kind"] in (None, "closed"):
            assert not found.is_session(day(text)), text
            with pytest.raises(NotFoundError, match="not a session"):
                found.session_open(day(text))
            continue
        assert found.is_session(day(text)), text
        got = found.session(day(text))
        assert got.kind == want["kind"], text
        assert found.session_open(day(text)) == datetime.fromisoformat(want["open"]), text
        assert found.session_close(day(text)) == datetime.fromisoformat(want["close"]), text


def test_the_port_and_its_ranges(store: Any) -> None:
    found = calendar(store, "xnse")
    port: Calendar = found
    assert port.ref == CalendarRef("xnse", 1)
    assert found.sessions(day("2024-02-29"), day("2024-03-04")) == tuple(
        map(day, ("2024-02-29", "2024-03-01", "2024-03-02", "2024-03-04"))
    )
    assert found.sessions(day("2024-03-03"), day("2024-03-03")) == ()
    with pytest.raises(DomainValidationError, match="from start to end"):
        found.sessions(day("2024-03-04"), day("2024-03-01"))
    with pytest.raises(DomainValidationError, match="SessionDate"):
        found.is_session(date(2024, 3, 4))  # type: ignore[arg-type]
    for outside in ("2014-12-31", "2028-01-03"):
        with pytest.raises(NotFoundError, match="outside the days"):
            found.is_session(day(outside))
    assert found.next_session(day("2024-03-01")) == day("2024-03-02")
    assert found.previous_session(day("2024-03-04")) == day("2024-03-02")
    with pytest.raises(NotFoundError, match="outside the days"):
        found.next_session(day("2027-12-31"))
    with pytest.raises(NotFoundError, match="outside the days"):
        found.previous_session(day("2015-01-01"))


def test_every_year_says_how_well_it_is_documented(store: Any) -> None:
    found = calendar(store, "xnse")
    verified = {year for year in range(2015, 2028) if found.status(year) is SourceStatus.VERIFIED}
    assert verified == {2018, 2025, 2026, 2027}
    assert found.session(day("2024-03-02")).status is SourceStatus.DAY_VERIFIED
    assert found.session(day("2024-03-02")).source == "nse-msd60929"
    assert found.session(day("2024-05-18")).status is SourceStatus.UNVERIFIED
    assert found.session(day("2026-02-01")).status is SourceStatus.VERIFIED
    with pytest.raises(NotFoundError):
        found.status(2014)


def test_phases_follow_the_rules_of_their_day(store: Any) -> None:
    found = calendar(store, "xnse")

    def auction(text: str) -> list[tuple[str, str]]:
        return [
            (f"{p.opens:%H:%M}", f"{p.closes:%H:%M}")
            for p in found.phases(day(text))
            if p.name is PhaseName.CLOSING_AUCTION
        ]

    assert auction("2026-07-31") == []
    assert auction("2026-08-03") == auction("2026-12-04") == [("09:45", "10:05")]
    assert auction("2026-12-07") == auction("2026-12-08") == [("10:00", "10:10")]
    assert len([p for p in found.phases(day("2024-03-02")) if p.name is PhaseName.CONTINUOUS]) == 2


def test_the_us_trade_date_changes_with_overnight_trading(store: Any) -> None:
    found = calendar(store, "arcx")
    # 21:30 in New York is 02:30 UTC on the next day in winter.
    before = datetime(2026, 12, 3, 2, 30, tzinfo=UTC)  # Wednesday evening, 2 December
    after = datetime(2026, 12, 9, 2, 30, tzinfo=UTC)  # Tuesday evening, 8 December
    first = datetime(2026, 12, 7, 2, 30, tzinfo=UTC)  # Sunday evening, 6 December
    assert found.trade_date(before) is None
    assert found.trade_date(first) == day("2026-12-07")
    assert found.trade_date(after) == day("2026-12-09")
    assert found.trade_date(datetime(2026, 12, 9, 1, 30, tzinfo=UTC)) is None  # 20:30, closed
    assert found.trade_date(datetime(2026, 12, 9, 0, 30, tzinfo=UTC)) == day("2026-12-08")
    # Friday evening belongs to no session, and the open and close are those of the day.
    assert found.trade_date(datetime(2026, 12, 12, 2, 30, tzinfo=UTC)) is None
    assert found.session_open(day("2026-12-09")) == datetime(2026, 12, 9, 14, 30, tzinfo=UTC)
    assert found.session_close(day("2026-12-09")) == datetime(2026, 12, 9, 21, 0, tzinfo=UTC)


def test_a_holiday_announced_late(store: Any) -> None:
    """15 January 2026, announced by a circular of 12 January."""
    late = day("2026-01-15")
    with store.unit_of_work() as unit:
        before = unit.calendars.calendar_as_of("xnse", datetime(2026, 1, 12, 18, 29, tzinfo=UTC))
        after = unit.calendars.calendar_as_of("xnse", datetime(2026, 1, 12, 18, 30, tzinfo=UTC))
    assert before.is_session(late)
    assert not after.is_session(late)
    assert before.next_session(day("2026-01-14")) == late
    assert after.next_session(day("2026-01-14")) == day("2026-01-16")
    assert not calendar(store, "xnse").is_session(late)


def test_only_announced_sessions_and_hours_are_known(store: Any) -> None:
    with store.unit_of_work() as unit:
        early = unit.calendars.calendar_as_of("xnse", datetime(2025, 12, 1, tzinfo=UTC))
        listed = unit.calendars.calendar_as_of("xnse", datetime(2026, 1, 2, tzinfo=UTC))
        later = unit.calendars.calendar_as_of("xnse", datetime(2026, 8, 4, tzinfo=UTC))
    # The holiday list of 2026 was published on 12 December 2025.
    with pytest.raises(NotFoundError, match="not public"):
        early.is_session(day("2026-01-02"))
    with pytest.raises(NotFoundError, match="not public"):
        early.sessions(day("2025-12-29"), day("2026-01-02"))
    with pytest.raises(NotFoundError, match="not public"):
        early.next_session(day("2025-12-31"))
    # The Sunday session of 1 February was announced on 16 January.
    assert not listed.is_session(day("2026-02-01"))
    # New hours count only from the day they are known; before, the old ones are expected.
    assert listed.session_close(day("2026-08-05")) == datetime(2026, 8, 5, 10, 0, tzinfo=UTC)
    assert later.session_close(day("2026-08-05")) == datetime(2026, 8, 5, 10, 5, tzinfo=UTC)
    assert later.session_close(day("2026-07-31")) == datetime(2026, 7, 31, 10, 0, tzinfo=UTC)


def test_an_old_version_keeps_its_old_answer(store: Any) -> None:
    seed = raw_seed("xnse", version=2)
    seed["exceptions"].append(
        {
            "day": "2027-06-01",
            "kind": "closed",
            "name": "Synthetic holiday",
            "hours": None,
            "source": None,
            "status": "unverified",
        }
    )
    assert publish(store, seed) == 1  # only the changed day is stored
    old, new = (calendar(store, "xnse", version=n) for n in (1, 2))
    changed = day("2027-06-01")
    assert (old.is_session(changed), new.is_session(changed)) == (True, False)
    assert calendar(store, "xnse").ref == new.ref == CalendarRef("xnse", 2)
    everything = (day("2015-01-01"), day("2027-12-31"))
    assert set(old.sessions(*everything)) - set(new.sessions(*everything)) == {changed}
    with pytest.raises(NotFoundError, match="no version 3"):
        calendar(store, "xnse", version=3)
    with pytest.raises(NotFoundError, match="no version"):
        calendar(store, "nowhere")


def test_versions_are_published_in_order_and_keep_every_day(store: Any) -> None:
    with pytest.raises(ConflictError, match="next version of xnse is 2"):
        publish(store, raw_seed("xnse"))
    seed = raw_seed("xnse", version=2)
    seed["exceptions"] = [e for e in seed["exceptions"] if e["day"] != "2024-03-02"]
    with pytest.raises(ConflictError, match="mark it closed"):
        publish(store, seed)
    assert publish(store, raw_seed("xnse", version=2)) == 0


def _listings(store: Any) -> None:
    with store.unit_of_work() as unit:
        unit.instruments.put(Instrument(A, AssetClass.EQUITY, "Company A"))
        for index, listing_id in enumerate((IN_GROUP, NOT_IN_GROUP, UNKNOWN)):
            unit.listings.put(
                Listing(
                    listing_id,
                    A,
                    ExchangeRef("XNSE"),
                    f"SYN{index}",
                    synthetic_specs.equity(),
                    date(2015, 1, 1),
                )
            )
        for listing_id in (IN_GROUP, NOT_IN_GROUP):
            unit.calendars.record_membership(
                GroupMembership(listing_id, AUCTION, listing_id == IN_GROUP, date(2026, 8, 3)),
                start=RECORDER.modelled(
                    date(2026, 8, 3), start_of_day(date(2026, 8, 3), "Asia/Kolkata"), "day-start/1"
                ),
            )


def test_the_closing_method_of_each_day(store: Any) -> None:
    _listings(store)
    publish(store, raw_seed("xnys"))
    with store.unit_of_work() as unit:
        rules = unit.calendars.closing_rules("XNSE")
        known = unit.calendars.closing_rules("XNSE", as_of=datetime(2026, 7, 31, tzinfo=UTC))
        us = unit.calendars.closing_rules("XNYS")
    average, auction = ClosingMethod.AVERAGE_LAST_30_MINUTES, ClosingMethod.CLOSING_AUCTION
    for text, expected in {
        "2015-01-01": (average, average, average),
        "2026-07-31": (average, average, average),
        "2026-08-03": (auction, average, ClosingMethod.UNSPECIFIED),
        "2026-08-04": (auction, average, ClosingMethod.UNSPECIFIED),
        "2026-12-04": (auction, average, ClosingMethod.UNSPECIFIED),
        "2026-12-07": (auction, average, ClosingMethod.UNSPECIFIED),
        "2026-12-08": (auction, average, ClosingMethod.UNSPECIFIED),
    }.items():
        found = tuple(rules.method(i, day(text)) for i in (IN_GROUP, NOT_IN_GROUP, UNKNOWN))
        assert found == expected, text
    with pytest.raises(NotFoundError, match="no closing-price rule"):
        rules.method(IN_GROUP, day("2014-12-31"))
    # On 31 July nobody had been told by the document in the seed; the old rule stands open.
    assert known.method(IN_GROUP, day("2026-08-04")) is average
    assert us.method(UNKNOWN, day("2026-11-27")) is auction


def test_two_rules_for_one_day_raise(store: Any) -> None:
    _listings(store)
    extra = {
        "scope": "members",
        "group": "other",
        "effective_from": "2026-08-03",
        "effective_to": None,
        "method": "average_last_30_minutes",
        "source": None,
        "status": "unverified",
    }
    seed = raw_seed("xnse", version=2)
    seed["closing_rules"].append(extra)
    publish(store, seed)
    with store.unit_of_work() as unit:
        unit.calendars.record_membership(
            GroupMembership(IN_GROUP, "other", True, date(2026, 8, 3), date(2026, 9, 1)),
            start=RECORDER.unknown(date(2026, 8, 3)),
            end=RECORDER.unknown(date(2026, 9, 1)),
        )
    with store.unit_of_work() as unit:
        rules = unit.calendars.closing_rules("XNSE")
    with pytest.raises(NotFoundError, match="2 closing-price rules"):
        rules.method(IN_GROUP, day("2026-08-04"))
    assert rules.method(IN_GROUP, day("2026-09-01")) is ClosingMethod.CLOSING_AUCTION


def test_what_postgresql_stores() -> None:
    store: PostgresStore = fresh_store(CLOCK)
    publish(store, raw_seed("xnse"))
    _listings(store)
    with store.unit_of_work() as unit:
        assert [p for kind in CALENDAR_KINDS for p in fact_problems(unit, kind)] == []


def test_a_half_day_and_its_late_trading(store: Any) -> None:
    found = calendar(store, "arcx").session(day("2026-11-27"))
    assert found.kind is SessionKind.HALF_DAY
    assert found.closes - found.opens == timedelta(hours=3, minutes=30)
    assert found.phases[-1].name is PhaseName.AFTER_HOURS
    assert found.phases[-1].closes == datetime(2026, 11, 27, 22, 0, tzinfo=UTC)
