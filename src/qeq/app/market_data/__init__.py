"""Use cases of market data (P2-I07 onwards). Adapters come in from ``qeq.bootstrap``."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date
from typing import Any

from qeq.app.market_data.facts import FactImport, FactRequest
from qeq.app.market_data.ingest import Ingestion, IngestRequest, IngestResult
from qeq.app.market_data.quality import QualityCheck, QualityReport
from qeq.core.errors import DataValidationError
from qeq.core.ports import Clock, IdGenerator
from qeq.data.curated import verify_files
from qeq.data.ingest.actions import ActionReader
from qeq.data.ingest.members import MemberReader
from qeq.data.ingest.values import ValueFileReader
from qeq.data.model.bar_table import BarTable
from qeq.data.model.commit import Correction
from qeq.data.model.curated import CuratedFile
from qeq.data.model.dataset import DatasetKind
from qeq.data.model.rates import ValueTable
from qeq.data.ports import CuratedStore, RawStore, TableStore, ValueStore
from qeq.data.validate.statistics import PriceBand

__all__ = ["MarketData"]


@dataclass(frozen=True)
class MarketData:
    """The use cases over one database and one data folder."""

    unit_of_work: Callable[[], AbstractContextManager[Any]]
    raw: RawStore
    curated: CuratedStore
    values: ValueStore
    clock: Clock
    ids: IdGenerator

    def ingest(self, request: IngestRequest) -> IngestResult:
        """Take files to stored bars or facts. Doing it twice changes nothing."""
        with self.unit_of_work() as unit:
            kind = unit.datasets.declaration(request.dataset_id).kind
        if kind is DatasetKind.BAR_DAILY:
            run = Ingestion(self.unit_of_work, self.raw, self.clock, curated=self.curated)
            return run.run(request)
        only_bars = (request.mapping, request.complete or None, request.expected_day)
        if any(v is not None for v in only_bars) or request.correction is not Correction.PROVIDER:
            raise DataValidationError(
                f"{request.dataset_id} holds {kind.value}: its files have a fixed layout, and "
                "only bars have a mapping, a correction, a complete range or an expected day",
                details={"reason": "options"},
            )
        facts = FactImport(self.unit_of_work, self.raw, self.clock, readers=self._readers())
        return facts.run(
            FactRequest(request.dataset_id, request.files, request.again, request.origin)
        )

    def _readers(self) -> tuple[Any, ...]:
        return (
            ActionReader(self.ids),
            MemberReader(),
            ValueFileReader(DatasetKind.FX_FIXING, self.values, self.clock),
            ValueFileReader(DatasetKind.RATE_SERIES, self.values, self.clock),
        )

    def verify(self) -> list[str]:
        """Check every registered file. One line per problem; nothing is repaired."""
        with self.unit_of_work() as unit:
            files = unit.curated.all()
        stores: dict[str, TableStore[Any]] = {
            BarTable.KIND: self.curated,
            ValueTable.KIND: self.values,
        }
        groups: dict[str, list[CuratedFile]] = {}
        for file in files:  # curated/<kind>/<dataset>/...
            groups.setdefault(file.path.split("/")[1], []).append(file)
        problems: list[str] = []
        for kind, held in sorted(groups.items()):
            if kind in stores:
                problems += verify_files(held, stores[kind])
            else:
                problems += [f"{file.path}: files of an unknown kind" for file in held]
        return problems

    def check_quality(
        self,
        dataset_id: str,
        *,
        first: date | None = None,
        last: date | None = None,
        other_dataset: str | None = None,
        bands: Sequence[PriceBand] = (),
    ) -> QualityReport:
        """Look for gaps, stale prices, outliers and splits that do not fit (V06 to V12)."""
        return QualityCheck(self.unit_of_work, self.curated, self.clock).run(
            dataset_id, first=first, last=last, other_dataset=other_dataset, bands=bands
        )
