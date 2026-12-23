"""Every repository of market data over one fact store (P2-I12)."""

from __future__ import annotations

from typing import Any, Final

from qeq.core.ports import Clock
from qeq.core.serialization import SchemaRegistry
from qeq.data.batches import BATCH_KINDS, Batches
from qeq.data.calendars.repository import CALENDAR_KINDS, Calendars
from qeq.data.corporate_actions import CorporateActions
from qeq.data.corporate_actions.repository import CORPORATE_ACTION_KINDS
from qeq.data.curated import CURATED_KINDS, CuratedFiles
from qeq.data.datasets import DATASET_KINDS, Datasets
from qeq.data.facts import FactKind, FactStore
from qeq.data.fx.series import SERIES_KINDS, SeriesCatalog
from qeq.data.model.knowledge import Recorder
from qeq.data.quality import QUALITY_KINDS, Quality
from qeq.data.reference import (
    REFERENCE_KINDS,
    ContractSpecs,
    Instruments,
    Listings,
    ProviderSymbols,
)
from qeq.data.snapshots import SNAPSHOT_KINDS, Snapshots
from qeq.data.universe.repository import UNIVERSE_KINDS, Universes

__all__ = ["FACT_KINDS", "Repositories"]

#: Every kind of record. A kind comes after those that its records point to.
FACT_KINDS: Final[tuple[FactKind[Any], ...]] = (
    *REFERENCE_KINDS,
    *CALENDAR_KINDS,
    *DATASET_KINDS,
    *BATCH_KINDS,
    *CURATED_KINDS,
    *QUALITY_KINDS,
    *CORPORATE_ACTION_KINDS,
    *UNIVERSE_KINDS,
    *SERIES_KINDS,
    *SNAPSHOT_KINDS,
)


class Repositories:
    """The units of work are these repositories, plus a transaction."""

    def __init__(self, store: FactStore, clock: Clock, registry: SchemaRegistry) -> None:
        self.instruments = Instruments(store)
        self.listings = Listings(store)
        self.symbols = ProviderSymbols(store)
        self.specs = ContractSpecs(store)
        self.calendars = Calendars(store, Recorder(clock))
        self.datasets = Datasets(store, registry)
        self.batches = Batches(store, clock)
        self.curated = CuratedFiles(store)
        self.quality = Quality(store)
        self.actions = CorporateActions(store, clock)
        self.universes = Universes(store)
        self.series = SeriesCatalog(store)
        self.snapshots = Snapshots(store)
        self.registry = registry
