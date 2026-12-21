"""Synthetic contract specifications for tests only (P1-I10; AC-P1-12, FR-PLAT-006).

Five invented contracts, one per kind the core types must represent: a cash equity, an
index future, a spot FX pair, a European option and a fractional digital asset. The
numbers are made up and stand for no real instrument. They prove the asset-agnostic
types can hold each kind of contract; the asset-class modules themselves arrive later
(P1-I11 for equities and ETFs; P11 and P12 for the rest).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from qeq.assets.base import (
    ContractSpec,
    ExerciseStyle,
    ExposureBasis,
    OptionRight,
    SettlementSpec,
    SettlementType,
    TickBand,
    TickTable,
)
from qeq.core.money import INR, QEQT, USD
from qeq.core.quantity import Price, PriceConvention, QuantityUnit

FROM = date(2026, 1, 1)


def equity() -> ContractSpec:
    """Cash equity in INR: whole shares, a two-band tick table, T+1 cash settlement."""
    return ContractSpec(
        quantity_unit=QuantityUnit.SHARES,
        quantity_increment=Decimal(1),
        lot_size=Decimal(1),
        fractional=False,
        multiplier=Decimal(1),
        price_convention=PriceConvention.PER_UNIT,
        tick_table=TickTable(
            (TickBand(None, Decimal("0.01")), TickBand(Decimal(15), Decimal("0.05")))
        ),
        quote_currency=INR,
        settlement=SettlementSpec(SettlementType.CASH, 1, INR),
        exposure_basis=ExposureBasis.MARKET_VALUE,
        effective_from=FROM,
    )


def index_future() -> ContractSpec:
    """Index future: contracts of 50 x index points, daily variation margin, an expiry."""
    return ContractSpec(
        quantity_unit=QuantityUnit.CONTRACTS,
        quantity_increment=Decimal(1),
        lot_size=Decimal(1),
        fractional=False,
        multiplier=Decimal(50),
        price_convention=PriceConvention.INDEX_POINTS,
        tick_table=TickTable.single("0.05"),
        quote_currency=INR,
        settlement=SettlementSpec(SettlementType.DAILY_VARIATION_MARGIN, 1, INR),
        exposure_basis=ExposureBasis.NOTIONAL,
        effective_from=FROM,
        effective_to=date(2026, 3, 27),
        margin_model_id="span.synthetic",
        expiry=date(2026, 3, 26),
    )


def fx_pair() -> ContractSpec:
    """Spot USD/INR: quantity in base-currency units (lots of 1000), T+2 physical."""
    return ContractSpec(
        quantity_unit=QuantityUnit.BASE_CURRENCY,
        quantity_increment=Decimal(1),
        lot_size=Decimal(1000),
        fractional=False,
        multiplier=Decimal(1),
        price_convention=PriceConvention.QUOTE_PER_BASE,
        tick_table=TickTable.single("0.0001"),
        quote_currency=INR,
        settlement=SettlementSpec(SettlementType.PHYSICAL, 2, INR),
        exposure_basis=ExposureBasis.BASE_NOTIONAL,
        effective_from=FROM,
    )


def european_option() -> ContractSpec:
    """European call in USD on 100 units, premium per underlying unit, cash-settled."""
    return ContractSpec(
        quantity_unit=QuantityUnit.CONTRACTS,
        quantity_increment=Decimal(1),
        lot_size=Decimal(1),
        fractional=False,
        multiplier=Decimal(100),
        price_convention=PriceConvention.PREMIUM_PER_UNDERLYING_UNIT,
        tick_table=TickTable(
            (TickBand(None, Decimal("0.01")), TickBand(Decimal(3), Decimal("0.05")))
        ),
        quote_currency=USD,
        settlement=SettlementSpec(SettlementType.CASH, 1, USD),
        exposure_basis=ExposureBasis.DELTA_ADJUSTED_NOTIONAL,
        effective_from=FROM,
        effective_to=date(2026, 6, 20),
        expiry=date(2026, 6, 19),
        exercise_style=ExerciseStyle.EUROPEAN,
        option_right=OptionRight.CALL,
        strike=Price("150", USD, PriceConvention.PER_UNIT),
    )


def fractional_digital_asset() -> ContractSpec:
    """A digital asset traded in steps of 0.00000001 units, quoted in USD, delivered at once."""
    return ContractSpec(
        quantity_unit=QuantityUnit.ASSET_UNITS,
        quantity_increment=Decimal("0.00000001"),
        lot_size=Decimal("0.00000001"),
        fractional=True,
        multiplier=Decimal(1),
        price_convention=PriceConvention.PER_UNIT,
        tick_table=TickTable.single("0.01"),
        quote_currency=USD,
        settlement=SettlementSpec(SettlementType.PHYSICAL, 0, QEQT),
        exposure_basis=ExposureBasis.MARKET_VALUE,
        effective_from=FROM,
    )


ALL = {
    "equity": equity,
    "index_future": index_future,
    "fx_pair": fx_pair,
    "european_option": european_option,
    "fractional_digital_asset": fractional_digital_asset,
}
