# QEQ — Product Requirements Document

| Field | Value |
|---|---|
| Status | Accepted with Phase 0 (owner, 2026-12-19) — specification only, nothing implemented |
| Version | 0.2.0 (2026-12-19) — FR-DATA-014, FR-QUANT-005, FR-BT-009, FR-EXEC-010, FR-PLAT-006 added; FR-PORT-003, FR-RISK-005 clarified (review response) |
| Owner | Jaskaran Singh |
| Related | `SYSTEM_ARCHITECTURE.md`, `DEVELOPMENT_ROADMAP.md`, `OPEN_DECISIONS.md` |

## 1. Product summary

QEQ is a personal-first, institutional-quality platform for quantitative investment research, portfolio construction, backtesting, risk management, paper trading and (eventually, behind explicit gates) live trading, across multiple markets and asset classes.

Its defining property is **trustworthiness of numbers**: every metric has one specification, every result can be reproduced from a manifest, every simulated trade respects what was knowable and executable at the time, and every real order passes risk checks and leaves an audit trail.

## 2. Problem statement

Typical personal research setups (notebooks plus ad-hoc scripts) fail in predictable ways:

1. **Silent bias.** Adjusted price histories, today's index constituents and same-bar execution inflate backtest results through look-ahead and survivorship bias.
2. **Inconsistent definitions.** Sharpe ratio, drawdown or VaR are computed differently in different places, with unstated annualisation and risk-free conventions.
3. **Irreproducibility.** Results cannot be regenerated because data was overwritten, code changed, or random seeds were not recorded.
4. **Overfitting.** Many parameter combinations are tried and only the best is reported, with no multiple-testing correction.
5. **Unsafe path to trading.** Research code is wired directly to a broker without an order state machine, pre-trade risk checks, reconciliation or a kill switch.

QEQ addresses each of these structurally rather than by convention.

## 3. Goals and non-goals

### 3.1 Goals

| ID | Goal |
|---|---|
| G1 | Mathematically correct, centrally specified analytics with documented edge-case behaviour |
| G2 | Bias-resistant historical simulation (point-in-time data, explicit decision/execution timing, realistic costs) |
| G3 | Full reproducibility of any research result from a stored run manifest |
| G4 | Unified multi-asset, multi-market, multi-currency domain model with asset-specific adapters |
| G5 | Statistical validation that makes overfitting visible (walk-forward, multiple-testing adjustments) |
| G6 | A safe, staged path from research → paper trading → gated live trading |
| G7 | Maintainable modular architecture that one developer can operate, and that can grow to multiple users |
| G8 | A codebase and documentation set of portfolio-piece quality (clear, tested, explainable) |

### 3.2 Non-goals (for the foreseeable roadmap)

- High-frequency or latency-sensitive trading (sub-second decision loops, co-location, order-book microstructure strategies).
- Acting as a broker, custodian, or investment adviser to third parties; QEQ provides no investment advice.
- Managing other people's money or offering a public SaaS product (multi-user support in P13 is for a small trusted group).
- Building proprietary market data feeds; QEQ consumes provider data through adapters.
- Automatic strategy deployment from research to live without a human decision.

## 4. Users and personas

The first deployment has one human user who plays several roles. Roles are modelled explicitly from day one so that multi-user operation (P13) does not require redesign.

| Persona / role | Primary needs | Key permissions (see `SECURITY_AND_RELIABILITY.md` §3) |
|---|---|---|
| Researcher | Load data, compute signals, run backtests and experiments, compare results | Read data; create experiments and runs |
| Portfolio manager | Build target portfolios under constraints; review risk | Create portfolio versions; approve rebalances |
| Risk officer | Define limits, review breaches, run stress tests, authorise live trading | Manage risk limits; arm/disarm live trading; trigger kill switch |
| Trader / operator | Approve manual orders, monitor executions, reconcile | Submit/cancel orders within limits; arm/disarm a live session |
| Administrator | Manage users, credentials, deployments, backups | System configuration; never trading permissions by default |

