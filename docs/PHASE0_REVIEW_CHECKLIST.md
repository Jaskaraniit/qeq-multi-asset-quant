# QEQ — Phase 0 Review Checklist (Traceability)

| Field | Value |
|---|---|
| Status | Traceability record. Phase 0 accepted by the owner on 2026-12-19 (§14); the author did not declare acceptance |
| Version | 0.3.5 (2026-12-19) — Phase 0 closeout; 0.3.4: final review finding 13; 0.3.3: finding 12; 0.3.2: manifest provenance clarification; 0.3.1: final review finding 11 added (see `PHASE0_FINAL_REVIEW_RESPONSE.md`); 0.3.0: owner decisions recorded; see §13–§14, `PHASE0_OWNER_DECISIONS.md` and `PHASE0_FINAL_STATUS.md` |

Each row maps a requirement of the Phase 0 brief to where it is addressed. "✔ addressed" means the documentation covers it; whether it is covered *well enough* is for the reviewer and owner to decide. Section references use the abbreviations in `docs/README.md`.

## 1. Brief §2 — Independence

| Requirement | Where | State |
|---|---|---|
| No reuse of code, algorithms, documentation, outputs, UI, structure or naming from the excluded project; no inspection of its archive | `README.md` §2 (independence statement); all designs derived from cited public literature and first principles; no external archive was opened during Phase 0 | ✔ addressed |
| Independently designed architecture, naming, data models, maths, documentation | Entire set; naming conventions REPO §7 | ✔ addressed |

## 2. Brief §3 — Product vision

| Capability | Where | State |
|---|---|---|
| Multiple markets; multiple asset classes | PRD §5.1; ARCH §8; DATA §4, ARCH §9 | ✔ |
| Strategy research | RV §2–§6 | ✔ |
| Portfolio optimisation | PORT | ✔ |
| Historical backtesting | BT | ✔ |
| Risk analytics | RISK | ✔ |
| Paper trading | EXEC §8; roadmap P9 | ✔ |
| Live trading via broker integrations | EXEC §4, EXEC §10; roadmap P10 | ✔ |
| Priorities: accuracy, reproducibility, integrity, extensibility, correctness | PRD §3.1; ARCH §2 | ✔ |

## 3. Brief §4 — Asset-class architecture

| Requirement | Where | State |
|---|---|---|
| Equities, ETFs, futures, options, FX, digital assets in one architecture | ARCH §8 (`AssetClassModule`); DATA §4.3–§4.7; BT §9 | ✔ |
| Asset-specific logic via independent adapters/domain modules | ARCH §8; REPO §3 (`qeq.assets`); roadmap P11 acceptance (no asset-class branching in engines) | ✔ |
| Trading calendars and sessions; time zones | DATA §9; ARCH §10 (Time) | ✔ |
| Currency conversion | DATA §10; BT §8.4 | ✔ |
| Corporate actions; dividends and splits | DATA §4.8, DATA §8; BT §7; ADR-0009 | ✔ |
| Futures expiry; continuous contracts | DATA §4.6; BT §9 | ✔ |
| Multipliers and tick sizes | DATA §4.2, DATA §4.6; ARCH §8; PORT §8 | ✔ |
| Options expiration and Greeks | DATA §4.7; QUANT §10; BT §9 | ✔ |
| Financing and borrowing costs | BT §8.5 | ✔ |
| Fees and exchange costs | DATA §4.2 (`fee_schedule`); BT §6.3 | ✔ |
| Short selling and margin | BT §8.5; RISK §7, BT §11; PORT §5.2 | ✔ |
| Market-specific restrictions | DATA §4.2 (`trading_rule`); BT §6.5; RISK §11 | ✔ |
| No assumption of identical execution/accounting/risk across classes | ARCH §8 table, ARCH §8.1; BT §9; RISK §3 (exposure definitions per class); ADR-0017 | ✔ |
| Charter's bonds/commodities vs. brief's six classes | OD-002 | Open decision |

## 4. Brief §5 — Required modules

### A. Market data infrastructure

| Item | Where |
|---|---|
| Historical ingestion; real-time ingestion | DATA §6.1–§6.2; DATA §6.5 |
| Normalisation; validation | DATA §6.3; DATA §7 |
| Missing-data and duplicate detection | DATA §7 (V05, V06) |
| Corporate-action processing | DATA §8 |
| Point-in-time support | DATA §5; ADR-0005 |
| Historical storage | DATA §3; ADR-0004 |
| Calendar management | DATA §9 |
| Provider adapters | DATA §6.2 |

