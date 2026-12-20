# ADR-0009: Store raw prices; apply corporate actions as events

| Field | Value |
|---|---|
| Status | Proposed (pending owner decision) |
| Date | 2026-12-18 |
| Deciders | Owner (Jaskaran Singh) |
| Related | DATA_ARCHITECTURE §8; BACKTESTING_SPEC §7 |

## Context

Provider-adjusted price series change retroactively whenever a new corporate action occurs, embed adjustment conventions that are often undocumented, and make simulated fills happen at prices that never traded.

## Decision

Store unadjusted prices and corporate actions separately. Adjusted series for signals are derived on read, as-of a knowledge time, using only corporate actions known by then. Simulation trades and values positions at raw prices and applies corporate actions as events (quantity changes, dividend receivables, spin-offs, delistings). Provider-adjusted data is stored only as a separately flagged dataset and cannot feed authoritative backtests.

## Alternatives considered

- Use provider-adjusted prices for everything — rejected: look-ahead through future adjustments, unrealistic fill prices, opaque conventions.
- Store adjusted prices and recompute on each corporate action — rejected: overwrites history, breaks reproducibility.

## Consequences

+ Fill prices are real traded prices; dividends and splits are booked like a real account.
+ Adjustments are transparent and PIT-correct.
− Requires reliable corporate-action data and handlers for each action type; unsupported types block rather than approximate.
