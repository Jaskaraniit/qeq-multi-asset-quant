"""Use cases of market data (P2-I07 onwards). Adapters come in from ``qeq.bootstrap``."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass

from qeq.app.market_data.ingest import Ingestion, IngestRequest, IngestResult, IngestUnit
from qeq.core.ports import Clock
from qeq.data.curated import verify_files
from qeq.data.ports import CuratedStore, RawStore

__all__ = ["MarketData"]


@dataclass(frozen=True)
class MarketData:
    """The use cases over one database and one data folder."""

    unit_of_work: Callable[[], AbstractContextManager[IngestUnit]]
    raw: RawStore
    curated: CuratedStore
    clock: Clock

    def ingest(self, request: IngestRequest) -> IngestResult:
        """Take files to registered bars. Doing it twice changes nothing."""
        return Ingestion(self.unit_of_work, self.raw, self.curated, self.clock).run(request)

    def verify(self) -> list[str]:
        """Check every registered file. One line per problem; nothing is repaired."""
        with self.unit_of_work() as unit:
            files = unit.curated.all()
        return verify_files(files, self.curated)
