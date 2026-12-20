# ADR-0004: PostgreSQL for relational and transactional data; Parquet + DuckDB for bulk time series

| Field | Value |
|---|---|
| Status | Proposed (pending owner decision) |
| Date | 2026-12-18 |
| Deciders | Owner (Jaskaran Singh) |
| Related | DATA_ARCHITECTURE §3, §5.4; TECH_STACK §3.4 |

## Context

QEQ needs relational integrity for reference data, catalog and trading state, and efficient columnar storage for large, append-only time series. Reproducibility requires immutable data versions. Operations must stay simple for one person on Windows.

## Decision

PostgreSQL is the system of record for reference data, catalog/lineage, research records, and (from P9) orders, executions, ledger and audit. Bulk time series are stored as immutable, partitioned Parquet files under `QEQ_DATA_ROOT`, registered in the catalog after they are durably written, and queried with DuckDB/PyArrow. Snapshots pin sets of files by checksum.

## Alternatives considered

- PostgreSQL only (including time series) — workable at daily scale, but loses cheap immutability and columnar scan performance; heavier backups.
- TimescaleDB from the start — deferred until intraday/tick volumes justify it (TECH §5).
- SQLite as system of record — rejected: weak concurrency once API, workers and trading daemon run together; later migration cost.
- Files only (no database) — rejected: no transactional integrity for trading state or catalog.

## Consequences

+ Immutable files make snapshots and reproducibility straightforward; no server for analytics.
+ ACID guarantees where they matter (trading, catalog).
− Two stores to keep consistent (write-then-register protocol, garbage collection of unregistered files).
− Parquet is unsuited to high-frequency small writes; live data is micro-batched.
