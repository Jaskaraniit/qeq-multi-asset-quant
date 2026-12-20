# ADR-0007: One metric registry as the only source of metric definitions

| Field | Value |
|---|---|
| Status | Proposed (pending owner decision) |
| Date | 2026-12-18 |
| Deciders | Owner (Jaskaran Singh) |
| Related | QUANT_ENGINE_SPEC §2, §3, §9 |

## Context

Different modules computing "Sharpe ratio" or "VaR" with different conventions is a common, silent source of contradictory numbers.

## Decision

All performance, risk and statistical metrics, estimators and decompositions are defined in `QUANT_ENGINE_SPEC.md`, implemented only in `qeq.quant`, and accessed through a versioned `MetricRegistry`. Results carry status codes rather than NaN/inf. Definition changes create new versions; old versions stay available. CI checks that spec and registry agree and that no other module implements a registered metric.

## Alternatives considered

- Shared utility functions without a registry or versions — rejected: no protection against drift or silent redefinition.
- Using a third-party analytics package as the definition — rejected: conventions are not under QEQ's control and may change between releases.

## Consequences

+ One number, one definition, everywhere (reports, risk limits, research).
+ Historical results remain explainable after definitions evolve.
− Registry overhead for adding metrics; every new metric needs spec text and golden cases.

## Amendment 1 (2026-12-19, proposed) — adjusted variants and pre-implementation corrections

*Reason:* independent review findings 4 and 7.

*Decision added:*
1. **Variants are separate IDs.** A materially different calculation, such as autocorrelation-adjusted annualisation, is registered as a separate ID (`annualized_volatility_ac@1`, `sharpe_ratio_ac@1`). It is never a convention switch that changes the value of an existing ID. Reports show related IDs side by side.
2. **Pre-implementation corrections.** Before a definition is first implemented and accepted, draft defects may be corrected under the same ID, provided the change is listed in the owning document's change log and in a review response, and approved by the owner (OD-030). After implementation, every change is a new version.
3. **Inventory.** The specification keeps a registry inventory with counts (QUANT §3.4), and CI checks it against the defined IDs, so documents cannot misreport how many metrics exist.

*Owner decision (2026-12-19):* point 2 (pre-implementation corrections) was approved as OD-030; point 1 was applied through OD-028 (further adjusted variants deferred, existing definitions preserved). The ADR as a whole remains **Proposed** until Phase 0 is accepted.
