# ADR-0012: Convex optimisation through CVXPY with open-source solvers

| Field | Value |
|---|---|
| Status | Proposed (pending owner decision) |
| Date | 2026-12-18 |
| Deciders | Owner (Jaskaran Singh) |
| Related | PORTFOLIO_ENGINE_SPEC §4–§6; TECH_STACK §3.3 |

## Context

Portfolio construction requires quadratic and conic programs with many linear constraints, clear status reporting and the ability to switch solvers when one fails.

## Decision

Formulate optimisation problems in CVXPY using parameters for reuse; solve with open-source solvers in a fixed order (Clarabel, OSQP, SCS) and map their statuses to QEQ statuses with post-solve verification. Non-convex methods are either reformulated (maximum Sharpe via homogenisation; risk parity via the logarithmic-barrier formulation) or handled outside the optimiser.

## Alternatives considered

- `scipy.optimize` only — rejected as primary: general-purpose NLP solvers give weaker status information and handle many constraints poorly; kept for specific non-convex cases.
- Commercial solvers — deferred until mixed-integer needs or accuracy problems appear (OD-008).
- Hand-written solvers — rejected: high risk, little benefit.

## Consequences

+ Constraints read like the specification; solver-independent; good diagnostics.
− Problem compilation overhead; mitigated with parameters.
− Dependency on CVXPY's release cycle; pinned via the lockfile.