## 5. Scope

### 5.1 Markets and asset classes

| Dimension | Initial scope (first usable release, end of P7) | Planned extension |
|---|---|---|
| Markets | India (NSE, BSE), United States (major US exchanges) | Other markets via calendar + venue + fee-schedule configuration |
| Asset classes | Equities, ETFs (daily bars) | Futures, FX, digital assets (P11); options (P12); bonds and spot commodities (extension points, OD-002) |
| Data frequency | Daily | Intraday bars (P11+); tick/quote data only where a strategy requires it |
| Currencies | INR, USD, with portfolio base-currency conversion | Any ISO 4217 currency; digital-asset units |
| Execution | Simulated (backtest) | Paper (P9), live pilot (P10), manual and automated modes |

### 5.2 Release slices

| Release | Phases | Outcome |
|---|---|---|
| R1 "Research core" | P1–P7 | Reproducible, validated research on equities/ETFs in India and the US, via CLI and notebooks |
| R2 "Operable platform" | P8–P9 | API, job processing, read-mostly web UI, paper trading |
| R3 "Live pilot" | P10 | Live trading for one broker, one market, small capital, behind all gates |
| R4 "Multi-asset" | P11–P12 | Futures, FX, digital assets, options |
| R5 "Shared & hosted" | P13 | Multi-user, cloud deployment, operational hardening |

## 6. Functional requirements

Requirements are traceable to specifications (right column) and to roadmap phases. "Phase" is the phase in which the requirement is first delivered.

### 6.1 Market data (module A)

| ID | Requirement | Phase | Spec |
|---|---|---|---|
| FR-DATA-001 | Ingest historical daily OHLCV data from file-based sources (CSV/Parquet) and at least one provider adapter, recording provenance for every batch | P2 | DATA §6 |
| FR-DATA-002 | Normalise provider data to the canonical model (instrument identity, currency, units, timestamps in UTC with session date) | P2 | DATA §6.3 |
| FR-DATA-003 | Validate every batch (schema, ranges, OHLC consistency, calendar alignment, stale prices, outliers) and record issues without silently modifying data | P2 | DATA §7 |
| FR-DATA-004 | Detect missing sessions and duplicate records against the venue calendar | P2 | DATA §7 |
| FR-DATA-005 | Store raw unadjusted prices plus corporate actions; derive adjusted series on read, as-of a knowledge time | P2 | DATA §8 |
| FR-DATA-006 | Support point-in-time queries: any dataset can be read as it was known at a given knowledge time | P2 | DATA §5 |
| FR-DATA-007 | Maintain versioned trading calendars and session schedules per venue, including holidays and special sessions | P2 | DATA §9 |
| FR-DATA-008 | Maintain point-in-time universe membership, including delisted instruments | P2 | DATA §4.4 |
| FR-DATA-009 | Ingest FX rates and risk-free-rate series with source and fixing time | P2 | DATA §10 |
| FR-DATA-010 | Ingest real-time market data through adapters for paper/live trading | P9 | DATA §6.5 |
| FR-DATA-011 | Support futures contract chains and continuous-series construction as derived datasets | P11 | DATA §4.6 |
| FR-DATA-012 | Support option contract reference data and option price/quote history | P12 | DATA §4.7 |
| FR-DATA-013 | Create immutable, content-addressed dataset snapshots referenced by run manifests | P2 | DATA §5.4 |
| FR-DATA-014 | Classify every record's availability basis (observed, provider-reported, modelled, unknown) and every batch's revision basis; derive a run-level point-in-time confidence label and never claim observed point-in-time accuracy when the source cannot establish it | P2 | DATA §5.2 |

### 6.2 Quantitative analytics (module B)

