# QEQ — Persistence contract for Phase 2 adapters (P1-I15)

| Field | Value |
|---|---|
| Status | Design note produced by P1-I15 under decision P1-D06 (decided under the owner's delegation; not owner-approved) |
| Version | 0.1.0 (2026-12-21) |
| Related | `qeq/core/ports.py` (`UnitOfWork`), `qeq/data/ports.py`, `qeq/infra/memory/`, `tests/contracts/persistence/`, ADR-0004, DATA_ARCHITECTURE §4 |

## 1. What Phase 1 provides

Phase 1 has no database (P1-D06). It defines persistence **ports** and **in-memory adapters**, and a **contract suite** that every adapter must pass:
- `UnitOfWork` (`commit`, `rollback`, context manager: commit on success, roll back on an exception);
- `InstrumentRepository` (instruments by internal ID, and time-ranged external identifiers);
- `ContractSpecRepository` (contract-spec versions of a listing, by effective dates).

## 2. Semantics every adapter keeps

| Rule | Meaning |
|---|---|
| `get` / `find` | `get` raises `NotFoundError` and never returns `None`; `find` returns the record or `None` |
| Append-only | A write under an existing key appends a revision (DATA D1). Revisions stay readable (`get_revision`). Nothing is updated in place |
| Conflicts | `ConflictError` when an identifier is held by two instruments over an overlapping period, when contract-spec versions of a listing overlap, or when another unit committed first (a serialisation failure the caller retries) |
| Explicit dates | Validity-range queries (`resolve`, spec `get`/`find`) take an explicit date. No query uses "today" |
| Visibility | A unit's writes are invisible to other units until it commits; a rollback discards them |
| Serialized storage | Records are stored in their canonical encoding (ADR-0019) and decoded on read. A read never returns the caller's object |

## 3. Adapters that must pass the suite

| Adapter | Phase | How it joins the suite |
|---|---|---|
| In-memory (`qeq.infra.memory`) | P1 | In `FACTORIES` today |
| PostgreSQL `InstrumentRepository` | P2 | Add its factory to `FACTORIES` in `tests/contracts/persistence/test_persistence_contract.py` |
| PostgreSQL `ContractSpecRepository` | P2 | Same |
| PostgreSQL `UnitOfWork` (one transaction per unit; the serialisable isolation level, or an equivalent version check, for the concurrent-commit rule) | P2 | Same |

Any later repository added to `qeq.data.ports` (market data, corporate actions) gets its own tests in the same suite before its first adapter is written.

## 4. Limits

- The in-memory unit of work copies the whole store on entry. That is fine for tests and Phase 1, not for volume.
- The suite does not cover performance, migrations or SQL; those start with the P2 adapters (ADR-0004).

## Change log

| Version | Change |
|---|---|
| 0.1.0 (2026-12-21) | Created by P1-I15 |
