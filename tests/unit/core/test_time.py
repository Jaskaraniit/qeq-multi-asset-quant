"""Tests for qeq.core.time: utc_instant, SessionDate and the clocks (P1-I05, AC-P1-07).

Time zones are loaded from the pinned ``tzdata`` package (P1-D05), never from the
operating system, so the DST cases below test the same database on Windows and
Linux. Expected instants are worked out by hand from the published 2026 transition
dates and PEP 495 (``fold``); they are not copied from the code under test.

Naive datetimes and ``datetime.min``/``max`` are this module's test inputs, so the
ruff rules that flag them (DTZ001, DTZ901) are disabled for this file only.
"""

# ruff: noqa: DTZ001, DTZ901

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
import typing
from dataclasses import FrozenInstanceError
from datetime import UTC, date, datetime, timedelta, timezone, tzinfo
from functools import cache
from importlib import import_module
from importlib.resources import files
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from hypothesis import given
from hypothesis import strategies as st

from qeq.core.errors import DomainValidationError
from qeq.core.ports import Clock
from qeq.core.time import FixedClock, SessionDate, SteppingClock, SystemClock, utc_instant

REPO_ROOT = Path(__file__).resolve().parents[3]

# --------------------------------------------------------------------------- tzdata


@cache
def tz(key: str) -> ZoneInfo:
    """A zone read from the pinned tzdata package, whatever the OS ships."""
    resource = files("tzdata.zoneinfo").joinpath(*key.split("/"))
    with resource.open("rb") as handle:
        return ZoneInfo.from_file(handle, key=key)


ZONE_KEYS: tuple[str, ...] = tuple(
    files("tzdata").joinpath("zones").read_text(encoding="utf-8").split()
)


def test_zones_come_from_the_pinned_tzdata_package() -> None:
    iana_version: object = getattr(import_module("tzdata"), "IANA_VERSION", None)
    assert isinstance(iana_version, str)
    assert iana_version, "tzdata reports its IANA release"
    assert len(ZONE_KEYS) > 500
    for key in ("America/New_York", "Europe/London", "Australia/Sydney", "Asia/Kolkata"):
        assert key in ZONE_KEYS
        assert tz(key).key == key


# --------------------------------------------------------------------------- helpers


def reason(exc: pytest.ExceptionInfo[DomainValidationError]) -> object:
    return exc.value.to_dict()["details"]


def expected_utc_naive(dt: datetime) -> datetime:
    """The instant ``dt`` denotes, by definition: local wall time minus its offset."""
    offset = dt.utcoffset()
    assert offset is not None
    return dt.replace(tzinfo=None) - offset


class _NanosecondDatetime(datetime):
    """A datetime subclass with a nanosecond field, as some libraries provide."""

    nanosecond: int = 0


class _Offset(tzinfo):
    """A tzinfo returning a fixed ``utcoffset``, valid or not.

    Python validates what ``utcoffset()`` returns when ``datetime.utcoffset()`` is
    called: a value that is not a ``timedelta`` raises ``TypeError``, and one not
    strictly between -24 h and +24 h raises ``ValueError``.
    """

    def __init__(self, offset: object) -> None:
        self._offset = offset

    def utcoffset(self, dt: datetime | None) -> timedelta | None:
        return self._offset  # type: ignore[return-value]

    def dst(self, dt: datetime | None) -> timedelta | None:
        return None

    def tzname(self, dt: datetime | None) -> str | None:
        return "test"


_INVALID_OFFSETS = [
    pytest.param(timedelta(hours=24), ValueError, id="plus-24h"),
    pytest.param(timedelta(hours=-24), ValueError, id="minus-24h"),
    pytest.param(5, TypeError, id="int-offset"),
]


class _NoOffset(tzinfo):
    """A tzinfo whose utcoffset is None: such a datetime is naive by definition."""

    def utcoffset(self, dt: datetime | None) -> timedelta | None:
        return None

    def dst(self, dt: datetime | None) -> timedelta | None:
        return None

    def tzname(self, dt: datetime | None) -> str | None:
        return None


# --------------------------------------------------------------------------- utc_instant


@pytest.mark.parametrize(
    "value",
    [
        datetime(2026, 12, 18, 9, 15),
        datetime(2026, 12, 18, 9, 15, tzinfo=_NoOffset()),
        datetime.min,
        datetime.max,
    ],
)
def test_naive_datetimes_are_rejected(value: datetime) -> None:
    with pytest.raises(DomainValidationError) as exc:
        utc_instant(value)
    assert exc.value.field_path == "instant"
    assert reason(exc) == {"reason": "naive_datetime"}