| ID | Requirement | Phase | Spec |
|---|---|---|---|
| FR-QUANT-001 | Provide every metric listed in `QUANT_ENGINE_SPEC.md` §6 through a single metric registry | P3 | QUANT §3, §6 |
| FR-QUANT-002 | Each metric result carries value, status code, observation count, annualisation factor, parameters and spec version | P3 | QUANT §3.2 |
| FR-QUANT-003 | No module computes a registered metric outside the registry | P3 | QUANT §2, ADR-0007 |
| FR-QUANT-004 | Provide covariance/correlation estimators (sample, shrinkage, EWMA) used by both portfolio and risk engines | P3 | QUANT §7 |
| FR-QUANT-005 | State the serial-correlation assumption of √A annualisation and provide autocorrelation-adjusted volatility and Sharpe ratio as separate versioned metrics, with a serial-correlation diagnostic | P3 | QUANT §4.2.1, QUANT §6.20–§6.22 |

### 6.3 Portfolio construction (module C)

| ID | Requirement | Phase | Spec |
|---|---|---|---|
| FR-PORT-001 | Equal-weight, market-cap, mean-variance, minimum-variance, maximum-Sharpe, risk-parity, hierarchical risk parity and Black-Litterman allocation | P4 | PORT §4 |
| FR-PORT-002 | Long-only and long-short portfolios with position, group (sector/asset-class), exposure and turnover constraints | P4 | PORT §5 |
| FR-PORT-003 | Transaction-cost-aware optimisation using the same cost model family as the backtester, in a unit-consistent formulation (penalty, budget or net-of-cost target) | P4 | PORT §3.4, PORT §4.3–§4.4, PORT §5.5 |
| FR-PORT-004 | Deterministic, explicit handling of solver failure, infeasibility and ill-conditioned covariance, all recorded | P4 | PORT §6 |

### 6.4 Backtesting (module D)

| ID | Requirement | Phase | Spec |
|---|---|---|---|
| FR-BT-001 | Event-driven authoritative simulation with a deterministic event ordering | P5 | BT §3 |
| FR-BT-002 | Signal → target portfolio → orders → fills → ledger pipeline with explicit decision and execution times | P5 | BT §4 |
| FR-BT-003 | Fees, spread, slippage, market impact, partial fills and volume participation caps | P5 | BT §6 |
| FR-BT-004 | Corporate actions applied as events on raw prices (splits, bonuses, dividends, delistings) | P5 | BT §7 |
| FR-BT-005 | Multi-currency cash management; margin and financing for leveraged/short positions | P5 (cash, short), P11 (futures margin) | BT §8 |
| FR-BT-006 | Benchmark comparison and performance attribution | P5 | BT §10 |
| FR-BT-007 | Structural controls against look-ahead, survivorship, leakage and unrealistic execution, each with an automated test | P5 | BT §5 |
| FR-BT-008 | Every run produces a manifest sufficient to reproduce its outputs bit-for-bit on the same platform | P5 | BT §11 |
| FR-BT-009 | Execution models read only fields available at their execution instant (field-level availability), and every fill is classified as executable or ex-post | P5 | BT §4.1, §6.2 |

### 6.5 Risk management (module E)

| ID | Requirement | Phase | Spec |
|---|---|---|---|
| FR-RISK-001 | Portfolio and position-level risk: volatility, VaR, CVaR, contribution to risk | P6 | RISK §3 |
| FR-RISK-002 | Exposure (gross, net, asset class, sector, currency) and concentration measures | P6 | RISK §4 |
| FR-RISK-003 | Historical and hypothetical stress tests and scenario analysis | P6 | RISK §6 |
| FR-RISK-004 | Drawdown, leverage and margin monitoring | P6 (margin: P9/P11) | RISK §5, §7 |
| FR-RISK-005 | Volatility targeting as an overlay usable in backtests that never breaches gross or net exposure limits | P6 | RISK §8 |
| FR-RISK-006 | Correlation-breakdown analysis | P6 | RISK §9 |
| FR-RISK-007 | Hierarchical risk limits with soft/hard thresholds, breach records and alerts | P6 | RISK §10 |
| FR-RISK-008 | Pre-trade risk checks shared by paper and live trading | P9 | RISK §11, EXEC §6 |

