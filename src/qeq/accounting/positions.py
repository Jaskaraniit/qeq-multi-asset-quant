"""Positions, cash balances and account and portfolio references (P1-I13).

Value records only: no cost basis, valuation, P&L or ledger (Phase 5). An account's
mode has no default: ``live`` (or any mode) must be given explicitly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

from qeq.core.codecs import (
    currency_data,
    currency_from,
    money_data,
    money_from,
    quantity_data,
    quantity_from,
    required,
)
from qeq.core.enums import AccountMode
from qeq.core.errors import DomainValidationError
from qeq.core.ids import AccountId, InstrumentId, PortfolioId
from qeq.core.money import Currency, Money
from qeq.core.quantity import Quantity
from qeq.core.serialization import Reader, SchemaRegistry

__all__ = [
    "ACCOUNT_REF_SCHEMA",
    "CASH_BALANCE_SCHEMA",
    "PORTFOLIO_REF_SCHEMA",
    "POSITION_SCHEMA",
    "AccountRef",
    "CashBalance",
    "PortfolioRef",
    "Position",
    "register_accounting_types",
]

_NAME: Final = re.compile(r"[\x21-\x7e](?:[\x20-\x7e]{0,126}[\x21-\x7e])?", re.ASCII)


def _fail(path: str, message: str, reason: str) -> DomainValidationError:
    return DomainValidationError(path, message, details={"reason": reason})


def _name(value: object, path: str) -> None:
    if not isinstance(value, str) or not _NAME.fullmatch(value):
        raise _fail(
            path, "1-128 printable ASCII characters without surrounding spaces", "invalid_name"
        )


@dataclass(frozen=True, slots=True)
class Position:
    """A signed quantity of one instrument held in one portfolio (negative = short)."""

    portfolio_id: PortfolioId
    instrument_id: InstrumentId
    quantity: Quantity

    def __post_init__(self) -> None:
        if not isinstance(self.portfolio_id, PortfolioId):
            raise _fail(
                "position.portfolio_id", "portfolio_id is a PortfolioId", "not_portfolio_id"
            )
        if not isinstance(self.instrument_id, InstrumentId):
            raise _fail(
                "position.instrument_id", "instrument_id is an InstrumentId", "not_instrument_id"
            )
        if not isinstance(self.quantity, Quantity):
            raise _fail("position.quantity", "quantity is a Quantity", "not_quantity")


@dataclass(frozen=True, slots=True)
class CashBalance:
    """Cash of one currency in one account (may be negative, e.g. an overdraft)."""

    account_id: AccountId
    balance: Money

    def __post_init__(self) -> None:
        if not isinstance(self.account_id, AccountId):
            raise _fail("cash_balance.account_id", "account_id is an AccountId", "not_account_id")
        if not isinstance(self.balance, Money):
            raise _fail("cash_balance.balance", "balance is Money", "not_money")


@dataclass(frozen=True, slots=True)
class AccountRef:
    """An account: base currency and mode. ``mode`` has no default (DATA §4.9)."""

    account_id: AccountId
    name: str
    base_currency: Currency
    mode: AccountMode

    def __post_init__(self) -> None:
        if not isinstance(self.account_id, AccountId):
            raise _fail("account.account_id", "account_id is an AccountId", "not_account_id")
        _name(self.name, "account.name")
        if not isinstance(self.base_currency, Currency):
            raise _fail("account.base_currency", "base_currency is a Currency", "not_currency")
        if not isinstance(self.mode, AccountMode):
            raise _fail(
                "account.mode", "mode is an AccountMode member, given explicitly", "invalid_mode"
            )


@dataclass(frozen=True, slots=True)
class PortfolioRef:
    """A logical book within an account."""

    portfolio_id: PortfolioId
    account_id: AccountId
    name: str

    def __post_init__(self) -> None:
        if not isinstance(self.portfolio_id, PortfolioId):
            raise _fail(
                "portfolio.portfolio_id", "portfolio_id is a PortfolioId", "not_portfolio_id"
            )
        if not isinstance(self.account_id, AccountId):
            raise _fail("portfolio.account_id", "account_id is an AccountId", "not_account_id")
        _name(self.name, "portfolio.name")


# --------------------------------------------------------------------------- serialization

POSITION_SCHEMA: Final = "qeq.accounting.position"
CASH_BALANCE_SCHEMA: Final = "qeq.accounting.cash_balance"
ACCOUNT_REF_SCHEMA: Final = "qeq.accounting.account_ref"
PORTFOLIO_REF_SCHEMA: Final = "qeq.accounting.portfolio_ref"


def _typed[T](obj: object, cls: type[T]) -> T:
    if not isinstance(obj, cls):
        raise _fail("value", f"expected a {cls.__name__}", "wrong_type")
    return obj


def _encode_position(obj: object) -> dict[str, object]:
    p = _typed(obj, Position)
    return {
        "instrument_id": str(p.instrument_id),
        "portfolio_id": str(p.portfolio_id),
        "quantity": quantity_data(p.quantity),
    }


def _decode_position(r: Reader) -> Position:
    f = r.fields("instrument_id", "portfolio_id", "quantity")
    return Position(
        PortfolioId.from_str(f["portfolio_id"].as_str()),
        InstrumentId.from_str(f["instrument_id"].as_str()),
        required(quantity_from(f["quantity"]), "position.quantity"),
    )


def _encode_cash(obj: object) -> dict[str, object]:
    c = _typed(obj, CashBalance)
    return {"account_id": str(c.account_id), "balance": money_data(c.balance)}


def _decode_cash(r: Reader) -> CashBalance:
    f = r.fields("account_id", "balance")
    return CashBalance(
        AccountId.from_str(f["account_id"].as_str()),
        required(money_from(f["balance"]), "cash_balance.balance"),
    )


def _encode_account(obj: object) -> dict[str, object]:
    a = _typed(obj, AccountRef)
    return {
        "account_id": str(a.account_id),
        "base_currency": currency_data(a.base_currency),
        "mode": a.mode,
        "name": a.name,
    }


def _decode_account(r: Reader) -> AccountRef:
    f = r.fields("account_id", "base_currency", "mode", "name")
    return AccountRef(
        AccountId.from_str(f["account_id"].as_str()),
        f["name"].as_str(),
        currency_from(f["base_currency"]),
        f["mode"].as_enum(AccountMode),
    )


def _encode_portfolio(obj: object) -> dict[str, object]:
    p = _typed(obj, PortfolioRef)
    return {"account_id": str(p.account_id), "name": p.name, "portfolio_id": str(p.portfolio_id)}


def _decode_portfolio(r: Reader) -> PortfolioRef:
    f = r.fields("account_id", "name", "portfolio_id")
    return PortfolioRef(
        PortfolioId.from_str(f["portfolio_id"].as_str()),
        AccountId.from_str(f["account_id"].as_str()),
        f["name"].as_str(),
    )


def register_accounting_types(registry: SchemaRegistry) -> None:
    """Register the position, cash-balance, account and portfolio schemas (version 1)."""
    registry.register(POSITION_SCHEMA, 1, _encode_position, _decode_position)
    registry.register(CASH_BALANCE_SCHEMA, 1, _encode_cash, _decode_cash)
    registry.register(ACCOUNT_REF_SCHEMA, 1, _encode_account, _decode_account)
    registry.register(PORTFOLIO_REF_SCHEMA, 1, _encode_portfolio, _decode_portfolio)