@pytest.mark.parametrize(("offset", "python_error"), _INVALID_OFFSETS)
def test_the_test_tzinfo_triggers_pythons_own_offset_validation(
    offset: object, python_error: type[Exception]
) -> None:
    with pytest.raises(python_error):
        datetime(2026, 12, 18, tzinfo=_Offset(offset)).utcoffset()


@pytest.mark.parametrize(("offset", "python_error"), _INVALID_OFFSETS)
def test_utc_instant_rejects_an_invalid_offset(offset: object, python_error: object) -> None:
    with pytest.raises(DomainValidationError) as exc:
        utc_instant(datetime(2026, 12, 18, 9, 15, tzinfo=_Offset(offset)))
    assert type(exc.value) is DomainValidationError
    assert exc.value.field_path == "instant"
    assert reason(exc) == {"reason": "invalid_offset"}
    assert exc.value.__cause__ is None
    assert exc.value.__suppress_context__ is True


@pytest.mark.parametrize(("offset", "python_error"), _INVALID_OFFSETS)
def test_fixed_clock_rejects_an_invalid_offset(offset: object, python_error: object) -> None:
    with pytest.raises(DomainValidationError) as exc:
        FixedClock(datetime(2026, 12, 18, 9, 15, tzinfo=_Offset(offset)))
    assert type(exc.value) is DomainValidationError
    assert exc.value.field_path == "instant"
    assert reason(exc) == {"reason": "invalid_offset"}


@pytest.mark.parametrize(("offset", "python_error"), _INVALID_OFFSETS)
def test_stepping_clock_rejects_an_invalid_offset(offset: object, python_error: object) -> None:
    with pytest.raises(DomainValidationError) as exc:
        SteppingClock(datetime(2026, 12, 18, 9, 15, tzinfo=_Offset(offset)), timedelta(1))
    assert type(exc.value) is DomainValidationError
    assert exc.value.field_path == "start"
    assert reason(exc) == {"reason": "invalid_offset"}


def test_a_naive_datetime_is_not_an_invalid_offset() -> None:
    with pytest.raises(DomainValidationError) as exc:
        utc_instant(datetime(2026, 12, 18, tzinfo=_Offset(None)))
    assert reason(exc) == {"reason": "naive_datetime"}


def test_a_valid_30_second_offset_converts_exactly() -> None:
    # 09:15:00.123456 at UTC+00:00:30 is 09:14:30.123456 UTC.
    result = utc_instant(
        datetime(2026, 12, 18, 9, 15, 0, 123456, tzinfo=_Offset(timedelta(seconds=30)))
    )
    assert result == datetime(2026, 12, 18, 9, 14, 30, 123456, tzinfo=UTC)
    assert result.tzinfo is UTC
    assert result.microsecond == 123456


@pytest.mark.parametrize("value", [date(2026, 12, 18), "2026-12-18T09:15:00Z", 0, 1.5, None])
def test_non_datetimes_are_rejected(value: object) -> None:
    with pytest.raises(DomainValidationError) as exc:
        utc_instant(value)  # type: ignore[arg-type]
    assert reason(exc) == {"reason": "not_datetime"}


def test_field_path_is_reported() -> None:
    with pytest.raises(DomainValidationError) as exc:
        utc_instant(datetime(2026, 1, 1), field_path="order.placed_at")
    assert exc.value.field_path == "order.placed_at"


def test_utc_input_is_returned_unchanged() -> None:
    value = datetime(2026, 12, 18, 9, 15, 30, 123456, tzinfo=UTC)
    result = utc_instant(value)
    assert result == value
    assert result.tzinfo is UTC
    assert type(result) is datetime


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        # India Standard Time, UTC+05:30, no DST: 09:15 IST is 03:45 UTC.
        (datetime(2026, 12, 18, 9, 15, tzinfo=tz("Asia/Kolkata")), datetime(2026, 12, 18, 3, 45)),
        # A fixed offset of -03:30 (Newfoundland standard time).
        (
            datetime(2026, 12, 31, 22, 0, 0, 7, tzinfo=timezone(timedelta(hours=-3, minutes=-30))),
            datetime(2027, 1, 1, 1, 30, 0, 7),
        ),
        # New York in winter, UTC-05:00: 09:30 is 14:30 UTC.
        (
            datetime(2026, 1, 15, 9, 30, tzinfo=tz("America/New_York")),
            datetime(2026, 1, 15, 14, 30),
        ),
        # New York in summer, UTC-04:00: 09:30 is 13:30 UTC.
        (
            datetime(2026, 7, 15, 9, 30, tzinfo=tz("America/New_York")),
            datetime(2026, 7, 15, 13, 30),
        ),
    ],
)
def test_aware_non_utc_datetimes_are_converted(value: datetime, expected: datetime) -> None:
    result = utc_instant(value)
    assert result.tzinfo is UTC
    assert result.replace(tzinfo=None) == expected
    assert result.microsecond == value.microsecond
    assert result.timestamp() == value.timestamp()