### 6.6 Strategy research (module F) and statistical validation (module G)

| ID | Requirement | Phase | Spec |
|---|---|---|---|
| FR-RES-001 | Strategy framework supporting momentum, mean reversion, trend following, statistical arbitrage, factor and multi-factor, pairs trading and regime-aware strategies | P7 | RV §3 |
| FR-RES-002 | Signal evaluation (IC, rank IC, decay, quantile spreads, turnover) | P7 | RV §4 |
| FR-RES-003 | Parameter optimisation in which every trial is recorded | P7 | RV §5 |
| FR-RES-004 | Strategy versioning and experiment tracking tied to run manifests | P7 | RV §6 |
| FR-VAL-001 | Regression analysis with robust standard errors; hypothesis tests and confidence intervals | P7 | RV §7 |
| FR-VAL-002 | Walk-forward and out-of-sample validation with purging and embargo | P7 | RV §8 |
| FR-VAL-003 | Bootstrap and Monte Carlo analysis | P7 | RV §9 |
| FR-VAL-004 | Multiple-testing adjustments and overfitting diagnostics (deflated Sharpe, PBO) | P7 | RV §10 |
| FR-VAL-005 | Robustness analysis (parameter sensitivity, cost sensitivity, sub-period stability) | P7 | RV §11 |

### 6.7 Execution and trading (module H)

| ID | Requirement | Phase | Spec |
|---|---|---|---|
| FR-EXEC-001 | Provider-independent broker and market-data adapter interfaces with capability declaration | P9 | EXEC §4 |
| FR-EXEC-002 | Order management with a single, persisted order state machine | P9 | EXEC §5 |
| FR-EXEC-003 | Pre-trade risk checks on every order, without bypass | P9 | EXEC §6 |
| FR-EXEC-004 | Paper trading using the same fill and cost models as the backtester | P9 | EXEC §8, ADR-0010 |
| FR-EXEC-005 | Position, cash and order reconciliation against the broker | P9 (paper), P10 (live) | EXEC §9 |
| FR-EXEC-006 | Manual (human-approved ticket) and automated execution modes | P9 | EXEC §7 |
| FR-EXEC-007 | Live trading disabled by default; enabled only through all gates in EXEC §10 | P10 | EXEC §10, ADR-0011 |
| FR-EXEC-008 | Kill switch that cancels open orders and blocks new ones | P9 | EXEC §11 |
| FR-EXEC-009 | Execution reports and append-only, tamper-evident audit logs | P9 | EXEC §12, SEC §6 |
| FR-EXEC-010 | Journal every broker report before processing; derive order status deterministically regardless of report order, duplicates or races; never lose an execution; recover by rebuilding from the journal | P9 | EXEC §5.2–§5.6 |

### 6.8 Platform

| ID | Requirement | Phase | Spec |
|---|---|---|---|
| FR-PLAT-001 | CLI and notebook access to all research functions | P1–P7 | ARCH §4 |
| FR-PLAT-002 | Versioned HTTP API and WebSocket channel for UI and automation | P8 | ARCH §6 |
| FR-PLAT-003 | Background job processing for long-running work (ingestion, backtests, experiments) | P8 | ARCH §7 |
| FR-PLAT-004 | Web UI for research results, portfolios, risk and (later) trading monitoring | P8 | ARCH §4 |
| FR-PLAT-005 | Authentication and role-based authorisation | P8 (single user), P13 (multi-user) | SEC §3 |
| FR-PLAT-006 | Asset-agnostic core financial types (currency precision, money, quantity units, price conventions, contract, settlement and margin specifications), tested in P1 against synthetic multi-asset specifications | P1 | ARCH §8.1 |

## 7. Non-functional requirements

