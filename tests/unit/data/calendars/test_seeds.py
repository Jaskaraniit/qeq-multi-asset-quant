"""Seed files: what is refused, and that every real seed is complete (P2-I04; P2-D13)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, date, datetime
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

from qeq.core.errors import DataValidationError
from qeq.core.time import SessionDate
from qeq.data.calendars import VersionedCalendar
from qeq.data.calendars.seeds import DATED, UNDATED, compile_seed, parse_seed
from qeq.data.model.sessions import SourceStatus

VENUES = Path(__file__).resolve().parents[4] / "configs" / "venues"
NAMES = ("arcx", "bats", "xase", "xbom", "xnas", "xnse", "xnys")


def small() -> dict[str, Any]:
    """A made-up venue in the week from Monday, 5 January 2026."""
    entry = {"source": None, "status": "unverified"}
    return {
        "calendar_id": "syn",
        "version": 1,
        "mic": "XNSE",
        "zone": "Asia/Kolkata",
        "first_day": "2026-01-05",
        "last_day": "2026-01-11",
        "documents": {
            "list": {"title": "List", "url": "https://example.org/a", "published": "2025-12-01"},
            "late": {"title": "Late", "url": "https://example.org/b", "published": "2026-01-06"},
            "undated": {"title": "Page", "url": "https://example.org/c", "published": None},
        },
        "schedules": [
            {
                "effective_from": "2026-01-01",
                "effective_to": None,
                "regular": [["continuous", "09:15", "15:30"]],
                "half_day": None,
                **entry,
            }
        ],
        "years": [
            {
                "year": 2026,
                "source": "list",
                "status": "verified",
                "closed": {"2026-01-07": "Holiday"},
                "half_days": {},
            }
        ],
        "exceptions": [
            {
                "day": "2026-01-10",
                "kind": "special",
                "name": "Test",
                "hours": "regular",
                "source": "late",
                "status": "verified",
            }
        ],
        "closing_rules": [],
    }


def compiled(seed: dict[str, Any]) -> Any:
    parsed, digest = parse_seed(json.dumps(seed).encode())
    return compile_seed(parsed, digest, "x")


def _exception(seed: dict[str, Any], **change: Any) -> None:
    seed["exceptions"][0] |= change


def _schedule(seed: dict[str, Any], start: str, end: str | None) -> None:
    seed["schedules"].append(seed["schedules"][0] | {"effective_from": start, "effective_to": end})


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (lambda s: s.update(extra=1), "invalid_seed"),
        (
            lambda s: s["schedules"][0].update(regular=[["continuous", "9:15", "15:30"]]),
            "invalid_seed",
        ),
        (lambda s: _exception(s, source="nowhere"), "unknown_document"),
        (lambda s: _exception(s, source=None), "source_status"),
        (lambda s: _exception(s, status="unverified"), "source_status"),
        (lambda s: s.update(schedules=[]), "no_schedule"),
        (lambda s: s["schedules"][0].update(effective_from="2026-01-06"), "no_schedule"),
        (lambda s: s["schedules"][0].update(effective_to="2026-01-11"), "no_schedule"),
        (lambda s: _schedule(s, "2026-01-08", None), "schedule_gap"),
        (lambda s: s["exceptions"].append(s["exceptions"][0]), "duplicate_day"),
        (lambda s: s["years"][0]["closed"].update({"2026-01-10": "Saturday"}), "listed_day"),
        (lambda s: s["years"][0]["closed"].update({"2025-01-10": "Other year"}), "listed_day"),
        (lambda s: s["years"][0]["half_days"].update({"2026-01-07": "Both"}), "duplicate_day"),
        (lambda s: s["years"][0]["half_days"].update({"2026-01-08": "No hours"}), "no_hours"),
        (lambda s: _exception(s, hours=None), "no_hours"),
    ],
)
def test_a_bad_seed_is_refused(change: Callable[[dict[str, Any]], None], reason: str) -> None:
    seed = small()
    change(seed)
    with pytest.raises(DataValidationError) as caught:
        compiled(seed)
    assert caught.value.details["reason"] == reason


def test_when_each_state_became_known() -> None:
    days = compiled(small()).days
    assert sorted(d.isoformat() for d in days) == [
        "2026-01-05",
        "2026-01-06",
        "2026-01-07",
        "2026-01-08",
        "2026-01-09",
        "2026-01-10",
    ]
    # The hours have no document and count from the first day; India is 5:30 ahead.
    (monday,) = days[date(2026, 1, 5)]
    assert (monday.available_at, monday.rule) == (
        datetime(2026, 1, 4, 18, 30, tzinfo=UTC),
        UNDATED,
    )
    assert monday.record.status is SourceStatus.DAY_VERIFIED  # the day is, its hours are not
    # A holiday needs no hours: known when the day of the list ended.
    (holiday,) = days[date(2026, 1, 7)]
    assert (holiday.available_at, holiday.rule) == (
        datetime(2025, 12, 1, 18, 30, tzinfo=UTC),
        DATED,
    )
    (special,) = days[date(2026, 1, 10)]
    assert special.available_at == datetime(2026, 1, 6, 18, 30, tzinfo=UTC)


def test_an_undated_document_counts_from_the_day_itself() -> None:
    seed = small()
    _exception(seed, source="undated")
    (special,) = compiled(seed).days[date(2026, 1, 10)]
    assert (special.available_at, special.rule) == (
        datetime(2026, 1, 9, 18, 30, tzinfo=UTC),
        UNDATED,
    )


def test_announced_hours_replace_the_expected_ones() -> None:
    seed = small()
    seed["schedules"][0]["effective_to"] = "2026-01-09"
    seed["schedules"].append(
        {
            "effective_from": "2026-01-09",
            "effective_to": None,
            "regular": [["continuous", "09:15", "15:45"]],
            "half_day": None,
            "source": "late",
            "status": "verified",
        }
    )
    thursday, friday = (compiled(seed).days[date(2026, 1, d)] for d in (8, 9))
    assert len(thursday) == 1  # a new rule changes no earlier session
    assert [f"{state.record.closes:%H:%M}" for state in friday] == ["10:00", "10:15"]
    assert friday[1].available_at == datetime(2026, 1, 6, 18, 30, tzinfo=UTC)


@pytest.mark.parametrize("name", NAMES)
def test_the_real_seeds_cover_every_day(name: str) -> None:
    seed = parse_seed((VENUES / f"{name}.json").read_bytes())[0]
    result = compiled(json.loads((VENUES / f"{name}.json").read_text(encoding="utf-8")))
    calendar = VersionedCalendar(result.version, [k[-1].record for k in result.days.values()])
    first, last = SessionDate(date(2015, 1, 1)), SessionDate(date(2027, 12, 31))
    assert (seed.first_day, seed.last_day) == (first.value, last.value)
    assert len(calendar.sessions(first, last)) > 3200  # raises if a weekday is missing
    assert seed.mic.lower() == name
    # Whatever is not documented says so.
    for entry in (*seed.schedules, *seed.years, *seed.exceptions, *seed.closing_rules):
        assert entry.source is not None or entry.status is SourceStatus.UNVERIFIED
    # No state of a day is known from an undocumented source before the day begins there.
    for states in result.days.values():
        assert all(a.available_at < b.available_at for a, b in pairwise(states))