def test_microseconds_are_preserved_and_the_result_is_a_plain_datetime() -> None:
    value = _NanosecondDatetime(2026, 3, 1, 0, 0, 0, 999999, tzinfo=tz("Europe/London"))
    result = utc_instant(value)
    assert type(result) is datetime
    assert result.microsecond == 999999


def test_sub_microsecond_precision_is_rejected_not_rounded() -> None:
    value = _NanosecondDatetime(2026, 3, 1, 12, 0, 0, 1, tzinfo=UTC)
    value.nanosecond = 500
    with pytest.raises(DomainValidationError) as exc:
        utc_instant(value)
    assert reason(exc) == {"reason": "sub_microsecond"}


@pytest.mark.parametrize(
    "value",
    [
        datetime.min.replace(tzinfo=timezone(timedelta(hours=1))),
        datetime.max.replace(tzinfo=timezone(timedelta(hours=-1))),
    ],
)
def test_instants_outside_the_utc_range_are_rejected(value: datetime) -> None:
    with pytest.raises(DomainValidationError) as exc:
        utc_instant(value)
    assert reason(exc) == {"reason": "out_of_range"}


def test_fold_does_not_leak_into_the_result() -> None:
    result = utc_instant(datetime(2026, 11, 1, 1, 30, fold=1, tzinfo=tz("America/New_York")))
    assert result.fold == 0


# --------------------------------------------------------------------------- DST (P1-D23)

_NY = "America/New_York"
_LONDON = "Europe/London"
_SYDNEY = "Australia/Sydney"

# (zone, local wall time, fold, expected UTC). 2026 transitions:
#   New York:  DST starts 8 Mar 02:00 EST -> 03:00 EDT; ends 1 Nov 02:00 EDT -> 01:00 EST.
#   London:    BST starts 29 Mar 01:00 GMT -> 02:00; ends 25 Oct 02:00 BST -> 01:00 GMT.
#   Sydney:    AEDT ends 5 Apr 03:00 -> 02:00 AEST; starts 4 Oct 02:00 AEST -> 03:00.
# Overlap (wall time occurs twice): fold=0 is the first occurrence (the pre-transition
# offset), fold=1 the second. Gap (wall time never occurs): PEP 495 applies the
# pre-transition offset for fold=0 and the post-transition offset for fold=1.
DST_CASES = [
    # overlaps
    (_NY, datetime(2026, 11, 1, 1, 30), 0, datetime(2026, 11, 1, 5, 30)),  # EDT, -4
    (_NY, datetime(2026, 11, 1, 1, 30), 1, datetime(2026, 11, 1, 6, 30)),  # EST, -5
    (_LONDON, datetime(2026, 10, 25, 1, 30), 0, datetime(2026, 10, 25, 0, 30)),  # BST, +1
    (_LONDON, datetime(2026, 10, 25, 1, 30), 1, datetime(2026, 10, 25, 1, 30)),  # GMT, +0
    (_SYDNEY, datetime(2026, 4, 5, 2, 30), 0, datetime(2026, 4, 4, 15, 30)),  # AEDT, +11
    (_SYDNEY, datetime(2026, 4, 5, 2, 30), 1, datetime(2026, 4, 4, 16, 30)),  # AEST, +10
    # gaps (nonexistent wall times)
    (_NY, datetime(2026, 3, 8, 2, 30), 0, datetime(2026, 3, 8, 7, 30)),  # EST, -5
    (_NY, datetime(2026, 3, 8, 2, 30), 1, datetime(2026, 3, 8, 6, 30)),  # EDT, -4
    (_LONDON, datetime(2026, 3, 29, 1, 30), 0, datetime(2026, 3, 29, 1, 30)),  # GMT, +0
    (_LONDON, datetime(2026, 3, 29, 1, 30), 1, datetime(2026, 3, 29, 0, 30)),  # BST, +1
    (_SYDNEY, datetime(2026, 10, 4, 2, 30), 0, datetime(2026, 10, 3, 16, 30)),  # AEST, +10
    (_SYDNEY, datetime(2026, 10, 4, 2, 30), 1, datetime(2026, 10, 3, 15, 30)),  # AEDT, +11
]


