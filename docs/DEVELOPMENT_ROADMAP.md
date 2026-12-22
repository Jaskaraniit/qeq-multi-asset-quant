# QEQ — Development Roadmap

| Field | Value |
|---|---|
| Status | Accepted with Phase 0 (owner, 2026-12-19) — plan only. P0 is accepted. P1 is merged but **not accepted**. P2 is authorised to begin, with planning first (owner, 2026-12-22). No later phase is authorised |
| Version | 0.3.14 (2026-12-22) — P2 planning approved in principle, OD-029 timing amended (P2-D15); 0.3.13 (2026-12-22) — P2-D15 shown as proposed; 0.3.12 (2026-12-22) — P1 and P2 status; 0.3.11 (2026-12-20) — P1 status: P1-I05 merged, P1-I06 authorised; 0.3.10 — P1-I04 merged, P1-I05 authorised; 0.3.9 — P1-I03 merged, P1-I04 authorised; 0.3.8 — P1-I02 merged, P1-I03 authorised; 0.3.7 — P1-I01 merged, P1-I02 authorised; 0.3.6 — P1 scope amended (P1-D01) |
| Related | `PRD.md` §5–§8, `TESTING_STRATEGY.md` §12, `OPEN_DECISIONS.md` |

## 1. Rules for every phase

1. **Authorisation:** a phase starts only when the owner authorises it in writing. Phase 0 being complete does not authorise Phase 1.
2. **Dependencies:** a phase starts only when every phase it depends on has been accepted (§3), except where "may overlap" is stated.
3. **Acceptance:** evidence pack (TESTING_STRATEGY §12) → independent review → owner sign-off. The implementer never declares its own phase accepted.
4. **Honest status:** anything not meeting acceptance criteria is listed as a known limitation; nothing is presented as implemented before acceptance (NFR-014).
5. **Specification first:** if implementation reveals a specification gap, the specification (and an ADR if architectural) is updated in the same phase, through the change process in `docs/README.md` §5.
6. **Blocking decisions:** open decisions marked as blocking a phase (OPEN_DECISIONS) must be resolved before that phase starts.

Relative size: S (≈ 1–2 weeks), M (≈ 3–5 weeks), L (≈ 6–10 weeks), XL (> 10 weeks) of part-time solo work — indicative only.

## 2. Phase dependency graph

```mermaid
flowchart TD
    P0["P0 Definition & architecture"] --> P1["P1 Engineering foundation & domain kernel"]
    P1 --> P2["P2 Market data infrastructure v1"]
    P1 -.may overlap kernels.-> P3
    P2 --> P3["P3 Quantitative analytics engine"]
    P3 --> P4["P4 Portfolio construction engine"]
    P2 --> P5
    P3 --> P5
    P4 --> P5["P5 Backtesting engine v1"]
    P3 --> P6["P6 Risk engine v1"]
    P5 --> P6
    P5 --> P7["P7 Strategy research & statistical validation"]
    P6 --> P7
    P7 --> R1(("R1 Research core"))
    P7 --> P8["P8 API, jobs & research UI"]
    P8 --> P9["P9 Execution infrastructure & paper trading"]
    P6 --> P9
    P9 --> P10["P10 Live trading pilot (gated)"]
    P7 --> P11["P11 Multi-asset: futures, FX, digital assets, intraday"]
    P11 --> P12["P12 Options"]
    P10 --> P13["P13 Multi-user, cloud & hardening"]
    P12 --> P13
```

Critical path to the first useful release (R1): P1 → P2 → P3 → P4 → P5 → P6 → P7. Data infrastructure (P2) precedes every quantitative capability that consumes real data; paper trading (P9) precedes live trading (P10).

## 3. Phases

### P0 — Product definition & technical architecture (**accepted by the owner, 2026-12-19**)

| Item | Content |
|---|---|
| Objective | Define requirements, architecture, specifications and plan before any production code |
| Scope | The documents in `docs/`; ADRs; open decisions |
| Dependencies | None |
| Expected modules | None (documentation only) |
| Deliverables | 15 required deliverables plus `RESEARCH_AND_VALIDATION_SPEC.md`, `PHASE0_REVIEW_CHECKLIST.md` and, after independent review, `PHASE0_REVIEW_RESPONSE.md` |
| Testing | Manual consistency review; mechanical cross-reference check (links, IDs) |
| Acceptance criteria | Every Phase 0 requirement traced in `PHASE0_REVIEW_CHECKLIST.md`; no unresolved cross-reference; blocking open decisions for P1 resolved by the owner |
| Risks | Over-specification before contact with data; mitigated by allowing spec changes through the change process |

