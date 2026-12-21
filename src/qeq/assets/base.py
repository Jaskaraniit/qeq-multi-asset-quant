"""Asset-agnostic contract specifications and asset-class protocols (P1-I10).

SYSTEM_ARCHITECTURE §8.1 and ADR-0017: every class-specific parameter is *data* in a
:class:`ContractSpec`, so the kernel never assumes shares, a price x quantity valuation,
a single currency or immediate settlement. There are no defaults for units,
conventions or currencies: a specification states all of them.

Decision P1-D12 (decided under the owner's delegation) splits the asset-class module
interface into small protocols. Phase 1 defines only :class:`ExposureModel`,
:class:`ContractValidation` and :class:`ShortSaleRule`; ``LedgerPosting``,
``LifecycleEvents``, ``MarginModel`` and ``RiskFactorModel`` are defined by the phases
that need them. A :class:`ContractSpec` keeps only a margin-model *identifier*.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Final, Protocol

from qeq.core.errors import DomainValidationError
from qeq.core.money import Currency, CurrencyKind, FxRate, Money, Rounding, _to_decimal
from qeq.core.quantity import Price, PriceConvention, Quantity, QuantityUnit
from qeq.core.serialization import Reader, SchemaRegistry

__all__ = [
    "CONTRACT_SPEC_SCHEMA",
    "ContractSpec",
    "ContractValidation",
    "ExerciseStyle",
    "ExposureBasis",
    "ExposureModel",
    "OptionRight",
    "SettlementSpec",
    "SettlementType",
    "ShortSaleRule",
    "Sizing",
    "TickBand",
    "TickTable",
    "contract_spec_data",
    "contract_spec_from",
    "is_multiple_of",
    "register_contract_types",
]

_MODEL_ID: Final = re.compile(r"[a-z][a-z0-9_.-]{0,63}", re.ASCII)
_MAX_CYCLE_DAYS: Final = 30


def _fail(path: str, message: str, reason: str) -> DomainValidationError:
    return DomainValidationError(path, message, details={"reason": reason})


def _positive(value: object, path: str) -> Decimal:
    number = _to_decimal(value, path)
    if number <= 0:
        raise _fail(path, "must be greater than zero", "not_positive")
    return number


def _scaled(value: Decimal) -> tuple[int, int]:
    """``(coefficient, exponent)`` of a finite Decimal, with the sign in the coefficient."""
    sign, digits, exponent = value.as_tuple()
    coefficient = int("".join(map(str, digits)))
    return (-coefficient if sign else coefficient), int(exponent)


def is_multiple_of(value: Decimal, step: Decimal) -> bool:
    """``True`` if ``value`` is an exact integer multiple of ``step`` (``step > 0``).

    Integer arithmetic on the coefficients, so no decimal context is involved.
    """
    v, ve = _scaled(value)
    s, se = _scaled(step)
    exponent = min(ve, se)
    remainder: int = (v * 10 ** (ve - exponent)) % (s * 10 ** (se - exponent))
    return remainder == 0


class SettlementType(StrEnum):
    """How a position settles (SYSTEM_ARCHITECTURE §8.1)."""

    CASH = "cash"
    PHYSICAL = "physical"
    DAILY_VARIATION_MARGIN = "daily_variation_margin"


class ExposureBasis(StrEnum):
    """What an asset-class module reports as exposure (SYSTEM_ARCHITECTURE §8.1)."""

    MARKET_VALUE = "market_value"
    NOTIONAL = "notional"
    DELTA_ADJUSTED_NOTIONAL = "delta_adjusted_notional"
    BASE_NOTIONAL = "base_notional"
    MARKET_VALUE_WITH_ACCRUED = "market_value_with_accrued"


class ExerciseStyle(StrEnum):
    EUROPEAN = "european"
    AMERICAN = "american"


class OptionRight(StrEnum):
    CALL = "call"
    PUT = "put"


@dataclass(frozen=True, slots=True)
class TickBand:
    """Prices from ``lower`` upward (up to the next band) move in steps of ``tick``.

    ``lower`` is ``None`` only for the first band, which covers every lower price.
    """

    lower: Decimal | None
    tick: Decimal

    def __post_init__(self) -> None:
        if self.lower is not None:
            object.__setattr__(self, "lower", _to_decimal(self.lower, "tick_band.lower"))
        object.__setattr__(self, "tick", _positive(self.tick, "tick_band.tick"))


@dataclass(frozen=True, slots=True)
class TickTable:
    """The tick-size rule of a contract: one band (a single tick) or an ordered table.

    The first band has ``lower=None``; each later band has a ``lower`` strictly above
    the previous one. Every price therefore falls in exactly one band.
    """

    bands: tuple[TickBand, ...]

    def __post_init__(self) -> None:
        bands: object = self.bands
        if not isinstance(bands, tuple) or not bands:
            raise _fail(
                "tick_table.bands", "a tick table is a non-empty tuple of bands", "empty_tick_table"
            )
        previous: Decimal | None = None
        for index, band in enumerate(bands):
            path = f"tick_table.bands[{index}]"
            if not isinstance(band, TickBand):
                raise _fail(path, "every band is a TickBand", "not_tick_band")
            if index == 0:
                if band.lower is not None:
                    raise _fail(
                        path,
                        "the first band has lower=None (it covers all lower prices)",
                        "first_band_bounded",
                    )
                continue
            if band.lower is None:
                raise _fail(path, "only the first band has lower=None", "unbounded_band")
            if previous is not None and band.lower <= previous:
                raise _fail(
                    path, "band lower bounds must increase strictly", "tick_table_unordered"
                )
            previous = band.lower

    @classmethod
    def single(cls, tick: Decimal | int | str) -> TickTable:
        """A table with one tick size for every price."""
        return cls((TickBand(None, _to_decimal(tick, "tick_band.tick")),))

    def tick_for(self, price: Decimal) -> Decimal:
        """The tick size that applies at ``price``."""
        tick = self.bands[0].tick
        for band in self.bands[1:]:
            # Every band after the first has a lower bound (checked in __post_init__).
            if band.lower is not None and price >= band.lower:
                tick = band.tick
        return tick


@dataclass(frozen=True, slots=True)
class SettlementSpec:
    """Settlement type, cycle in business days (T+n) and settlement currency."""

    type: SettlementType
    cycle_days: int
    currency: Currency

    def __post_init__(self) -> None:
        if not isinstance(self.type, SettlementType):
            raise _fail(
                "settlement.type", "type is a SettlementType member", "invalid_settlement_type"
            )
        cycle: object = self.cycle_days
        if type(cycle) is not int or not 0 <= cycle <= _MAX_CYCLE_DAYS:
            raise _fail(
                "settlement.cycle_days",
                f"cycle_days is an int from 0 to {_MAX_CYCLE_DAYS}",
                "invalid_cycle",
            )
        currency: object = self.currency
        if not isinstance(currency, Currency):
            raise _fail("settlement.currency", "a settlement currency is required", "not_currency")


@dataclass(frozen=True, slots=True)
class ContractSpec:
    """Every class-specific contract parameter, as data (SYSTEM_ARCHITECTURE §8.1).

    Versioned by ``effective_from`` (inclusive) and ``effective_to`` (exclusive, or
    ``None`` for open-ended). Option attributes (``exercise_style``, ``option_right``,
    ``strike``) are given together or not at all; ``expiry`` may stand alone (futures).
    """

    quantity_unit: QuantityUnit
    quantity_increment: Decimal
    lot_size: Decimal
    fractional: bool
    multiplier: Decimal
    price_convention: PriceConvention
    tick_table: TickTable
    quote_currency: Currency
    settlement: SettlementSpec
    exposure_basis: ExposureBasis
    effective_from: date
    effective_to: date | None = None
    margin_model_id: str | None = None
    expiry: date | None = None
    exercise_style: ExerciseStyle | None = None
    option_right: OptionRight | None = None
    strike: Price | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.quantity_unit, QuantityUnit):
            raise _fail(
                "spec.quantity_unit", "quantity_unit is a QuantityUnit member", "invalid_unit"
            )
        increment = _positive(self.quantity_increment, "spec.quantity_increment")
        lot = _positive(self.lot_size, "spec.lot_size")
        fractional: object = self.fractional
        if type(fractional) is not bool:
            raise _fail("spec.fractional", "fractional is a bool", "not_bool")
        if not fractional and not is_multiple_of(increment, Decimal(1)):
            raise _fail(
                "spec.quantity_increment",
                "a non-fractional contract has a whole-number increment",
                "fractional_increment",
            )
        if not is_multiple_of(lot, increment):
            raise _fail(
                "spec.lot_size",
                "the lot size is a multiple of the quantity increment",
                "lot_not_multiple",
            )
        object.__setattr__(self, "quantity_increment", increment)
        object.__setattr__(self, "lot_size", lot)
        object.__setattr__(self, "multiplier", _positive(self.multiplier, "spec.multiplier"))
        if not isinstance(self.price_convention, PriceConvention):
            raise _fail(
                "spec.price_convention",
                "price_convention is a PriceConvention member",
                "invalid_convention",
            )
        if not isinstance(self.tick_table, TickTable):
            raise _fail("spec.tick_table", "tick_table is a TickTable", "not_tick_table")
        if not isinstance(self.quote_currency, Currency):
            raise _fail("spec.quote_currency", "quote_currency is a Currency", "not_currency")
        if not isinstance(self.settlement, SettlementSpec):
            raise _fail("spec.settlement", "settlement is a SettlementSpec", "not_settlement")
        if not isinstance(self.exposure_basis, ExposureBasis):
            raise _fail(
                "spec.exposure_basis",
                "exposure_basis is an ExposureBasis member",
                "invalid_exposure_basis",
            )
        for name in ("effective_from", "effective_to", "expiry"):
            value: object = getattr(self, name)
            optional = name != "effective_from"
            if (value is None and optional) or (type(value) is date):
                continue
            raise _fail(
                f"spec.{name}", f"{name} is a date" + (" or None" if optional else ""), "not_date"
            )
        if self.effective_to is not None and self.effective_to <= self.effective_from:
            raise _fail(
                "spec.effective_to", "effective_to is after effective_from", "invalid_validity"
            )
        model: object = self.margin_model_id
        if model is not None and (not isinstance(model, str) or not _MODEL_ID.fullmatch(model)):
            raise _fail(
                "spec.margin_model_id",
                "a margin-model id is 1-64 characters: a lowercase letter, then a-z, 0-9, _ . -",
                "invalid_margin_model_id",
            )
        option = (self.exercise_style, self.option_right, self.strike)
        if any(part is not None for part in option) and any(part is None for part in option):
            raise _fail(
                "spec.strike",
                "exercise_style, option_right and strike come together",
                "partial_option",
            )
        if self.exercise_style is not None:
            if not isinstance(self.exercise_style, ExerciseStyle):
                raise _fail(
                    "spec.exercise_style",
                    "exercise_style is an ExerciseStyle member",
                    "invalid_exercise_style",
                )
            if not isinstance(self.option_right, OptionRight):
                raise _fail(
                    "spec.option_right",
                    "option_right is an OptionRight member",
                    "invalid_option_right",
                )
            if not isinstance(self.strike, Price):
                raise _fail("spec.strike", "strike is a Price", "not_price")
            if self.expiry is None:
                raise _fail("spec.expiry", "an option has an expiry", "missing_expiry")

    def quantity(self, value: Decimal | int | str) -> Quantity:
        """A :class:`Quantity` in this contract's unit. Increments are checked by
        :class:`ContractValidation`, not here."""
        return Quantity(value, self.quantity_unit)

    def price(self, value: Decimal | int | str) -> Price:
        """A :class:`Price` in this contract's quote currency and convention."""
        return Price(value, self.quote_currency, self.price_convention)

    def tick_for(self, price: Price) -> Decimal:
        """The tick size at ``price`` (which must use this contract's currency and convention)."""
        if price.currency != self.quote_currency or price.convention is not self.price_convention:
            raise _fail(
                "price",
                "the price does not use this contract's currency and convention",
                "price_mismatch",
            )
        return self.tick_table.tick_for(price.value)

    def is_effective_on(self, day: date) -> bool:
        """``True`` if this version of the specification applies on ``day``."""
        return self.effective_from <= day and (self.effective_to is None or day < self.effective_to)


