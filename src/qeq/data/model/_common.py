"""Shared validation for the data records (P1-I12)."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Final

from qeq.core.enums import AvailabilityClass
from qeq.core.errors import DomainValidationError
from qeq.core.money import Currency, CurrencyKind, Money
from qeq.core.quantity import Price, PriceConvention, Quantity, QuantityUnit
from qeq.core.serialization import Reader
from qeq.core.time import utc_instant

_BATCH: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", re.ASCII)


def fail(path: str, message: str, reason: str) -> DomainValidationError:
    return DomainValidationError(path, message, details={"reason": reason})


def instant(value: object, path: str) -> datetime:
    if not isinstance(value, datetime):
        raise fail(path, f"{path.rsplit('.', 1)[-1]} is a timezone-aware datetime", "not_datetime")
    return utc_instant(value, field_path=path)


def availability(available_at: object, availability_class: object, path: str) -> datetime | None:
    """Check the presence rule: ``available_at`` is given unless the class is UNKNOWN,
    and absent for UNKNOWN. Only presence is checked; the value is never compared."""
    if not isinstance(availability_class, AvailabilityClass):
        raise fail(
            f"{path}.availability_class",
            "an AvailabilityClass member",
            "invalid_availability_class",
        )
    if availability_class is AvailabilityClass.UNKNOWN:
        if available_at is not None:
            raise fail(
                f"{path}.available_at",
                "UNKNOWN availability has no available_at",
                "unexpected_available_at",
            )
        return None
    if available_at is None:
        raise fail(
            f"{path}.available_at",
            f"{availability_class.value} availability needs available_at",
            "missing_available_at",
        )
    return instant(available_at, f"{path}.available_at")


def revision(value: object, path: str) -> int:
    if type(value) is not int or value < 0:
        raise fail(f"{path}.revision", "revision is an int of at least 0", "invalid_revision")
    return value


def batch_id(value: object, path: str) -> str:
    if not isinstance(value, str) or not _BATCH.fullmatch(value):
        raise fail(
            f"{path}.batch_id", "batch_id is 1-128 of A-Z a-z 0-9 . _ : -", "invalid_batch_id"
        )
    return value


# --------------------------------------------------------------------------- codec helpers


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
