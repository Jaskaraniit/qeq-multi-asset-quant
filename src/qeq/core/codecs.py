"""Small helpers that encode and decode kernel value types inside envelopes (P1-I13).

Used by the ``data``, ``execution`` and ``accounting`` record codecs, so each record
writes a ``Price``, ``Quantity``, ``Money`` or ``Currency`` with the same field layout
(the layout of ``qeq.core.price``, ``qeq.core.quantity``, ``qeq.core.money`` and
``qeq.core.currency`` v1). ``None`` is written as JSON ``null``.
"""

from __future__ import annotations

from qeq.core.errors import DomainValidationError
from qeq.core.money import Currency, CurrencyKind, Money
from qeq.core.quantity import Price, PriceConvention, Quantity, QuantityUnit
from qeq.core.serialization import Reader

__all__ = [
    "currency_data",
    "currency_from",
    "money_data",
    "money_from",
    "price_data",
    "price_from",
    "quantity_data",
    "quantity_from",
    "required",
]


def fail(path: str, message: str, reason: str) -> DomainValidationError:
    return DomainValidationError(path, message, details={"reason": reason})


def currency_data(currency: Currency) -> dict[str, object]:
    return {"code": currency.code, "kind": currency.kind, "precision": currency.precision}


def currency_from(reader: Reader) -> Currency:
    f = reader.fields("code", "kind", "precision")
    return Currency(f["code"].as_str(), f["kind"].as_enum(CurrencyKind), f["precision"].as_int())


def price_data(price: Price | None) -> dict[str, object] | None:
    if price is None:
        return None
    return {
        "convention": price.convention,
        "currency": currency_data(price.currency),
        "value": price.value,
    }


def price_from(reader: Reader) -> Price | None:
    if reader.is_null():
        return None
    f = reader.fields("convention", "currency", "value")
    return Price(
        f["value"].as_decimal(),
        currency_from(f["currency"]),
        f["convention"].as_enum(PriceConvention),
    )


def quantity_data(quantity: Quantity | None) -> dict[str, object] | None:
    return None if quantity is None else {"unit": quantity.unit, "value": quantity.value}


def quantity_from(reader: Reader) -> Quantity | None:
    if reader.is_null():
        return None
    f = reader.fields("unit", "value")
    return Quantity(f["value"].as_decimal(), f["unit"].as_enum(QuantityUnit))


def money_data(money: Money | None) -> dict[str, object] | None:
    return (
        None
        if money is None
        else {"amount": money.amount, "currency": currency_data(money.currency)}
    )


def money_from(reader: Reader) -> Money | None:
    if reader.is_null():
        return None
    f = reader.fields("amount", "currency")
    return Money(f["amount"].as_decimal(), currency_from(f["currency"]))


def required[T](value: T | None, path: str) -> T:
    if value is None:
        raise fail(path, "a value is required here", "missing_value")
    return value
