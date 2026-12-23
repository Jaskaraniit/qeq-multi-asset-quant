"""qeq.core.analytics: the one boundary from exact Decimal values to float64 analytics.

ADR-0008: accounting uses ``Decimal``; analytics use ``float64``. The conversion is
explicit and happens here only (AC-P1-11). Static rule ``FLOAT-BOUNDARY``
(``tools/check_static.py``) rejects every other ``float(...)``, ``numpy.float64(...)``,
float ``dtype`` and ``__float__`` call in ``src/qeq``.

* :func:`to_analytics_float` converts one ``Decimal``. The result is the nearest
  ``float64`` (ties to even), as Python's ``float(Decimal)`` defines it. A value with
  more significant digits than a double holds (about 15-17) loses precision; that is
  the documented cost of the analytics path. A value beyond the double range
  (magnitude ``>= 2**1024`` after rounding) raises instead of becoming an infinity, and
  a non-zero value that would round to zero raises instead of vanishing.
* :func:`to_analytics_array` converts a sequence of ``Decimal`` values to a new
  one-dimensional :data:`Float64Array`.
* :func:`decimal_column_to_float64` converts a whole column of fixed-point numbers, given
  as unscaled 128-bit integers. It returns the same bits as :func:`to_analytics_float`
  (P2-D03). PyArrow's own cast does not, so it is never used.
* :func:`ratio_to_float64` converts one exact fraction, such as an adjusted price.
* :func:`require_finite` checks that an analytics array is ``float64`` and holds no
  NaN or infinity.

``purpose`` names why the conversion happens (``"nav_series"``, ``"returns"`` ...);
it is carried in the error details so a failing conversion can be traced.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable
from decimal import Decimal
from fractions import Fraction
from typing import Final

import numpy as np
import numpy.typing as npt

from qeq.core.errors import DomainValidationError

__all__ = [
    "Float64Array",
    "decimal_column_to_float64",
    "ratio_to_float64",
    "require_finite",
    "to_analytics_array",
    "to_analytics_float",
]

type Float64Array = npt.NDArray[np.float64]
"""A NumPy array of ``float64`` values, the only float container of analytics code."""

_PURPOSE: Final = re.compile(r"[a-z][a-z0-9_.-]{0,63}", re.ASCII)
_NAME: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*", re.ASCII)


def _fail(path: str, message: str, reason: str, **details: str | int) -> DomainValidationError:
    return DomainValidationError(path, message, details={"reason": reason, **details})


def _check_purpose(purpose: object) -> str:
    if not isinstance(purpose, str) or not _PURPOSE.fullmatch(purpose):
        raise _fail(
            "purpose",
            "purpose is 1-64 characters: a lowercase letter, then a-z, 0-9, '_', '.' or '-'",
            "invalid_purpose",
        )
    return purpose


def to_analytics_float(value: Decimal, *, purpose: str) -> float:
    """The nearest ``float64`` to ``value``; raises if it is not finite or out of range."""
    reason = _check_purpose(purpose)
    candidate: object = value
    if not isinstance(candidate, Decimal):
        raise _fail(
            "value",
            f"expected a Decimal, not {type(candidate).__name__}",
            "not_decimal",
            purpose=reason,
        )
    if not candidate.is_finite():
        raise _fail(
            "value", "NaN and infinities have no analytics value", "non_finite", purpose=reason
        )
    result = float(candidate)
    if math.isinf(result):
        raise _fail(
            "value",
            f"{candidate} is beyond the float64 range",
            "out_of_float_range",
            purpose=reason,
        )
    if result == 0.0:
        if not candidate.is_zero():
            raise _fail(
                "value",
                f"{candidate} would round to zero in float64",
                "float_underflow",
                purpose=reason,
            )
        return 0.0  # one zero: the sign of a Decimal zero carries no analytics meaning
    return result


def to_analytics_array(values: Iterable[Decimal], *, purpose: str) -> Float64Array:
    """A new 1-D ``float64`` array of :func:`to_analytics_float` of each value."""
    _check_purpose(purpose)
    converted: list[float] = []
    for index, value in enumerate(values):
        try:
            converted.append(to_analytics_float(value, purpose=purpose))
        except DomainValidationError as error:
            raise DomainValidationError(
                f"values[{index}]", error.message, details=error.details
            ) from None
    return np.array(converted, dtype=np.float64)


#: Integers up to 2**53 and powers of ten up to 10**22 are exact in a float64, so their
#: quotient is rounded once and therefore correctly (IEEE 754).
_EXACT_INTEGER: Final = 2**53
_MAX_SCALE: Final = 22


def decimal_column_to_float64(
    unscaled: npt.NDArray[np.int64],
    scale: int,
    *,
    purpose: str,
    valid: npt.NDArray[np.bool_] | None = None,
) -> Float64Array:
    """The nearest ``float64`` of each ``unscaled / 10**scale``; NaN where not ``valid``.

    ``unscaled`` has one row per number: the low and the high 64 bits of a signed 128-bit
    integer, as Arrow stores a ``decimal128`` in memory. Integers beyond 2**53 take the exact
    path through ``Decimal``.
    """
    _check_purpose(purpose)
    if unscaled.dtype != np.int64 or unscaled.ndim != 2 or unscaled.shape[1] != 2:
        raise _fail("unscaled", "expected an int64 array of shape (n, 2)", "not_words")
    if type(scale) is not int or not 0 <= scale <= _MAX_SCALE:
        raise _fail("scale", f"scale is an int from 0 to {_MAX_SCALE}", "invalid_scale")
    low, high = unscaled[:, 0], unscaled[:, 1]
    fits = (high == low >> 63) & (low <= _EXACT_INTEGER) & (low >= -_EXACT_INTEGER)
    result: Float64Array = low.astype(np.float64) / np.float64(10**scale)
    result += 0.0  # one zero, as in to_analytics_float
    present = np.ones(low.shape, np.bool_) if valid is None else valid
    for index in np.flatnonzero(~fits & present):
        number = (int(high[index]) << 64) | (int(low[index]) & (2**64 - 1))
        result[index] = to_analytics_float(Decimal(number).scaleb(-scale), purpose=purpose)
    result[~present] = np.nan
    return result


def ratio_to_float64(value: Fraction, *, purpose: str) -> float:
    """The nearest ``float64`` to an exact fraction, rounded once (P2-D17).

    Python divides integers with a single correct rounding, whatever their size. The limits
    are those of :func:`to_analytics_float`: no infinity, and no non-zero value becomes zero.
    """
    reason = _check_purpose(purpose)
    candidate: object = value
    if not isinstance(candidate, Fraction):
        raise _fail("value", "expected a Fraction", "not_fraction", purpose=reason)
    try:
        result = candidate.numerator / candidate.denominator
    except OverflowError:
        raise _fail(
            "value", "beyond the float64 range", "out_of_float_range", purpose=reason
        ) from None
    if result == 0.0 and candidate:
        raise _fail("value", "would round to zero in float64", "float_underflow", purpose=reason)
    return result


def require_finite(array: Float64Array, name: str) -> Float64Array:
    """Return ``array`` if it is a ``float64`` ndarray with only finite values."""
    label: object = name
    if not isinstance(label, str) or not _NAME.fullmatch(label):
        raise _fail(
            "name", "name is a dotted identifier such as 'returns' or 'nav.daily'", "invalid_name"
        )
    candidate: object = array
    if not isinstance(candidate, np.ndarray) or candidate.dtype != np.float64:
        kind = type(candidate).__name__
        if isinstance(candidate, np.ndarray):
            kind = f"ndarray of {candidate.dtype}"
        raise _fail(name, f"expected a float64 ndarray, not {kind}", "not_float64_array")
    finite = np.isfinite(candidate)
    if not bool(finite.all()):
        bad = np.flatnonzero(~finite)
        raise _fail(
            name,
            f"{bad.size} non-finite value(s); the first at flat index {int(bad[0])}",
            "non_finite",
            count=int(bad.size),
            first_index=int(bad[0]),
        )
    return array
