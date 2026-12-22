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

## Amendment 1 (2026-12-22, proposed) — exact values, and who decides what exists

*Reason:* decisions P2-D02, P2-D03, P2-D09 and P2-D20.

*Decision changed:*
- Prices, volumes and turnover are stored as `decimal128(38, 9)`, not `float64`. A value with more digits is refused.
- PostgreSQL decides whether a file exists for QEQ; the file decides what the values are. A disagreement is an error and is never resolved by picking one.
- A file is written to `staging/`, flushed, read back, renamed to a name that was never used, and then registered in one transaction.
- DuckDB is not used in Phase 2. PyArrow reads the files.

*Consequences:* a crash leaves an unregistered file, which no reader sees and a command can remove after 24 hours. Every read checks the checksum of the whole file. The ADR remains **Proposed**.
