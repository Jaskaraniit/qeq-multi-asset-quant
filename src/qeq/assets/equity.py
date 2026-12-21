"""Cash equities: the Phase 1 asset-class module (P1-I11; P1-D12, ADR-0017).

Implements the three Phase 1 protocols of :mod:`qeq.assets.base` for a cash security
whose exposure is its market value:

* **Exposure** ``= quantity x price x multiplier`` in the quote currency, exact, then
  converted to the base currency through the given :class:`~qeq.core.money.FxRate`
  only (rounded once, with the caller's mode, to the base currency's minor unit). With
  no conversion the result is exact.
* **Sizing** (PORT §8): the target exposure divided by the exposure of one unit gives
  an exact rational quantity; it is rounded to a whole number of lots with the given
  mode (default toward zero, so ``|exposure| <= |target|``) and the mode is recorded
  on the :class:`~qeq.assets.base.Sizing`, with the exact exposure of the result in the
  quote currency (no conversion, so no rounding). The arithmetic uses exact fractions,
  so the result does not depend on any decimal precision.
* **Order notional** equals the exposure of the order quantity.
* **Validation**: a positive quantity in the contract's unit, in whole lots; a price in
  the contract's currency and convention, positive and on the tick grid.
* **Short sales** need borrow: unknown availability (``None``) means not shortable
  (BT §6.5).
"""

from __future__ import annotations

from fractions import Fraction

from qeq.assets.base import ContractSpec, Sizing, is_multiple_of
from qeq.core.errors import CurrencyMismatchError, DomainValidationError
from qeq.core.money import Currency, FxRate, Money, Rounding
from qeq.core.quantity import Price, Quantity

__all__ = ["EquityModule", "round_fraction"]


def _fail(path: str, message: str, reason: str) -> DomainValidationError:
    return DomainValidationError(path, message, details={"reason": reason})


def round_fraction(value: Fraction, rounding: Rounding) -> int:
    """Round an exact rational to an integer with one of the eight decimal modes."""
    if not isinstance(rounding, Rounding):
        raise _fail(
            "rounding", "a rounding mode is a qeq.core.money.Rounding member", "invalid_rounding"
        )
    negative = value < 0
    magnitude = -value if negative else value
    down = magnitude.numerator // magnitude.denominator
    rest = magnitude - down
    if rest == 0 or rounding is Rounding.DOWN:
        result = down
    elif rounding is Rounding.UP:
        result = down + 1
    elif rounding is Rounding.CEILING:
        result = down if negative else down + 1
    elif rounding is Rounding.FLOOR:
        result = down + 1 if negative else down
    elif rounding is Rounding.ZERO_FIVE_UP:
        result = down + 1 if down % 10 in (0, 5) else down
    else:
        half = Fraction(1, 2)
        if rest != half:
            result = down + 1 if rest > half else down
        elif rounding is Rounding.HALF_UP:
            result = down + 1
        elif rounding is Rounding.HALF_DOWN:
            result = down
        else:  # HALF_EVEN
            result = down + (down % 2)
    return -result if negative else result