@pytest.mark.parametrize(("zone", "wall", "fold", "expected"), DST_CASES)
def test_dst_overlap_and_gap_follow_pep_495(
    zone: str, wall: datetime, fold: int, expected: datetime
) -> None:
    result = utc_instant(wall.replace(tzinfo=tz(zone), fold=fold))
    assert result == expected.replace(tzinfo=UTC)


@pytest.mark.parametrize(
    ("zone", "start"),
    [
        (_NY, datetime(2026, 3, 8, 5, 0, tzinfo=UTC)),
        (_NY, datetime(2026, 11, 1, 4, 0, tzinfo=UTC)),
        (_LONDON, datetime(2026, 3, 28, 23, 0, tzinfo=UTC)),
        (_LONDON, datetime(2026, 10, 24, 23, 0, tzinfo=UTC)),
        (_SYDNEY, datetime(2026, 4, 4, 14, 0, tzinfo=UTC)),
        (_SYDNEY, datetime(2026, 10, 3, 14, 0, tzinfo=UTC)),
    ],
)
def test_every_minute_across_a_transition_round_trips(zone: str, start: datetime) -> None:
    for minute in range(4 * 60):
        instant = start + timedelta(minutes=minute)
        assert utc_instant(instant.astimezone(tz(zone))) == instant


# --------------------------------------------------------------------------- properties

_ANY_NAIVE = st.datetimes(min_value=datetime(1, 1, 3), max_value=datetime(9999, 12, 29))


@given(naive=_ANY_NAIVE, key=st.sampled_from(ZONE_KEYS), fold=st.integers(0, 1))
def test_property_conversion_preserves_the_instant(naive: datetime, key: str, fold: int) -> None:
    aware = naive.replace(tzinfo=tz(key), fold=fold)
    result = utc_instant(aware)
    assert result.tzinfo is UTC
    assert type(result) is datetime
    assert result.replace(tzinfo=None) == expected_utc_naive(aware)
    assert result.microsecond == aware.microsecond
    assert utc_instant(result) == result


@given(naive=_ANY_NAIVE, key=st.sampled_from(ZONE_KEYS))
def test_property_utc_to_zone_and_back_is_identity(naive: datetime, key: str) -> None:
    instant = naive.replace(tzinfo=UTC)
    assert utc_instant(instant.astimezone(tz(key))) == instant


@given(naive=_ANY_NAIVE)
def test_property_naive_is_always_rejected(naive: datetime) -> None:
    with pytest.raises(DomainValidationError):
        utc_instant(naive)


@given(
    naive=_ANY_NAIVE,
    minutes=st.integers(-(24 * 60 - 1), 24 * 60 - 1),
)
def test_property_fixed_offsets_preserve_the_instant(naive: datetime, minutes: int) -> None:
    aware = naive.replace(tzinfo=timezone(timedelta(minutes=minutes)))
    assert utc_instant(aware).replace(tzinfo=None) == expected_utc_naive(aware)


# --------------------------------------------------------------------------- SessionDate


def test_session_date_from_a_plain_date() -> None:
    day = SessionDate(date(2026, 12, 18))
    assert day.value == date(2026, 12, 18)
    assert str(day) == day.isoformat() == "2026-12-18"


@pytest.mark.parametrize(
    "value",
    [
        datetime(2026, 12, 18),
        datetime(2026, 12, 18, tzinfo=UTC),
        datetime(2026, 12, 17, 23, 30, tzinfo=tz("America/New_York")),
    ],
)
def test_session_date_cannot_be_built_from_a_datetime(value: datetime) -> None:
    with pytest.raises(DomainValidationError) as exc:
        SessionDate(value)
    assert exc.value.field_path == "session_date"
    assert reason(exc) == {"reason": "datetime"}


class _DateSubclass(date):
    pass


@pytest.mark.parametrize("value", ["2026-12-18", 20261218, None, _DateSubclass(2026, 12, 18)])
def test_session_date_rejects_everything_but_a_plain_date(value: object) -> None:
    with pytest.raises(DomainValidationError) as exc:
        SessionDate(value)  # type: ignore[arg-type]
    assert reason(exc) == {"reason": "not_date"}


