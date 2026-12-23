# Architecture Decision Records

All ADRs are **Proposed** until the owner accepts them. By decision P1-D11 (decided under the owner's delegation, 2026-12-21), an ADR becomes Accepted when the owner accepts the phase that implements it; the implementer never marks one Accepted. Format: context → decision → alternatives → consequences. Accepted ADRs are immutable; changes are made by superseding ADRs.

| ADR | Title | Status |
|---|---|---|
| [ADR-0001](0001-record-architecture-decisions.md) | Record architecture decisions | Proposed |
| [ADR-0002](0002-modular-monolith-ports-and-adapters.md) | Modular monolith with ports and adapters | Proposed |
| [ADR-0003](0003-python-numpy-kernels-dataframe-agnostic.md) | Python with NumPy kernels; dataframes only at the edges | Proposed |
| [ADR-0004](0004-postgresql-and-parquet-duckdb-storage.md) | PostgreSQL for relational and transactional data; Parquet + DuckDB for bulk time series | Proposed |
| [ADR-0005](0005-bitemporal-point-in-time-data.md) | Bitemporal, point-in-time data model | Proposed (amended 2026-12-19) |
| [ADR-0006](0006-hybrid-event-driven-backtesting.md) | Hybrid backtesting: event-driven authoritative engine plus vectorised exploratory path | Proposed |
| [ADR-0007](0007-single-metric-registry.md) | One metric registry as the only source of metric definitions | Proposed (amended 2026-12-19) |
| [ADR-0008](0008-decimal-ledger-float-analytics.md) | Decimal for accounting and orders; float64 for analytics | Proposed |
| [ADR-0009](0009-raw-prices-with-corporate-action-events.md) | Store raw prices; apply corporate actions as events | Proposed |
| [ADR-0010](0010-shared-fill-and-cost-models.md) | Shared fill and cost models for backtest, optimiser and paper trading | Proposed (amended 2026-12-19) |
| [ADR-0011](0011-live-trading-disabled-by-default-with-gates.md) | Live trading disabled by default, enabled only through multiple independent gates | Proposed |
| [ADR-0012](0012-cvxpy-open-source-solvers.md) | Convex optimisation through CVXPY with open-source solvers | Proposed |
| [ADR-0013](0013-postgres-job-queue-redis-deferred.md) | PostgreSQL-backed job queue; Redis deferred | Proposed |
| [ADR-0014](0014-internal-instrument-identity.md) | Internal instrument identity with time-ranged external identifiers | Proposed |
| [ADR-0015](0015-field-level-execution-information-availability.md) | Field-level information availability for execution models | Proposed (new 2026-12-19) |
| [ADR-0016](0016-execution-report-journal-and-derived-order-status.md) | Execution-report journal with order status derived from it | Proposed (new 2026-12-19) |
| [ADR-0017](0017-asset-agnostic-core-financial-types.md) | Asset-agnostic core financial types | Proposed (new 2026-12-19; amended 2026-12-21 by P1-D12, decided under the owner's delegation) |
| [ADR-0018](0018-kernel-domain-types-frozen-slotted-dataclasses.md) | Kernel domain types as frozen, slotted dataclasses | Proposed (new 2026-12-20; decision P1-D02 approved) |
| [ADR-0019](0019-canonical-json-and-content-hashing.md) | Canonical JSON encoding and SHA-256 content hashing | Proposed (new 2026-12-20; decisions P1-D08, P1-D24, P1-D25 approved) |
| [ADR-0020](0020-decimal-precision-and-rounding-policy.md) | Decimal precision and rounding policy for money | Proposed (new 2026-12-21; decision P1-D04 decided under the owner's delegation, not owner-approved) |
| [ADR-0021](0021-snapshot-identity-from-logical-content.md) | Snapshot identity from logical content | Proposed (new 2026-12-23; decision P2-D10 decided under the owner's delegation, not owner-approved) |

## Template

New ADRs copy the structure of any file above: header table (status, date, deciders, related), Context, Decision, Alternatives considered, Consequences.