# --------------------------------------------------------------------------- protocols (P1-D12)


@dataclass(frozen=True, slots=True)
class Sizing:
    """The result of :meth:`ExposureModel.quantity_for_exposure` (P1-I11).

    ``quantity`` is a whole number of lots; ``rounding`` is the mode used to reach it
    (recorded, as the task breakdown for P1-I11 requires); ``exposure`` is the exact
    exposure of ``quantity`` in the contract's quote currency (not converted, so not
    rounded).
    """

    quantity: Quantity
    rounding: Rounding
    exposure: Money


class ExposureModel(Protocol):
    """Exposure, sizing and notional of one asset class (SYSTEM_ARCHITECTURE §8.1).

    ``fx`` converts the contract's quote currency into ``base``: it is required when
    they differ and must be ``None`` when they are equal. ``rounding`` is the explicit
    rounding of that conversion (ADR-0020); it is unused when no conversion happens.
    """

    def exposure(
        self,
        quantity: Quantity,
        price: Price,
        spec: ContractSpec,
        *,
        base: Currency,
        fx: FxRate | None,
        rounding: Rounding,
    ) -> Money:
        """The exposure of a position, in ``base``, on the spec's exposure basis."""
        ...

    def quantity_for_exposure(
        self,
        target: Money,
        price: Price,
        spec: ContractSpec,
        *,
        fx: FxRate | None,
        rounding: Rounding = Rounding.DOWN,
    ) -> Sizing:
        """The quantity whose exposure is closest to ``target`` in whole lots, rounded
        with ``rounding`` (default: toward zero, PORT §8)."""
        ...

    def order_notional(
        self,
        quantity: Quantity,
        price: Price,
        spec: ContractSpec,
        *,
        base: Currency,
        fx: FxRate | None,
        rounding: Rounding,
    ) -> Money:
        """The notional of an order, in ``base``, for pre-trade checks."""
        ...


