"""Tests for qeq.core.calendar: ExchangeRef, CalendarRef and the Calendar port (P1-I05)."""

from __future__ import annotations

import inspect
import re
import typing
from collections.abc import Sequence
from dataclasses import FrozenInstanceError
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from qeq.core.calendar import Calendar, CalendarRef, ExchangeRef
from qeq.core.errors import DomainValidationError
from qeq.core.time import SessionDate


def reason(exc: pytest.ExceptionInfo[DomainValidationError]) -> object:
    return exc.value.to_dict()["details"]


# --------------------------------------------------------------------------- ExchangeRef


@pytest.mark.parametrize("mic", ["XNSE", "XBOM", "XNYS", "XNAS", "XLON", "BATS", "XA1B", "0000"])
def test_valid_mics(mic: str) -> None:
    ref = ExchangeRef(mic)
    assert ref.mic == mic
    assert str(ref) == mic


@pytest.mark.parametrize(
    "mic",
    [
        # invalid length
        "",
        "XNS",
        "XNSEE",
        # lowercase
        "xnse",
        "Xnse",
        "XNSe",
        # invalid characters
        "XN-E",
        "XN E",
        "XN_E",
        "XNS.",
        "XNS\u00c9",  # E with acute accent
        "\uff38\uff2e\uff33\uff25",  # full-width XNSE
        "XNS\u0661",  # Arabic-Indic digit one
        "XNSE\n",
        " XNSE",
    ],
)
def test_invalid_mics_are_rejected(mic: str) -> None:
    with pytest.raises(DomainValidationError) as exc:
        ExchangeRef(mic)
    assert exc.value.field_path == "mic"
    assert reason(exc) == {"reason": "invalid_mic"}


class _Str(str):
    __slots__ = ()


@pytest.mark.parametrize("mic", [b"XNSE", None, 1234, _Str("XNSE")])
def test_non_str_mics_are_rejected(mic: object) -> None:
    with pytest.raises(DomainValidationError) as exc:
        ExchangeRef(mic)  # type: ignore[arg-type]
    assert reason(exc) == {"reason": "not_str"}


_MIC = re.compile(r"[A-Z0-9]{4}", re.ASCII)


@given(st.text(max_size=6))
def test_property_a_mic_is_accepted_exactly_when_it_matches_the_format(text: str) -> None:
    if _MIC.fullmatch(text):
        assert ExchangeRef(text).mic == text
    else:
        with pytest.raises(DomainValidationError):
            ExchangeRef(text)


