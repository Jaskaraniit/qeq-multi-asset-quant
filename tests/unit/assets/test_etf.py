"""Tests for qeq.assets.etf (P1-I11): an ETF is sized, valued and validated as a cash equity."""

from __future__ import annotations

import dataclasses
from decimal import Decimal

import synthetic_specs

from qeq.assets.equity import EquityModule
from qeq.assets.etf import EtfModule
from qeq.core.money import INR, Money, Rounding


def test_etf_reuses_the_equity_rules() -> None:
    module = EtfModule()
    assert isinstance(module, EquityModule)
    spec = dataclasses.replace(synthetic_specs.equity(), lot_size=Decimal(5))
    sizing = module.quantity_for_exposure(Money(100_000, INR), spec.price("412.30"), spec, fx=None)
    assert str(sizing.quantity.value) == "240"  # 242.54 shares = 48.5 lots -> 48 lots
    assert str(sizing.exposure.amount) == "98952.00"
    assert (
        str(
            module.exposure(
                spec.quantity(10),
                spec.price("412.30"),
                spec,
                base=INR,
                fx=None,
                rounding=Rounding.DOWN,
            ).amount
        )
        == "4123.00"
    )
    assert not module.may_short(spec, borrow_available=None)