### P1 — Engineering foundation & domain kernel (size M) — **P1-I01 to P1-I16 merged, not accepted (2026-12-21)**

| Item | Content |
|---|---|
| Objective | A repository, toolchain and kernel that make correct work the easy path |
| Scope | **Amended by owner decision P1-D01 (2026-12-20):** the scope is the owner's Phase 1 brief as planned in `phase1/PHASE1_IMPLEMENTATION_PLAN.md` §3. That covers repository and structure; Python 3.13 with uv; packaging and configuration; logging, structured errors and observability foundations; deterministic identifiers and time; Decimal monetary primitives; float analytics primitives; asset-agnostic domain types (instrument, asset class, currency, exchange and calendar references, market-data observations, orders and executions, portfolio and positions, corporate actions) as **value types, invariants and interfaces only**; validation; serialization and schema versioning; persistence boundaries (protocols and in-memory adapters, no database); testing infrastructure; CI quality gates; onboarding. It is delivered in 16 increments (`phase1/PHASE1_TASK_BREAKDOWN.md`). Ingestion, ledger and simulation, and the order state machine remain in P2, P5 and P9 |
| Dependencies | P0 accepted by the owner. Decisions OD-001 (Python 3.13), OD-018 (repository private initially; licence deferred until the repository is made public), OD-019 (no reuse of earlier work) and OD-030 were recorded on 2026-12-19 |
| Expected modules | `qeq.core`, `qeq.assets` (equity, etf), `qeq.cli` (skeleton), `qeq.infra.config`, `qeq.infra.logging`, `tools/` |
| Deliverables | Working CI; evidence-pack command; kernel with tests; contributor guide |
| Testing | Unit + property tests for `Money` (no cross-currency arithmetic, Decimal rounding rules), time types (UTC enforcement, session-date conversions), IDs; CI green on both OSes |
| Acceptance criteria | `uv run nox` passes on the owner's Windows machine and in CI; import contracts enforced (a deliberate violation fails CI); docs checker passes; FR-PLAT-006 met: multi-asset readiness tests pass (core types represent the synthetic future, FX, option and fractional digital-asset specs); no business logic beyond the kernel |
| Risks | Tooling friction on Windows (mitigation: CI Windows runner from day one); over-engineering the kernel (mitigation: REPO §5 rule) |

### P2 — Market data infrastructure v1 (size L) — **planning approved in principle (owner, 2026-12-22); implementation not started**

Planned in `phase2/PHASE2_IMPLEMENTATION_PLAN.md`. The owner authorised beginning P2 although rule 2 of §1 asks for an accepted P1; P2 cannot be accepted before P1 (P2-D01). On 2026-12-22 the owner approved P2-D15: OD-029's assessments and approvals are required before *authoritative use* of each dataset, not before the phase. No provider or dataset has been approved.

| Item | Content |
|---|---|
| Objective | Trustworthy, point-in-time daily data for equities and ETFs in India and the US |
| Scope | PostgreSQL schema + Alembic (reference, catalog tables); Parquet curated store with write-then-register ordering; raw landing; file-import provider adapter; normalisation; validation rules V01–V12; availability classes, revision basis and availability profiles (DATA §5.2); corporate-action storage and PIT adjustment factors; calendars and session schedules (NSE, BSE, US venues); instrument/listing/identifier model with time-ranged identifiers; PIT universe membership; FX and risk-free rate series; snapshots; `PitReader`; one network provider adapter **only if** OD-004 selects one |
| Dependencies | P1; OD-004 (provider), OD-013 (calendar source) and OD-024 (base currency) resolved. **Before authoritative use of a dataset** (amended by the owner, P2-D15): its availability and revision-risk assessment completed and owner-approved (OD-029, DATA §5.2.3) |
| Expected modules | `qeq.data.*`, `qeq.infra.db`, `qeq.infra.store` |
| Deliverables | Ingestion CLI; data-quality report; snapshot creation; PIT read API; sample dataset with known issues for tests |
| Testing | Integration tests (Postgres, Parquet); property tests for PIT reads (TESTING §5); validation-rule tests with seeded defects; corporate-action factor tests vs. hand calculations; calendar tests for known holidays and special sessions; benchmark for PIT read (TESTING §8) |
| Acceptance criteria | FR-DATA-001…009, 013, 014 met; every row carries an availability class and no backfill is classed `OBSERVED` (BC-20); a correction ingested later is invisible to earlier knowledge times; re-ingesting the same file is idempotent; snapshot IDs stable on rebuild; every record traceable to a raw file checksum |
| Risks | Free data lacks delisted securities/corporate actions (→ universe completeness flag, OD-004); provider identifier quirks; Indian corporate-action data quality; calendar special sessions |

