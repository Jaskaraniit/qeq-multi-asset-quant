# ADR-0006: Hybrid backtesting: event-driven authoritative engine plus vectorised exploratory path

| Field | Value |
|---|---|
| Status | Proposed (pending owner decision) |
| Date | 2026-12-18 |
| Deciders | Owner (Jaskaran Singh) |
| Related | BACKTESTING_SPEC §2, §13 |

## Context

Vectorised backtests are fast but make look-ahead easy and cannot model partial fills, path-dependent constraints, cash, margin or corporate actions as events. Event-driven engines mirror live trading but are slower.

## Decision

The event-driven engine is the only source of authoritative results. It uses explicit decision and execution times, a deterministic event ordering and the shared accounting and fill/cost models. A vectorised path exists for exploratory signal screening, reuses the same signal code and PIT data, labels its results `EXPLORATORY_VECTORISED`, and is checked against the event-driven engine by a consistency test.

## Alternatives considered

- Vectorised only — rejected: realism and bias-control limitations.
- Event-driven only — acceptable, but parameter screening becomes slow; the vectorised path is cheap to keep if it is clearly non-authoritative.
- Adopting an existing open-source backtesting framework — rejected: QEQ must define its own timing, accounting and bias semantics end to end and keep them consistent with paper/live trading.

## Consequences

+ Realistic, auditable results with the same code path as paper/live.
+ Fast exploration remains possible.
− Two paths to keep consistent (covered by a test).
− Event-driven performance must be watched (NFR-005).
