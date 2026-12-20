# QEQ — Strategy Research and Statistical Validation Specification

| Field | Value |
|---|---|
| Status | Accepted with Phase 0 (owner, 2026-12-19) — specification only, nothing implemented |
| Version | 0.3.4 (2026-12-19) — serialised event appends per experiment (§6.1; final review finding 13, see `PHASE0_FINAL_REVIEW_RESPONSE.md` §7) |
| Owning modules | `qeq.research` (module F), `qeq.validation` (module G) |
| Related | `BACKTESTING_SPEC.md`, `QUANT_ENGINE_SPEC.md` §6.6, §7.2; ADR-0006, ADR-0007 |

## 1. Purpose

Provide a disciplined research workflow: strategies expressed once and run unchanged in backtest, paper and live; signals evaluated with standard statistics; every experiment and trial recorded; and conclusions subjected to out-of-sample testing and multiple-testing-aware inference, so that overfitting is visible rather than hidden.

## 2. Strategy framework

### 2.1 `Strategy` contract

| Element | Specification |
|---|---|
| `metadata` | `strategy_id`, version, parameter schema (typed, with bounds), data requirements (datasets, history length), universe rule, decision schedule, allocation method and constraint set |
| `on_decision(view, state, params) → StrategyOutput` | `view` is a PIT data view as-of $t_d$; `state` is explicit strategy state persisted by the engine (e.g. open pair trades); returns forecasts/scores **or** target weights, plus diagnostics |
| Purity | No I/O, no wall clock, no global state, no randomness except through an injected seeded generator |
| Portability | The same strategy version runs in the backtester (P5), paper trading (P9) and live (P10) without code changes |

### 2.2 Signal construction standards

- Cross-sectional transforms at $t$ use only the cross-section at $t$: winsorise at the 1st/99th percentile **of that cross-section**, then z-score; optional neutralisation by regressing on group dummies (sector, country) and/or size at $t$, keeping residuals.
- Time-series transforms use trailing windows ending at $t_d$.
- Missing signal values mean "no view": the instrument is excluded from ranking, never assigned zero, unless the strategy declares a different policy.
- Signals are stored as `signal_snapshot` datasets keyed by (strategy version, decision time) for reuse and audit.

## 3. Strategy families (reference implementations, P7)

| Family | Reference definition | PIT / leakage notes |
|---|---|---|
| **Cross-sectional momentum** | Score = return from $t-252$ to $t-21$ sessions (skip the most recent month), Jegadeesh & Titman (1993) style; long top quantile, optionally short bottom | Uses adjusted prices as-of $t_d$ |
| **Time-series momentum / trend following** | Sign or scaled magnitude of trailing 12-month excess return, position scaled by inverse ex-ante volatility (Moskowitz, Ooi & Pedersen, 2012); moving-average crossover and channel-breakout variants | Volatility estimated with past data only |
| **Mean reversion** | Short-term reversal (trailing 5-session return, negative score); price z-score vs. trailing mean | Sensitive to bid-ask bounce; requires realistic spread costs (BT §6.3) |
| **Statistical arbitrage** | Residual returns after removing exposure to the first $k$ principal components (or sector ETFs), traded on the z-score of cumulative residuals (Avellaneda & Lee, 2010) | PCA fitted on trailing window ending at $t_d$ |
| **Factor investing** | Price-based factors first (momentum, low volatility, size from PIT market cap); fundamental factors (value, quality) only with PIT fundamentals (OD-009) | Fundamentals must use report *availability* dates, not period-end dates |
| **Multi-factor** | Weighted sum of standardised factor scores; weights fixed, IC-weighted (trailing IC) or optimised in-sample only; optional orthogonalisation | Weight estimation is part of the fitted model → walk-forward |
| **Pairs trading** | Formation window: candidate selection by distance (Gatev, Goetzmann & Rouwenhorst, 2006) or Engle–Granger cointegration; hedge ratio by OLS on the formation window or a causal Kalman filter; trade the spread z-score with entry/exit/stop thresholds; half-life $= -\ln 2 / \ln\phi$ from an AR(1) fit of the spread | Formation and trading windows strictly sequential; cointegration re-tested on rolling windows |
| **Regime detection** | Volatility regimes (EWMA volatility thresholds); Gaussian hidden Markov model; online change-point detection (Adams & MacKay, 2007) | Only **filtered** probabilities $P(S_t \mid \mathcal{F}_t)$; smoothed probabilities use future data and are forbidden in decisions; model parameters refit on expanding windows |