### P3 — Quantitative analytics engine (size M)

| Item | Content |
|---|---|
| Objective | The central metric registry, implemented exactly as specified |
| Scope | `MetricRegistry`, `MetricResult`, statuses/warnings; return construction (TWR, MWR); every metric in QUANT §6, including the serial-correlation metrics (QUANT §6.20–§6.22); estimators and decompositions in QUANT §7; registry ↔ spec consistency check |
| Dependencies | P2 (for real-data examples and rate series); kernel work may overlap with late P2 |
| Expected modules | `qeq.quant` |
| Deliverables | Registry with all metrics; golden case library; metric documentation generated from the registry |
| Testing | Golden cases for every metric and status code; property tests (TESTING §5); independent cross-checks (TESTING §4.2); benchmark NFR-006; mutation testing baseline |
| Acceptance criteria | FR-QUANT-001…005; NFR-001, NFR-006; no metric implemented outside `qeq.quant` (contract C8 active); every edge case in QUANT §8 tested |
| Risks | Ambiguities discovered in definitions (→ spec update + version bump); floating-point edge cases near tolerances |

### P4 — Portfolio construction engine (size L)

| Item | Content |
|---|---|
| Objective | Constrained allocation with deterministic failure handling |
| Scope | All methods in PORT §4, including both HRP methods and the min-variance cost modes; constraints PORT §5.1–§5.5; covariance diagnostics/repair; solver wrapper and status mapping; infeasibility diagnosis; fallback policies; `AllocationResult`; weights-to-quantities sizing |
| Dependencies | P3 |
| Expected modules | `qeq.portfolio`, sizing in `qeq.execution.ems` |
| Deliverables | Allocation API; efficient-frontier utility; diagnostics report |
| Testing | Closed-form cases; property tests; failure-path tests for every status and fallback; solver cross-checks; performance benchmark |
| Acceptance criteria | FR-PORT-001…004; every failure path produces the documented status and diagnostics; no silent fallback |
| Risks | Solver numerical issues on ill-conditioned inputs; CVXPY compile overhead in sweeps (→ parameterised problems) |

### P5 — Backtesting engine v1 (size XL)

| Item | Content |
|---|---|
| Objective | Authoritative, bias-resistant daily simulation for equities/ETFs |
| Scope | Event model and ordering; clock and schedules; decision/execution views; fill models (BT §6.2); cost model with fee schedules; partial fills; corporate-action handling; double-entry ledger (`qeq.accounting`); cash, settlement, multi-currency, short selling with borrow fees, margin borrowing; benchmark comparison; Brinson–Fachler attribution; run manifest; outputs; vectorised exploratory path + consistency test |
| Dependencies | P2, P3, P4; OD-031 decided before fill models are implemented |
| Expected modules | `qeq.backtest`, `qeq.accounting`, `qeq.execution.simulation`, `qeq.execution.ems` |
| Deliverables | `qeq backtest run` CLI; run store; standard backtest report; reference runs with baselines |
| Testing | Bias canaries BC-01…BC-10, BC-12…BC-19, BC-21; accounting property tests; hand-booked ledger scenarios; manifest reproduction (NFR-002/003); benchmark NFR-005 |
| Acceptance criteria | FR-BT-001…009; every canary detected; reproduced run bit-identical on the same platform; authoritative/non-authoritative flags enforced |
| Risks | Scope creep (multi-asset belongs to P11); performance of the Python event loop (measure first, optimise hot spots); corporate-action edge cases |

