"""The interface of a provider (P2-I08; plan section 4.3)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Protocol, runtime_checkable

from qeq.data.model.dataset import ProviderCapabilities
from qeq.data.model.rows import DecodedBatch

__all__ = ["FetchRequest", "FetchStep", "ProviderAdapter"]


@dataclass(frozen=True, slots=True)
class FetchRequest:
    """Which sessions of which dataset are wanted."""

    dataset_id: str
    first: date
    last: date


@dataclass(frozen=True, slots=True)
class FetchStep:
    """One request that a transport would make. Transport is not part of an adapter."""

    name: str


@runtime_checkable
class ProviderAdapter(Protocol):
    """One provider. Pure: bytes in, rows out."""

    @property
    def mapping_id(self) -> str:
        """Name and version of the mapping that :meth:`decode` applies."""
        ...

    def capabilities(self) -> ProviderCapabilities: ...

    def plan(self, request: FetchRequest) -> Sequence[FetchStep]:
        """The requests for ``request``; empty if the files are brought by the owner."""
        ...

    def decode(self, content: bytes) -> DecodedBatch:
        """Every record of the file, as a row or as a problem. ``ProviderError`` if the file
        as a whole is not what the mapping says; then nothing of it can be used."""
        ...
