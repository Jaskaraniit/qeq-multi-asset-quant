"""Use cases of market data (P2-I07 onwards). Adapters come in from ``qeq.bootstrap``."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol

from qeq.data.curated import CuratedFiles, verify_files
from qeq.data.ports import CuratedStore

__all__ = ["MarketData", "MarketDataUnit"]


class MarketDataUnit(Protocol):
    """The parts of a unit of work that these use cases need."""

    @property
    def curated(self) -> CuratedFiles: ...


@dataclass(frozen=True)
class MarketData:
    """The use cases over one database and one data folder."""

    unit_of_work: Callable[[], AbstractContextManager[MarketDataUnit]]
    curated: CuratedStore

    def verify(self) -> list[str]:
        """Check every registered file. One line per problem; nothing is repaired."""
        with self.unit_of_work() as unit:
            files = unit.curated.all()
        return verify_files(files, self.curated)