### P6 — Risk engine v1 (size M)

| Item | Content |
|---|---|
| Objective | Risk measurement, stress testing and limits for simulated portfolios |
| Scope | RISK §3–§6 and RISK §8–§10 (margin monitoring limited to cash/short accounts); scenario library v1 (OD-017); limit model and breach lifecycle; risk reports in backtests |
| Dependencies | P3, P5 |
| Expected modules | `qeq.risk` (except `pretrade`, which is P9) |
| Deliverables | `RiskReport`; stress-test CLI; limit configuration format |
| Testing | RISK §13 (decomposition identities, VaR back-testing on simulated data, limit tables) |
| Acceptance criteria | FR-RISK-001…007 for simulated portfolios; all risk numbers come from registered metrics |
| Risks | Proxy mapping for short-history instruments; scenario data availability for Indian markets |

### P7 — Strategy research & statistical validation (size L)

| Item | Content |
|---|---|
| Objective | Disciplined research workflow with overfitting controls |
| Scope | Strategy contract; reference strategies (RV §3, price-based factors only unless OD-009 resolved); signal evaluation; parameter search with trial logging; experiment tracking with pre-registered plans and holdout ledger; regression/hypothesis tools; walk-forward with purge/embargo; CPCV; bootstrap/Monte Carlo; multiple testing; PSR/DSR/PBO; robustness; research report |
| Dependencies | P5, P6 |
| Expected modules | `qeq.research`, `qeq.validation` |
| Deliverables | Research CLI and notebook templates; tear sheet; at least two fully documented example studies |
| Testing | RV §13 (coverage tests, synthetic null pipeline, PSR/DSR/PBO checks); BC-06, BC-11 |
| Acceptance criteria | FR-RES-001…004, FR-VAL-001…005; synthetic-null false-positive rate within tolerance; R1 release criteria (PRD §5.2) met |
| Risks | Computational cost of sweeps (job parallelism arrives in P8; keep P7 sweeps modest); fundamentals data unavailability limits factor research |

### P8 — API, job processing & research UI (size L)

| Item | Content |
|---|---|
| Objective | Make the platform operable as a service with a web interface |
| Scope | FastAPI app (`/api/v1`), OpenAPI schema, problem-details errors, idempotency; local authentication and RBAC; Postgres-backed job queue and workers; WebSocket streams for jobs and later trading topics; React + TypeScript UI (read-mostly: data catalogue, runs, reports, risk); generated TypeScript client |
| Dependencies | P7; OD-014 |
| Expected modules | `qeq.api`, `qeq.app` (expanded), `qeq.infra.jobs`, `frontend/` |
| Deliverables | Running local stack via Docker Compose and natively; UI for runs/reports/risk |
| Testing | API contract and authz matrix tests; job-queue integration (crash/retry/idempotency); frontend unit + a few Playwright flows |
| Acceptance criteria | FR-PLAT-002…005 (single-user); API exposes no business logic beyond `qeq.app`; no metric computed in the frontend |
| Risks | UI scope creep; async/CPU-bound mixing in FastAPI (→ all heavy work in jobs) |

### P9 — Execution infrastructure & paper trading (size XL)

| Item | Content |
|---|---|
| Objective | Full order lifecycle against a paper broker, with all controls that live trading will use |
| Scope | Order model; execution-report journal and derived order status (EXEC §5.2–§5.6); OMS persistence; pre-trade checks (RISK §11); EMS (immediate, TWAP); `PaperBrokerAdapter` with shared simulation models; real-time market-data adapter (OD-004/OD-011); strategy runtime in the trading daemon; manual and automated modes; reconciliation (paper); kill switch; execution reports; hash-chained audit log; monitoring-mode risk; alerts (in-app); runbooks |
| Dependencies | P6, P8; OD-011 (market-data/broker API for real-time data) |
| Expected modules | `qeq.execution` (except `live`), `qeq.risk.pretrade`, `qeq.infra.secrets`, trading daemon entry point |
| Deliverables | Paper-trading daemon; trading screens in UI (orders, positions, breaches, kill switch); runbooks |
| Testing | EXEC §14 (state machine, no-bypass, recovery/crash injection, reconciliation breaks); RISK §13 pre-trade tests; audit-chain tamper test; paper/backtest consistency check |
| Acceptance criteria | FR-DATA-010; FR-EXEC-001…006, 008–010; FR-RISK-008; ≥ 20 consecutive paper sessions without unexplained breaks at phase exit (the 60-session requirement is the P10 entry criterion) |
| Risks | Real-time data costs/licensing; daemon reliability on a personal machine; complexity of state handling |