| ID | Category | Requirement | Verification |
|---|---|---|---|
| NFR-001 | Correctness | Every registered metric passes its golden test cases within the tolerances in `QUANT_ENGINE_SPEC.md` §4.3 | Automated tests |
| NFR-002 | Reproducibility | Re-running a backtest from its manifest on the same platform and dependency lock produces identical ledger and metrics (bit-identical float64) | Regression test |
| NFR-003 | Reproducibility | Re-running on a different OS produces metrics equal within `rtol = 1e-9` | CI matrix (Windows, Linux) |
| NFR-004 | Data integrity | No in-place mutation of stored market data; corrections are new revisions | Storage tests, schema constraints |
| NFR-005 | Performance | Daily backtest of 500 instruments × 20 years with monthly rebalancing completes in ≤ 5 minutes on a developer laptop (8 cores, 16 GB RAM) | Benchmark suite (P5) |
| NFR-006 | Performance | Metric suite on a 20-year daily series completes in ≤ 1 second | Benchmark suite (P3) |
| NFR-007 | Safety | No code path can send a live order unless every gate in EXEC §10 is satisfied | Tests + review |
| NFR-008 | Auditability | Every order state transition, risk decision, limit change and live-trading authorisation is recorded in the audit log | Tests |
| NFR-009 | Security | No secret is stored in the repository, logs or run manifests | Secret scanning in CI |
| NFR-010 | Portability | Development and test run natively on Windows (PowerShell) and Linux | CI matrix |
| NFR-011 | Maintainability | Module boundaries in `REPOSITORY_STRUCTURE.md` §4 are enforced automatically | Import-contract check in CI |
| NFR-012 | Observability | Structured logs with correlation IDs for every job, run and order | Tests, log review |
| NFR-013 | Recoverability | Restore of database and data store from backup is rehearsed at least once per release | Restore drill record |
| NFR-014 | Honesty of status | No feature is presented in UI, API or documentation as available before its acceptance criteria are met | Review gate |

## 8. Success measures

- 100 % of registered metrics have golden tests and documented edge cases (P3 exit).
- Bias canary tests (`TESTING_STRATEGY.md` §6) detect each planted bias (P5 exit).
- Any result shown in a report can be traced to a run manifest and regenerated (P5 onward).
- Paper trading runs ≥ 60 consecutive trading sessions with zero unexplained reconciliation breaks before live pilot (P10 entry).
- Every phase passes independent review and owner sign-off before the next dependent phase begins.

## 9. Constraints and assumptions

| Type | Statement |
|---|---|
| Constraint | Single developer-owner; architecture must be operable by one person |
| Constraint | Primary development machine is Windows with PowerShell |
| Constraint | No paid data provider integration during Phase 0; provider selection is OD-004 |
| Constraint | Live trading only after paper trading track record and explicit authorisation |
| Assumption | Daily frequency covers the first research programme; intraday is needed later only for execution realism and specific strategies |
| Assumption | Data volumes for R1 are modest (≈ 10⁴ instruments × 10⁴ days ≈ 10⁸ bar rows worst case), fitting on local disk |
| Assumption | Regulatory obligations for personal algorithmic trading in India and the US must be confirmed before P10 (OD-022) |

## 10. Risks (product level)

Technical risks are tracked per phase in `DEVELOPMENT_ROADMAP.md`; the product-level ones are:

| Risk | Impact | Mitigation |
|---|---|---|
| Free/low-cost data is incomplete (no delisted securities, no PIT fundamentals) | Survivorship-biased research | Data-quality reporting; explicit "universe completeness" flag on every run; OD-004 |
| Scope is very large for one person | Stalled delivery | Strict phase gates; R1 is useful on its own |
| False confidence from attractive backtests | Financial loss in live trading | Validation module, deflated Sharpe, paper-trading track record, small live pilot |
| Broker API changes or restrictions | Execution outage | Adapter isolation; reconciliation; manual mode fallback |
| Regulatory non-compliance in live trading | Legal exposure | OD-022 resolved before P10 |

## 11. Acceptance of this PRD

This PRD is accepted when the owner signs off after independent review. Open questions that block acceptance are in `OPEN_DECISIONS.md` (those marked *Blocking P1*).
