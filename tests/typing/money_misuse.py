"""Negative typing cases for qeq.core.money (P1-I08, AC-P1-10).

mypy --strict must report exactly the errors marked ``# expect[...]``; see README.md.
"""

from decimal import Decimal

from qeq.core.money import INR, USD, FxRate, Money, Rounding


def misuse(m: Money, fx: FxRate, items: list[Money]) -> None:
    Money(1.5, USD)  # expect[arg-type]
    m + 1  # expect[operator]
    m + Decimal(1)  # expect[operator]
    1 + m  # expect[operator]
    sum(items)  # expect[arg-type]
    m * 1.5  # expect[operator]
    m * m  # expect[operator]
    _ = m < 1  # expect[operator]
    float(m)  # expect[arg-type]
    m.quantize()  # expect[call-arg]
    m.quantize(rounding="ROUND_HALF_EVEN")  # expect[arg-type]
    fx.convert(m)  # expect[call-arg]
    fx.convert(Decimal(1), rounding=Rounding.HALF_EVEN)  # expect[arg-type]
    fx.invert()  # expect[call-arg]


def correct(m: Money, fx: FxRate, items: list[Money]) -> None:
    Money.total(items, currency=USD)
    (m + m) * 2 - m * Decimal("0.5")
    fx.convert(m, rounding=Rounding.HALF_EVEN).quantize(rounding=Rounding.DOWN)
    _ = Money(1, INR) == m