### P10 — Live trading pilot (gated) (size M)

| Item | Content |
|---|---|
| Objective | Prove the live path safely with one broker, one market and small capital |
| Scope | One `LiveBrokerAdapter` (OD-011) with conformance and sandbox certification; live gates G1–G6; live authorisation workflow; live reconciliation; broker-side limits configured; dedicated always-on host (OD-012); WAL-based backups; incident drills; manual mode first, automated mode only for strategy versions meeting G5 |
| Dependencies | P9 accepted; ≥ 60 consecutive paper sessions without unexplained reconciliation breaks for the strategy versions to be traded; OD-011, OD-012, OD-022 resolved |
| Expected modules | `qeq.execution.live`, adapter package |
| Deliverables | Certified live adapter; signed live authorisation; pilot report after a defined period (e.g. 20 sessions) |
| Testing | All live-gate tests; certification run; restore drill on the live host; kill-switch drill in production with zero open positions |
| Acceptance criteria | FR-EXEC-005 (live), FR-EXEC-007; NFR-007; pilot completes with zero unexplained breaks and zero limit bypasses; all incidents documented |
| Risks | Broker API instability; regulatory requirements for algorithmic orders; operational mistakes (→ small capital, manual mode first) |

### P11 — Multi-asset expansion: futures, FX, digital assets, intraday (size XL)

| Item | Content |
|---|---|
| Objective | Extend data, simulation, risk and paper trading to futures, FX and digital assets; add intraday bars |
| Scope | `qeq.assets` future/fx/digital modules; futures series/contracts, roll rules, continuous series; variation margin and futures margin models; FX swap/rollover; 24×7/24×5 calendars; digital-asset fractional quantities and funding; intraday bars and quote-driven fill models; Monte Carlo VaR; bonds/commodities only if OD-002 decides |
| Dependencies | P7 (research path); P9 for paper trading of new classes; OD-002, OD-005 |
| Expected modules | `qeq.assets.*`, extensions across `data`, `backtest`, `risk`, `execution.simulation` |
| Deliverables | Multi-asset backtests; futures roll reports; paper trading for new classes |
| Testing | Asset-module conformance tests; roll and margin hand-booked ledgers; continuous-series construction tests; calendar tests for 24×7 cut-offs |
| Acceptance criteria | FR-DATA-011; FR-BT-005 (futures margin); asset-class behaviour exclusively through asset modules (no `if asset_class` branches in engines — reviewed + tested) |
| Risks | Data cost and quality for futures/digital assets; venue-specific rules; storage scale for intraday data (→ TECH §5 triggers) |

### P12 — Options (size XL)

| Item | Content |
|---|---|
| Objective | Options data, pricing, Greeks, risk and simulation |
| Scope | Option reference data and corporate-action adjustments; QUANT §10 models; implied volatility and surfaces; option risk (full revaluation stress, Greeks aggregation); expiry/exercise/assignment in simulation; option margin models; paper trading for options |
| Dependencies | P11; OD-015 |
| Expected modules | `qeq.assets.option`, `qeq.quant` (derivatives), extensions to risk/backtest |
| Deliverables | Option analytics; option strategies in research; option risk reports |
| Testing | Pricing vs. textbook values and put–call parity; Greeks vs. finite differences; American lattice convergence; expiry ledger scenarios |
| Acceptance criteria | FR-DATA-012; pricing tests at T3; expiry/assignment handled through events with correct ledgers |
| Risks | Data volume (chains); early-exercise and dividend modelling; margin complexity |

### P13 — Multi-user, cloud deployment & operational hardening (size L)