### B. Quantitative analytics engine (formula, inputs, annualisation, assumptions, edge cases for each)

| Metric | Section |
|---|---|
| Total return / CAGR / annualised return | QUANT §6.1 / QUANT §6.2 / QUANT §6.3 |
| Volatility | QUANT §6.4 |
| Sharpe / Sortino / Calmar / Omega | QUANT §6.6 / QUANT §6.7 / QUANT §6.10 / QUANT §6.11 |
| Maximum drawdown; drawdown duration; recovery duration | QUANT §6.8; QUANT §6.9 |
| VaR; CVaR | QUANT §6.12; QUANT §6.13 |
| Alpha and beta | QUANT §6.14 |
| Information ratio; tracking error | QUANT §6.16; QUANT §6.15 |
| Downside deviation | QUANT §6.5 |
| Skewness and kurtosis | QUANT §6.17 |
| Correlation and covariance | QUANT §6.18; QUANT §7 |
| Per-metric minimum observations and zero-denominator rules | QUANT §6.23 |
| Serial-correlation assumption; adjusted volatility and Sharpe | QUANT §4.2.1, QUANT §6.20–§6.22 |
| Registry inventory: the brief's 19 metric items map to 32 registered metric IDs in QUANT §6 (27 in the v0.1.0 summary table + 2 omitted drawdown IDs + 3 new), and 56 registered IDs in total | QUANT §3.4 |

### C. Portfolio construction

| Item | Where |
|---|---|
| Equal weight, market cap, mean-variance, minimum variance, maximum Sharpe, risk parity, HRP (standard and direct-distance variant), Black–Litterman | PORT §4.1–§4.8 |
| Long-only, long-short; position, sector/asset, turnover constraints | PORT §5.1–§5.4 |
| Transaction-cost-aware optimisation (unit-consistent penalty, budget or net-of-cost target) | PORT §3.4, PORT §4.3–§4.4, PORT §5.5; ADR-0010 |
| Optimisation failures; unstable covariance; infeasible constraints | PORT §6.1; PORT §6.2; PORT §6.3–§6.4 |

### D. Backtesting

| Item | Where |
|---|---|
| Event-driven / justified hybrid | BT §2; ADR-0006 |
| Simulation, signals, orders, execution, accounting | BT §3–§4, BT §6, BT §8 |
| Transaction costs, slippage, market impact, partial fills | BT §6.3–§6.4 |
| Cash management; corporate actions; margin and financing | BT §8.3; BT §7; BT §8.5 |
| Benchmark comparison; attribution | BT §10 |
| Look-ahead, survivorship, leakage, unrealistic execution prevention | BT §5; TESTING §6 |
| Field-level availability for daily execution; executable vs. ex-post prices | BT §4.1, BT §6.2; ADR-0015 |

### E. Risk management

| Item | Where |
|---|---|
| Portfolio- and position-level risk | RISK §3 |
| Asset-class and sector exposure; concentration | RISK §4 |
| Volatility targeting (exposure-capped, any initial gross) | RISK §8 |
| VaR / CVaR | RISK §3.2 (formulas QUANT §6.12–§6.13) |
| Stress testing; scenario analysis | RISK §6 |
| Drawdown, leverage, margin monitoring | RISK §5, RISK §7 |
| Correlation breakdown | RISK §9 |
| Limits and breach alerts | RISK §10 |

### F. Strategy research

| Item | Where |
|---|---|
| Momentum, mean reversion, trend following, stat arb, factor, multi-factor, pairs, regime detection | RV §3 |
| Signal evaluation; parameter optimisation | RV §4; RV §5 |
| Strategy versioning; reproducible experiment tracking | RV §6; BT §11 |

### G. Statistical validation

| Item | Where |
|---|---|
| Regression; hypothesis tests; significance; confidence intervals | RV §7 |
| Walk-forward; out-of-sample | RV §8 |
| Monte Carlo; bootstrap | RV §9 |
| Multiple testing; overfitting detection | RV §10 |
| Robustness analysis | RV §11 |

### H. Execution and trading

