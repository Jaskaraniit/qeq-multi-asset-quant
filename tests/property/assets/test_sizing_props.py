"""Property tests for equity sizing (P1-I11; PORT §8).

Rounding toward zero never overshoots: the exposure of the sized quantity is at most
the target in absolute value, and adding one more lot would exceed it. The integer
rounding is checked against an independent formulation built from ``math.floor`` and
``math.ceil``.
"""

from __future__ import annotations

import dataclasses
import math
from datetime import UTC, datetime
from decimal import Decimal
from fractions import Fraction

import synthetic_specs
from hypothesis import given
from hypothesis import strategies as st

from qeq.assets.equity import EquityModule, round_fraction
from qeq.core.money import INR, USD, FxRate, Money, Rounding

MODULE = EquityModule()
prices = st.integers(1, 10**8).map(lambda n: Decimal(n).scaleb(-2))
targets = st.integers(-(10**12), 10**12).map(lambda n: Decimal(n).scaleb(-2))
lots = st.sampled_from([Decimal(1), Decimal(5), Decimal(10), Decimal(100)])


@given(targets, prices, lots)
def test_toward_zero_never_overshoots(target: Decimal, price: Decimal, lot: Decimal) -> None:
    spec = dataclasses.replace(synthetic_specs.equity(), lot_size=lot)
    sizing = MODULE.quantity_for_exposure(Money(target, INR), spec.price(price), spec, fx=None)
    exposure = Fraction(sizing.exposure.amount)
    assert abs(exposure) <= abs(Fraction(target))
    one_more = abs(exposure) + Fraction(price) * Fraction(lot)
    assert one_more > abs(Fraction(target))
    assert Fraction(sizing.quantity.value) % Fraction(lot) == 0
    assert (exposure >= 0) == (Fraction(target) >= 0) or exposure == 0


@given(targets, prices, st.integers(1, 10**6).map(lambda n: Decimal(n).scaleb(-4)))
def test_foreign_sizing_never_overshoots(target: Decimal, price: Decimal, rate: Decimal) -> None:
    spec = dataclasses.replace(synthetic_specs.equity(), quote_currency=USD)
    fx = FxRate(USD, INR, rate, "prop", datetime(2026, 12, 18, tzinfo=UTC))
    sizing = MODULE.quantity_for_exposure(Money(target, INR), spec.price(price), spec, fx=fx)
    in_base = Fraction(sizing.exposure.amount) * Fraction(rate)
    assert abs(in_base) <= abs(Fraction(target))


def independent(value: Fraction, mode: Rounding) -> int:
    lo, hi = math.floor(value), math.ceil(value)
    if lo == hi:
        return lo
    toward_zero = lo if value > 0 else hi
    away = hi if value > 0 else lo
    nearer = lo if value - lo < hi - value else hi if value - lo > hi - value else None
    if mode is Rounding.DOWN:
        return toward_zero
    if mode is Rounding.UP:
        return away
    if mode is Rounding.FLOOR:
        return lo
    if mode is Rounding.CEILING:
        return hi
    if mode is Rounding.ZERO_FIVE_UP:
        return away if abs(toward_zero) % 10 in (0, 5) else toward_zero
    if nearer is not None:
        return nearer
    if mode is Rounding.HALF_UP:
        return away
    if mode is Rounding.HALF_DOWN:
        return toward_zero
    return lo if lo % 2 == 0 else hi


@given(st.fractions(max_denominator=1000), st.sampled_from(list(Rounding)))
def test_round_fraction_matches_an_independent_formulation(value: Fraction, mode: Rounding) -> None:
    assert round_fraction(value, mode) == independent(value, mode)
