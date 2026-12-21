"""Negative typing cases for qeq.core.quantity and qeq.core.analytics (P1-I09).

mypy --strict must report exactly the errors marked ``# expect[...]``; see README.md.
"""

from decimal import Decimal

from qeq.core.analytics import to_analytics_float
from qeq.core.money import Money, Rounding
from qeq.core.quantity import Price, Quantity, QuantityUnit


def misuse(q: Quantity, p: Price, m: Money, items: list[Quantity]) -> None:
    p * q  # expect[operator]
    q * p  # expect[operator]
    p * m  # expect[operator]
    m * q  # expect[operator]
    q + m  # expect[operator]
    q * 1.5  # expect[operator]
    sum(items)  # expect[arg-type]
    Quantity(1.5, QuantityUnit.SHARES)  # expect[arg-type]
    q.quantize(rounding=Rounding.DOWN)  # expect[call-arg]
    float(q)  # expect[arg-type]
    to_analytics_float(1.5, purpose="x")  # expect[arg-type]
    to_analytics_float(Decimal(1))  # expect[call-arg]


def correct(q: Quantity, p: Price) -> None:
    _ = (q + q) * 2 - q * Decimal("0.5")
    _ = p - p
    _ = to_analytics_float(p.value, purpose="price")
