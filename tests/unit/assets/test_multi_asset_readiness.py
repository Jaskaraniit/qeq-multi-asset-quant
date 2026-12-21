"""Multi-asset readiness suite (P1-I10; AC-P1-12, FR-PLAT-006, ADR-0017).

Each synthetic specification (an equity, an index future, a spot FX pair, a European
option and a fractional digital asset) must construct, serialize byte for byte as its
hand-written golden case, round-trip, and yield correctly typed ``Quantity`` and
``Price`` values. The suite fails if any kind of contract cannot be represented.
"""

from __future__ import annotations

import hashlib
from datetime import date
from decimal import Decimal

import pytest
import synthetic_specs
from loader import GoldenCase, load_cases

from qeq.assets.base import ContractSpec, ExposureBasis, SettlementType, register_contract_types
from qeq.core.money import INR, QEQT, USD
from qeq.core.quantity import Price, PriceConvention, Quantity, QuantityUnit
from qeq.core.serialization import SchemaRegistry

# The assets area also holds the P1-I11 sizing cases; the readiness cases name a fixture.
CASES = [case for case in load_cases("assets") if "fixture" in case.inputs]
BY_FIXTURE = {str(case.inputs["fixture"]): case for case in CASES}


def registry() -> SchemaRegistry:
    reg = SchemaRegistry()
    register_contract_types(reg)
    return reg


def test_every_synthetic_spec_has_a_golden_case() -> None:
    assert set(BY_FIXTURE) == set(synthetic_specs.ALL)
    assert len(CASES) == 5


@pytest.mark.parametrize("case", CASES, ids=[case.id for case in CASES])
def test_spec_serializes_as_its_golden_case(case: GoldenCase) -> None:
    spec = synthetic_specs.ALL[str(case.inputs["fixture"])]()
    produced = registry().encode("qeq.assets.contract_spec", 1, spec).to_bytes()
    expected = case.expected["canonical_utf8"]
    assert isinstance(expected, str)
    assert produced == expected.encode("utf-8")
    assert hashlib.sha256(produced).hexdigest() == case.expected["sha256"]
    decoded = registry().decode(produced)
    assert decoded == spec
    assert registry().encode("qeq.assets.contract_spec", 1, decoded).to_bytes() == produced


# (fixture, quantity text, unit, price text, currency, convention, tick at that price)
READINESS = [
    ("equity", "25", QuantityUnit.SHARES, "2345.65", INR, PriceConvention.PER_UNIT, "0.05"),
    (
        "index_future",
        "-3",
        QuantityUnit.CONTRACTS,
        "22150.50",
        INR,
        PriceConvention.INDEX_POINTS,
        "0.05",
    ),
    (
        "fx_pair",
        "250000",
        QuantityUnit.BASE_CURRENCY,
        "83.2145",
        INR,
        PriceConvention.QUOTE_PER_BASE,
        "0.0001",
    ),
    (
        "european_option",
        "10",
        QuantityUnit.CONTRACTS,
        "2.35",
        USD,
        PriceConvention.PREMIUM_PER_UNDERLYING_UNIT,
        "0.01",
    ),
    (
        "fractional_digital_asset",
        "0.00012345",
        QuantityUnit.ASSET_UNITS,
        "64250.12",
        USD,
        PriceConvention.PER_UNIT,
        "0.01",
    ),
]


@pytest.mark.parametrize(
    ("fixture", "qty", "unit", "px", "currency", "convention", "tick"),
    READINESS,
    ids=[row[0] for row in READINESS],
)
def test_spec_yields_typed_quantities_and_prices(
    fixture: str,
    qty: str,
    unit: QuantityUnit,
    px: str,
    currency: object,
    convention: PriceConvention,
    tick: str,
) -> None:
    spec = synthetic_specs.ALL[fixture]()
    quantity = spec.quantity(qty)
    price = spec.price(px)
    assert isinstance(quantity, Quantity)
    assert (quantity.value, quantity.unit) == (Decimal(qty), unit)
    assert isinstance(price, Price)
    assert (price.value, price.currency, price.convention) == (Decimal(px), currency, convention)
    assert spec.tick_for(price) == Decimal(tick)
    with pytest.raises(TypeError):
        price * quantity  # type: ignore[operator]  # valuation needs the asset-class module


def test_each_kind_keeps_its_own_parameters() -> None:
    future = synthetic_specs.index_future()
    assert (future.multiplier, future.settlement.type) == (
        Decimal(50),
        SettlementType.DAILY_VARIATION_MARGIN,
    )
    assert future.expiry == date(2026, 3, 26)
    assert future.margin_model_id == "span.synthetic"
    assert not future.is_effective_on(date(2026, 3, 27))
    fx = synthetic_specs.fx_pair()
    assert (fx.lot_size, fx.exposure_basis) == (Decimal(1000), ExposureBasis.BASE_NOTIONAL)
    option = synthetic_specs.european_option()
    assert option.strike == Price("150", USD, PriceConvention.PER_UNIT)
    assert option.exposure_basis is ExposureBasis.DELTA_ADJUSTED_NOTIONAL
    coin = synthetic_specs.fractional_digital_asset()
    assert coin.fractional
    assert str(coin.quantity_increment) == "1E-8"
    assert coin.settlement.currency is QEQT
    assert coin.quote_currency is USD


@pytest.mark.parametrize("make", list(synthetic_specs.ALL.values()), ids=list(synthetic_specs.ALL))
def test_specs_are_immutable_and_effective_from_2026(make: object) -> None:
    assert callable(make)
    spec = make()
    assert isinstance(spec, ContractSpec)
    assert spec.is_effective_on(date(2026, 1, 1))
    assert not spec.is_effective_on(date(2025, 12, 31))
    with pytest.raises(AttributeError):
        spec.multiplier = Decimal(2)  # type: ignore[misc]