@given(st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", min_size=4, max_size=4))
def test_property_every_four_uppercase_alphanumerics_are_a_mic(text: str) -> None:
    assert ExchangeRef(text).mic == text


def test_exchange_refs_compare_hash_and_are_immutable() -> None:
    assert ExchangeRef("XNSE") == ExchangeRef("XNSE")
    assert ExchangeRef("XNSE") != ExchangeRef("XBOM")
    assert sorted([ExchangeRef("XNSE"), ExchangeRef("XBOM")]) == [
        ExchangeRef("XBOM"),
        ExchangeRef("XNSE"),
    ]
    assert len({ExchangeRef("XNSE"), ExchangeRef("XNSE")}) == 1
    ref = ExchangeRef("XNSE")
    with pytest.raises(FrozenInstanceError):
        ref.mic = "XBOM"  # type: ignore[misc]
    assert not hasattr(ref, "__dict__")


# --------------------------------------------------------------------------- CalendarRef


@pytest.mark.parametrize(
    ("calendar_id", "version"),
    [("xnse", 1), ("xnys", 3), ("in-nse_equity", 12), ("0", 1), ("a" * 64, 2**40)],
)
def test_valid_calendar_refs(calendar_id: str, version: int) -> None:
    ref = CalendarRef(calendar_id, version)
    assert (ref.calendar_id, ref.version) == (calendar_id, version)
    assert str(ref) == f"{calendar_id}@{version}"


@pytest.mark.parametrize(
    "calendar_id",
    ["", "XNSE", "Xnse", "-xnse", "_xnse", "x nse", "xnse.v1", "xns\u00e9", "a" * 65, "xnse\n"],
)
def test_invalid_calendar_ids_are_rejected(calendar_id: str) -> None:
    with pytest.raises(DomainValidationError) as exc:
        CalendarRef(calendar_id, 1)
    assert exc.value.field_path == "calendar_id"
    assert reason(exc) == {"reason": "invalid_calendar_id"}


@pytest.mark.parametrize("calendar_id", [None, b"xnse", 7, _Str("xnse")])
def test_non_str_calendar_ids_are_rejected(calendar_id: object) -> None:
    with pytest.raises(DomainValidationError) as exc:
        CalendarRef(calendar_id, 1)  # type: ignore[arg-type]
    assert reason(exc) == {"reason": "not_str"}


@pytest.mark.parametrize(
    ("version", "why"),
    [
        (0, "not_positive"),
        (-1, "not_positive"),
        (True, "not_int"),
        (False, "not_int"),
        (1.0, "not_int"),
        ("1", "not_int"),
        (Decimal(1), "not_int"),
        (None, "not_int"),
    ],
)
def test_invalid_versions_are_rejected(version: object, why: str) -> None:
    with pytest.raises(DomainValidationError) as exc:
        CalendarRef("xnse", version)  # type: ignore[arg-type]
    assert exc.value.field_path == "version"
    assert reason(exc) == {"reason": why}


def test_versions_distinguish_references() -> None:
    v1, v2 = CalendarRef("xnse", 1), CalendarRef("xnse", 2)
    assert v1 != v2
    assert v1 == CalendarRef("xnse", 1)
    assert len({v1, v2, CalendarRef("xnse", 1)}) == 2
    assert sorted([CalendarRef("xnys", 1), v2, v1]) == [v1, v2, CalendarRef("xnys", 1)]
    with pytest.raises(FrozenInstanceError):
        v1.version = 3  # type: ignore[misc]
    assert not hasattr(v1, "__dict__")


@given(
    calendar_id=st.from_regex(r"[a-z0-9][a-z0-9_-]{0,63}", fullmatch=True),
    version=st.integers(min_value=1),
)
def test_property_valid_calendar_refs_round_trip(calendar_id: str, version: int) -> None:
    ref = CalendarRef(calendar_id, version)
    assert str(ref) == f"{calendar_id}@{version}"


@given(version=st.integers(max_value=0))
def test_property_non_positive_versions_are_rejected(version: int) -> None:
    with pytest.raises(DomainValidationError):
        CalendarRef("xnse", version)


# --------------------------------------------------------------------------- Calendar port


def test_calendar_port_declares_the_p1_d21_methods() -> None:
    assert typing.get_protocol_members(Calendar) == frozenset(
        {"ref", "is_session", "sessions", "session_open", "session_close"}
    )
    assert list(inspect.signature(Calendar.is_session).parameters) == ["self", "day"]
    assert list(inspect.signature(Calendar.sessions).parameters) == ["self", "start", "end"]
    assert list(inspect.signature(Calendar.session_open).parameters) == ["self", "day"]
    assert list(inspect.signature(Calendar.session_close).parameters) == ["self", "day"]


class _WeekdayCalendar:
    """A test double proving the port can be implemented; not QEQ calendar data."""

    def __init__(self) -> None:
        self._ref = CalendarRef("test-weekdays", 1)

    @property
    def ref(self) -> CalendarRef:
        return self._ref

    def is_session(self, day: SessionDate) -> bool:
        return day.value.weekday() < 5

    def sessions(self, start: SessionDate, end: SessionDate) -> Sequence[SessionDate]:
        days = (end.value - start.value).days + 1
        candidates = (SessionDate(start.value + timedelta(n)) for n in range(days))
        return [d for d in candidates if self.is_session(d)]

    def session_open(self, day: SessionDate) -> datetime:
        return datetime.combine(day.value, datetime.min.time(), tzinfo=UTC)

    def session_close(self, day: SessionDate) -> datetime:
        return self.session_open(day) + timedelta(hours=6)


def test_a_structural_implementation_satisfies_the_port() -> None:
    calendar: Calendar = _WeekdayCalendar()
    friday, monday = SessionDate(date(2026, 12, 18)), SessionDate(date(2026, 12, 21))
    assert calendar.ref == CalendarRef("test-weekdays", 1)
    assert calendar.sessions(friday, monday) == [friday, monday]
    assert calendar.session_close(friday) - calendar.session_open(friday) == timedelta(hours=6)
