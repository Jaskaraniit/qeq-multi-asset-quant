"""Tests for qeq.accounting.positions (P1-I13)."""

from __future__ import annotations

from uuid import UUID

import pytest

from qeq.accounting.positions import (
    AccountRef,
    CashBalance,
    PortfolioRef,
    Position,
    register_accounting_types,
)
from qeq.core.enums import AccountMode
from qeq.core.errors import DomainValidationError
from qeq.core.ids import AccountId, InstrumentId, PortfolioId
from qeq.core.money import INR, Money
from qeq.core.quantity import Quantity, QuantityUnit
from qeq.core.serialization import SchemaRegistry

ACC = AccountId(UUID("019b76da-a802-7000-8000-000000000004"))
PF = PortfolioId(UUID("019b76da-a802-7000-8000-000000000005"))
IID = InstrumentId(UUID("019b76da-a802-7000-8000-000000000006"))


def reason(info: pytest.ExceptionInfo[DomainValidationError]) -> object:
    return info.value.details["reason"]


def test_account_mode_must_be_given() -> None:
    with pytest.raises(TypeError, match="mode"):
        AccountRef(ACC, "Synthetic paper account", INR)  # type: ignore[call-arg]
    assert AccountRef(ACC, "Synthetic live account", INR, AccountMode.LIVE).mode is AccountMode.LIVE


@pytest.mark.parametrize(
    ("make", "why"),
    [
        (lambda: Position(ACC, IID, Quantity(1, QuantityUnit.SHARES)), "not_portfolio_id"),  # type: ignore[arg-type]
        (lambda: Position(PF, ACC, Quantity(1, QuantityUnit.SHARES)), "not_instrument_id"),  # type: ignore[arg-type]
        (lambda: Position(PF, IID, 1), "not_quantity"),  # type: ignore[arg-type]
        (lambda: CashBalance(PF, Money(1, INR)), "not_account_id"),  # type: ignore[arg-type]
        (lambda: CashBalance(ACC, 1), "not_money"),  # type: ignore[arg-type]
        (lambda: AccountRef(PF, "a", INR, AccountMode.PAPER), "not_account_id"),  # type: ignore[arg-type]
        (lambda: AccountRef(ACC, "", INR, AccountMode.PAPER), "invalid_name"),
        (lambda: AccountRef(ACC, "a", "INR", AccountMode.PAPER), "not_currency"),  # type: ignore[arg-type]
        (lambda: AccountRef(ACC, "a", INR, "live"), "invalid_mode"),  # type: ignore[arg-type]
        (lambda: AccountRef(ACC, "a", INR, None), "invalid_mode"),  # type: ignore[arg-type]
        (lambda: PortfolioRef(ACC, ACC, "p"), "not_portfolio_id"),  # type: ignore[arg-type]
        (lambda: PortfolioRef(PF, PF, "p"), "not_account_id"),  # type: ignore[arg-type]
        (lambda: PortfolioRef(PF, ACC, " p"), "invalid_name"),
    ],
)
def test_invariants(make: object, why: str) -> None:
    assert callable(make)
    with pytest.raises(DomainValidationError) as info:
        make()
    assert reason(info) == why


def test_signed_values_and_round_trips() -> None:
    short = Position(PF, IID, Quantity(-25, QuantityUnit.SHARES))
    overdraft = CashBalance(ACC, Money("-10.50", INR))
    reg = SchemaRegistry()
    register_accounting_types(reg)
    for schema, value in (
        ("qeq.accounting.position", short),
        ("qeq.accounting.cash_balance", overdraft),
        (
            "qeq.accounting.account_ref",
            AccountRef(ACC, "Synthetic account", INR, AccountMode.BACKTEST),
        ),
        ("qeq.accounting.portfolio_ref", PortfolioRef(PF, ACC, "Core book")),
    ):
        assert reg.decode(reg.encode(schema, 1, value).to_bytes()) == value
        with pytest.raises(DomainValidationError):
            reg.encode(schema, 1, object())
