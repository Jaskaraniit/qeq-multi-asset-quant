"""Provider-specific knowledge: pure decoders behind one interface (P2-I08; P2-D23).

A decoder receives bytes and returns rows. It opens no file and no connection.
"""

from qeq.data.providers.base import FetchRequest, FetchStep, ProviderAdapter
from qeq.data.providers.file_bars import FileBarsAdapter

__all__ = ["FetchRequest", "FetchStep", "FileBarsAdapter", "ProviderAdapter"]