| Item | Where |
|---|---|
| Broker and market-data adapters | EXEC §4 |
| Order management; order state management (journal, deterministic status, recovery) | EXEC §5; ADR-0016 |
| Execution management | EXEC §7 |
| Position reconciliation | EXEC §9 |
| Pre-submission risk checks | EXEC §6; RISK §11 |
| Paper trading; live trading | EXEC §8; EXEC §10 |
| Execution reports; audit logs | EXEC §12; SEC §6 |
| Live disabled by default; explicit configuration and risk authorisation | EXEC §10 (G1–G6); ADR-0011 |

## 5. Brief §6 — Architecture requirements

| Requirement | Where | State |
|---|---|---|
| Evaluate: Python, NumPy/pandas or alternatives, SciPy/optimisation, FastAPI, PostgreSQL, time-series storage, Redis, React/TS, background jobs, WebSockets, Docker | TECH §2–§3, TECH §5 | ✔ |
| Advantages, disadvantages, operational cost, suitability; not chosen for popularity | TECH §1, TECH §3, TECH §4 | ✔ |
| Boundaries between the nine layers | ARCH §4 (layer table), ARCH §5 (dependency rules); REPO §4 (enforced contracts) | ✔ |
| Avoid unnecessary microservices; evolvable modular design | ARCH §3, ARCH §12; ADR-0002 | ✔ |

## 6. Brief §7 — Mathematical and financial correctness

| Requirement | Section |
|---|---|
| Central mathematical specification | Whole document; QUANT §2 |
| Exact formula; input data | QUANT §6 (each metric) |
| Return frequency; annualisation | QUANT §4.1–§4.2 |
| Risk-free treatment; benchmark treatment | QUANT §4.4; QUANT §4.5 |
| Missing values; numerical precision | QUANT §4.6; QUANT §4.3 |
| Zero denominators; insufficient observations | QUANT §4.8; QUANT §4.7 and QUANT §6.23 |
| Independent test cases and known examples | TESTING §8; TESTING §4 |
| No conflicting definitions across modules | REPO §2; ADR-0007; REPO §4 (C8); TESTING §9 |

## 7. Brief §8 — Data architecture

| Entity / concern | Section |
|---|---|
| Instruments, asset classes, exchanges, currencies, sessions | DATA §4.2–§4.3 |
| OHLCV; trades and quotes | DATA §4.5 |
| Corporate actions | DATA §4.8 |
| Futures contracts; options contracts | DATA §4.6; DATA §4.7 |
| Holdings, orders, executions, cash balances, positions | DATA §4.9 |
| Strategies, signals, backtest runs, performance records | DATA §4.10 |
| Historical corrections; versioning | DATA §5.3; DATA §5.4 |
| Provenance | DATA §11 |
| Timestamps | DATA §4.5, DATA §5.1; ARCH §10 |
| Point-in-time reproducibility | DATA §5; ADR-0005 |
| Observed vs. modelled availability; revision basis; PIT confidence labels | DATA §5.2; ADR-0005 amendment 1 |

## 8. Brief §9 — Quality, security, reliability

| Requirement | Where |
|---|---|
| Unit, integration, end-to-end, property-based, numerical, regression, API, performance, security testing | TESTING §3–§8, TESTING §10 |
| Authentication and authorisation | SEC §3 |
| Credential protection; secret management | SEC §4 |
| Encryption | SEC §5 |
| Audit logging | SEC §6 |
| Database migrations | SEC §9 |
| Error handling | SEC §7 |
| Observability | SEC §8 |
| Backup and recovery | SEC §10 |
| Fault tolerance | SEC §11 |
| Reproducible deployments | SEC §12 |

## 9. Brief §10 — Deliverables