## 4. Signal evaluation (`qeq.research.evaluation`)

Forward returns are measured **from the execution time implied by the fill model** (e.g. next open), not from the decision time: $r_{i, t \to t+h}$ = return from $t_e$ to $t_e + h$ sessions.

| Statistic | Definition |
|---|---|
| Information coefficient | $IC_t = \text{corr}_{Pearson}(s_{\cdot,t}, r_{\cdot,t\to t+h})$ across instruments |
| Rank IC | Spearman rank correlation of the same quantities |
| Mean IC, IC volatility, ICIR | $\overline{IC}$, $s(IC)$, $\overline{IC}/s(IC)$ |
| IC $t$-statistic | $\overline{IC}$ divided by its Newey–West standard error with lag $h-1$ (overlapping horizons) |
| IC decay | Mean rank IC for $h \in \{1, 5, 10, 21, 63\}$ |
| Quantile analysis | Sort into $Q$ quantiles (default 5) at each $t$; equal-weight forward returns per quantile; top-minus-bottom spread; monotonicity (Spearman correlation of quantile rank vs mean return) |
| Signal turnover | $1 - $ rank autocorrelation of $s_{\cdot,t}$ and $s_{\cdot,t-1}$ |
| Coverage | Fraction of the universe with a valid signal |

These statistics are registered metrics (QUANT §7.2). Minimum cross-section for a valid $IC_t$: 20 instruments; dates below it are skipped and counted.

## 5. Parameter optimisation

- Search methods: grid, random (seeded), and later Bayesian optimisation (OD-021); all parameters must lie within the schema bounds.
- The objective is evaluated **only on training folds** (§8); test folds are never used for selection.
- **Every trial is persisted** (`trial`: parameters, seed, fold results, status), including failed and discarded ones. The trial count $K$ for an experiment is the input to the deflated Sharpe ratio (§10.2); an estimate of the number of *effectively independent* trials (clustering trial return series by correlation) may be reported alongside, but the conservative default is $K$ = all trials.
- Plateau preference: reports show the objective surface; a selection rule may prefer the centroid of the top-decile region over the single best point (configurable, recorded).

## 6. Strategy versioning and experiment tracking

| Entity | Content | Immutability |
|---|---|---|
| `strategy` | Name, description, owner | Mutable metadata |
| `strategy_version` | Git commit, module path, parameter schema hash, default parameters, allocation and constraint configuration, semantic version | Immutable |
| `experiment` | Hypothesis (free text), **evaluation plan recorded before results** (metrics, folds, holdout, success criteria), dataset snapshots, any owner-approved data waivers for restricted datasets (DATA §5.2.3), any owner approval for estimated resting limit fills (BT §6.2), created time | Plan immutable once the first trial runs; versioned and hashed (§6.1) |
| `trial` | Parameter set, seed, status | Immutable |
| `backtest_run` | One run per trial × fold, with manifest (BT §11) | Immutable |
| `holdout_access` | Every evaluation on the reserved holdout (§8.3), with timestamp and strategy version | Append-only |

### 6.1 Plan snapshots, approvals, freezing and trial start

**Snapshots.** An experiment's evaluation plan is stored as **versioned snapshots**. Each snapshot is canonical JSON with a `plan_version` and a SHA-256 `plan_hash`. Approval records are part of the snapshot that introduces them: `approval_id`, `type`, `approved_by` (owner), `reason`, and its recording event (below). Any change to a plan, including adding an approval, creates a new snapshot. Snapshots are never edited.

