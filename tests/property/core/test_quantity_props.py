"""Property tests for qeq.core.quantity and qeq.core.analytics (P1-I09).

The float oracle uses :class:`fractions.Fraction` and :func:`math.ulp`: the converted
value must be the double nearest to the exact Decimal, independently of how the code
under test converts.
"""

from __future__ import annotations

import math
from decimal import Decimal
from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st

from qeq.core.analytics import to_analytics_array, to_analytics_float
from qeq.core.errors import DomainValidationError
from qeq.core.money import USD
from qeq.core.quantity import (
    Price,
    PriceConvention,
    Quantity,
    QuantityUnit,
    register_quantity_types,
)
from qeq.core.serialization import SchemaRegistry

values = st.integers(-(10**20), 10**20).flatmap(
    lambda n: st.integers(0, 12).map(lambda p: Decimal(n).scaleb(-p))
)
units = st.sampled_from(list(QuantityUnit))
decimals_any = st.decimals(allow_nan=False, allow_infinity=False, places=None).filter(
    lambda d: (
        Decimal("-1E+300") < d < Decimal("1E+300") and (d.is_zero() or abs(d) > Decimal("1E-300"))
    )
)


@given(values, values, units)
def test_quantity_addition_is_exact_commutative_and_invertible(
    a: Decimal, b: Decimal, unit: QuantityUnit
) -> None:
    x, y = Quantity(a, unit), Quantity(b, unit)
    assert x + y == y + x
    assert Fraction((x + y).value) == Fraction(a) + Fraction(b)
    assert (x + y) - y == x


@given(values, values, values, units)
def test_quantity_addition_is_associative(
    a: Decimal, b: Decimal, c: Decimal, unit: QuantityUnit
) -> None:
    x, y, z = Quantity(a, unit), Quantity(b, unit), Quantity(c, unit)
    assert ((x + y) + z).value.as_tuple() == (x + (y + z)).value.as_tuple()


@given(values, units, units)
def test_units_never_mix(a: Decimal, u: QuantityUnit, v: QuantityUnit) -> None:
    if u is v:
        assert Quantity(a, u) - Quantity(a, v) == Quantity(0, u)
        return
    with pytest.raises(DomainValidationError):
        _ = Quantity(a, u) + Quantity(a, v)


@given(values, values)
def test_price_difference_is_exact(a: Decimal, b: Decimal) -> None:
    diff = Price(a, USD, PriceConvention.PER_UNIT) - Price(b, USD, PriceConvention.PER_UNIT)
    assert Fraction(diff.value) == Fraction(a) - Fraction(b)
    assert diff.convention is PriceConvention.PER_UNIT


@given(values, units)
def test_quantity_serialization_round_trip(a: Decimal, unit: QuantityUnit) -> None:
    registry = SchemaRegistry()
    register_quantity_types(registry)
    q = Quantity(a, unit)
    data = registry.encode("qeq.core.quantity", 1, q).to_bytes()
    decoded = registry.decode(data)
    assert isinstance(decoded, Quantity)
    assert decoded.value.as_tuple() == q.value.as_tuple()


@given(decimals_any)
def test_conversion_is_the_nearest_double(d: Decimal) -> None:
    x = to_analytics_float(d, purpose="prop")
    assert math.isfinite(x)
    exact = Fraction(d)
    error = abs(Fraction(x) - exact)
    half_ulp = Fraction(math.ulp(x)) / 2
    assert error <= half_ulp
    # No other double is closer: the neighbours are at least as far away.
    for neighbour in (math.nextafter(x, math.inf), math.nextafter(x, -math.inf)):
        assert abs(Fraction(neighbour) - exact) >= error


@given(st.lists(decimals_any, max_size=20))
def test_array_matches_the_scalar_conversion(ds: list[Decimal]) -> None:
    array = to_analytics_array(ds, purpose="prop")
    assert array.tolist() == [to_analytics_float(d, purpose="prop") for d in ds]