| Item | Content |
|---|---|
| Objective | Run QEQ for a small trusted group in a hosted environment |
| Scope | OIDC + MFA; per-user data separation; container deployment; managed Postgres and object storage; infrastructure as code; SBOM and image scanning; tracing; external alert channels; data-licence enforcement in UI; penetration test |
| Dependencies | P10, P12 (or P10 alone if multi-asset is deferred); OD-012, OD-020, OD-022, OD-026 |
| Expected modules | `qeq.infra` (hosted adapters), deployment definitions |
| Deliverables | Hosted environment; operations handbook; security review report |
| Testing | Security tests (SEC §13), restore drill in cloud, load tests for expected user count |
| Acceptance criteria | FR-PLAT-005 (multi-user); NFR-009, NFR-013 in hosted environment; external security review findings resolved or accepted by the owner |
| Risks | Operating cost; data-redistribution licences; security exposure of a hosted trading system |

## 4. Requirement coverage by phase

| Requirement group | First phase | Completed by |
|---|---|---|
| FR-DATA | P2 | P12 |
| FR-QUANT | P3 | P3 (derivatives in P12) |
| FR-PORT | P4 | P4 |
| FR-BT | P5 | P11 (futures margin) |
| FR-RISK | P6 | P9 (pre-trade), P11/P12 (margin for derivatives) |
| FR-RES, FR-VAL | P7 | P7 |
| FR-EXEC | P9 | P10 |
| FR-PLAT | P1 (CLI) | P13 |

## 5. Cross-cutting technical risks

| Risk | Phases | Mitigation |
|---|---|---|
| Data quality and survivorship gaps in affordable sources | P2 onward | Quality reports; completeness flags; OD-004 decision with explicit trade-offs |
| Single-developer bandwidth | All | Strict phase gates; R1 usable on its own; defer UI and multi-asset |
| Specification drift between documents and code | All | Docs/registry consistency checks in CI (TESTING §9) |
| Performance of Python event loop | P5, P11 | Benchmarks; algorithmic fixes before native code |
| Safety of live trading | P9–P10 | Gates, kill switch, reconciliation, small pilot |
| Regulatory uncertainty | P10, P13 | OD-022 resolved before live |

## 6. Change log

| Version | Change |
|---|---|
| 0.3.14 (2026-12-22) | P2: planning approved in principle; dependency on OD-029 amended by owner decision P2-D15 |
| 0.3.13 (2026-12-22) | P2 note: OD-029 stands as written while P2-D15 is only proposed. No phase content changed |
| 0.3.12 (2026-12-22) | P1 status (merged, not accepted) and P2 status (planning). No phase content changed |
| 0.3.11 (2026-12-20) | P1 status line updated (P1-I05 merged, P1-I06 authorised). No phase content changed |
| 0.3.10 (2026-12-20) | P1 status line updated (P1-I04 merged, P1-I05 authorised). No phase content changed |
| 0.3.9 (2026-12-20) | P1 status line updated (P1-I03 merged, P1-I04 authorised). No phase content changed |
| 0.3.8 (2026-12-20) | P1 status line updated (P1-I02 merged, P1-I03 authorised). No phase content changed |
| 0.3.7 (2026-12-20) | P1 status line updated (P1-I01 merged, P1-I02 authorised). No phase content changed |
| 0.3.6 (2026-12-20) | P1 scope amended per owner decision P1-D01; P1 authorised for increment P1-I01 only. No phase moved |
| 0.3.5 (2026-12-19) | P0 marked accepted. P1 scope may be amended by the Phase 1 planning documents once the owner approves them (`phase1/PHASE1_ARCHITECTURE_DECISIONS.md`, P1-D01); until then §3 P1 stands as written |
| 0.3.1 (2026-12-19) | P5 testing adds BC-21 and the OD-031 decision is due before P5 implementation |
| 0.3.0 (2026-12-19) | P1 dependencies reflect recorded decisions OD-001, OD-018, OD-019, OD-030; P2 dependencies add OD-024 and the per-dataset OD-029 assessment. No phase moved |
| 0.2.0 (2026-12-19) | Phase scopes and acceptance criteria updated for the review corrections: P1 core types and readiness tests (asset-class phases unchanged), P2 availability classes, P3 serial-correlation metrics, P4 HRP methods and cost modes, P5 new canaries, P9 execution journal |
| 0.1.0 (2026-12-18) | Initial draft |