**Experiment event log.** Every lifecycle step is an event in the append-only, hash-chained `experiment_event` log, which has the same tamper-evidence design as the audit log (SEC §6). Each event stores:
- `event_seq`, taken from a database sequence;
- `prev_hash`, the hash of the previous event of the same experiment;
- `event_hash`.

**Ordering is decided by `event_seq` within an experiment, never by timestamps.** Each event also stores `committed_at`, the UTC database commit time with microsecond precision, for audit only.

**Why a sequence alone is not enough.** A database sequence hands out increasing numbers when they are requested, not when transactions commit. One transaction can draw a lower number, pause, and commit after another transaction that drew a higher number. QEQ therefore does **not** rely on the sequence for commit order. Order within an experiment comes from the following append protocol, which serialises all appends for that experiment.

**Append protocol.** It is mandatory for every event type: `PLAN_SNAPSHOT_CREATED`, `PLAN_FROZEN`, `TRIAL_STARTED` and `RESULT_RECORDED`. Each event is written in its own short transaction, in this order:

1. **Lock first.** Lock the experiment's row (`SELECT … FOR UPDATE` on `experiment`). This is the transaction's first statement on experiment data. In PostgreSQL's default `READ COMMITTED` isolation, a waiting transaction re-reads the row's latest committed version once it obtains the lock, so the head values read in step 2 are current.
2. **Read the head.** Read `last_event_seq` and `last_event_hash` from the locked row.
3. **Check preconditions.** Apply the lifecycle preconditions in the table below.
4. **Allocate only now.** Take `event_seq` from the sequence. This happens only after the lock is held, never earlier in the transaction or in a previous one.
5. **Write.** Insert the event with `prev_hash = last_event_hash` and `event_hash = SHA-256(prev_hash ‖ canonical event)`. Update the experiment row's `last_event_seq` and `last_event_hash`.
6. **Commit.** The lock is held until this commit (row locks are released only at transaction end), so the event and its hash-chain update become visible together.

**Database-enforced checks (defence in depth).** In the same transaction, a constraint or trigger rejects the insert unless:
- `event_seq > last_event_seq` of the locked row; and
- `prev_hash` equals the stored `last_event_hash`.

A write path that broke the protocol — for example by drawing its number before locking — fails these checks if any later-numbered event of the experiment committed first. It cannot commit out of order.

**Guarantee.** For any two events of the same experiment, `event_seq` order equals commit order, which equals hash-chain order:
- Transaction A cannot draw its number until it holds the lock.
- No other appender for that experiment can draw a number until A has committed or rolled back.

**What is not guaranteed, or needed.**
- **Gaps.** A transaction that rolls back after drawing a number leaves a gap; so do sequence caching and appends to other experiments. Verification requires strictly increasing, not consecutive, numbers.
- **Cross-experiment order.** Events of *different* experiments use different row locks and proceed concurrently. Their sequence numbers interleave in no guaranteed commit order, and nothing depends on that order.

**Operational rules.**
- Append transactions contain only the event write. Long work, such as running a backtest, happens outside them, and the lock is held only for the append.
- A transaction that must append to several experiments locks them in ascending `experiment_id` order, to avoid deadlocks.
- A lock-wait timeout aborts the append (leaving at most a gap), and the caller retries from step 1.

**Lifecycle.** Four event types, which must occur in this order for a given experiment:

| # | Event | Records | Preconditions enforced by the database |
|---|---|---|---|
| 1 | `PLAN_SNAPSHOT_CREATED` | `plan_version`, `plan_hash`, and every approval the snapshot introduces; each such approval's `recorded_seq` is this event's `event_seq` | The experiment is not frozen |
| 2 | `PLAN_FROZEN` | The frozen `plan_version` and `plan_hash`; `plan_frozen_seq` = this event's `event_seq`; `plan_frozen_at` = its `committed_at` | The snapshot exists, is the experiment's latest snapshot, and the experiment has no earlier freeze. At most one freeze per experiment |
| 3 | `TRIAL_STARTED` | `trial_id`, `plan_hash` of the frozen snapshot | A committed `PLAN_FROZEN` event exists for the experiment, and its `plan_hash` equals the trial's `plan_hash`. Like every append, the trial-start transaction holds the experiment-row lock (append protocol above), so a freeze cannot be pending or concurrent |
| 4 | `RESULT_RECORDED` | Run ID and output references | The run's trial has a committed `TRIAL_STARTED` event |

