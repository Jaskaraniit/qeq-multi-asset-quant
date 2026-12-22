"""Tests for qeq.data.model.corporate_actions (P1-I12; DATA §4.8)."""

from __future__ import annotations

import dataclasses
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

import pytest

from qeq.core.enums import AvailabilityClass, CorporateActionType
from qeq.core.errors import DomainValidationError
from qeq.core.ids import CorporateActionId, InstrumentId
from qeq.core.money import INR, Money
from qeq.core.serialization import SchemaRegistry
from qeq.data.model.corporate_actions import (
    CashBasis,
    CorporateAction,
    register_corporate_action_types,
)

T = CorporateActionType
CA = CorporateActionId(UUID("019b76da-a802-7000-8000-000000000001"))
OLD = InstrumentId(UUID("019b76da-a802-7000-8000-000000000002"))
NEW = InstrumentId(UUID("019b76da-a802-7000-8000-000000000003"))
AT = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)


def action(kind: CorporateActionType, **fields: object) -> CorporateAction:
    base: dict[str, object] = {
        "ca_id": CA,
        "instrument_id": OLD,
        "type": kind,
        "ex_date": date(2026, 12, 20),
        "recorded_at": AT,
        "batch_id": "ca-batch-1",
        "revision": 0,
    }
    base.update(fields)
    return CorporateAction(**base)  # type: ignore[arg-type]


def reason(info: pytest.ExceptionInfo[DomainValidationError]) -> object:
    return info.value.details["reason"]


VALID = [
    (
        T.CASH_DIVIDEND,
        {"cash_amount": Money("12.50", INR), "withholding_tax_rate": Decimal("0.10")},
    ),
    (T.SPECIAL_DIVIDEND, {"cash_amount": Money("5", INR)}),
    (T.RETURN_OF_CAPITAL, {"cash_amount": Money("5", INR)}),
    (T.MERGER_CASH, {"cash_amount": Money("450", INR)}),
    (T.SPLIT, {"ratio_numerator": 2, "ratio_denominator": 1}),
    (T.REVERSE_SPLIT, {"ratio_numerator": 1, "ratio_denominator": 10}),
    (T.STOCK_DIVIDEND, {"ratio_numerator": 1, "ratio_denominator": 20}),
    (T.BONUS, {"ratio_numerator": 1, "ratio_denominator": 1}),
    (T.RIGHTS, {"ratio_numerator": 1, "ratio_denominator": 5, "cash_amount": Money("80", INR)}),
    (T.SPIN_OFF, {"ratio_numerator": 1, "ratio_denominator": 4, "new_instrument_id": NEW}),
    (T.MERGER_STOCK, {"ratio_numerator": 3, "ratio_denominator": 2, "new_instrument_id": NEW}),
    (T.SYMBOL_CHANGE, {}),
    (
        T.DELISTING,
        {
            "announcement_date": date(2026, 12, 1),
            "record_date": date(2026, 12, 21),
            "pay_date": date(2027, 1, 5),
        },
    ),
]


def test_every_type_is_covered() -> None:
    assert {kind for kind, _ in VALID} == set(T)


@pytest.mark.parametrize(("kind", "fields"), VALID, ids=[k.value for k, _ in VALID])
def test_valid_actions_round_trip(kind: CorporateActionType, fields: dict[str, object]) -> None:
    ca = action(kind, **fields)
    reg = SchemaRegistry()
    register_corporate_action_types(reg)
    assert reg.decode(reg.encode("qeq.data.corporate_action", 1, ca).to_bytes()) == ca


