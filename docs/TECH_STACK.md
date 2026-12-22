# QEQ — Technology Stack

| Field | Value |
|---|---|
| Status | Accepted with Phase 0 (owner, 2026-12-19) — recommendations, nothing installed yet |
| Version | 0.3.0 (2026-12-22) — PostgreSQL 17, psycopg 3; pandas and DuckDB not in Phase 2 (P2-I01). 0.2.0 (2026-12-19) — Python 3.13 recorded (OD-001; see `PHASE0_OWNER_DECISIONS.md`) |
| Related | ADR-0002, ADR-0003, ADR-0004, ADR-0008, ADR-0012, ADR-0013 |

## 1. Selection criteria

Each technology is judged on, in order:

1. **Correctness support** — does it help us get numbers right (types, precision, testability)?
2. **Fit to scale** — daily-frequency research on ≤ 10⁸ rows; a single operator.
3. **Operational cost** — processes to run, upgrade burden, failure modes, money.
4. **Windows + Linux parity** — the owner develops on Windows/PowerShell; deployment will be Linux containers.
5. **Longevity and community** — maintained, documented, widely understood (important for a portfolio piece).
6. **Popularity is not a criterion by itself.**

**Python 3.13 is the owner-approved interpreter (OD-001, 2026-12-19).** Exact dependency versions are pinned in Phase 1 after verifying that every dependency ships wheels for Python 3.13 on Windows and Linux; if a required dependency does not, the owner decides between a substitute and a different interpreter version before work continues.

## 2. Summary

| Concern | Choice | Phase introduced | Alternatives considered |
|---|---|---|---|
| Language (backend, quant) | Python 3.13 (CPython; owner decision OD-001) | P1 | Rust/C++ core (deferred: only for measured hot spots), Julia |
| Environment & dependencies | `uv` with committed lockfile | P1 | Poetry, pip-tools, conda |
| Numerical core | NumPy (`float64`) | P1 | — |
| Tabular data | pandas (with PyArrow-backed dtypes) at research edges; not a runtime dependency in P2 (P2-D20) | P3 | Polars (OD-003) |
| Scientific computing | SciPy | P3 | — |
| Statistics / econometrics | statsmodels | P3/P7 | linearmodels, hand-rolled |
| Convex optimisation | CVXPY with open-source solvers (Clarabel, OSQP, SCS) | P4 | scipy.optimize only; commercial solvers (MOSEK, Gurobi) |
| Clustering (HRP) | `scipy.cluster.hierarchy` | P4 | scikit-learn |
| Relational database | PostgreSQL **17** (the only supported major version, P2-D07) | P2 | SQLite, MySQL |
| Time-series storage | Parquet files (partitioned) read with PyArrow; DuckDB is not used in P2 (P2-D20) | P2 | TimescaleDB, ClickHouse, Arctic-style stores |
| DB access & migrations | SQLAlchemy 2.x Core (no ORM) + Alembic, with psycopg 3 | P2 | Django ORM, raw SQL, asyncpg |
| Data validation (schemas) | Pydantic v2 for configs/DTOs; explicit validation rules in `qeq.data` | P1 | pandera, Great Expectations |
| Backend framework | FastAPI + Uvicorn | P8 | Litestar, Django REST |
| Job processing | PostgreSQL-backed queue | P8 | Celery/Dramatiq + Redis, RQ |
| Cache / pub-sub | None initially; Postgres `LISTEN/NOTIFY`; Redis only on trigger (ADR-0013) | P8+ | Redis from day one |
| Frontend | React + TypeScript + Vite | P8 | Svelte, server-rendered templates, Streamlit/Dash |
| Real-time UI | WebSocket (FastAPI native) | P8 | SSE, polling |
| CLI | Typer | P1 | Click, argparse |
| Task runner | nox (Python, cross-platform) | P1 | make (poor on Windows), just, invoke |
| Testing | pytest, Hypothesis, pytest-benchmark, a local PostgreSQL 17 server (P2-D08) | P1 | unittest |
| Static analysis | Ruff (lint + format), mypy (strict on engines), import-linter | P1 | pyright, flake8/black |
| Logging | structlog (JSON) | P1 | stdlib logging only |
| Metrics / tracing | Prometheus client + OpenTelemetry | P9/P13 | — |
| Containers | Docker, Docker Compose | P2 (Postgres only), P8 (full stack) | Podman |
| CI | GitHub Actions, Windows + Linux matrix | P1 | GitLab CI |
| Secrets | OS keyring (local) → cloud secret manager (P13) | P9 | `.env` files (rejected for broker secrets) |