Freezing is therefore a **distinct, separately committed event** that always precedes the first `TRIAL_STARTED` event. It is not a side effect of starting a trial. A trial cannot start against an unfrozen plan, and no result can exist before a trial starts. Every result of the experiment therefore comes after the freeze, and every approval in the frozen snapshot comes before it.

After `PLAN_FROZEN`, the experiment accepts no new snapshot. An approval wanted after freezing requires a new experiment, which records the earlier experiment's results and holdout accesses. This keeps the rule that approvals are recorded before results are seen.

**Verification rule** (used by BT §11). An approval is **verified before results** if and only if all of the following hold:
1. The approval appears in the snapshot whose `plan_hash` equals the run manifest's `experiment.plan_hash`.
2. That hash equals the hash recomputed from the stored snapshot.
3. The snapshot is the experiment's frozen snapshot.
4. $\texttt{recorded\_seq} < \texttt{plan\_frozen\_seq} < \texttt{first\_trial\_start\_seq}$, where `first_trial_start_seq` is the smallest `event_seq` of any `TRIAL_STARTED` event of the experiment.
5. The hash chain of the experiment event log verifies from the snapshot event through the first trial-start event, and `event_seq` strictly increases along the chain's `prev_hash` links. A chain whose link order disagrees with sequence order fails verification.

The inequalities in (4) can always be met by a correctly ordered history, because the three values are sequence numbers of three different events that the database forces into this order. Equal sequence numbers cannot occur. Under the append protocol, sequence order is also commit order within the experiment.

**Timestamps.** Timestamps are evidence, not the ordering rule. Equal `committed_at` values, at any precision, are allowed and do not affect verification. If timestamps contradict sequence order (a later `event_seq` with an earlier `committed_at`, for example after a clock correction), the run is flagged `EVENT_CLOCK_ANOMALY` and treated as non-authoritative until a human review is recorded. The approval is not silently accepted.

**Worked example (lifecycle; proposed test fixture, not executed).**

| `event_seq` | Event | `committed_at` (UTC) | Note |
|---|---|---|---|
| 101 | `PLAN_SNAPSHOT_CREATED` v1 | 2027-01-04 09:00:00.000000 | No approvals |
| 102 | `PLAN_SNAPSHOT_CREATED` v2, approval A1 (`estimated_limit_fills`) | 2027-01-04 09:05:00.000000 | A1 `recorded_seq` = 102 |
| 103 | `PLAN_FROZEN` v2 | 2027-01-04 09:10:00.000000 | `plan_frozen_seq` = 103 |
| 104 | `TRIAL_STARTED` T1 | 2027-01-04 09:10:00.000000 | Same timestamp as 103 — irrelevant |
| 105 | `RESULT_RECORDED` run R1 | 2027-01-04 09:40:00.000000 | |

R1's manifest cites v2's `plan_hash` and A1. Check: 102 < 103 < 104, the hash matches, and v2 is the frozen snapshot, so A1 is verified. Variations:
- A manifest citing v1's hash, or an approval A2 introduced in an attempted v3 after seq 103, fails. The database rejects v3, and any manifest citing a non-frozen snapshot fails rule 3.
- An event at seq 104 with `committed_at` earlier than seq 103's raises `EVENT_CLOCK_ANOMALY`.

**Manifests.** Every run manifest names the experiment, the frozen snapshot and the approvals it relies on, with their sequence numbers (BT §11).

