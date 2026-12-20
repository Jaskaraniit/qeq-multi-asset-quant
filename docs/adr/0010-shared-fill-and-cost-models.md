# ADR-0010: Shared fill and cost models for backtest, optimiser and paper trading

| Field | Value |
|---|---|
| Status | Proposed (pending owner decision) |
| Date | 2026-12-18 |
| Deciders | Owner (Jaskaran Singh) |
| Related | BACKTESTING_SPEC §6; EXECUTION_ENGINE_SPEC §8; PORTFOLIO_ENGINE_SPEC §5.5 |

## Context

If the backtester, the cost-aware optimiser and paper trading each model costs differently, research results cannot be compared with paper results, and differences cannot be attributed.

## Decision

Fill and cost models live in `qeq.execution.simulation`, are versioned (`fill_*@n`, cost model versions), and are used by the backtester and the paper broker. The portfolio optimiser's cost term uses the same parameters expressed in weight space. A daily paper/backtest consistency check re-simulates paper-trading days with recorded data.

## Alternatives considered

- Separate models per component — rejected: unexplainable divergence.
- Paper trading through a broker's own simulated account only — kept as an optional cross-check, but QEQ's own paper broker is primary because its behaviour is known and versioned.

## Consequences

+ Comparable results from research to paper; calibration from paper fills (OD-010) improves all three at once.
− Changes to cost models affect several components and require regression baseline updates.

## Amendment 1 (2026-12-19, proposed) — unit-consistent use of shared costs

*Reason:* independent review findings 2 and 6.

*Decision added:*
- The optimiser uses the shared cost parameters as a one-off cost in units of return over the rebalancing horizon. Costs may enter only as a penalty with a dimensionless multiplier next to return-unit terms, as a budget constraint, or inside a net-of-cost return target. They are never added to a pure variance objective (PORT §4.3–§4.4, §5.5).
- Participation caps in the shared fill models depend on the fill model's execution instant: open fills use prior average volume, and close or whole-session fills use the session's volume (BT §6.4, ADR-0015).

*Owner decision (2026-12-19):* budget mode is the default when a cost model is supplied, with an explicit budget per strategy (PD-01); opening and resting-limit participation defaults of 1 % and 5 % are approved as **provisional** values pending calibration (PD-04, PD-05). The ADR remains **Proposed**.
