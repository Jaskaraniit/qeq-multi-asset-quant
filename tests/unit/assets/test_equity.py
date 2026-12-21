"""Tests for qeq.assets.equity (P1-I11; P1-D12; PORT §8; BT §6.5)."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime
from decimal import Decimal
from fractions import Fraction

import pytest
import synthetic_specs
from loader import GoldenCase, load_cases

from qeq.assets.base import ContractSpec, ContractValidation, ExposureModel, ShortSaleRule, Sizing
from qeq.assets.equity import EquityModule, round_fraction
from qeq.core.errors import CurrencyMismatchError, DomainValidationError
from qeq.core.money import INR, USD, FxRate, Money, Rounding, builtin_currency
from qeq.core.quantity import Price, PriceConvention, Quantity, QuantityUnit

MODULE = EquityModule()
AS_OF = datetime(2026, 12, 18, 10, 30, tzinfo=UTC)
USD_INR = FxRate(USD, INR, Decimal("83.2145"), "test-feed", AS_OF)


def reason(info: pytest.ExceptionInfo[DomainValidationError]) -> object:
    return info.value.details["reason"]


def inr_spec(**overrides: object) -> ContractSpec:
    return dataclasses.replace(synthetic_specs.equity(), **overrides)  # type: ignore[arg-type]


def usd_spec() -> ContractSpec:
    return inr_spec(quote_currency=USD)


def test_the_module_satisfies_the_protocols() -> None:
    exposure: ExposureModel = MODULE
    validation: ContractValidation = MODULE
    short: ShortSaleRule = MODULE
    assert all(protocol is MODULE for protocol in (exposure, validation, short))


# --------------------------------------------------------------------------- goldens

SIZING = [case for case in load_cases("assets") if "function" in case.inputs]


def _spec(inputs: dict[str, object]) -> ContractSpec:
    overrides = inputs.get("overrides", {})
    assert isinstance(overrides, dict)
    changes: dict[str, object] = {}
    if "lot_size" in overrides:
        changes["lot_size"] = Decimal(str(overrides["lot_size"]))
    if "quote_currency" in overrides:
        changes["quote_currency"] = builtin_currency(str(overrides["quote_currency"]))
    return inr_spec(**changes)


def _fx(inputs: dict[str, object], spec: ContractSpec, base: str) -> FxRate | None:
    if "fx_rate" not in inputs:
        return None
    return FxRate(
        spec.quote_currency,
        builtin_currency(base),
        Decimal(str(inputs["fx_rate"])),
        "test-feed",
        AS_OF,
    )


def test_the_sizing_goldens_exist() -> None:
    assert len(SIZING) == 6


@pytest.mark.parametrize("case", SIZING, ids=[case.id for case in SIZING])
def test_golden(case: GoldenCase) -> None:
    inputs = dict(case.inputs)
    spec = _spec(inputs)
    price = spec.price(str(inputs["price"]))
    rounding = Rounding(str(inputs["rounding"]))
    expected = case.expected
    if inputs["function"] == "quantity_for_exposure":
        target = Money(str(inputs["target"]), builtin_currency(str(inputs["target_currency"])))
        sizing = MODULE.quantity_for_exposure(
            target,
            price,
            spec,
            fx=_fx(inputs, spec, str(inputs["target_currency"])),
            rounding=rounding,
        )
        assert str(sizing.quantity.value) == expected["quantity"]
        assert sizing.quantity.unit is QuantityUnit.SHARES
        assert sizing.rounding is rounding
        exposure = sizing.exposure
    else:
        assert inputs["function"] == "exposure"
        base = str(inputs["base"])
        exposure = MODULE.exposure(
            spec.quantity(str(inputs["quantity"])),
            price,
            spec,
            base=builtin_currency(base),
            fx=_fx(inputs, spec, base),
            rounding=rounding,
        )
    assert str(exposure.amount) == expected["exposure"]
    assert exposure.currency.code == expected["exposure_currency"]


# --------------------------------------------------------------------------- exposure


def test_exposure_without_conversion_is_exact() -> None:
    spec = inr_spec()
    value = MODULE.exposure(
        spec.quantity(426), spec.price("2345.65"), spec, base=INR, fx=None, rounding=Rounding.DOWN
    )
    assert str(value.amount) == "999246.90"
    assert value.currency is INR
    notional = MODULE.order_notional(
        spec.quantity(3), spec.price("2345.65"), spec, base=INR, fx=None, rounding=Rounding.DOWN
    )
    assert str(notional.amount) == "7036.95"
    multiplied = inr_spec(multiplier=Decimal(10))
    assert (
        str(
            MODULE.exposure(
                multiplied.quantity(2),
                multiplied.price("1.5"),
                multiplied,
                base=INR,
                fx=None,
                rounding=Rounding.DOWN,
            ).amount
        )
        == "30.0"
    )


def test_foreign_currency_needs_the_right_fx_rate() -> None:
    spec = usd_spec()
    args = (spec.quantity(79), spec.price("150.25"), spec)
    with pytest.raises(DomainValidationError) as info:
        MODULE.exposure(*args, base=INR, fx=None, rounding=Rounding.HALF_EVEN)
    assert reason(info) == "missing_fx"
    inr_usd = USD_INR.invert(rounding=Rounding.HALF_EVEN)
    with pytest.raises(CurrencyMismatchError):
        MODULE.exposure(*args, base=INR, fx=inr_usd, rounding=Rounding.HALF_EVEN)
    with pytest.raises(DomainValidationError) as info:
        MODULE.exposure(*args, base=USD, fx=USD_INR, rounding=Rounding.HALF_EVEN)
    assert reason(info) == "unexpected_fx"
    with pytest.raises(DomainValidationError) as info:
        MODULE.exposure(*args, base=INR, fx=Decimal("83"), rounding=Rounding.HALF_EVEN)  # type: ignore[arg-type]
    assert reason(info) == "not_fx_rate"
    with pytest.raises(DomainValidationError) as info:
        MODULE.exposure(*args, base="INR", fx=None, rounding=Rounding.HALF_EVEN)  # type: ignore[arg-type]
    assert reason(info) == "not_currency"
    with pytest.raises(DomainValidationError) as info:
        MODULE.quantity_for_exposure(Money(1000, INR), spec.price("150.25"), spec, fx=None)
    assert reason(info) == "missing_fx"


@pytest.mark.parametrize(
    ("quantity", "price", "why"),
    [
        (
            Quantity(1, QuantityUnit.CONTRACTS),
            Price("1", INR, PriceConvention.PER_UNIT),
            "unit_mismatch",
        ),
        (Decimal(1), Price("1", INR, PriceConvention.PER_UNIT), "unit_mismatch"),
        (Quantity(1, QuantityUnit.SHARES), Decimal(1), "not_price"),
        (
            Quantity(1, QuantityUnit.SHARES),
            Price("1", USD, PriceConvention.PER_UNIT),
            "price_mismatch",
        ),
        (
            Quantity(1, QuantityUnit.SHARES),
            Price("1", INR, PriceConvention.INDEX_POINTS),
            "price_mismatch",
        ),
    ],
)
def test_exposure_checks_its_inputs(quantity: object, price: object, why: str) -> None:
    with pytest.raises(DomainValidationError) as info:
        MODULE.exposure(quantity, price, inr_spec(), base=INR, fx=None, rounding=Rounding.DOWN)  # type: ignore[arg-type]
    assert reason(info) == why
    with pytest.raises(DomainValidationError) as info:
        MODULE.exposure(quantity, price, None, base=INR, fx=None, rounding=Rounding.DOWN)  # type: ignore[arg-type]
    assert reason(info) == "not_contract_spec"


# --------------------------------------------------------------------------- sizing


def test_sizing_defaults_to_toward_zero_and_records_the_mode() -> None:
    spec = inr_spec()
    sizing = MODULE.quantity_for_exposure(
        Money(1_000_000, INR), spec.price("2345.65"), spec, fx=None
    )
    assert isinstance(sizing, Sizing)
    assert sizing.rounding is Rounding.DOWN
    assert str(sizing.quantity.value) == "426"


def test_sizing_exact_and_zero_targets() -> None:
    spec = inr_spec()
    exact = MODULE.quantity_for_exposure(
        Money("4691.30", INR), spec.price("2345.65"), spec, fx=None
    )
    assert str(exact.quantity.value) == "2"
    zero = MODULE.quantity_for_exposure(Money(0, INR), spec.price("2345.65"), spec, fx=None)
    assert zero.quantity.is_zero()
    small = MODULE.quantity_for_exposure(Money(100, INR), spec.price("2345.65"), spec, fx=None)
    assert small.quantity.is_zero()


def test_sizing_rejects_bad_inputs() -> None:
    spec = inr_spec()
    with pytest.raises(DomainValidationError) as info:
        MODULE.quantity_for_exposure(Decimal(1000), spec.price(1), spec, fx=None)  # type: ignore[arg-type]
    assert reason(info) == "not_money"
    with pytest.raises(DomainValidationError) as info:
        MODULE.quantity_for_exposure(Money(1000, INR), spec.price(0), spec, fx=None)
    assert reason(info) == "not_positive"
    with pytest.raises(DomainValidationError) as info:
        MODULE.quantity_for_exposure(Money(1000, INR), spec.price(-5), spec, fx=None)
    assert reason(info) == "not_positive"
    with pytest.raises(DomainValidationError) as info:
        MODULE.quantity_for_exposure(Money(1000, INR), spec.price(1), "spec", fx=None)  # type: ignore[arg-type]
    assert reason(info) == "not_contract_spec"
    bad: object = "ROUND_DOWN"
    with pytest.raises(DomainValidationError) as info:
        MODULE.quantity_for_exposure(Money(1000, INR), spec.price(1), spec, fx=None, rounding=bad)  # type: ignore[arg-type]
    assert reason(info) == "invalid_rounding"


# --------------------------------------------------------------------------- validation


def test_check_quantity() -> None:
    spec = inr_spec(lot_size=Decimal(5))
    MODULE.check_quantity(spec.quantity(10), spec)
    for value, why in (("0", "not_positive"), ("-5", "not_positive"), ("7", "not_whole_lots")):
        with pytest.raises(DomainValidationError) as info:
            MODULE.check_quantity(spec.quantity(value), spec)
        assert reason(info) == why
    with pytest.raises(DomainValidationError) as info:
        MODULE.check_quantity(Quantity(5, QuantityUnit.UNITS), spec)
    assert reason(info) == "unit_mismatch"
    with pytest.raises(DomainValidationError) as info:
        MODULE.check_quantity(spec.quantity(5), None)  # type: ignore[arg-type]
    assert reason(info) == "not_contract_spec"


def test_check_price_uses_the_tick_table() -> None:
    spec = inr_spec()  # 0.01 below 15, 0.05 from 15
    MODULE.check_price(spec.price("14.99"), spec)
    MODULE.check_price(spec.price("2345.65"), spec)
    for value, why in (
        ("15.01", "off_tick"),
        ("2345.66", "off_tick"),
        ("0", "not_positive"),
        ("-1", "not_positive"),
    ):
        with pytest.raises(DomainValidationError) as info:
            MODULE.check_price(spec.price(value), spec)
        assert reason(info) == why
    with pytest.raises(DomainValidationError) as info:
        MODULE.check_price(Price(1, USD, PriceConvention.PER_UNIT), spec)
    assert reason(info) == "price_mismatch"
    with pytest.raises(DomainValidationError) as info:
        MODULE.check_price(Decimal(1), spec)  # type: ignore[arg-type]
    assert reason(info) == "not_price"
    with pytest.raises(DomainValidationError) as info:
        MODULE.check_price(spec.price(1), None)  # type: ignore[arg-type]
    assert reason(info) == "not_contract_spec"


# --------------------------------------------------------------------------- short sales


def test_short_sales_need_known_borrow() -> None:
    spec = inr_spec()
    assert MODULE.may_short(spec, borrow_available=True)
    assert not MODULE.may_short(spec, borrow_available=False)
    assert not MODULE.may_short(spec, borrow_available=None)
    with pytest.raises(DomainValidationError) as info:
        MODULE.may_short(spec, borrow_available=1)  # type: ignore[arg-type]
    assert reason(info) == "not_bool"
    with pytest.raises(DomainValidationError):
        MODULE.may_short(None, borrow_available=True)  # type: ignore[arg-type]


# --------------------------------------------------------------------------- round_fraction


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        # By hand: HALF_EVEN, HALF_UP, HALF_DOWN, UP, DOWN, CEILING, FLOOR, ZERO_FIVE_UP
        (Fraction(5, 2), (2, 3, 2, 3, 2, 3, 2, 2)),
        (Fraction(7, 2), (4, 4, 3, 4, 3, 4, 3, 3)),
        (Fraction(-5, 2), (-2, -3, -2, -3, -2, -2, -3, -2)),
        (Fraction(13, 5), (3, 3, 3, 3, 2, 3, 2, 2)),
        (Fraction(51, 10), (5, 5, 5, 6, 5, 6, 5, 6)),
        (Fraction(1, 3), (0, 0, 0, 1, 0, 1, 0, 1)),
        (Fraction(-1, 3), (0, 0, 0, -1, 0, 0, -1, -1)),
        (Fraction(4), (4, 4, 4, 4, 4, 4, 4, 4)),
    ],
)
def test_round_fraction_by_hand(value: Fraction, expected: tuple[int, ...]) -> None:
    modes = (
        Rounding.HALF_EVEN,
        Rounding.HALF_UP,
        Rounding.HALF_DOWN,
        Rounding.UP,
        Rounding.DOWN,
        Rounding.CEILING,
        Rounding.FLOOR,
        Rounding.ZERO_FIVE_UP,
    )
    assert tuple(round_fraction(value, mode) for mode in modes) == expected
