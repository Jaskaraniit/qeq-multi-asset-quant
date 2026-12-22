"""Codecs derived from dataclasses (P2-I04), and the checks of the session records."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, cast

import pytest

from qeq.core.errors import DomainValidationError
from qeq.core.money import INR, Currency
from qeq.core.serialization import SchemaRegistry
from qeq.core.time import SessionDate
from qeq.data.model._codec import register_record
from qeq.data.model.sessions import (
    CalendarVersion,
    ClosingRule,
    GroupMembership,
    Phase,
    PhaseName,
    RuleScope,
    Session,
    SessionKind,
    SourceStatus,
)
from qeq.schema_catalog import instances


@dataclass(frozen=True)
class Inner:
    amount: Decimal
    day: SessionDate


@dataclass(frozen=True)
class Outer:
    text: str
    count: int
    flag: bool
    at: datetime
    on: date | None
    currency: Currency
    inner: Inner | None
    many: tuple[Inner, ...]


@dataclass(frozen=True)
class Unsupported:
    values: list[int]


INNER = Inner(Decimal("1.10"), SessionDate(date(2026, 1, 5)))
OUTER = Outer("é", 3, True, datetime(2026, 1, 5, 9, tzinfo=UTC), None, INR, INNER, (INNER, INNER))


def test_a_derived_codec_round_trips_every_supported_type() -> None:
    registry = SchemaRegistry()
    register_record(registry, "test.outer", 1, Outer)
    for value in (OUTER, replace(OUTER, on=date(2026, 1, 1), inner=None, many=())):
        data = registry.encode("test.outer", 1, value).to_bytes()
        assert registry.decode(data) == value
    data = registry.encode("test.outer", 1, OUTER).to_bytes()
    assert b'"inner":{"amount":"1.10","day":"2026-01-05"}' in data
    with pytest.raises(DomainValidationError, match="expected a Outer"):
        registry.encode("test.outer", 1, INNER)
    with pytest.raises(DomainValidationError):
        registry.decode(data.replace(b'"flag":true', b'"flag":1'))


def test_an_unsupported_field_type_fails_at_registration() -> None:
    with pytest.raises(TypeError, match="no canonical form"):
        register_record(SchemaRegistry(), "test.bad", 1, Unsupported)


def _instance(name: str, index: int = 0) -> Any:
    return instances()[(name, 1)][index]


AT = datetime(2026, 2, 1, 4, tzinfo=UTC)


@pytest.mark.parametrize(
    ("schema", "change", "reason"),
    [
        ("session", {"day": date(2026, 2, 1)}, "not_session_date"),
        ("session", {"kind": "special"}, "invalid_kind"),
        ("session", {"status": "verified"}, "invalid_status"),
        ("session", {"source": None}, "source_status"),
        ("session", {"kind": SessionKind.CLOSED}, "phases_kind"),
        ("session", {"phases": ()}, "phases_kind"),
        (
            "session",
            {"phases": (Phase(PhaseName.PRE_OPEN, AT, AT + timedelta(hours=1)),)},
            "phases_kind",
        ),
        (
            "session",
            {
                "phases": (
                    Phase(PhaseName.CONTINUOUS, AT + timedelta(hours=1), AT + timedelta(hours=2)),
                    Phase(PhaseName.PRE_OPEN, AT, AT + timedelta(hours=1)),
                )
            },
            "phase_order",
        ),
        ("calendar_version", {"last_day": date(2025, 1, 1)}, "invalid_range"),
        ("calendar_version", {"last_day": date(2027, 1, 1)}, "years"),
        ("closing_rule", {"scope": "all"}, "invalid_scope"),
        ("closing_rule", {"group": "x"}, "group_scope"),
        ("closing_rule", {"scope": RuleScope.MEMBERS}, "invalid_id"),
        ("closing_rule", {"method": "auction"}, "invalid_method"),
        ("closing_rule", {"status": SourceStatus.VERIFIED}, "source_status"),
        ("group_membership", {"listing_id": "x"}, "not_listing_id"),
        ("group_membership", {"member": 1}, "not_bool"),
    ],
)
def test_session_records_check_themselves(schema: str, change: dict[str, Any], reason: str) -> None:
    record = cast(
        "Session | CalendarVersion | ClosingRule | GroupMembership",
        _instance(f"qeq.data.{schema}"),
    )
    with pytest.raises(DomainValidationError) as caught:
        replace(record, **change)
    assert caught.value.details["reason"] == reason


def test_phases_and_documents_check_themselves() -> None:
    with pytest.raises(DomainValidationError):
        Phase(PhaseName.CONTINUOUS, AT, AT)
    with pytest.raises(DomainValidationError):
        Phase(cast(PhaseName, "continuous"), AT, AT + timedelta(hours=1))
    document = _instance("qeq.data.calendar_version", 1).documents[0]
    with pytest.raises(DomainValidationError):
        replace(document, url="http://example.org")
