"""Invariant tests for qeq.assets.base (P1-I10).

Required: positive multiplier, positive increments, valid validity ranges, settlement
currency present, an ordered tick table; plus the other construction checks.
"""

from __future__ import annotations

import dataclasses
from datetime import date
from decimal import Decimal

import pytest
import synthetic_specs

from qeq.assets.base import (
    ContractSpec,
    ExerciseStyle,
    OptionRight,
    SettlementSpec,
    SettlementType,
    TickBand,
    TickTable,
    is_multiple_of,
    register_contract_types,
)
from qeq.core.errors import DomainValidationError
from qeq.core.money import INR, USD, Money
from qeq.core.quantity import Price, PriceConvention
from qeq.core.serialization import SchemaRegistry


def reason(info: pytest.ExceptionInfo[DomainValidationError]) -> object:
    return info.value.details["reason"]


def changed(**fields: object) -> ContractSpec:
    return dataclasses.replace(synthetic_specs.equity(), **fields)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("fields", "path", "why"),
    [
        ({"multiplier": Decimal(0)}, "spec.multiplier", "not_positive"),
        ({"multiplier": Decimal(-50)}, "spec.multiplier", "not_positive"),
        ({"multiplier": 1.5}, "spec.multiplier", "float_rejected"),
        ({"quantity_increment": Decimal(0)}, "spec.quantity_increment", "not_positive"),
        ({"quantity_increment": Decimal("-1")}, "spec.quantity_increment", "not_positive"),
        ({"lot_size": Decimal(0)}, "spec.lot_size", "not_positive"),
        ({"quantity_increment": Decimal("0.5")}, "spec.quantity_increment", "fractional_increment"),
        (
            {"quantity_increment": Decimal(2), "lot_size": Decimal(3)},
            "spec.lot_size",
            "lot_not_multiple",
        ),
        ({"fractional": 1}, "spec.fractional", "not_bool"),
        ({"quantity_unit": "shares"}, "spec.quantity_unit", "invalid_unit"),
        ({"price_convention": "per_unit"}, "spec.price_convention", "invalid_convention"),
        ({"tick_table": Decimal("0.05")}, "spec.tick_table", "not_tick_table"),
        ({"quote_currency": "INR"}, "spec.quote_currency", "not_currency"),
        ({"settlement": None}, "spec.settlement", "not_settlement"),
        ({"exposure_basis": "market_value"}, "spec.exposure_basis", "invalid_exposure_basis"),
        ({"effective_from": "2026-01-01"}, "spec.effective_from", "not_date"),
        ({"effective_to": date(2026, 1, 1)}, "spec.effective_to", "invalid_validity"),
        ({"effective_to": date(2025, 1, 1)}, "spec.effective_to", "invalid_validity"),
        ({"expiry": "2026-03-26"}, "spec.expiry", "not_date"),
        ({"margin_model_id": "SPAN"}, "spec.margin_model_id", "invalid_margin_model_id"),
        ({"margin_model_id": ""}, "spec.margin_model_id", "invalid_margin_model_id"),
        ({"margin_model_id": 3}, "spec.margin_model_id", "invalid_margin_model_id"),
        ({"strike": Price(1, INR, PriceConvention.PER_UNIT)}, "spec.strike", "partial_option"),
        (
            {"exercise_style": ExerciseStyle.EUROPEAN, "option_right": OptionRight.PUT},
            "spec.strike",
            "partial_option",
        ),
        (
            {
                "exercise_style": "european",
                "option_right": OptionRight.PUT,
                "strike": Price(1, INR, PriceConvention.PER_UNIT),
            },
            "spec.exercise_style",
            "invalid_exercise_style",
        ),
        (
            {
                "exercise_style": ExerciseStyle.AMERICAN,
                "option_right": "put",
                "strike": Price(1, INR, PriceConvention.PER_UNIT),
            },
            "spec.option_right",
            "invalid_option_right",
        ),
        (
            {
                "exercise_style": ExerciseStyle.AMERICAN,
                "option_right": OptionRight.PUT,
                "strike": Decimal(1),
            },
            "spec.strike",
            "not_price",
        ),
        (
            {
                "exercise_style": ExerciseStyle.AMERICAN,
                "option_right": OptionRight.PUT,
                "strike": Price(1, INR, PriceConvention.PER_UNIT),
            },
            "spec.expiry",
            "missing_expiry",
        ),
    ],
)
def test_invalid_contract_spec(fields: dict[str, object], path: str, why: str) -> None:
    with pytest.raises(DomainValidationError) as info:
        changed(**fields)
    assert info.value.field_path == path
    assert reason(info) == why


def test_valid_variants() -> None:
    spec = changed(
        quantity_increment="0.5",
        lot_size="1.5",
        fractional=True,
        multiplier=7,
        effective_to=date(2026, 1, 2),
        expiry=date(2026, 1, 1),
    )
    assert (spec.quantity_increment, spec.lot_size, spec.multiplier) == (
        Decimal("0.5"),
        Decimal("1.5"),
        Decimal(7),
    )
    assert spec.is_effective_on(date(2026, 1, 1))
    assert not spec.is_effective_on(date(2026, 1, 2))