class EquityModule:
    """Exposure, validation and short-sale rule for cash equities."""

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _check(quantity: Quantity, price: Price, spec: ContractSpec) -> None:
        if not isinstance(spec, ContractSpec):
            raise _fail("spec", "spec is a ContractSpec", "not_contract_spec")
        candidate: object = quantity
        if not isinstance(candidate, Quantity) or candidate.unit is not spec.quantity_unit:
            raise _fail("quantity", f"a quantity in {spec.quantity_unit.value}", "unit_mismatch")
        if not isinstance(price, Price):
            raise _fail("price", "price is a Price", "not_price")
        if price.currency != spec.quote_currency or price.convention is not spec.price_convention:
            raise _fail(
                "price",
                "the price does not use this contract's currency and convention",
                "price_mismatch",
            )

    @staticmethod
    def _rate(spec: ContractSpec, base: Currency, fx: FxRate | None) -> FxRate | None:
        """The FX rate quote currency -> base, or ``None`` when no conversion is needed."""
        if not isinstance(base, Currency):
            raise _fail("base", "base is a Currency", "not_currency")
        if spec.quote_currency == base:
            if fx is not None:
                raise _fail(
                    "fx",
                    "no FX rate is needed when the quote currency is the base currency",
                    "unexpected_fx",
                )
            return None
        if fx is None:
            raise _fail(
                "fx",
                f"an FX rate {spec.quote_currency.code}->{base.code} is required",
                "missing_fx",
            )
        if not isinstance(fx, FxRate):
            raise _fail("fx", "fx is an FxRate", "not_fx_rate")
        if fx.base != spec.quote_currency or fx.quote != base:
            raise CurrencyMismatchError(
                f"the FX rate converts {fx.base.code}->{fx.quote.code}, "
                f"not {spec.quote_currency.code}->{base.code}",
                details={
                    "left": f"{fx.base.code}/{fx.quote.code}",
                    "right": f"{spec.quote_currency.code}/{base.code}",
                },
            )
        return fx

    @staticmethod
    def _local_value(quantity: Quantity, price: Price, spec: ContractSpec) -> Money:
        # Exact: quantity x price x multiplier in the quote currency.
        return Money(price.value, spec.quote_currency) * quantity.value * spec.multiplier

    # ------------------------------------------------------------------ ExposureModel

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
        self._check(quantity, price, spec)
        rate = self._rate(spec, base, fx)
        local = self._local_value(quantity, price, spec)
        return local if rate is None else rate.convert(local, rounding=rounding)

    def quantity_for_exposure(
        self,
        target: Money,
        price: Price,
        spec: ContractSpec,
        *,
        fx: FxRate | None,
        rounding: Rounding = Rounding.DOWN,
    ) -> Sizing:
        if not isinstance(target, Money):
            raise _fail("target", "target is Money", "not_money")
        if not isinstance(spec, ContractSpec):
            raise _fail("spec", "spec is a ContractSpec", "not_contract_spec")
        self._check(spec.quantity(0), price, spec)
        if price.value <= 0:
            raise _fail("price", "sizing needs a positive price", "not_positive")
        rate = self._rate(spec, target.currency, fx)
        per_unit = Fraction(price.value) * Fraction(spec.multiplier)
        if rate is not None:
            per_unit *= Fraction(rate.rate)
        lots = round_fraction(
            Fraction(target.amount) / (per_unit * Fraction(spec.lot_size)), rounding
        )
        quantity = spec.quantity(spec.lot_size * lots)
        return Sizing(quantity, rounding, self._local_value(quantity, price, spec))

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
        return self.exposure(quantity, price, spec, base=base, fx=fx, rounding=rounding)

    # ------------------------------------------------------------------ ContractValidation

    def check_quantity(self, quantity: Quantity, spec: ContractSpec) -> None:
        if not isinstance(spec, ContractSpec):
            raise _fail("spec", "spec is a ContractSpec", "not_contract_spec")
        candidate: object = quantity
        if not isinstance(candidate, Quantity) or candidate.unit is not spec.quantity_unit:
            raise _fail("quantity", f"a quantity in {spec.quantity_unit.value}", "unit_mismatch")
        if quantity.value <= 0:
            raise _fail(
                "quantity",
                "an order quantity is positive (the side gives the direction)",
                "not_positive",
            )
        if not is_multiple_of(quantity.value, spec.lot_size):
            raise _fail(
                "quantity",
                f"the quantity is a whole number of lots of {spec.lot_size}",
                "not_whole_lots",
            )

    def check_price(self, price: Price, spec: ContractSpec) -> None:
        if not isinstance(spec, ContractSpec):
            raise _fail("spec", "spec is a ContractSpec", "not_contract_spec")
        if not isinstance(price, Price):
            raise _fail("price", "price is a Price", "not_price")
        tick = spec.tick_for(price)
        if price.value <= 0:
            raise _fail("price", "a price is positive", "not_positive")
        if not is_multiple_of(price.value, tick):
            raise _fail("price", f"the price is a multiple of the tick {tick}", "off_tick")

    # ------------------------------------------------------------------ ShortSaleRule

    def may_short(self, spec: ContractSpec, *, borrow_available: bool | None) -> bool:
        if not isinstance(spec, ContractSpec):
            raise _fail("spec", "spec is a ContractSpec", "not_contract_spec")
        if borrow_available is not None and type(borrow_available) is not bool:
            raise _fail("borrow_available", "borrow_available is True, False or None", "not_bool")
        return borrow_available is True
