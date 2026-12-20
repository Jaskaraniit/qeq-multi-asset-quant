# ADR-0008: Decimal for accounting and orders; float64 for analytics

| Field | Value |
|---|---|
| Status | Proposed (pending owner decision) |
| Date | 2026-12-18 |
| Deciders | Owner (Jaskaran Singh) |
| Related | BACKTESTING_SPEC §8; QUANT_ENGINE_SPEC §4.3 |

## Context

Broker statements, fees and cash balances must reconcile exactly; binary floating point cannot represent many decimal amounts exactly. Analytics need fast vectorised arithmetic.

## Decision

All money, quantities and prices in orders, executions and ledger entries use Python `Decimal` with explicit rounding rules per currency and instrument (minor units, tick sizes, lot sizes). The same ledger code books backtest, paper and live activity. NAV series are converted to `float64` once, at the boundary to `qeq.quant`; all analytics use `float64`.

## Alternatives considered

- float64 everywhere — rejected: reconciliation against brokers would need tolerances that can hide real breaks.
- Integer minor units everywhere — workable for cash, awkward for prices with sub-minor tick sizes and fractional quantities; Decimal covers both.
- Separate fast float ledger for backtests — rejected: two accounting implementations would diverge.

## Consequences

+ Exact reconciliation; one accounting implementation.
− Decimal arithmetic is slower than float; acceptable at daily frequency, monitored by NFR-005 benchmarks.
− Conversions must be explicit and tested.