- Built-in tracking in PostgreSQL + run artefacts in the file store; an external tool (e.g. MLflow) is deferred (TECH §5).
- Any change to strategy code or default parameters produces a new `strategy_version`; results never migrate between versions.

## 7. Regression analysis and hypothesis testing (`qeq.validation`)

| Tool | Specification |
|---|---|
| OLS | Coefficients, standard errors (classical, White HC, Newey–West HAC with lag $L = \lfloor 4(T/100)^{2/9} \rfloor$ by default), $t$-stats, $R^2$, adjusted $R^2$, residual diagnostics |
| Time-series factor regressions | Strategy excess returns on declared factor series; alpha with HAC inference |
| Fama–MacBeth | Cross-sectional regressions per date; time-series means of coefficients with Newey–West standard errors |
| Mean-return test | $H_0: \mathbb{E}[e] = 0$ with HAC $t$-statistic |
| Sharpe ratio inference | Standard error per QUANT §6.6; confidence interval $\widehat{SR} \pm z_{1-a/2}\,\text{SE}$; difference of two Sharpe ratios by studentised stationary bootstrap (Ledoit & Wolf, 2008) |
| Distribution tests | Jarque–Bera (normality); Ljung–Box (autocorrelation) |
| Stationarity / cointegration | ADF, KPSS, Engle–Granger, Johansen (statsmodels), with reported lag selection |
| VaR model back-testing | Kupiec POF and Christoffersen independence tests (RISK §3.2) |

Reporting convention: every inferential result shows the estimate, its confidence interval, the test statistic, the $p$-value, the number of observations and **the number of hypotheses tested in the experiment**.

## 8. Walk-forward and out-of-sample testing

### 8.1 Walk-forward schemes

```mermaid
gantt
    dateFormat YYYY-MM-DD
    axisFormat %Y
    title Rolling walk-forward with purge and embargo (illustrative)
    section Fold 1
    Train            :t1, 2012-01-01, 2015-12-31
    Purge            :crit, p1, 2016-01-01, 2016-01-31
    Test             :active, s1, 2016-02-01, 2016-12-31
    section Fold 2
    Train            :t2, 2013-01-01, 2016-12-31
    Purge            :crit, p2, 2017-01-01, 2017-01-31
    Test             :active, s2, 2017-02-01, 2017-12-31
    section Holdout
    Locked holdout   :done, h1, 2023-01-01, 2025-12-31
```

- Schemes: **rolling** (fixed training length) and **anchored/expanding**. Parameters: training length, test length, step, number of folds.
- **Purging:** training observations whose label horizon $[t, t+h]$ overlaps any test observation are removed (López de Prado, 2018).
- **Embargo:** after each test segment, a gap of $h_e$ periods (default $\max(h, 1\%$ of $T)$) is excluded from subsequent training data.
- Fitted components (parameters, factor weights, PCA loadings, HMM parameters, normalisation constants that are not cross-sectional) are refit per fold on training data only.
- The **stitched out-of-sample equity curve** (concatenated test segments, each from the event-driven engine) is the primary result.

### 8.2 Combinatorial purged cross-validation (CPCV)
Partition the sample into $N_g$ groups; each combination of $k_g$ test groups yields a fold with purging and embargo; produces a distribution of out-of-sample paths and is the input to PBO (§10.3). Defaults $N_g = 10$, $k_g = 2$.

### 8.3 Locked holdout
A final period (default: the most recent 20 % of the available history, at least 2 years) is reserved at experiment creation. It may be evaluated **once per strategy version**; each access is recorded in `holdout_access` and reports show the access count. Repeated access is permitted only by creating a new experiment, which records the prior accesses.

## 9. Bootstrap and Monte Carlo

