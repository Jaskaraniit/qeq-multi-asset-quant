"""Kernel enumerations shared across QEQ (P1-I10).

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

__all__ = ["AssetClass"]


class AssetClass(StrEnum):
    """The asset classes QEQ models (P1-D07)."""

    EQUITY = "equity"
    ETF = "etf"
    FUTURE = "future"
    OPTION = "option"
    FX = "fx"
    DIGITAL_ASSET = "digital_asset"