class ContractValidation(Protocol):
    """Order and quantity checks against a :class:`ContractSpec`."""

    def check_quantity(self, quantity: Quantity, spec: ContractSpec) -> None:
        """Raise ``DomainValidationError`` if the quantity breaks the spec."""
        ...

    def check_price(self, price: Price, spec: ContractSpec) -> None:
        """Raise ``DomainValidationError`` if the price is off the tick grid or mismatched."""
        ...


class ShortSaleRule(Protocol):
    """Whether a short sale is allowed. Unknown borrow availability means "no"."""

    def may_short(self, spec: ContractSpec, *, borrow_available: bool | None) -> bool: ...


# --------------------------------------------------------------------------- serialization

CONTRACT_SPEC_SCHEMA: Final = "qeq.assets.contract_spec"


def _currency_data(currency: Currency) -> dict[str, object]:
    return {"code": currency.code, "kind": currency.kind, "precision": currency.precision}


def _currency_from(reader: Reader) -> Currency:
    fields = reader.fields("code", "kind", "precision")
    return Currency(
        fields["code"].as_str(), fields["kind"].as_enum(CurrencyKind), fields["precision"].as_int()
    )


def contract_spec_data(spec: ContractSpec) -> dict[str, object]:
    """The ``data`` of a ``qeq.assets.contract_spec`` v1 envelope."""
    strike = spec.strike
    return {
        "effective_from": spec.effective_from,
        "effective_to": spec.effective_to,
        "exercise_style": spec.exercise_style,
        "expiry": spec.expiry,
        "exposure_basis": spec.exposure_basis,
        "fractional": spec.fractional,
        "lot_size": spec.lot_size,
        "margin_model_id": spec.margin_model_id,
        "multiplier": spec.multiplier,
        "option_right": spec.option_right,
        "price_convention": spec.price_convention,
        "quantity_increment": spec.quantity_increment,
        "quantity_unit": spec.quantity_unit,
        "quote_currency": _currency_data(spec.quote_currency),
        "settlement": {
            "currency": _currency_data(spec.settlement.currency),
            "cycle_days": spec.settlement.cycle_days,
            "type": spec.settlement.type,
        },
        "strike": None
        if strike is None
        else {
            "convention": strike.convention,
            "currency": _currency_data(strike.currency),
            "value": strike.value,
        },
        "tick_table": [{"lower": band.lower, "tick": band.tick} for band in spec.tick_table.bands],
    }


