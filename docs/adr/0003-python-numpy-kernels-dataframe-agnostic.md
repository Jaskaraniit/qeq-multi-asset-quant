# ADR-0003: Python with NumPy kernels; dataframes only at the edges

| Field | Value |
|---|---|
| Status | Proposed (pending owner decision) |
| Date | 2026-12-18 |
| Deciders | Owner (Jaskaran Singh) |
| Related | TECH_STACK §3.1–§3.2, OD-003 |

## Context

The quantitative ecosystem is strongest in Python. Dataframe libraries make research convenient but implicit index alignment is a common source of silent numerical errors, and the choice between pandas and Polars may change.

## Decision

Use Python for all backend and quantitative code. Engine kernels (`qeq.quant`, and the numerical cores of `qeq.portfolio` and `qeq.risk`) accept NumPy `float64` arrays plus explicit metadata (timestamps, instrument IDs, annualisation factor) and do not import pandas. Dataframes (pandas initially, OD-003) are used in `qeq.data`, `qeq.research`, reports and notebooks, with tested converters at the boundaries.

## Alternatives considered

- pandas throughout — rejected for kernels: hidden alignment and dtype coercion; ties formulas to one library.
- Polars throughout — deferred: faster and stricter, but less familiar to the owner and less expected by statistical libraries.
- Compiled core (Rust/C++) from the start — rejected: premature; optimise measured hot spots later (TECH §5).

## Consequences

+ Formulas are library-agnostic, easy to test against hand calculations, and explicit about alignment.
+ Dataframe library can change without touching formulas.
− Conversion code at boundaries; must be tested.
− Python performance limits for event loops; mitigated by benchmarks and targeted optimisation.

## Amendment 1 (2026-12-22, proposed) — columnar data in Phase 2

*Reason:* decisions P2-D03 and P2-D20.

*Decision changed:* `qeq.data` and `qeq.infra.store` work with Arrow tables (PyArrow). No dataframe library is used in Phase 2. Kernels still receive NumPy `float64` arrays, which are now made from exact decimal columns by `qeq.core.analytics.decimal_column_to_float64`. PyArrow's own conversion from decimal to float is forbidden by the static rule FLOAT-BOUNDARY, because it is not correctly rounded.

*Consequences:* contract `C11-arrow` keeps PyArrow out of every other package. The ADR remains **Proposed**.
