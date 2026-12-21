"""Kernel enumerations shared across QEQ (P1-I10, P1-I12).

:class:`AssetClass` has the six members of decision P1-D07 (decided under the owner's
delegation). Values are stable strings: they are written into canonical encodings and
hashes, so a value is never renamed. Adding a member later (for example ``bond`` or
``commodity`` once OD-002 is decided) is a non-breaking change.

Kernel *logic* never branches on a specific asset class (AC-P1-12): behaviour lives in
contract specifications (data) and asset-class modules. This module and the
asset-class module registries are the only places that name the members.
"""

from __future__ import annotations

from enum import StrEnum

__all__ = ["AssetClass", "AvailabilityClass", "CorporateActionType", "RevisionBasis"]


class AssetClass(StrEnum):
    """The asset classes QEQ models (P1-D07)."""

    EQUITY = "equity"
    ETF = "etf"
    FUTURE = "future"
    OPTION = "option"
    FX = "fx"
    DIGITAL_ASSET = "digital_asset"


class AvailabilityClass(StrEnum):
    """How a record's ``available_at`` was set (DATA_ARCHITECTURE §5.2.1).

    ``UNKNOWN`` records have no ``available_at``; every other class has one.
    """

    OBSERVED = "observed"
    PROVIDER_REPORTED = "provider_reported"
    MODELLED = "modelled"
    UNKNOWN = "unknown"


class RevisionBasis(StrEnum):
    """How a dataset's history treats corrections (DATA_ARCHITECTURE §5.2.2)."""

    VINTAGED = "vintaged"
    FIRST_RELEASE = "first_release"
    LATEST_ONLY = "latest_only"
    UNKNOWN = "unknown"


class CorporateActionType(StrEnum):
    """Corporate-action types (DATA_ARCHITECTURE §4.8)."""

    CASH_DIVIDEND = "cash_dividend"
    STOCK_DIVIDEND = "stock_dividend"
    SPLIT = "split"
    REVERSE_SPLIT = "reverse_split"
    BONUS = "bonus"
    RIGHTS = "rights"
    SPIN_OFF = "spin_off"
    MERGER_CASH = "merger_cash"
    MERGER_STOCK = "merger_stock"
    SYMBOL_CHANGE = "symbol_change"
    DELISTING = "delisting"
    SPECIAL_DIVIDEND = "special_dividend"
    RETURN_OF_CAPITAL = "return_of_capital"