| Method | Specification |
|---|---|
| Stationary bootstrap (Politis & Romano, 1994) | Default resampling for time series; mean block length chosen by Politis & White (2004) automatic selection; $B = 10{,}000$ replications by default; percentile and BCa intervals for Sharpe, CAGR, max drawdown, IC |
| Moving-block bootstrap | Available alternative, block length recorded |
| Trade/return reshuffling | Distribution of path-dependent metrics (max drawdown, longest drawdown) under random ordering of returns or trades — answers "how lucky was the path?" |
| Parametric simulation | Multivariate normal or Student-$t$ with estimated parameters; GARCH(1,1) per asset optional (P7 stretch) |
| Synthetic null data | Data generated with **known zero alpha** to measure false-positive rates of the full research pipeline |

All random procedures take a seeded generator; seeds are stored with results.

## 10. Multiple testing and overfitting detection

### 10.1 Family-wise and false-discovery control
Holm–Bonferroni (FWER), Benjamini–Hochberg (FDR), Romano–Wolf step-down (bootstrap, accounts for dependence). White's Reality Check (2000) and Hansen's SPA test (2005) for "is the best of $K$ strategies better than the benchmark?". Harvey, Liu & Zhu (2016) $t > 3.0$ shown as an advisory hurdle.

### 10.2 Probabilistic and deflated Sharpe ratios (Bailey & López de Prado, 2012, 2014)
With per-period $\widehat{SR}$, population skewness $\hat\gamma_3$ and population (non-excess) kurtosis $\hat\gamma_4$ of the excess returns over $N$ observations (as exposed in `MetricResult.details` of QUANT §6.17, consistent with QUANT §6.6):

$$\text{PSR}(SR^*) = \Phi\!\left(\frac{(\widehat{SR} - SR^*)\sqrt{N-1}}{\sqrt{1 - \hat\gamma_3\widehat{SR} + \frac{\hat\gamma_4 - 1}{4}\widehat{SR}^2}}\right)$$

Deflated Sharpe ratio: $\text{DSR} = \text{PSR}(SR_0^*)$ with

$$SR_0^* = \sqrt{\widehat{V}\big[\{\widehat{SR}_k\}\big]}\left((1-\gamma_E)\,\Phi^{-1}\!\left(1 - \tfrac{1}{K}\right) + \gamma_E\,\Phi^{-1}\!\left(1 - \tfrac{1}{K e}\right)\right)$$

PSR and DSR, like the standard error in QUANT §6.6, assume serially independent returns. When `serial_correlation_diagnostics@1` rejects independence (Ljung–Box $p < 0.05$), reports show this warning next to PSR/DSR, and the stationary-bootstrap intervals (§9) take precedence.

Here $\{\widehat{SR}_k\}$ are the per-period Sharpe ratios of all $K$ trials, $\gamma_E \approx 0.5772156649$ (Euler–Mascheroni) and $e$ is Euler's number. $K = 1$ → DSR is undefined (status `UNDEFINED`; report PSR(0) instead).

### 10.3 Probability of backtest overfitting (Bailey, Borwein, López de Prado & Zhu, 2017)
Combinatorially symmetric cross-validation: split the $T \times K$ matrix of trial returns into $S$ (default 16) equal blocks; for each of the $\binom{S}{S/2}$ splits, select the best trial in-sample, compute its relative rank $\bar\omega$ out-of-sample, $\lambda = \ln(\bar\omega/(1-\bar\omega))$; $\text{PBO} = \Pr[\lambda \le 0]$. Also reported: performance degradation (OOS vs. IS Sharpe regression slope) and probability of loss OOS.

### 10.4 Acceptance heuristics (defaults, configurable per experiment plan)
A strategy is labelled **candidate for paper trading** only if: DSR ≥ 0.95; PBO ≤ 0.2; stitched walk-forward Sharpe CI excludes 0; results survive 2× transaction costs with positive net Sharpe; holdout evaluated once with a result inside the walk-forward bootstrap 90 % interval. These are research gates, not guarantees.

## 11. Robustness analysis

