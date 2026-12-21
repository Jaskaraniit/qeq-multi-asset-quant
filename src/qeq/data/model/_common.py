"""Shared validation for the data records (P1-I12); codec helpers re-exported from
:mod:`qeq.core.codecs` (moved there in P1-I13)."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Final

from qeq.core.codecs import (
    currency_data,
    currency_from,
    money_data,
    money_from,
    price_data,
    price_from,
    quantity_data,
    quantity_from,
    required,
)
from qeq.core.enums import AvailabilityClass
from qeq.core.errors import DomainValidationError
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


__all__ = [
    "availability",
    "batch_id",
    "currency_data",
    "currency_from",
    "fail",
    "instant",
    "money_data",
    "money_from",
    "price_data",
    "price_from",
    "quantity_data",
    "quantity_from",
    "required",
    "revision",
]