| # | Deliverable | File | Present |
|---|---|---|---|
| 1 | PRD | `PRD.md` | ✔ |
| 2 | System architecture | `SYSTEM_ARCHITECTURE.md` | ✔ |
| 3 | Tech stack | `TECH_STACK.md` | ✔ |
| 4 | Repository structure | `REPOSITORY_STRUCTURE.md` | ✔ |
| 5 | Data architecture | `DATA_ARCHITECTURE.md` | ✔ |
| 6 | Quant engine spec | `QUANT_ENGINE_SPEC.md` | ✔ |
| 7 | Portfolio engine spec | `PORTFOLIO_ENGINE_SPEC.md` | ✔ |
| 8 | Backtesting spec | `BACKTESTING_SPEC.md` | ✔ |
| 9 | Risk engine spec | `RISK_ENGINE_SPEC.md` | ✔ |
| 10 | Execution engine spec | `EXECUTION_ENGINE_SPEC.md` | ✔ |
| 11 | Testing strategy | `TESTING_STRATEGY.md` | ✔ |
| 12 | Security and reliability | `SECURITY_AND_RELIABILITY.md` | ✔ |
| 13 | Development roadmap | `DEVELOPMENT_ROADMAP.md` | ✔ |
| 14 | Open decisions | `OPEN_DECISIONS.md` | ✔ |
| 15 | ADRs | `adr/` (ADR-0001 … ADR-0017 + index; ADR-0005, ADR-0007, ADR-0010 amended, ADR-0015 to ADR-0017 new on 2026-12-19) | ✔ |
| — | Mermaid architecture and data-flow diagrams | 19 diagrams across ARCH, DATA, PORT, BT, RISK, RV, EXEC, TESTING, ROADMAP | ✔ (all parse with the Mermaid 11 parser) |
| + | Additional: research & validation spec; this checklist; review response | `RESEARCH_AND_VALIDATION_SPEC.md`, `PHASE0_REVIEW_CHECKLIST.md`, `PHASE0_REVIEW_RESPONSE.md` | ✔ |

## 10. Brief §11 — Restrictions during Phase 0

| Restriction | Compliance |
|---|---|
| No production code | Only Markdown documents were produced; code snippets in documents are illustrative (one SQL example in DATA §5.1) |
| No functional trading application; no dashboard | None created |
| No broker connections; no real or simulated orders | None made or created |
| No paid data provider integration | None; provider choice is OD-004 |
| No premature complex infrastructure | Deferred technologies and triggers in TECH §5 |
| Nothing marked as implemented | Every document carries "specification only, nothing implemented"; NFR-014 |

## 11. Brief §12 — Roadmap

| Requirement | Where |
|---|---|
| Dependency-aware roadmap for the whole platform | ROADMAP §2 (graph), ROADMAP §3 (P0–P13) |
| Each phase: objective, scope, dependencies, modules, deliverables, testing, acceptance criteria, risks | ROADMAP §3 (one table per phase) |
| Data infrastructure precedes dependent quantitative functionality | P2 → P3/P5 (ROADMAP §2) |
| Paper trading and execution simulation precede live trading | P5 (simulation) and P9 (paper) → P10 (live); P10 entry requires ≥ 60 paper sessions |

## 12. Consistency review performed (re-run 2026-12-19 on v0.2.0)

| Check | Result |
|---|---|
| Relative links between documents resolve | Pass |
| Every `ADR-NNNN`, `OD-NNN`, `FR-…`, `NFR-…` and phase ID referenced is defined | Pass |
| Every versioned ID (`name@n`, including IDs that contain digits) referenced is defined in its owning document | Pass. The review fixed the checker, which had skipped IDs containing digits in v0.1.0 |
| Section cross-references point to existing sections | Pass |
| Registry inventory (QUANT §3.4) matches the IDs defined in the specification | Pass: 32 / 5 / 6 / 8 / 5 = 56 |
| All Mermaid diagrams parse | Pass (19/19) |
| Manual read-through for conflicting definitions (metrics, order statuses, phase numbering, gate definitions, module names, fill models) | Done by the author; to be repeated by the independent reviewer |

These checks were run with review scripts in the author's workspace, not with QEQ tooling (which will exist from P1).

## 13. Independent review findings (2026-12-19)