| Perturbation | Report |
|---|---|
| Parameters | Metric surface over ±1–2 grid steps around the chosen point; plateau vs. spike |
| Transaction costs | Results at 0.5×, 1×, 2×, 3× modelled costs |
| Execution delay | +1 session delay; alternative fill models |
| Sub-periods | By calendar year, by market regime (§3), pre/post structural dates |
| Universe | Random 80 % subsamples (seeded, ≥ 100 draws); excluding the top contributors |
| Rebalance timing | Offset sweep (BT §5) |
| Data | Small multiplicative noise on prices (seeded); alternative data source where available |
| Estimators | Alternative covariance estimators and windows |

## 12. Research reports

A strategy report (tear sheet) includes: run manifest summary and authoritative/non-authoritative status; point-in-time confidence label and availability profile (DATA §5.2.4); metric table with status codes and warnings, with `sharpe_ratio@1` and `sharpe_ratio_ac@1` side by side and the serial-correlation diagnostic; fill price classes (BT §12); equity, drawdown and rolling-metric charts; attribution and costs; walk-forward and holdout results; DSR, PBO, confidence intervals; number of trials and hypotheses; robustness tables; data-quality and universe-completeness flags; a plain-language limitations section.

## 13. Testing requirements

- Each reference strategy: unit tests on synthetic data with known expected signals; PIT test (future perturbation) as in BT §5.
- IC and quantile statistics vs. hand-computed small cases.
- Bootstrap: coverage tests on simulated i.i.d. and AR(1) data (95 % intervals cover the true parameter in 93–97 % of 1,000 seeded simulations).
- DSR/PSR against values computed independently in tests (closed form); PBO on synthetic trials where all are noise (PBO ≈ 0.5) and where one dominates (PBO ≈ 0).
- Synthetic null pipeline test: a sweep of noise strategies must not produce a "candidate for paper trading" more often than the configured false-positive tolerance.

## 14. References

Jegadeesh & Titman (1993); Moskowitz, Ooi & Pedersen (2012); Gatev, Goetzmann & Rouwenhorst (2006); Avellaneda & Lee (2010); Engle & Granger (1987); Johansen (1991); Hamilton (1989); Adams & MacKay (2007); Newey & West (1987, 1994); Fama & MacBeth (1973); Politis & Romano (1994); Politis & White (2004); Ledoit & Wolf (2008); White (2000); Hansen (2005); Romano & Wolf (2005); Benjamini & Hochberg (1995); Harvey, Liu & Zhu (2016); Bailey & López de Prado (2012, 2014); Bailey, Borwein, López de Prado & Zhu (2017); López de Prado (2018) *Advances in Financial Machine Learning*.

## 15. Change log

| Version | Change |
|---|---|
| 0.3.4 (2026-12-19) | §6.1: mandatory append protocol for all four event types. Lock the experiment row first, allocate `event_seq` only after locking, hold the lock through the event and hash-chain commit. Database checks on `event_seq > last_event_seq` and on `prev_hash`. Guarantee: sequence order = commit order = chain order within an experiment. Gaps allowed; different experiments run concurrently. Verification rule 5 adds the sequence-along-chain check. Pre-registration and verification rules otherwise unchanged |
| 0.3.3 (2026-12-19) | §6.1 rewritten: experiment event log with strictly increasing `event_seq`; freeze is a distinct committed event that must precede any trial start (enforced by the database); verification uses `recorded_seq < plan_frozen_seq < first_trial_start_seq` plus hash checks; timestamps are audit evidence only; `EVENT_CLOCK_ANOMALY`; worked lifecycle example. Fixes the v0.3.2 contradiction in which freeze and first trial start were the same event |
| 0.3.2 (2026-12-19) | §6.1 added: versioned, hashed plan snapshots; approval records inside snapshots; freeze rule; manifest linkage |
| 0.3.1 (2026-12-19) | §6: experiment plans record owner approvals for estimated resting limit fills |
| 0.2.0 (2026-12-19) | Experiment plans record data waivers (§6). The independence assumption of PSR/DSR is stated with a reporting rule (§10.2). Reports gain the PIT confidence label, side-by-side IID and autocorrelation-adjusted Sharpe, and fill price classes (§12) |
| 0.1.0 (2026-12-18) | Initial draft |