@pytest.mark.parametrize(
    ("bands", "why"),
    [
        ((), "empty_tick_table"),
        ([TickBand(None, Decimal("0.01"))], "empty_tick_table"),
        ((TickBand(Decimal(0), Decimal("0.01")),), "first_band_bounded"),
        ((TickBand(None, Decimal("0.01")), TickBand(None, Decimal("0.05"))), "unbounded_band"),
        (
            (
                TickBand(None, Decimal("0.01")),
                TickBand(Decimal(15), Decimal("0.05")),
                TickBand(Decimal(15), Decimal(1)),
            ),
            "tick_table_unordered",
        ),
        (
            (
                TickBand(None, Decimal("0.01")),
                TickBand(Decimal(15), Decimal("0.05")),
                TickBand(Decimal(10), Decimal(1)),
            ),
            "tick_table_unordered",
        ),
        ((TickBand(None, Decimal("0.01")), Decimal("0.05")), "not_tick_band"),
    ],
)
def test_tick_table_must_be_ordered(bands: object, why: str) -> None:
    with pytest.raises(DomainValidationError) as info:
        TickTable(bands)  # type: ignore[arg-type]
    assert reason(info) == why


@pytest.mark.parametrize(
    ("lower", "tick", "why"),
    [
        (None, Decimal(0), "not_positive"),
        (None, "-0.01", "not_positive"),
        (1.5, Decimal(1), "float_rejected"),
    ],
)
def test_invalid_tick_band(lower: object, tick: object, why: str) -> None:
    with pytest.raises(DomainValidationError) as info:
        TickBand(lower, tick)  # type: ignore[arg-type]
    assert reason(info) == why


def test_tick_lookup() -> None:
    table = TickTable(
        (
            TickBand(None, Decimal("0.01")),
            TickBand(Decimal(15), Decimal("0.05")),
            TickBand(Decimal(1000), Decimal(1)),
        )
    )
    assert table.tick_for(Decimal("-5")) == Decimal("0.01")
    assert table.tick_for(Decimal("14.99")) == Decimal("0.01")
    assert table.tick_for(Decimal(15)) == Decimal("0.05")
    assert table.tick_for(Decimal("999.95")) == Decimal("0.05")
    assert table.tick_for(Decimal(1000)) == Decimal(1)
    assert TickTable.single("0.25").tick_for(Decimal(7)) == Decimal("0.25")
    spec = synthetic_specs.equity()
    with pytest.raises(DomainValidationError) as info:
        spec.tick_for(Price(10, USD, PriceConvention.PER_UNIT))
    assert reason(info) == "price_mismatch"
    with pytest.raises(DomainValidationError) as info:
        spec.tick_for(Price(10, INR, PriceConvention.INDEX_POINTS))
    assert reason(info) == "price_mismatch"


@pytest.mark.parametrize(
    ("kind", "cycle", "currency", "path", "why"),
    [
        ("cash", 1, INR, "settlement.type", "invalid_settlement_type"),
        (SettlementType.CASH, -1, INR, "settlement.cycle_days", "invalid_cycle"),
        (SettlementType.CASH, 31, INR, "settlement.cycle_days", "invalid_cycle"),
        (SettlementType.CASH, True, INR, "settlement.cycle_days", "invalid_cycle"),
        (SettlementType.CASH, 1, None, "settlement.currency", "not_currency"),
        (SettlementType.CASH, 1, "INR", "settlement.currency", "not_currency"),
    ],
)
def test_settlement_needs_type_cycle_and_currency(
    kind: object, cycle: object, currency: object, path: str, why: str
) -> None:
    with pytest.raises(DomainValidationError) as info:
        SettlementSpec(kind, cycle, currency)  # type: ignore[arg-type]
    assert (info.value.field_path, reason(info)) == (path, why)


@pytest.mark.parametrize(
    ("value", "step", "expected"),
    [
        ("10", "1", True),
        ("10.5", "1", False),
        ("1.5", "0.5", True),
        ("0.00012345", "1E-8", True),
        ("0.000123455", "1E-8", False),
        ("1000", "1E+3", True),
        ("1500", "1E+3", False),
        ("-2.5", "0.5", True),
        ("0", "0.05", True),
    ],
)
def test_is_multiple_of(value: str, step: str, expected: bool) -> None:
    assert is_multiple_of(Decimal(value), Decimal(step)) is expected


def test_contract_spec_registry() -> None:
    reg = SchemaRegistry()
    register_contract_types(reg)
    with pytest.raises(DomainValidationError) as info:
        reg.encode("qeq.assets.contract_spec", 1, Money(1, INR))
    assert reason(info) == "wrong_type"