| # | Finding | Where addressed | Status |
|---|---|---|---|
| 1 | HRP specification | PORT §4.7, PORT §9.1–§9.2, PORT §10 | Corrected; OD-027 approved (standard = distance of distances); primary-source check still recommended |
| 2 | Transaction-cost dimensional consistency | PORT §3.4, PORT §4.3–§4.4, PORT §5.5, PORT §9.2; ADR-0010 amendment | Resolved; OD-030 approved; budget default PD-01 (provisional) |
| 3 | Volatility targeting and leverage limits | RISK §8 | Resolved; band PD-02 (provisional); explicit policies PD-03 |
| 4 | Serial-correlation-aware analytics | QUANT §4.2.1, QUANT §6.20–§6.22, QUANT §8; RV §10.2; ADR-0007 amendment | Resolved for vol and Sharpe; other variants deferred (OD-028) |
| 5 | PIT availability confidence | DATA §5.2, DATA §5.3, DATA §11; BT §11; ADR-0005 amendment | Resolved; categories provisionally accepted (OD-029); per-dataset assessment before P2 |
| 6 | Daily execution information boundaries | BT §3, BT §4.1, BT §6.2–§6.6; ADR-0015 | Resolved; participation 1 %/5 % provisional (PD-04, PD-05); calibration OD-010 |
| 7 | Metric counts, traceability, cross-references | QUANT §3.4; PRD §6; ROADMAP §3; §12 above | Resolved |
| 8 | Order state machine | EXEC §5.2–§5.6, EXEC §13–§14; ADR-0016 | Resolved |
| 9 | Multi-asset architecture | ARCH §8.1; PORT §5.2, PORT §8; BT §8.1; EXEC §5.1; RISK §11; DATA §4.3; ADR-0017 | Resolved; phases unchanged |
| 10 | Process and deliverables | `PHASE0_REVIEW_RESPONSE.md` | Complied with |
| 11 | Resting limit fills from daily OHLCV (final review) | BT §4.1, BT §6.2, BT §6.4, BT §11–§12; TESTING §6 (BC-21); ADR-0015 amendment 1; OD-031 | Resolved (reviewer-confirmed); manifest traceability of approvals added in v0.3.2 (BT §11, RV §6.1); ID rename proposed (OD-031, owner decision) |
| 12 | Plan freeze vs. first-trial ordering (final review) | RV §6.1; BT §11; TESTING §6 (BC-21) | Resolved: freeze is a distinct event; verification by event sequence and hashes, not timestamps; reviewer-confirmed |
| 13 | Sequence allocation vs. commit order (final review) | RV §6.1 (append protocol); TESTING §6 (BC-21 cases g–j) | Resolved: per-experiment row lock before sequence allocation, held through commit; DB checks; gaps allowed; reviewer-confirmed |

Phase 0 acceptance was the owner's decision (recorded 2026-12-19); the author did not mark it approved.

## 14. Phase 0 acceptance checklist (final state, v0.3.5)

| # | Acceptance item | State | Evidence |
|---|---|---|---|
| 1 | All 15 required deliverables exist | ✔ | §9 |
| 2 | Every brief requirement traced to a document section | ✔ | §1–§11 |
| 3 | Review findings 1–13 addressed, each with a recorded status | ✔ | §13; `PHASE0_REVIEW_RESPONSE.md`; `PHASE0_FINAL_REVIEW_RESPONSE.md`; `PHASE0_FINAL_STATUS.md` §1 |
| 4 | Owner decisions recorded with date, rationale and type | ✔ | `OPEN_DECISIONS.md` §2; `PHASE0_OWNER_DECISIONS.md` |
| 5 | Provisional values distinguished from technical guarantees | ✔ | `PHASE0_OWNER_DECISIONS.md` §3 |
| 6 | No approved decision contradicts another document | ✔ (author check) | `PHASE0_OWNER_DECISIONS.md` §4; consistency checks in `PHASE0_FINAL_STATUS.md` §5 |
| 7 | Mechanical consistency checks pass | ✔ | `PHASE0_FINAL_STATUS.md` §5 |
| 8 | No production code, integrations or Phase 1 work | ✔ | `PHASE0_FINAL_STATUS.md` §8 |
| 9 | No open decision blocks Phase 1 | ✔ | `OPEN_DECISIONS.md` §3 |
| 10 | HRP reading checked against the primary source | ☐ Not done by the author; recorded as a known limitation; OD-027 approved by the owner on the stated basis | OD-027; `PHASE0_FINAL_STATUS.md` §2 |
| 11 | Final independent review | ✔ Findings 11–13 resolved; reviewer recommended acceptance of v0.3.4, subject to historical wording cleanup (done in v0.3.5) | `PHASE0_FINAL_REVIEW_RESPONSE.md` |
| 12 | **Owner acceptance of Phase 0** | ✔ **Accepted by the owner on 2026-12-19** (v0.3.4, subject to the v0.3.5 wording cleanup) | `PHASE0_OWNER_DECISIONS.md` §7; `PHASE0_CLOSEOUT_REPORT.md` |
| 13 | Executable tests | ☐ None exist yet — no test has been run; all golden values and scenarios are proposed | `PHASE0_FINAL_STATUS.md` §6 |
