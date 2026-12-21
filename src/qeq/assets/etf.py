"""Exchange-traded funds: the Phase 1 asset-class module (P1-I11).

In Phase 1 an ETF behaves as a cash equity for exposure, sizing, validation and
short sales, so :class:`EtfModule` reuses :class:`~qeq.assets.equity.EquityModule`.
Distributions and creation/redemption are Phase 5 and are not modelled here.
"""

from __future__ import annotations

from qeq.assets.equity import EquityModule

__all__ = ["EtfModule"]


class EtfModule(EquityModule):
    """Exposure, validation and short-sale rule for ETFs (as cash equities in Phase 1)."""
