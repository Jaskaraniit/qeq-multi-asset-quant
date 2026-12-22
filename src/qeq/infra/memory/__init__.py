"""qeq.infra.memory: in-memory implementations of the persistence ports (P1-D15, P1-D06; P1-I15).

They keep records as canonical bytes (ADR-0019) behind a unit of work, so they behave
like a database adapter: reads decode, writes become visible only on commit, and
nothing is overwritten. The PostgreSQL adapters (P2-I03) pass the same contract suite
(``tests/contracts/persistence``; ``docs/phase1/PERSISTENCE_CONTRACT.md``).
"""

from qeq.infra.memory.store import MemoryStore, MemoryUnitOfWork

__all__ = ["MemoryStore", "MemoryUnitOfWork"]