def _optional[T](reader: Reader, read: Callable[[Reader], T]) -> T | None:
    return None if reader.is_null() else read(reader)


def contract_spec_from(reader: Reader) -> ContractSpec:
    """Decode the ``data`` of a ``qeq.assets.contract_spec`` v1 envelope."""
    f = reader.fields(
        "effective_from",
        "effective_to",
        "exercise_style",
        "expiry",
        "exposure_basis",
        "fractional",
        "lot_size",
        "margin_model_id",
        "multiplier",
        "option_right",
        "price_convention",
        "quantity_increment",
        "quantity_unit",
        "quote_currency",
        "settlement",
        "strike",
        "tick_table",
    )
    settlement = f["settlement"].fields("currency", "cycle_days", "type")

    def strike(r: Reader) -> Price:
        s = r.fields("convention", "currency", "value")
        return Price(
            s["value"].as_decimal(),
            _currency_from(s["currency"]),
            s["convention"].as_enum(PriceConvention),
        )

    def band(r: Reader) -> TickBand:
        b = r.fields("lower", "tick")
        return TickBand(_optional(b["lower"], Reader.as_decimal), b["tick"].as_decimal())

    return ContractSpec(
        quantity_unit=f["quantity_unit"].as_enum(QuantityUnit),
        quantity_increment=f["quantity_increment"].as_decimal(),
        lot_size=f["lot_size"].as_decimal(),
        fractional=f["fractional"].as_bool(),
        multiplier=f["multiplier"].as_decimal(),
        price_convention=f["price_convention"].as_enum(PriceConvention),
        tick_table=TickTable(tuple(band(r) for r in f["tick_table"].as_list())),
        quote_currency=_currency_from(f["quote_currency"]),
        settlement=SettlementSpec(
            settlement["type"].as_enum(SettlementType),
            settlement["cycle_days"].as_int(),
            _currency_from(settlement["currency"]),
        ),
        exposure_basis=f["exposure_basis"].as_enum(ExposureBasis),
        effective_from=f["effective_from"].as_date(),
        effective_to=_optional(f["effective_to"], Reader.as_date),
        margin_model_id=_optional(f["margin_model_id"], Reader.as_str),
        expiry=_optional(f["expiry"], Reader.as_date),
        exercise_style=_optional(f["exercise_style"], lambda r: r.as_enum(ExerciseStyle)),
        option_right=_optional(f["option_right"], lambda r: r.as_enum(OptionRight)),
        strike=_optional(f["strike"], strike),
    )


def _encode_spec(obj: object) -> dict[str, object]:
    if not isinstance(obj, ContractSpec):
        raise _fail("value", "expected a ContractSpec", "wrong_type")
    return contract_spec_data(obj)


def register_contract_types(registry: SchemaRegistry) -> None:
    """Register ``qeq.assets.contract_spec`` (version 1)."""
    registry.register(CONTRACT_SPEC_SCHEMA, 1, _encode_spec, contract_spec_from)
