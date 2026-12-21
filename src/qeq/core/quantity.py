"""Quantities and prices with their units and conventions (P1-I09; SYSTEM_ARCHITECTURE §8.1).

Both follow the Decimal policy of :mod:`qeq.core.money` (P1-D04, ADR-0020): values are
exact ``Decimal`` (never ``float``), arithmetic is exact or raises, and rounding is one
explicit step with a required :class:`~qeq.core.money.Rounding`.

* :class:`Quantity` is a signed amount of one :class:`QuantityUnit` (shares, contracts,
  face amount, coins ...). Quantities of different units never mix.
* :class:`Price` is a value in a quote currency under a :class:`PriceConvention`.
  Prices of different currencies or conventions never mix. A price may be negative
  (spreads, and some futures have traded below zero).
* ``Price * Quantity`` raises ``TypeError``. Turning a price and a quantity into money
  needs the instrument's contract specification (multiplier, convention), which is
  P1-I11's valuation function, never an implicit product.

Rounding to a non-power-of-ten increment (a 0.05 tick, a lot of 100) belongs to the
contract specification's tick and lot tables (P1-I10); here only decimal places are
rounded.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from enum import StrEnum
from typing import Final, Self

from qeq.core.errors import CurrencyMismatchError, DomainValidationError
from qeq.core.money import (
    Currency,
    CurrencyKind,
    Rounding,
    _check_places,
    _check_rounding,
    _guard,
    _normalise,
    _round,
    _to_decimal,
    decimal_context,
)
from qeq.core.serialization import Reader, SchemaRegistry

# The private helpers imported above implement the P1-D04 Decimal policy once, in
# qeq.core.money; quantities and prices reuse them rather than restate the policy.

__all__ = [
    "PRICE_SCHEMA",
    "QUANTITY_SCHEMA",
    "Price",
    "PriceConvention",
    "Quantity",
    "QuantityUnit",
    "register_quantity_types",
]

QUANTITY_SCHEMA: Final = "qeq.core.quantity"
PRICE_SCHEMA: Final = "qeq.core.price"


def _fail(path: str, message: str, reason: str) -> DomainValidationError:
    return DomainValidationError(path, message, details={"reason": reason})


class QuantityUnit(StrEnum):
    """What a quantity counts (SYSTEM_ARCHITECTURE §8.1)."""

    SHARES = "shares"
    UNITS = "units"
    CONTRACTS = "contracts"
    BASE_CURRENCY = "base_currency"
    FACE_AMOUNT = "face_amount"
    ASSET_UNITS = "asset_units"


class PriceConvention(StrEnum):
    """How a price is quoted (SYSTEM_ARCHITECTURE §8.1)."""

    PER_UNIT = "per_unit"
    INDEX_POINTS = "index_points"
    PERCENT_OF_PAR = "percent_of_par"
    QUOTE_PER_BASE = "quote_per_base"
    PREMIUM_PER_UNDERLYING_UNIT = "premium_per_underlying_unit"


def _factor(value: object) -> Decimal | None:
    """The Decimal of an ``int`` or ``Decimal`` factor; ``None`` for anything else."""
    if isinstance(value, bool) or not isinstance(value, int | Decimal):
        return None
    return _to_decimal(value, "factor")


class _Exact:
    """Shared immutable plumbing for :class:`Quantity` and :class:`Price`."""

    __slots__ = ("_value",)
    _value: Decimal

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable; cannot set {name!r}")

    def __delattr__(self, name: str) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable; cannot delete {name!r}")

    @property
    def value(self) -> Decimal:
        return self._value

    def is_zero(self) -> bool:
        return self._value.is_zero()

    def __bool__(self) -> bool:
        raise TypeError(f"{type(self).__name__} has no truth value; use is_zero()")


class Quantity(_Exact):
    """A signed, exact amount of one :class:`QuantityUnit`. Immutable and hashable.

    Supported: ``+`` and ``-`` with the same unit, unary ``-``, ``abs()``, ``*`` by an
    ``int`` or ``Decimal`` (exact or an error), ordering within one unit, and
    :meth:`quantize`. Mixing units raises ``DomainValidationError`` (reason
    ``unit_mismatch``); ``==`` across units is ``False``. There is no ``float()``,
    ``__radd__`` (``sum()`` raises; use :meth:`total`), division or truth value.
    """

    __slots__ = ("_unit",)
    __match_args__ = ("value", "unit")
    _unit: QuantityUnit

    def __init__(self, value: Decimal | int | str, unit: QuantityUnit) -> None:
        if not isinstance(unit, QuantityUnit):
            raise _fail("quantity.unit", "unit is a QuantityUnit member", "invalid_unit")
        object.__setattr__(self, "_value", _to_decimal(value, "quantity.value"))
        object.__setattr__(self, "_unit", unit)

    @classmethod
    def _exact(cls, value: Decimal, unit: QuantityUnit) -> Self:
        made = object.__new__(cls)
        object.__setattr__(made, "_value", _normalise(value, "quantity.value"))
        object.__setattr__(made, "_unit", unit)
        return made

    @classmethod
    def total(cls, items: Iterable[Quantity], *, unit: QuantityUnit) -> Quantity:
        """The exact sum of ``items``, all in ``unit``; ``0`` for no items."""
        result = cls(0, unit)
        for index, item in enumerate(items):
            if not isinstance(item, Quantity):
                raise _fail(f"items[{index}]", "every item is a Quantity", "not_quantity")
            result = result + item
        return result

    @property
    def unit(self) -> QuantityUnit:
        return self._unit

    def __reduce__(self) -> tuple[object, tuple[Decimal, QuantityUnit]]:
        return (Quantity, (self._value, self._unit))

    def _same(self, other: Quantity) -> None:
        if self._unit is not other._unit:
            raise DomainValidationError(
                "quantity.unit",
                f"cannot combine {self._unit.value} and {other._unit.value}",
                details={
                    "reason": "unit_mismatch",
                    "left": self._unit.value,
                    "right": other._unit.value,
                },
            )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Quantity):
            return NotImplemented
        return self._unit is other._unit and self._value == other._value

    def __hash__(self) -> int:
        return hash((self._unit, self._value))

    def __lt__(self, other: Quantity) -> bool:
        if not isinstance(other, Quantity):
            return NotImplemented
        self._same(other)
        return self._value < other._value

    def __le__(self, other: Quantity) -> bool:
        if not isinstance(other, Quantity):
            return NotImplemented
        self._same(other)
        return self._value <= other._value

    def __gt__(self, other: Quantity) -> bool:
        if not isinstance(other, Quantity):
            return NotImplemented
        self._same(other)
        return self._value > other._value

    def __ge__(self, other: Quantity) -> bool:
        if not isinstance(other, Quantity):
            return NotImplemented
        self._same(other)
        return self._value >= other._value

    def __add__(self, other: Quantity) -> Quantity:
        if not isinstance(other, Quantity):
            return NotImplemented
        self._same(other)
        return Quantity._exact(
            _guard("quantity.value", decimal_context().add, self._value, other._value), self._unit
        )

    def __sub__(self, other: Quantity) -> Quantity:
        if not isinstance(other, Quantity):
            return NotImplemented
        self._same(other)
        return Quantity._exact(
            _guard("quantity.value", decimal_context().subtract, self._value, other._value),
            self._unit,
        )

    def __neg__(self) -> Quantity:
        return Quantity._exact(
            _guard("quantity.value", decimal_context().minus, self._value), self._unit
        )

    def __pos__(self) -> Quantity:
        return self

    def __abs__(self) -> Quantity:
        return Quantity._exact(
            _guard("quantity.value", decimal_context().abs, self._value), self._unit
        )

    def __mul__(self, factor: int | Decimal) -> Quantity:
        number = _factor(factor)
        if number is None:
            return NotImplemented
        return Quantity._exact(
            _guard("quantity.value", decimal_context().multiply, self._value, number), self._unit
        )

    def __rmul__(self, factor: int | Decimal) -> Quantity:
        return self.__mul__(factor)

    def quantize(self, *, places: int, rounding: Rounding) -> Quantity:
        """Round once to ``places`` decimals. Both arguments are required."""
        mode = _check_rounding(rounding, "rounding")
        digits = _check_places(places, "places")
        return Quantity._exact(_round(self._value, digits, mode, "quantity.value"), self._unit)

    def __repr__(self) -> str:
        return f"Quantity('{self._value}', {self._unit.value})"

    def __str__(self) -> str:
        return f"{self._value} {self._unit.value}"


class Price(_Exact):
    """An exact price in a quote currency under a :class:`PriceConvention`.

    Supported: ``+`` and ``-`` with a price of the same currency and convention (a
    price difference is a price), unary ``-``, ``abs()``, ``*`` by an ``int`` or
    ``Decimal``, ordering, and :meth:`quantize`. A different currency raises
    :class:`~qeq.core.errors.CurrencyMismatchError`; a different convention raises
    ``DomainValidationError`` (reason ``convention_mismatch``). ``==`` never raises.
    ``Price * Quantity`` raises ``TypeError``: valuation needs a contract specification.
    """

    __slots__ = ("_convention", "_currency")
    __match_args__ = ("value", "currency", "convention")
    _currency: Currency
    _convention: PriceConvention

    def __init__(
        self, value: Decimal | int | str, currency: Currency, convention: PriceConvention
    ) -> None:
        if not isinstance(currency, Currency):
            raise _fail("price.currency", "currency is a Currency", "not_currency")
        if not isinstance(convention, PriceConvention):
            raise _fail(
                "price.convention", "convention is a PriceConvention member", "invalid_convention"
            )
        object.__setattr__(self, "_value", _to_decimal(value, "price.value"))
        object.__setattr__(self, "_currency", currency)
        object.__setattr__(self, "_convention", convention)

    def _with(self, value: Decimal) -> Price:
        made = object.__new__(Price)
        object.__setattr__(made, "_value", _normalise(value, "price.value"))
        object.__setattr__(made, "_currency", self._currency)
        object.__setattr__(made, "_convention", self._convention)
        return made

    @property
    def currency(self) -> Currency:
        return self._currency

    @property
    def convention(self) -> PriceConvention:
        return self._convention

    def __reduce__(self) -> tuple[object, tuple[Decimal, Currency, PriceConvention]]:
        return (Price, (self._value, self._currency, self._convention))

    def _same(self, other: Price, operation: str) -> None:
        if self._currency != other._currency:
            raise CurrencyMismatchError(
                f"cannot {operation} prices in {self._currency.code} and {other._currency.code}",
                details={"left": self._currency.code, "right": other._currency.code},
            )
        if self._convention is not other._convention:
            raise DomainValidationError(
                "price.convention",
                f"cannot {operation} {self._convention.value} and {other._convention.value} prices",
                details={
                    "reason": "convention_mismatch",
                    "left": self._convention.value,
                    "right": other._convention.value,
                },
            )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Price):
            return NotImplemented
        return (
            self._currency == other._currency
            and self._convention is other._convention
            and self._value == other._value
        )

    def __hash__(self) -> int:
        return hash((self._currency, self._convention, self._value))

    def __lt__(self, other: Price) -> bool:
        if not isinstance(other, Price):
            return NotImplemented
        self._same(other, "compare")
        return self._value < other._value

    def __le__(self, other: Price) -> bool:
        if not isinstance(other, Price):
            return NotImplemented
        self._same(other, "compare")
        return self._value <= other._value

    def __gt__(self, other: Price) -> bool:
        if not isinstance(other, Price):
            return NotImplemented
        self._same(other, "compare")
        return self._value > other._value

    def __ge__(self, other: Price) -> bool:
        if not isinstance(other, Price):
            return NotImplemented
        self._same(other, "compare")
        return self._value >= other._value

    def __add__(self, other: Price) -> Price:
        if not isinstance(other, Price):
            return NotImplemented
        self._same(other, "add")
        return self._with(_guard("price.value", decimal_context().add, self._value, other._value))

    def __sub__(self, other: Price) -> Price:
        if not isinstance(other, Price):
            return NotImplemented
        self._same(other, "subtract")
        return self._with(
            _guard("price.value", decimal_context().subtract, self._value, other._value)
        )

    def __neg__(self) -> Price:
        return self._with(_guard("price.value", decimal_context().minus, self._value))

    def __pos__(self) -> Price:
        return self

    def __abs__(self) -> Price:
        return self._with(_guard("price.value", decimal_context().abs, self._value))

    def __mul__(self, factor: int | Decimal) -> Price:
        number = _factor(factor)
        if number is None:
            return NotImplemented
        return self._with(_guard("price.value", decimal_context().multiply, self._value, number))

    def __rmul__(self, factor: int | Decimal) -> Price:
        return self.__mul__(factor)

    def quantize(self, *, places: int, rounding: Rounding) -> Price:
        """Round once to ``places`` decimals. Both arguments are required."""
        mode = _check_rounding(rounding, "rounding")
        digits = _check_places(places, "places")
        return self._with(_round(self._value, digits, mode, "price.value"))

    def __repr__(self) -> str:
        return f"Price('{self._value}', {self._currency.code}, {self._convention.value})"

    def __str__(self) -> str:
        return f"{self._value} {self._currency.code} ({self._convention.value})"


# --------------------------------------------------------------------------- serialization


def _encode_quantity(obj: object) -> dict[str, object]:
    if not isinstance(obj, Quantity):
        raise _fail("value", "expected a Quantity", "wrong_type")
    return {"unit": obj.unit, "value": obj.value}


def _decode_quantity(reader: Reader) -> Quantity:
    fields = reader.fields("unit", "value")
    return Quantity(fields["value"].as_decimal(), fields["unit"].as_enum(QuantityUnit))


def _encode_price(obj: object) -> dict[str, object]:
    if not isinstance(obj, Price):
        raise _fail("value", "expected a Price", "wrong_type")
    currency = obj.currency
    return {
        "convention": obj.convention,
        "currency": {"code": currency.code, "kind": currency.kind, "precision": currency.precision},
        "value": obj.value,
    }


def _decode_price(reader: Reader) -> Price:
    fields = reader.fields("convention", "currency", "value")
    currency = fields["currency"].fields("code", "kind", "precision")
    return Price(
        fields["value"].as_decimal(),
        Currency(
            currency["code"].as_str(),
            currency["kind"].as_enum(CurrencyKind),
            currency["precision"].as_int(),
        ),
        fields["convention"].as_enum(PriceConvention),
    )


def register_quantity_types(registry: SchemaRegistry) -> None:
    """Register ``qeq.core.quantity`` and ``qeq.core.price`` (version 1)."""
    registry.register(QUANTITY_SCHEMA, 1, _encode_quantity, _decode_quantity)
    registry.register(PRICE_SCHEMA, 1, _encode_price, _decode_price)