@given(st.datetimes(timezones=st.none() | st.just(UTC) | st.sampled_from(ZONE_KEYS).map(tz)))
def test_property_no_datetime_becomes_a_session_date(value: datetime) -> None:
    with pytest.raises(DomainValidationError):
        SessionDate(value)


@given(st.dates())
def test_property_every_plain_date_is_a_session_date(value: date) -> None:
    day = SessionDate(value)
    assert day.value == value
    assert SessionDate.from_iso(day.isoformat()) == day


def test_session_date_from_iso() -> None:
    assert SessionDate.from_iso("2024-02-29") == SessionDate(date(2024, 2, 29))


@pytest.mark.parametrize(
    ("text", "why"),
    [
        ("2026-1-5", "not_iso_date"),
        ("20261218", "not_iso_date"),
        (" 2026-12-18", "not_iso_date"),
        ("2026-12-18\n", "not_iso_date"),
        ("2026-12-18T00:00", "not_iso_date"),
        ("2026-12-18T00:00:00+00:00", "not_iso_date"),
        ("\uff12\uff10\uff12\uff16-12-18", "not_iso_date"),  # full-width digits
        (b"2026-12-18", "not_iso_date"),
        ("2026-02-29", "invalid_date"),
        ("2026-13-01", "invalid_date"),
        ("0000-01-01", "invalid_date"),
    ],
)
def test_session_date_from_iso_rejects(text: object, why: str) -> None:
    with pytest.raises(DomainValidationError) as exc:
        SessionDate.from_iso(text)  # type: ignore[arg-type]
    assert reason(exc) == {"reason": why}


def test_session_date_is_not_a_date() -> None:
    day = SessionDate(date(2026, 12, 18))
    as_object: object = day
    assert not isinstance(as_object, date)
    assert day != date(2026, 12, 18)
    with pytest.raises(TypeError):
        _ = day < date(2026, 12, 19)  # type: ignore[operator]


def test_session_dates_order_hash_and_are_immutable() -> None:
    first, second = SessionDate(date(2026, 12, 18)), SessionDate(date(2026, 12, 21))
    assert first < second
    assert sorted([second, first]) == [first, second]
    assert {first: 1}[SessionDate(date(2026, 12, 18))] == 1
    with pytest.raises(FrozenInstanceError):
        first.value = date(2026, 1, 1)  # type: ignore[misc]
    assert not hasattr(first, "__dict__")


def test_no_api_derives_a_session_date_from_an_instant() -> None:
    public = {name for name in vars(SessionDate) if not name.startswith("_")}
    assert public == {"value", "from_iso", "isoformat"}


# --------------------------------------------------------------------------- clocks

_T0 = datetime(2026, 12, 18, 9, 15, 0, 123456, tzinfo=UTC)


def test_the_clocks_satisfy_the_clock_port() -> None:
    clocks: list[Clock] = [SystemClock(), FixedClock(_T0), SteppingClock(_T0, timedelta(1))]
    assert typing.get_protocol_members(Clock) == frozenset({"now"})
    for clock in clocks:
        assert isinstance(clock.now(), datetime)


def test_system_clock_returns_a_valid_utc_instant() -> None:
    before = datetime.now(UTC)  # tests may read the wall clock; src/ may not
    value = SystemClock().now()
    after = datetime.now(UTC)
    assert type(value) is datetime
    assert value.tzinfo is UTC
    assert utc_instant(value) == value
    assert before <= value <= after


def test_fixed_clock_is_deterministic() -> None:
    clock = FixedClock(datetime(2026, 12, 18, 14, 45, 0, 123456, tzinfo=tz("Asia/Kolkata")))
    assert clock.instant == _T0
    assert clock.instant.tzinfo is UTC
    assert [clock.now() for _ in range(5)] == [_T0] * 5
    assert FixedClock(_T0) == clock
    with pytest.raises(FrozenInstanceError):
        clock.instant = _T0  # type: ignore[misc]


def test_fixed_clock_rejects_a_naive_instant() -> None:
    with pytest.raises(DomainValidationError) as exc:
        FixedClock(datetime(2026, 12, 18))
    assert exc.value.field_path == "instant"


