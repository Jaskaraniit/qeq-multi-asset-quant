"""Tests for qeq.core.analytics, the Decimal-to-float64 boundary (P1-I09; AC-P1-11; ADR-0008).

Expected floats are written as literals whose meaning follows from IEEE 754 binary64
(the largest finite double, the smallest subnormal, 2**53 + 1 rounding to even); they
are not produced by the code under test.
"""

from __future__ import annotations

import sys
from decimal import Decimal

import numpy as np
import pytest

from qeq.core.analytics import require_finite, to_analytics_array, to_analytics_float
from qeq.core.errors import DomainValidationError


def reason(info: pytest.ExceptionInfo[DomainValidationError]) -> object:
    return info.value.details["reason"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("0.1"), 0.1),
        (Decimal("1.10"), 1.1),
        (Decimal("-2.5"), -2.5),
        (Decimal(0), 0.0),
        (Decimal("123456789.125"), 123456789.125),
        (Decimal("1E+308"), 1e308),
        (Decimal("1.7976931348623157E+308"), sys.float_info.max),
        (Decimal("2.2250738585072014E-308"), sys.float_info.min),
        (Decimal("5E-324"), 5e-324),  # smallest subnormal
        # 2**53 + 1 = 9007199254740993 lies halfway between two doubles; ties to even.
        (Decimal("9007199254740993"), 9007199254740992.0),
        (Decimal("9007199254740995"), 9007199254740996.0),
    ],
)
def test_nearest_double(value: Decimal, expected: float) -> None:
    assert to_analytics_float(value, purpose="nav_series") == expected


def test_zero_has_one_sign() -> None:
    for zero in (Decimal("-0"), Decimal("-0.00"), Decimal("0E+5")):
        result = to_analytics_float(zero, purpose="returns")
        assert result == 0.0
        assert str(result) == "0.0"


@pytest.mark.parametrize(
    ("value", "why"),
    [
        (Decimal("NaN"), "non_finite"),
        (Decimal("sNaN"), "non_finite"),
        (Decimal("Infinity"), "non_finite"),
        (Decimal("-Infinity"), "non_finite"),
        (Decimal("1.8E+308"), "out_of_float_range"),
        (Decimal("-1E+400"), "out_of_float_range"),
        (Decimal("2E-324"), "float_underflow"),
        (Decimal("-1E-400"), "float_underflow"),
        (1.5, "not_decimal"),
        (1, "not_decimal"),
        (True, "not_decimal"),
        ("1.5", "not_decimal"),
        (None, "not_decimal"),
    ],
)
def test_invalid_values_raise(value: object, why: str) -> None:
    with pytest.raises(DomainValidationError) as info:
        to_analytics_float(value, purpose="nav_series")  # type: ignore[arg-type]
    assert reason(info) == why
    assert info.value.details["purpose"] == "nav_series"


@pytest.mark.parametrize("purpose", ["", "NAV", "1nav", "nav series", "n" * 65, None, 3])
def test_purpose_is_required_and_checked(purpose: object) -> None:
    with pytest.raises(DomainValidationError) as info:
        to_analytics_float(Decimal(1), purpose=purpose)  # type: ignore[arg-type]
    assert reason(info) == "invalid_purpose"
    with pytest.raises(DomainValidationError):
        to_analytics_array([Decimal(1)], purpose=purpose)  # type: ignore[arg-type]
    assert to_analytics_float(Decimal(1), purpose="n" * 64) == 1.0
    assert to_analytics_float(Decimal(1), purpose="p1-i09.nav_2") == 1.0


def test_arrays() -> None:
    array = to_analytics_array([Decimal("0.1"), Decimal("-2.5"), Decimal(0)], purpose="returns")
    assert array.dtype == np.float64
    assert array.shape == (3,)
    assert array.tolist() == [0.1, -2.5, 0.0]
    assert to_analytics_array(iter([Decimal(1)]), purpose="returns").tolist() == [1.0]
    empty = to_analytics_array([], purpose="returns")
    assert empty.dtype == np.float64
    assert empty.shape == (0,)


def test_array_errors_name_the_element() -> None:
    with pytest.raises(DomainValidationError) as info:
        to_analytics_array([Decimal(1), Decimal(2), Decimal("NaN")], purpose="returns")
    assert info.value.field_path == "values[2]"
    assert reason(info) == "non_finite"
    with pytest.raises(DomainValidationError) as info:
        to_analytics_array([Decimal(1), 2.0], purpose="returns")  # type: ignore[list-item]
    assert info.value.field_path == "values[1]"
    assert reason(info) == "not_decimal"


def test_require_finite_accepts_finite_float64_arrays() -> None:
    array = np.array([1.0, -2.0, 0.0], dtype=np.float64)
    assert require_finite(array, "returns") is array
    matrix = np.zeros((2, 3), dtype=np.float64)
    assert require_finite(matrix, "nav.daily") is matrix
    empty = np.array([], dtype=np.float64)
    assert require_finite(empty, "x") is empty


@pytest.mark.parametrize(
    ("values", "count", "first"),
    [
        ([1.0, float("nan")], 1, 1),
        ([float("inf"), 1.0, float("-inf")], 2, 0),
        ([[1.0, 2.0], [3.0, float("nan")]], 1, 3),
    ],
)
def test_require_finite_reports_non_finite_values(
    values: list[object], count: int, first: int
) -> None:
    with pytest.raises(DomainValidationError) as info:
        require_finite(np.array(values, dtype=np.float64), "returns")
    assert reason(info) == "non_finite"
    assert info.value.field_path == "returns"
    assert info.value.details["count"] == count
    assert info.value.details["first_index"] == first


@pytest.mark.parametrize(
    "array",
    [
        np.array([1.0], dtype=np.float32),
        np.array([1], dtype=np.int64),
        np.array([Decimal(1)], dtype=object),
        [1.0, 2.0],
        1.0,
    ],
    ids=["float32", "int64", "object", "list", "scalar"],
)
def test_require_finite_rejects_other_types(array: object) -> None:
    with pytest.raises(DomainValidationError) as info:
        require_finite(array, "returns")  # type: ignore[arg-type]
    assert reason(info) == "not_float64_array"


@pytest.mark.parametrize("name", ["", "1x", "a b", "a..b", None])
def test_require_finite_checks_the_name(name: object) -> None:
    with pytest.raises(DomainValidationError) as info:
        require_finite(np.zeros(1), name)  # type: ignore[arg-type]
    assert reason(info) == "invalid_name"