## 3. Detailed rationale

### 3.1 Python as the primary language (ADR-0003)

- **Advantages:** unmatched quantitative ecosystem (NumPy, SciPy, statsmodels, CVXPY); fastest path from formula to tested code; the owner is already learning it; ubiquitous in quant hiring.
- **Disadvantages:** interpreter overhead in event loops; dynamic typing; packaging complexity.
- **Mitigations:** vectorise inside engines where it does not compromise event semantics; strict typing (`mypy --strict`) on engine packages; `uv` lockfiles; measure before optimising. If the event loop becomes a measured bottleneck (NFR-005), candidates are Numba for numeric kernels or a Rust extension for the event loop — not before.
- **Operational cost:** low.

### 3.2 NumPy core; dataframes only at the edges (ADR-0003)

Engine kernels in `qeq.quant`, `qeq.portfolio` and `qeq.risk` accept NumPy arrays plus explicit metadata (timestamps, instrument IDs, annualisation factor). Dataframes are used in `qeq.data`, `qeq.research` and notebooks.

- **Why:** formulas become library-agnostic and easy to test against hand calculations; no hidden index alignment (a frequent source of silent errors in pandas); the dataframe choice (OD-003) can change without touching formulas.
- **pandas vs Polars:** pandas is recommended initially because the owner is learning it, the statistical ecosystem expects it, and data volumes are modest. Polars is faster and stricter and remains a candidate for the ingestion pipeline if profiling justifies it. Mixing both adds cognitive load, so only one is adopted per module.
- **Disadvantage:** conversion code at boundaries; mitigated by a small set of tested converters in `qeq.data`.

### 3.3 SciPy, statsmodels, CVXPY (ADR-0012)

- **SciPy:** distributions, root finding, hierarchical clustering, non-convex fall-back optimisation.
- **statsmodels:** OLS with heteroskedasticity- and autocorrelation-consistent (HAC/Newey–West) standard errors, unit-root and cointegration tests. Used in `qeq.validation` and `qeq.research`; core metrics (alpha/beta) are implemented directly in `qeq.quant` and cross-checked against statsmodels in tests.
- **CVXPY:** declarative convex problems mean constraints are written once and read like the maths in `PORTFOLIO_ENGINE_SPEC.md`; solver-independent; reports precise status codes. Open-source solvers suffice for QEQ's problem sizes (≤ a few thousand assets).
  - *Disadvantages:* problem compilation overhead (≈ tens of ms) per solve — significant in large walk-forward sweeps; mitigated with CVXPY parameters (`cp.Parameter`) so problems compile once per structure.
  - *Not convex:* cardinality constraints and minimum-lot rounding need mixed-integer solvers; deferred (OD-008).

### 3.4 Storage: PostgreSQL + Parquet/DuckDB (ADR-0004)

| Data | Store | Why |
|---|---|---|
| Reference data (instruments, listings, identifiers, calendars, corporate actions, fee schedules) | PostgreSQL | Relational integrity, constraints, bitemporal validity ranges, transactional updates |
| Catalog and lineage (batches, snapshots, quality issues) | PostgreSQL | Transactional, queried by ID |
| Research records (strategies, experiments, runs, manifests) | PostgreSQL | Relational, small |
| Orders, executions, ledger, audit log (P9+) | PostgreSQL | ACID transactions are non-negotiable for trading state |
| Bulk time series (bars, quotes, signals, run outputs) | Parquet files | Columnar, compressed, immutable files map directly to snapshots; zero server cost; portable |
| Analytical queries over time series | DuckDB (embedded) / PyArrow | Fast SQL over Parquet without a server |

