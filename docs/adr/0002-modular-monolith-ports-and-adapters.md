# ADR-0002: Modular monolith with ports and adapters

| Field | Value |
|---|---|
| Status | Proposed (pending owner decision) |
| Date | 2026-12-18 |
| Deciders | Owner (Jaskaran Singh) |
| Related | SYSTEM_ARCHITECTURE §3, §5, §12 |

## Context

QEQ has many functional areas (data, quant, portfolio, backtest, risk, execution) but one operator, modest data volumes and a strong need for correctness and determinism. Microservices would add network failure modes, distributed transactions and deployment overhead.

## Decision

Build QEQ as one Python package with modules whose dependencies are enforced by import contracts (REPOSITORY_STRUCTURE §4). Engines depend on ports (Python Protocols) for anything external; adapters in `qeq.infra` or provider packages implement them. The same code runs as several processes (CLI, API, workers, trading daemon) selected at start-up.

## Alternatives considered

- Microservices per engine — rejected for now: operational cost and complexity without a scaling need; boundaries are drawn so selected parts can be extracted later (SYSTEM_ARCHITECTURE §12).
- Unstructured monolith (scripts and notebooks) — rejected: no enforceable boundaries, leading to duplicated definitions and hidden coupling.

## Consequences

+ Single deployable, simple local development on Windows and Linux, in-process calls (fast, deterministic).
+ Clear seams for testing (fake adapters) and for later extraction (trading daemon, market-data fan-out).
− Discipline required: boundaries are only as good as the import contracts and reviews.
− One language runtime for all components; CPU-heavy parts share the GIL within a process (mitigated by process-level parallelism for jobs).
