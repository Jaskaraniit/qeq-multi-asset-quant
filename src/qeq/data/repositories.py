"""Every repository of market data over one fact store (P2-I12)."""

from __future__ import annotations

from qeq.core.ports import Clock
from qeq.core.serialization import SchemaRegistry
from qeq.data.batches import Batches
from qeq.data.calendars.repository import Calendars
from qeq.data.corporate_actions import CorporateActions
from qeq.data.curated import CuratedFiles
from qeq.data.datasets import Datasets
from qeq.data.facts import FactStore
from qeq.data.fx.series import SeriesCatalog
from qeq.data.model.knowledge import Recorder
from qeq.data.quality import Quality
from qeq.data.reference import ContractSpecs, Instruments, Listings, ProviderSymbols
from qeq.data.universe.repository import Universes

__all__ = ["Repositories"]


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