def test_stepping_clock_is_deterministic() -> None:
    start = datetime(2026, 3, 8, 1, 59, tzinfo=tz("America/New_York"))  # 06:59 UTC
    first = SteppingClock(start, timedelta(minutes=1))
    second = SteppingClock(start, timedelta(minutes=1))
    values = [first.now() for _ in range(3)]
    assert values == [second.now() for _ in range(3)]
    assert values == [
        datetime(2026, 3, 8, 6, 59, tzinfo=UTC),
        datetime(2026, 3, 8, 7, 0, tzinfo=UTC),
        datetime(2026, 3, 8, 7, 1, tzinfo=UTC),
    ]
    assert first.start.tzinfo is UTC


@pytest.mark.parametrize(
    ("step", "why"),
    [
        (timedelta(0), "not_positive"),
        (timedelta(microseconds=-1), "not_positive"),
        (1, "not_timedelta"),
        (1.0, "not_timedelta"),
    ],
)
def test_stepping_clock_rejects_a_bad_step(step: object, why: str) -> None:
    with pytest.raises(DomainValidationError) as exc:
        SteppingClock(_T0, step)  # type: ignore[arg-type]
    assert exc.value.field_path == "step"
    assert reason(exc) == {"reason": why}


def test_stepping_clock_rejects_a_naive_start() -> None:
    with pytest.raises(DomainValidationError) as exc:
        SteppingClock(datetime(2026, 1, 1), timedelta(seconds=1))
    assert exc.value.field_path == "start"


def test_stepping_clock_stops_at_the_end_of_the_range() -> None:
    last = datetime.max.replace(tzinfo=UTC)
    clock = SteppingClock(last - timedelta(microseconds=1), timedelta(microseconds=1))
    assert clock.now() == last - timedelta(microseconds=1)
    assert clock.now() == last
    with pytest.raises(DomainValidationError) as exc:
        clock.now()
    assert reason(exc) == {"reason": "out_of_range"}


def _stamp(clock: Clock) -> datetime:
    """A consumer that receives its clock by injection."""
    return clock.now()


def test_injected_clocks_decide_the_time() -> None:
    assert _stamp(FixedClock(_T0)) == _T0
    stepping = SteppingClock(_T0, timedelta(seconds=30))
    assert [_stamp(stepping) for _ in range(2)] == [_T0, _T0 + timedelta(seconds=30)]


_NO_WALL_CLOCK = textwrap.dedent(
    """
    import datetime as _dt
    import time as _time

    def _forbidden(*args, **kwargs):
        raise AssertionError("WALL-CLOCK-READ")

    class _Datetime(_dt.datetime):
        now = classmethod(_forbidden)
        utcnow = classmethod(_forbidden)
        today = classmethod(_forbidden)

    class _Date(_dt.date):
        today = classmethod(_forbidden)

    _time.time = _forbidden
    _time.time_ns = _forbidden
    _dt.datetime = _Datetime
    _dt.date = _Date

    # Importing reads no clock.
    import qeq
    import qeq.core.calendar
    import qeq.core.errors
    import qeq.core.ports
    from qeq.core.time import FixedClock, SessionDate, SteppingClock, SystemClock

    from datetime import UTC, date, datetime, timedelta
    assert datetime is _Datetime and date is _Date

    t0 = datetime(2026, 12, 18, 9, 15, tzinfo=UTC)
    assert [FixedClock(t0).now() for _ in range(3)] == [t0] * 3
    stepping = SteppingClock(t0, timedelta(seconds=1))
    assert [stepping.now() for _ in range(3)] == [t0 + timedelta(seconds=i) for i in range(3)]
    assert SessionDate(date(2026, 12, 18)) == SessionDate.from_iso("2026-12-18")
    qeq.core.calendar.CalendarRef("xnse", 1)

    try:
        SystemClock().now()
    except AssertionError as exc:
        print("SystemClock:", exc)
    print("no hidden wall-clock read")
    """
)


def test_no_hidden_wall_clock_reads() -> None:
    """With every wall-clock function replaced by one that raises, importing the core
    and using FixedClock, SteppingClock and SessionDate still works; only SystemClock
    reaches the wall clock (the control that proves the replacement is in effect)."""
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run(  # noqa: S603 - fixed script, current interpreter
        [sys.executable, "-c", _NO_WALL_CLOCK],
        capture_output=True,
        encoding="utf-8",
        cwd=REPO_ROOT,
        env=env,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "SystemClock: WALL-CLOCK-READ",
        "no hidden wall-clock read",
    ]