@pytest.mark.parametrize(
    ("kind", "fields", "why"),
    [
        (T.SPLIT, {}, "invalid_ratio"),
        (T.SPLIT, {"ratio_numerator": 2}, "invalid_ratio"),
        (T.SPLIT, {"ratio_numerator": 1, "ratio_denominator": 2}, "invalid_ratio"),
        (T.SPLIT, {"ratio_numerator": 2, "ratio_denominator": 2}, "invalid_ratio"),
        (T.REVERSE_SPLIT, {"ratio_numerator": 10, "ratio_denominator": 1}, "invalid_ratio"),
        (T.BONUS, {"ratio_numerator": 0, "ratio_denominator": 1}, "invalid_ratio"),
        (T.BONUS, {"ratio_numerator": 1, "ratio_denominator": -1}, "invalid_ratio"),
        (T.BONUS, {"ratio_numerator": Decimal(1), "ratio_denominator": 1}, "invalid_ratio"),
        (T.BONUS, {"ratio_numerator": True, "ratio_denominator": 1}, "invalid_ratio"),
        (T.CASH_DIVIDEND, {"cash_amount": Money(1, INR), "ratio_numerator": 1}, "unexpected_ratio"),
        (T.CASH_DIVIDEND, {}, "missing_cash"),
        (T.CASH_DIVIDEND, {"cash_amount": Money(0, INR)}, "invalid_cash"),
        (T.CASH_DIVIDEND, {"cash_amount": Decimal(1)}, "invalid_cash"),
        (
            T.SPLIT,
            {"ratio_numerator": 2, "ratio_denominator": 1, "cash_amount": Money(1, INR)},
            "unexpected_cash",
        ),
        (
            T.CASH_DIVIDEND,
            {"cash_amount": Money(1, INR), "withholding_tax_rate": Decimal("1.5")},
            "invalid_withholding",
        ),
        (
            T.CASH_DIVIDEND,
            {"cash_amount": Money(1, INR), "withholding_tax_rate": Decimal("-0.1")},
            "invalid_withholding",
        ),
        (
            T.CASH_DIVIDEND,
            {"cash_amount": Money(1, INR), "withholding_tax_rate": 0.1},
            "float_rejected",
        ),
        (T.SYMBOL_CHANGE, {"withholding_tax_rate": Decimal("0.1")}, "unexpected_withholding"),
        (T.SPIN_OFF, {"ratio_numerator": 1, "ratio_denominator": 4}, "missing_new_instrument"),
        (
            T.SPIN_OFF,
            {"ratio_numerator": 1, "ratio_denominator": 4, "new_instrument_id": OLD},
            "same_instrument",
        ),
        (T.SYMBOL_CHANGE, {"new_instrument_id": NEW}, "unexpected_new_instrument"),
        (T.SYMBOL_CHANGE, {"announcement_date": date(2026, 12, 21)}, "announced_after_ex"),
        (T.SYMBOL_CHANGE, {"ex_date": None}, "not_date"),
        (T.SYMBOL_CHANGE, {"pay_date": "2026-12-25"}, "not_date"),
        (T.SYMBOL_CHANGE, {"ca_id": OLD}, "not_corporate_action_id"),
        (T.SYMBOL_CHANGE, {"instrument_id": CA}, "not_instrument_id"),
        (T.SYMBOL_CHANGE, {"recorded_at": date(2026, 12, 18)}, "not_datetime"),
        (T.SYMBOL_CHANGE, {"batch_id": ""}, "invalid_batch_id"),
        (T.SYMBOL_CHANGE, {"revision": -1}, "invalid_revision"),
    ],
)
def test_invalid_actions(kind: CorporateActionType, fields: dict[str, object], why: str) -> None:
    with pytest.raises(DomainValidationError) as info:
        action(kind, **fields)
    assert reason(info) == why


def test_type_must_be_a_member() -> None:
    with pytest.raises(DomainValidationError) as info:
        action("split")  # type: ignore[arg-type]
    assert reason(info) == "invalid_type"
    stored = action(T.CASH_DIVIDEND, cash_amount=Money(1, INR), withholding_tax_rate="0.15")
    assert stored.withholding_tax_rate == Decimal("0.15")
    assert dataclasses.replace(stored, revision=1).revision == 1


def test_encoder_rejects_other_types() -> None:
    reg = SchemaRegistry()
    register_corporate_action_types(reg)
    with pytest.raises(DomainValidationError):
        reg.encode("qeq.data.corporate_action", 1, object())


# ------------------------------------------------------------------ version 2 (P2-I02; P2-D04)


def _known(**changes: object) -> CorporateAction:
    from qeq.schema_catalog import instances

    action = instances()[("qeq.data.corporate_action", 2)][0]
    assert isinstance(action, CorporateAction)
    return dataclasses.replace(action, **changes)  # type: ignore[arg-type]


def test_version_1_bytes_still_decode_with_unknown_availability() -> None:
    from qeq.schema_catalog import build_schema_registry, canonical_instances

    registry = build_schema_registry()
    old = canonical_instances()["qeq.data.corporate_action"]
    decoded = registry.decode(registry.encode("qeq.data.corporate_action", 1, old).to_bytes())
    assert isinstance(decoded, CorporateAction)
    assert (decoded.available_at, decoded.availability_class) == (None, AvailabilityClass.UNKNOWN)
    assert (decoded.cancelled, decoded.cash_basis) == (False, None)


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {
            "available_at": None,
            "availability_class": AvailabilityClass.UNKNOWN,
            "availability_rule": None,
            "cancelled": True,
        },
    ],
)
def test_version_1_refuses_to_drop_what_it_cannot_hold(changes: dict[str, object]) -> None:
    from qeq.schema_catalog import build_schema_registry

    with pytest.raises(DomainValidationError) as caught:
        build_schema_registry().encode("qeq.data.corporate_action", 1, _known(**changes))
    assert caught.value.details["reason"] == "needs_v2"


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"available_at": None}, "missing_available_at"),
        ({"availability_class": AvailabilityClass.UNKNOWN}, "unexpected_available_at"),
        ({"availability_rule": None}, "invalid_rule"),
        ({"availability_class": AvailabilityClass.PROVIDER_REPORTED}, "unexpected_rule"),
        ({"cancelled": 1}, "not_bool"),
        ({"cash_basis": CashBasis.PRE_SPLIT}, "invalid_cash_basis"),
    ],
)
def test_version_2_invariants(changes: dict[str, object], reason: str) -> None:
    with pytest.raises(DomainValidationError) as caught:
        _known(**changes)
    assert caught.value.details["reason"] == reason