- **Advantages:** two well-understood components; immutability of Parquet files gives reproducibility almost for free; Postgres is free and runs on Windows natively or in Docker.
- **Disadvantages:** two stores means consistency between catalog and files must be managed (DATA §5.4 specifies write-then-register ordering); Parquet is not suited to high-frequency small writes (live ticks) — live data is buffered and flushed in batches, and intraday/tick scale is reassessed in P11.
- **Rejected for now:** TimescaleDB (adds an extension and operational coupling before volume justifies it; remains the first candidate if needed); a separate Redis/Kafka layer; SQLite as system of record (weak concurrency for API + workers + trading daemon, and migrating later is costly).
- **Operational cost:** one database server; a directory tree for Parquet with backups (SEC §10).

### 3.5 FastAPI (P8)

- **Advantages:** typed request/response models via Pydantic shared with configuration code; automatic OpenAPI; native async and WebSockets; small surface.
- **Disadvantages:** no built-in admin, auth or ORM (we want explicit control anyway); async pitfalls when calling CPU-bound engines — engines are never called inside the event loop; heavy work is always a job.
- **Operational cost:** one ASGI process behind a reverse proxy in hosted deployments.

### 3.6 Background jobs without Redis (ADR-0013)

A Postgres table with `SELECT … FOR UPDATE SKIP LOCKED` (directly, or through a maintained Postgres-backed queue library evaluated in P8) gives durable, transactional job submission — a job and the record that triggered it commit atomically. At QEQ's job rates (tens to thousands per day) this is ample. Redis is introduced only on a trigger listed in ADR-0013.

### 3.7 Frontend: React + TypeScript (P8)

- **Advantages:** strong typing end-to-end with a generated API client; mature charting and data-grid ecosystems; transferable skill.
- **Disadvantages:** a second language and toolchain; build tooling churn. Low-code dashboards (Streamlit/Dash) were considered — faster to start, but they couple UI to Python processes, have weak state management for trading screens, and are harder to secure for multi-user use.
- **Mitigation:** the UI is deferred to P8; R1 uses notebooks and CLI. Chart library choice is OD-014.

### 3.8 Tooling for Windows parity

- `uv` and `nox` run identically in PowerShell and bash; no Makefiles.
- All paths through `pathlib`; no shell-specific scripts in the critical path. Where scripts are unavoidable, both `.ps1` and `.sh` variants exist and are tested in CI.
- Line endings normalised via `.gitattributes`.
- PostgreSQL on Windows: native installer **or** Docker Desktop; the integration test suite supports both via a connection URL.

## 4. Operational cost summary

| Phase range | Always-on processes | Monthly cash cost (estimate) |
|---|---|---|
| P1–P7 | Postgres (local) | ≈ 0 (excluding data subscriptions, OD-004) |
| P8–P9 | Postgres, API, worker(s), paper-trading daemon (local) | ≈ 0 |
| P10 | As above on an always-on host | Host dependent (OD-012) |
| P13 | Managed Postgres, containers, object storage, monitoring | Provider dependent (OD-012) |

## 5. Explicitly deferred technologies and their triggers

| Technology | Trigger for adoption |
|---|---|
| Redis | Live market-data fan-out to > 1 consumer process with latency needs Postgres cannot meet; or job throughput > ~100/s |
| TimescaleDB / ClickHouse | Intraday/tick data where Parquet partition scans exceed latency targets (DATA §12) |
| Kubernetes | Multi-node deployment with > 5 services — not expected in the roadmap |
| Numba / Rust extension | NFR-005 or NFR-006 missed after algorithmic optimisation |
| Commercial optimiser | Mixed-integer constraints adopted (OD-008) or open solvers fail accuracy tests |
| MLflow or similar | Experiment volume/UI needs exceed the built-in tracking (RV §6) |

## 6. Change log

| Version | Change |
|---|---|
| 0.3.0 (2026-12-22) | §2: PostgreSQL 17, psycopg 3, a local server instead of Testcontainers; pandas and DuckDB not in Phase 2 (P2-I01; P2-D07, P2-D08, P2-D20) |
| 0.2.0 (2026-12-19) | Python 3.13 recorded as the owner-approved interpreter (OD-001); wheel verification remains a P1 task |
| 0.1.0 (2026-12-18) | Initial draft |
