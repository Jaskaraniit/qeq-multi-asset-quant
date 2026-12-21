"""Property tests for qeq.core.money (P1-I08; AC-P1-10; decision P1-D04).

The rounding oracle is written with :class:`fractions.Fraction` and integer arithmetic
from the definitions of the eight rounding modes, independently of the ``decimal``
module that the code under test uses.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from fractions import Fraction

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from qeq.core.errors import CurrencyMismatchError, DomainValidationError
from qeq.core.money import INR, QEQT, USD, Currency, FxRate, Money, Rounding, register_money_types
from qeq.core.serialization import SchemaRegistry

AS_OF = datetime(2026, 12, 18, tzinfo=UTC)


def oracle(value: Fraction, places: int, mode: Rounding) -> Fraction:
    """Round ``value`` to ``places`` decimals by the definition of ``mode``."""
    scale = 10**places
    scaled = value * scale
    sign = -1 if scaled < 0 else 1
    magnitude = abs(scaled)
    down = magnitude.numerator // magnitude.denominator  # toward zero
    rest = magnitude - down
    if rest == 0 or mode is Rounding.DOWN:
        result = down
    elif mode is Rounding.UP:
        result = down + 1
    elif mode is Rounding.CEILING:
        result = down + 1 if sign > 0 else down
    elif mode is Rounding.FLOOR:
        result = down + 1 if sign < 0 else down
    elif mode is Rounding.ZERO_FIVE_UP:
        result = down + 1 if down % 10 in (0, 5) else down
    elif rest > Fraction(1, 2):
        result = down + 1
    elif rest < Fraction(1, 2):
        result = down
    elif mode is Rounding.HALF_UP:
        result = down + 1
    elif mode is Rounding.HALF_DOWN:
        result = down
    else:
        assert mode is Rounding.HALF_EVEN
        result = down + (down % 2)
    return Fraction(sign * result, scale)


def amounts(places: int = 2, magnitude: int = 10**15) -> st.SearchStrategy[Decimal]:
    return st.integers(-magnitude, magnitude).map(lambda n: Decimal(n).scaleb(-places))


modes = st.sampled_from(list(Rounding))
long_amounts = st.integers(-(10**20), 10**20).flatmap(
    lambda n: st.integers(0, 12).map(lambda p: Decimal(n).scaleb(-p))
)
factors = st.integers(-(10**12), 10**12).flatmap(
    lambda n: st.integers(0, 15).map(lambda p: Decimal(n).scaleb(-p))
)


@given(amounts(), amounts())
def test_addition_is_commutative(a: Decimal, b: Decimal) -> None:
    assert Money(a, USD) + Money(b, USD) == Money(b, USD) + Money(a, USD)


@given(amounts(), amounts(), amounts())
def test_addition_is_associative(a: Decimal, b: Decimal, c: Decimal) -> None:
    x, y, z = Money(a, USD), Money(b, USD), Money(c, USD)
    assert (x + y) + z == x + (y + z)
    assert ((x + y) + z).amount.as_tuple() == (x + (y + z)).amount.as_tuple()


@given(long_amounts, long_amounts)
def test_addition_and_subtraction_are_exact(a: Decimal, b: Decimal) -> None:
    total = Money(a, USD) + Money(b, USD)
    assert Fraction(total.amount) == Fraction(a) + Fraction(b)
    assert (total - Money(b, USD)) == Money(a, USD)
    negated = -Money(a, USD)
    assert -negated == Money(a, USD)


def coefficient(value: Decimal) -> int:
    return int("".join(map(str, value.as_tuple().digits)))


@given(long_amounts, factors)
def test_multiplication_is_exact_or_raises(a: Decimal, f: Decimal) -> None:
    # The exact product's coefficient is the product of the coefficients; it fits
    # the 34-digit context exactly when it has at most 34 digits.
    fits = len(str(coefficient(a) * coefficient(f))) <= 34
    if fits:
        assert Fraction((Money(a, USD) * f).amount) == Fraction(a) * Fraction(f)
    else:
        with pytest.raises(DomainValidationError) as info:
            Money(a, USD) * f
        assert info.value.details["reason"] == "inexact"


@given(st.integers(10**20, 10**25), st.integers(10**14, 10**20))
def test_multiplication_beyond_34_digits_raises(n: int, m: int) -> None:
    assume(len(str(n * m)) > 34)
    with pytest.raises(DomainValidationError) as info:
        Money(n, USD) * m
    assert info.value.details["reason"] == "inexact"


@given(long_amounts, st.integers(0, 12), modes)
def test_quantize_matches_the_oracle(a: Decimal, places: int, mode: Rounding) -> None:
    result = Money(a, USD).quantize(rounding=mode, places=places)
    assert Fraction(result.amount) == oracle(Fraction(a), places, mode)
    assert result.amount.as_tuple().exponent == -places
    assert not (result.amount.is_zero() and result.amount.is_signed())


@given(long_amounts, factors, st.integers(0, 12), modes)
def test_scaled_rounds_the_exact_product_once(
    a: Decimal, f: Decimal, places: int, mode: Rounding
) -> None:
    expected = oracle(Fraction(a) * Fraction(f), places, mode)
    if len(str(abs(expected * 10**places))) > 34:  # the rounded coefficient does not fit
        with pytest.raises(DomainValidationError) as info:
            Money(a, USD).scaled(f, rounding=mode, places=places)
        assert info.value.details["reason"] == "too_many_digits"
        return
    result = Money(a, USD).scaled(f, rounding=mode, places=places)
    assert Fraction(result.amount) == expected


@given(long_amounts, modes)
def test_quantize_bounds(a: Decimal, mode: Rounding) -> None:
    result = Fraction(Money(a, USD).quantize(rounding=mode).amount)
    value, quantum = Fraction(a), Fraction(1, 100)
    assert abs(result - value) < quantum
    if mode is Rounding.FLOOR:
        assert result <= value
    if mode is Rounding.CEILING:
        assert result >= value
    if mode is Rounding.DOWN:
        assert abs(result) <= abs(value)
    if mode is Rounding.UP:
        assert abs(result) >= abs(value)
    if mode in (Rounding.HALF_EVEN, Rounding.HALF_UP, Rounding.HALF_DOWN):
        assert abs(result - value) <= quantum / 2


@given(long_amounts, modes)
def test_quantize_is_idempotent(a: Decimal, mode: Rounding) -> None:
    once = Money(a, USD).quantize(rounding=mode)
    assert once.is_quantized()
    for other in Rounding:
        assert once.quantize(rounding=other).amount.as_tuple() == once.amount.as_tuple()


@given(
    amounts(magnitude=10**11),
    st.integers(1, 10**8).flatmap(lambda n: st.integers(0, 4).map(lambda p: Decimal(n).scaleb(-p))),
)
def test_conversion_round_trip(a: Decimal, r: Decimal) -> None:
    assume(Decimal("0.0001") <= r <= Decimal("10000"))
    fx = FxRate(USD, INR, r, "prop", AS_OF)
    back = fx.invert(rounding=Rounding.HALF_EVEN)
    there = fx.convert(Money(a, USD), rounding=Rounding.HALF_EVEN, places=18)
    assert Fraction(there.amount) == oracle(Fraction(a) * Fraction(r), 18, Rounding.HALF_EVEN)
    assert back.convert(there, rounding=Rounding.HALF_EVEN) == Money(a, USD)


@given(amounts(), amounts())
def test_currencies_never_mix(a: Decimal, b: Decimal) -> None:
    usd, inr = Money(a, USD), Money(b, INR)
    assert usd != inr
    with pytest.raises(CurrencyMismatchError):
        _ = usd + inr
    with pytest.raises(CurrencyMismatchError):
        _ = usd < inr


@given(long_amounts, st.sampled_from([USD, INR, QEQT]))
def test_serialization_round_trip(a: Decimal, currency: Currency) -> None:
    registry = SchemaRegistry()
    register_money_types(registry)
    money = Money(a, currency)
    data = registry.encode("qeq.core.money", 1, money).to_bytes()
    decoded = registry.decode(data)
    assert isinstance(decoded, Money)
    assert decoded == money
    assert decoded.amount.as_tuple() == money.amount.as_tuple()
    assert registry.encode("qeq.core.money", 1, decoded).to_bytes() == data
