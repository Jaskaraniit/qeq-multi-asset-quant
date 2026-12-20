# QEQ — Quantitative Engine Specification (Central Mathematical Specification)

| Field | Value |
|---|---|
| Status | Accepted with Phase 0 (owner, 2026-12-19) — specification only, nothing implemented |
| Version | 0.3.0 (2026-12-19) — owner decisions recorded (OD-028, OD-030; see `PHASE0_OWNER_DECISIONS.md`) |
| Owning module | `qeq.quant` |
| Related | ADR-0003, ADR-0007, ADR-0008, `TESTING_STRATEGY.md` §4 |

## 1. Purpose and scope

This document is the **single authoritative definition** of every performance, risk and statistical metric used anywhere in QEQ, plus the shared estimators (covariance, correlation) and, from P12, derivative pricing analytics. Other specifications (portfolio, backtest, risk, research, validation) reference metrics by ID and must not redefine them.

## 2. Single-definition principle (ADR-0007)

1. Every metric has a stable ID and version: `<metric_id>@<n>`.
2. The implementation lives only in `qeq.quant` and is reached through the `MetricRegistry`.
3. Any change to a formula, convention or edge-case behaviour creates a new version (`@2`); old versions remain available so historical reports stay reproducible (§9).
4. Reports display the metric ID@version and its key parameters (annualisation factor, risk-free source, confidence level).
5. A CI check (TESTING_STRATEGY §9) fails if a registered metric ID is implemented outside `qeq.quant`.

## 3. Registry and result contract

### 3.1 Registry

Each `MetricSpec` declares: `id`, `version`, `inputs` (e.g. `returns`, `benchmark_returns`, `rf_returns`, `timestamps`), `parameters` with defaults, `hard_min_obs`, `output_kind` (`scalar`, `vector`, `matrix`, `table`), and a reference to the section of this document.

### 3.2 `MetricResult`

| Field | Type | Meaning |
|---|---|---|
| `metric` | str | `id@version` |
| `value` | float \| ndarray \| table \| None | `None` when status ≠ `OK` (scalar case) |
| `status` | `MetricStatus` | See §3.3 |
| `n_obs` | int | Observations used after the missing-value policy |
| `periods_per_year` | float \| None | Annualisation factor $A$ used, if any |
| `params` | mapping | Fully resolved parameters (confidence, MAR, threshold, rf source, ddof, …) |
| `warnings` | list[str] | Non-fatal conditions (§3.3) |
| `details` | mapping | Optional diagnostics (e.g. drawdown episodes, standard errors) |

**No metric ever returns `NaN` or `±inf` as `value`.** Undefined results are expressed through `status`.

### 3.3 Status and warning codes

| Status | When |
|---|---|
| `OK` | Value computed |
| `INSUFFICIENT_DATA` | $N <$ hard minimum for the metric |
| `ZERO_DENOMINATOR` | A denominator is zero within tolerance (§4.8) |
| `UNDEFINED` | Mathematically undefined for these inputs for another stated reason (e.g. recovery duration of an unrecovered drawdown) |
| `RUIN` | Wealth reached ≤ 0 (§4.9) |
| `INVALID_INPUT` | Non-finite values under the strict policy, misaligned inputs, negative period count, missing required benchmark, etc. |

| Warning | When |
|---|---|
| `LOW_SAMPLE` | $N < 30$ for dispersion-, ratio- or moment-based metrics |
| `SHORT_WINDOW` | Annualised metric computed over less than one year ($N < A$, or $Y < 1$ for CAGR) |
| `RF_ASSUMED_ZERO` | No risk-free series supplied; $r_f = 0$ used |
| `LOW_TAIL_SAMPLE` | Fewer than 10 observations in the tail used by VaR/CVaR |
| `UNRECOVERED_DRAWDOWN` | A drawdown episode had not recovered by the end of the sample |
| `NEAR_ZERO_DENOMINATOR` | Denominator below $10^{-8}$ but above the zero tolerance |
| `PAIRWISE_NOT_PSD` | Pairwise-deletion covariance is not positive semi-definite |
| `MISSING_DROPPED` | Observations removed under the `drop` missing-value policy |
| `IID_SCALING` | Horizon scaling assumed i.i.d. returns |
| `BENCHMARK_PRICE_RETURN` | Relative metric computed against a price-return (not total-return) benchmark |
| `CF_NON_MONOTONE` | Cornish–Fisher expansion is non-monotone for the estimated skewness/kurtosis |
| `ZERO_VARIANCE_ASSET` | One or more assets have zero variance; affected correlation entries are undefined |
| `SINGULAR` | Sample covariance is singular ($T \le n$ or exact collinearity) |

### 3.4 Registry inventory

The registry is the authoritative list. This table summarises it by section and is checked mechanically against the specification text (TESTING_STRATEGY §9). Counts are of **registered IDs**, not of the items named in the Phase 0 brief: the brief's 19 metric items map onto more IDs because some items have several estimators (VaR, CVaR), some IDs pair up (alpha and beta), and some IDs serve other modules.

| Group | Section | IDs | Count |
|---|---|---|---|
| Performance and risk metrics | §6 (summary table §6.23) | `total_return@1` … `serial_correlation_diagnostics@1` | 32 |
| — of which present in v0.1.0 | — | 27 in the v0.1.0 summary table, plus `drawdown_series@1` and `drawdown_episodes@1`, which v0.1.0 defined in §6.8–§6.9 but left out of the table | 29 |
| — added in v0.2.0 | §6.20–§6.22 | `annualized_volatility_ac@1`, `sharpe_ratio_ac@1`, `serial_correlation_diagnostics@1` | 3 |
| Shared estimators | §7 | `mu_sample@1`, `cov_sample@1`, `cov_ledoit_wolf@1`, `cov_ewma@1`, `corr_from_cov@1` | 5 |
| Risk decompositions and concentration | §7.1 | `risk_contributions@1` … `average_pairwise_correlation@1` | 6 |
| Research and validation statistics | §7.2 | `signal_ic@1` … `pbo_cscv@1` | 8 |
| Derivative analytics (P12) | §10 | `price_bsm@1` … `greeks@1` | 5 |
| **Total registered IDs** | | | **56** |

Allocation methods (`alloc_…`, PORT) and fill models (`fill_…`, BT) are versioned the same way but belong to their own registries.

## 4. Global conventions

### 4.1 Notation and return types

- Valuation instants $t = 0, 1, \dots, N$; a return series has $N$ observations $r_1, \dots, r_N$, where $r_t$ is the return over $(t-1, t]$.
- **Simple returns** are the default: $r_t = \dfrac{V_t}{V_{t-1} + F_t} - 1$ (§5).
- **Log returns** $\ell_t = \ln(1 + r_t)$ are used only where a metric says so.
- Wealth index: $W_0 = 1$, $W_t = \prod_{s=1}^{t}(1 + r_s)$.
- Sample mean $\bar r = \frac{1}{N}\sum r_t$. Sample standard deviation $s = \sqrt{\frac{1}{N-1}\sum (r_t - \bar r)^2}$ (ddof = 1) unless stated.
- All metric inputs are 1-D (or 2-D for multi-asset) `float64` arrays **already aligned on a common timestamp vector**; alignment is the caller's responsibility and is performed by `qeq.quant.returns.align` with an explicit join policy.

### 4.2 Annualisation

- $A$ = periods per year, an **explicit parameter carried with the return series**, never inferred silently from timestamps.
- Defaults by frequency and calendar type:

| Frequency | Exchange-traded (equities, ETFs, futures) | FX (24×5) | Digital assets (24×7) |
|---|---|---|---|
| Daily | 252 | 260 | 365 |
| Weekly | 52 | 52 | 52 |
| Monthly | 12 | 12 | 12 |
| Quarterly | 4 | 4 | 4 |

- A venue-specific value (e.g. the average number of sessions per year on a given exchange) may be configured; whether QEQ should default to venue-specific values is OD-006. The value used is always recorded in `MetricResult.periods_per_year`.
- Conventions by quantity type:
  - Mean returns: arithmetic scaling $A \cdot \bar r$ (used inside Sharpe and alpha).
  - Volatility-type quantities: $\sqrt{A} \cdot s$.
  - Compound growth: geometric $(1 + R)^{A/N} - 1$ (annualised return) or calendar-time CAGR (§6.2).
- Mixed-frequency inputs are rejected (`INVALID_INPUT`).

#### 4.2.1 Serial-correlation assumption behind square-root scaling

Square-root annualisation of any dispersion measure — `annualized_volatility@1`, `downside_deviation@1`, `tracking_error@1`, and therefore `sharpe_ratio@1`, `sortino_ratio@1` and `information_ratio@1` — relies on

$$\text{Var}\Big(\sum_{t=1}^{A} r_t\Big) = A\,\gamma_0,$$

which holds only if per-period returns are **serially uncorrelated** with constant variance over the year (identically distributed is sufficient but not necessary). For a covariance-stationary series with autocovariances $\gamma_k$, the exact identity (Lo, 2002) is

$$\text{Var}\Big(\sum_{t=1}^{q} r_t\Big) = q\,\gamma_0 + 2\sum_{k=1}^{q-1}(q-k)\,\gamma_k = q\,\gamma_0\,\text{VR}(q), \qquad \text{VR}(q) = 1 + 2\sum_{k=1}^{q-1}\Big(1-\tfrac{k}{q}\Big)\rho_k .$$

Positive autocorrelation (stale or smoothed prices, illiquid instruments, trend-following P&L) makes √A-scaled volatility too low and the Sharpe ratio too high, by a factor $1/\sqrt{\text{VR}(A)}$. Negative autocorrelation does the opposite. For example, an AR(1) process with $\rho_k = \phi^k$ and monthly data ($q = 12$) has VR = 1.2016 at $\phi = 0.1$ (Sharpe overstated by about 9.6 %), VR = 1.7551 at $\phi = 0.3$ (overstated by about 32 %), and VR = 0.6898 at $\phi = -0.2$ (understated by about 17 %).

**Decision.** The `@1` metrics above keep their definitions unchanged and state this assumption in their specifications. Autocorrelation-aware results are **separate, versioned metrics** (`annualized_volatility_ac@1`, `sharpe_ratio_ac@1`, §6.20–§6.21) plus a diagnostic (`serial_correlation_diagnostics@1`, §6.22). They are not calculation options on the existing IDs, because a switch that changes a value while keeping the same ID would make reports ambiguous. Reports show the IID and autocorrelation-adjusted values side by side together with the Ljung–Box diagnostic (BT §12, RV §12). Adjusted variants of the downside deviation, Sortino ratio, tracking error and information ratio are **deferred by owner decision OD-028 (2026-12-19)**; the existing versioned definitions of those metrics are preserved unchanged.


### 4.3 Numerical precision and tolerances

- All analytics use IEEE-754 `float64`. Accounting quantities arrive from the ledger as `Decimal` and are converted to `float64` once, at the NAV-series boundary (ADR-0008).
- Summations use NumPy's pairwise summation; cumulative products are computed directly in `float64` (no log transform), which is exact enough for $N \le 10^5$ and avoids the domain issue of $\ln(1+r)$ at $r = -1$.
- Comparisons of wealth levels (e.g. drawdown recovery) use relative tolerance $\epsilon_W = 10^{-12}$: $W_t \ge W_p (1 - \epsilon_W)$ counts as recovered.
- Test tolerances (`TESTING_STRATEGY.md` §4):

| Tier | Applies to | Tolerance |
|---|---|---|
| T1 | Closed-form metrics on golden cases | `rtol = 1e-10`, `atol = 1e-12` |
| T2 | Metrics on long series (≥ 10⁴ obs), cross-platform comparisons | `rtol = 1e-9` |
| T3 | Results involving iterative solvers or root finding | `rtol = 1e-6`, `atol = 1e-8` |
| T4 | Optimiser outputs (weights) | `atol = 1e-6` per weight, objective `rtol = 1e-6` |

### 4.4 Risk-free rate treatment

- The risk-free series must be in the **same currency as the return series** (portfolio base currency) and from a declared `rate_series` (DATA §10).
- Per-period risk-free return for period $(t-1, t]$, from an annualised money-market quote $y_{t-1}$ known at the start of the period, day count $d_t$ (calendar days between valuation dates) and basis $B$ (360 or 365 per the series' convention):
  $$r^f_t = y_{t-1} \cdot \frac{d_t}{B}$$
  Using $y_{t-1}$ (not $y_t$) avoids look-ahead.
- If the series quotes a compounded annual yield, $r^f_t = (1 + y_{t-1})^{d_t / 365} - 1$; the convention is a property of the rate series.
- If no series is supplied, $r^f_t = 0$ with warning `RF_ASSUMED_ZERO`. There is no implicit default rate.
- Excess return: $e_t = r_t - r^f_t$.

### 4.5 Benchmark treatment

- A benchmark is a return series in the same currency and aligned on the same timestamps as the portfolio series. Currency conversion of a foreign-currency benchmark is done before the metric call (unhedged: convert levels at the same FX fixing used for the portfolio; hedged: per a declared hedging model).
- Total-return benchmarks are required for relative metrics on total-return portfolios; using a price-return index raises warning `BENCHMARK_PRICE_RETURN` (recorded in `warnings`).
- Relative metrics (§6.14–§6.16) return `INVALID_INPUT` if no benchmark is supplied.

### 4.6 Missing-value policy

| Policy | Behaviour | Default |
|---|---|---|
| `strict` | Any non-finite input → `INVALID_INPUT` | **Default** |
| `drop` | Remove timestamps where any required input is non-finite (listwise); warning `MISSING_DROPPED` with count | Opt-in |
| `pairwise` | Only for covariance/correlation matrices; each pair uses its own common sample; warning if result is not PSD | Opt-in |

Missing values are **never** replaced by zero or forward-filled inside `qeq.quant`. A zero return on a day when the market was open but the instrument did not trade is a data decision made upstream (BT §6.6), not a metric decision.

### 4.7 Insufficient observations

Each metric declares a hard minimum $N_{min}$ (table in §6.23). Below it: `INSUFFICIENT_DATA`, `value = None`. Above it but below 30: `OK` with `LOW_SAMPLE`.

### 4.8 Zero and near-zero denominators

- Zero tolerance: a denominator $D$ with $|D| \le 10^{-12}$ is treated as zero → `ZERO_DENOMINATOR`. (Returns are dimensionless, so an absolute tolerance is meaningful.)
- $10^{-12} < |D| < 10^{-8}$ → computed, with `NEAR_ZERO_DENOMINATOR`.
- No metric returns $\pm\infty$; where the mathematical limit is $+\infty$ (e.g. Omega with no losses), status is `ZERO_DENOMINATOR` and `details.limit = "+inf"`.

### 4.9 Ruin

If any $r_t \le -1$ (possible with leverage or shorting), the wealth index reaches $\le 0$. Then: `total_return` = $-1$ (if exactly $-1$) or `RUIN` (if below); CAGR, annualised return, drawdown and ratio metrics return `RUIN`. Dispersion metrics on the raw returns (volatility, moments) remain computable.

## 5. Return construction (`qeq.quant.returns`)

Input: NAV series $V_0, \dots, V_N$ (base currency, from the ledger) and external flows $F_1, \dots, F_N$ (deposits positive, withdrawals negative), each flow assumed to occur **at the start** of its period, after the previous valuation.

$$r_t = \frac{V_t}{V_{t-1} + F_t} - 1$$

- This is a daily-linked **time-weighted return**; it removes the effect of external flows.
- If $V_{t-1} + F_t \le 0$ → `INVALID_INPUT` for that period (strict) — a portfolio cannot have non-positive capital at the start of a period unless it is a pure overlay; overlay strategies must supply a notional capital base instead.
- Internal cash flows (dividends, coupons, fees, financing) are **not** external flows; they are part of performance.
- Money-weighted return (IRR) is available as `money_weighted_return@1`: the $x$ solving $\sum_k F_k (1+x)^{-\tau_k} = 0$ over calendar-time year fractions $\tau_k$ (Act/365.25), including $-V_0$ at $\tau=0$ and $V_N$ at the end; solved by Brent's method on $(-0.9999, 10^3)$; no root or multiple sign changes with multiple roots → `UNDEFINED`.

## 6. Metric specifications

Each specification lists: **formula**, **inputs**, **annualisation**, **risk-free / benchmark**, **missing data**, **minimum observations**, **edge cases**.

### 6.1 `total_return@1`

$$R = \prod_{t=1}^{N}(1 + r_t) - 1 = W_N - 1$$

- Inputs: returns. Not annualised. No rf/benchmark.
- $N_{min} = 1$. Ruin per §4.9.

### 6.2 `cagr@1` — compound annual growth rate (calendar time)

$$\text{CAGR} = (1 + R)^{1/Y} - 1, \qquad Y = \frac{\text{date}(t_N) - \text{date}(t_0)}{365.25 \text{ days}}$$

- Inputs: returns and valuation timestamps including $t_0$ (the valuation before the first return).
- Uses **calendar time**, so it is comparable across calendars and frequencies.
- $N_{min} = 1$; $Y \le 0$ → `INVALID_INPUT`; $Y < 1$ → `SHORT_WINDOW`. $1 + R \le 0$ → `RUIN`.

### 6.3 `annualized_return@1` — geometric, by periods

$$R_{ann} = (1 + R)^{A / N} - 1$$

- Uses period count and $A$. Differs from CAGR when the calendar's actual sessions per year differ from $A$; both are reported, and reports label which is shown.
- $N_{min} = 1$; $N < A$ → `SHORT_WINDOW`.

### 6.4 `annualized_volatility@1`

$$\sigma_{ann} = \sqrt{A}\; s(r)$$

- $N_{min} = 2$. A constant series returns `OK` with value 0 (it is not a ratio).
- Assumes serially uncorrelated returns (§4.2.1); see `annualized_volatility_ac@1` (§6.20).

### 6.5 `downside_deviation@1`

$$DD_{MAR} = \sqrt{A}\;\sqrt{\frac{1}{N}\sum_{t=1}^{N}\min(0,\; r_t - m_t)^2}$$

- $m_t$ = minimum acceptable return per period; default $m_t = r^f_t$ (so $m_t = 0$ with `RF_ASSUMED_ZERO` when no rf). A constant annual MAR $M$ is converted as $m = (1+M)^{1/A} - 1$.
- The denominator is $N$ (all observations), **not** the count of below-MAR observations (Sortino & Price, 1994 convention).
- $N_{min} = 2$. Value 0 is valid (no shortfall).

### 6.6 `sharpe_ratio@1`

$$SR = \sqrt{A}\;\frac{\bar e}{s(e)}, \qquad e_t = r_t - r^f_t$$

- Arithmetic mean of excess returns over their sample standard deviation (ddof = 1), annualised by $\sqrt{A}$ (Sharpe, 1994, ex-post form). The $\sqrt{A}$ factor assumes serially uncorrelated excess returns (§4.2.1); `sharpe_ratio_ac@1` (§6.21) is the adjusted counterpart.
- $N_{min} = 2$; $s(e) \le 10^{-12}$ → `ZERO_DENOMINATOR`.
- `details` include the per-period ratio $\widehat{SR}_p = \bar e / s(e)$ and its standard error under non-normal returns (Mertens, 2002):
  $$\text{SE}(\widehat{SR}_p) = \sqrt{\frac{1 - \hat\gamma_3 \widehat{SR}_p + \frac{\hat\gamma_4 - 1}{4}\widehat{SR}_p^2}{N - 1}}$$
  with $\hat\gamma_3$ the skewness and $\hat\gamma_4$ the (non-excess) kurtosis of $e$ (population moments). This standard error allows non-normal but assumes **independent** returns. Used by `qeq.validation` (RV §10).

### 6.7 `sortino_ratio@1`

$$\text{Sortino} = \frac{\sqrt{A}\;\overline{(r - m)}}{DD^{(per\,period)}_{MAR}} = \frac{A\,\overline{(r-m)}}{DD_{MAR}}$$

where $DD^{(per\,period)}_{MAR}$ is §6.5 without the $\sqrt{A}$ factor. Equivalently $\sqrt{A}$ × (mean excess over MAR) / (per-period downside deviation).

- Same MAR as §6.5 (default rf). $N_{min} = 2$. Downside deviation $\le 10^{-12}$ → `ZERO_DENOMINATOR` (`details.limit = "+inf"` if the numerator is positive).

### 6.8 `max_drawdown@1` and `drawdown_series@1`

$$P_t = \max_{0 \le s \le t} W_s, \qquad DD_t = \frac{W_t}{P_t} - 1 \;\;(t = 0..N), \qquad \text{MDD} = \min_t DD_t$$

- $W_0 = 1$ is included, so a loss in the first period counts as a drawdown.
- Reported as a **non-positive** number (e.g. −0.35). Ratios that need a magnitude use $|\text{MDD}|$.
- $N_{min} = 1$. Ruin → `RUIN`.

### 6.9 Drawdown episodes, `max_drawdown_duration@1`, `recovery_duration@1`

An **episode** is defined by:
- peak index $p$: an index where $W_p = P_p$ and $W_{p+1} < P_p (1-\epsilon_W)$;
- trough index $\tau = \arg\min_{p < t < q} W_t$ (first occurrence if tied);
- recovery index $q$ = first $t > p$ with $W_t \ge W_p(1-\epsilon_W)$, or undefined if none by $N$.

Per episode: depth $W_\tau / W_p - 1$; decline length $\tau - p$; **duration** (peak to recovery) $q - p$; **recovery length** (trough to recovery) $q - \tau$. Lengths are reported both in periods and in calendar days (from timestamps).

- `drawdown_episodes@1` (table output): all episodes, ordered by start.
- `max_drawdown_duration@1` = $\max$ over episodes of $(q - p)$; an unrecovered episode contributes the lower bound $N - p$ and adds `UNRECOVERED_DRAWDOWN`.
- `recovery_duration@1` = $q - \tau$ for the **deepest** episode (the one defining MDD; earliest if tied). If that episode is unrecovered → `UNDEFINED` with `details.lower_bound = N - \tau`.
- No drawdown at all → `max_drawdown_duration = 0`, `recovery_duration = 0`, status `OK`.

### 6.10 `calmar_ratio@1`

$$\text{Calmar} = \frac{\text{CAGR}}{|\text{MDD}|}$$

- Computed over the **same window** as the inputs (the conventional 36-month window is achieved by the caller passing a 36-month window; reports state the window).
- Inherits CAGR's requirements. $|\text{MDD}| \le 10^{-12}$ → `ZERO_DENOMINATOR`.

### 6.11 `omega_ratio@1`

$$\Omega(\theta) = \frac{\sum_{t}\max(r_t - \theta, 0)}{\sum_t \max(\theta - r_t, 0)}$$

- $\theta$ = per-period threshold; default $\theta_t = r^f_t$ (per-period). A constant annual threshold $\Theta$ converts as $\theta = (1+\Theta)^{1/A} - 1$.
- Discrete empirical form of Keating & Shadwick (2002). Not annualised.
- $N_{min} = 2$. Denominator 0 → `ZERO_DENOMINATOR` with `details.limit = "+inf"`.

### 6.12 Value at Risk — `var_historical@1`, `var_gaussian@1`, `var_cornish_fisher@1`

**Sign convention:** VaR is reported as a **loss expressed as a positive fraction** of portfolio value; a negative VaR means the quantile is a gain. Confidence level $\alpha \in (0, 1)$, default 0.95 and 0.99 both reported. Horizon $h$ periods, default 1.

**Historical:** sort the $h$-period returns ascending $r_{(1)} \le \dots \le r_{(N)}$; let $k = \lceil N(1-\alpha) \rceil$ (computed as `ceil(N*(1-α) - 1e-9)` to avoid floating-point artefacts).
$$\text{VaR}^{hist}_\alpha = -\,r_{(k)}$$
- For $h > 1$, $h$-period returns are compounded from **non-overlapping** blocks ending at the last observation (overlapping blocks are an opt-in parameter with a warning because they understate sampling error). No $\sqrt{h}$ scaling.
- $k < 1$ (i.e. $N < 1/(1-\alpha)$) → `INSUFFICIENT_DATA`; $k < 10$ → `LOW_TAIL_SAMPLE`.

**Gaussian (parametric):** with $\hat\mu = \bar r$, $\hat\sigma = s(r)$ and $z = \Phi^{-1}(1-\alpha)$ (negative for $\alpha > 0.5$):
$$\text{VaR}^{G}_\alpha = -(\hat\mu + \hat\sigma z)$$
- Horizon scaling: $\hat\mu h$, $\hat\sigma\sqrt{h}$ with warning `IID_SCALING`. $N_{min} = 2$.

**Cornish–Fisher (modified):** with sample skewness $S$ and excess kurtosis $K$ (§6.17):
$$z_{CF} = z + \frac{(z^2 - 1)S}{6} + \frac{(z^3 - 3z)K}{24} - \frac{(2z^3 - 5z)S^2}{36}, \qquad \text{VaR}^{CF}_\alpha = -(\hat\mu + \hat\sigma z_{CF})$$
- $N_{min} = 4$. If the expansion is non-monotone for the given $(S, K)$ (checked numerically over $\alpha \in [0.9, 0.999]$), add warning `CF_NON_MONOTONE`.

### 6.13 Conditional VaR (Expected Shortfall) — `cvar_historical@1`, `cvar_gaussian@1`

**Historical** (same $k$ and sorting as §6.12):
$$\text{CVaR}^{hist}_\alpha = -\frac{1}{k}\sum_{i=1}^{k} r_{(i)}$$
- This "mean of the $k$ worst outcomes" estimator guarantees $\text{CVaR} \ge \text{VaR}$.

**Gaussian:**
$$\text{CVaR}^{G}_\alpha = -\hat\mu + \hat\sigma\,\frac{\varphi\!\left(\Phi^{-1}(\alpha)\right)}{1 - \alpha}$$

Same minimums, horizon rules and warnings as §6.12.

### 6.14 `beta@1` and `alpha@1`

Ordinary least squares of portfolio excess returns on benchmark excess returns:
$$e^p_t = \alpha_p + \beta\, e^b_t + \varepsilon_t$$
$$\hat\beta = \frac{\widehat{\text{Cov}}(e^p, e^b)}{\widehat{\text{Var}}(e^b)}, \qquad \hat\alpha_p = \bar e^p - \hat\beta\, \bar e^b, \qquad \hat\alpha_{ann} = A\,\hat\alpha_p$$

- Both covariance and variance use ddof = 1 (the ratio is unaffected).
- `alpha@1` reports the **arithmetically annualised** intercept (Jensen's alpha). `details` include per-period alpha, OLS standard errors, $t$-statistics and $R^2$. HAC (Newey–West) errors are available through `qeq.validation` (RV §7).
- $N_{min} = 3$. $\widehat{\text{Var}}(e^b) \le 10^{-12}$ → `ZERO_DENOMINATOR` for both.
- Using raw (non-excess) returns is not supported under `@1`; it would be a different metric ID.

### 6.15 `tracking_error@1`

$$a_t = r^p_t - r^b_t, \qquad TE = \sqrt{A}\; s(a)$$

- Ex-post, arithmetic active returns, ddof = 1. $N_{min} = 2$.

### 6.16 `information_ratio@1`

$$IR = \frac{A\,\bar a}{TE} = \sqrt{A}\,\frac{\bar a}{s(a)}$$

- $N_{min} = 2$; $s(a) \le 10^{-12}$ → `ZERO_DENOMINATOR`.

### 6.17 `skewness@1` and `excess_kurtosis@1`

With central moments $m_k = \frac{1}{N}\sum (x_t - \bar x)^k$, $g_1 = m_3 / m_2^{3/2}$, $g_2 = m_4/m_2^2 - 3$:

$$G_1 = \frac{\sqrt{N(N-1)}}{N-2}\, g_1 \qquad G_2 = \frac{(N-1)\big[(N+1)\,g_2 + 6\big]}{(N-2)(N-3)}$$

- Reported values are the **bias-adjusted** $G_1$ and $G_2$ (excess kurtosis; a normal distribution gives ≈ 0).
- $N_{min}$: 3 (skewness), 4 (kurtosis). $m_2 \le 10^{-24}$ (i.e. $s \le 10^{-12}$) → `ZERO_DENOMINATOR`.
- Population moments ($g_1$, $g_2 + 3$) are exposed in `details` because §6.6 and RV §10 require them.

### 6.18 `covariance_matrix@1` and `correlation_matrix@1`

For a $T \times n$ matrix of returns $X$ with column means $\bar x$:
$$S = \frac{1}{T-1}(X - \mathbf{1}\bar x^\top)^\top (X - \mathbf{1}\bar x^\top), \qquad C = D^{-1/2} S D^{-1/2},\; D = \text{diag}(S)$$

- Annualised covariance (when requested) $= A\,S$; correlation is scale-free.
- Missing data: `strict` default; `drop` = listwise; `pairwise` opt-in with `PAIRWISE_NOT_PSD` check (minimum eigenvalue $< -10^{-12}\,\text{tr}(S)/n$).
- Zero-variance column $i$: row/column $i$ of $C$ is undefined; `value` contains the matrix with those entries masked and `details.undefined_assets` lists them; status `OK` with warning `ZERO_VARIANCE_ASSET`.
- $T_{min} = 2$; if $T \le n$, $S$ is singular: status `OK` with warning `SINGULAR` (estimators in §7 should be used for optimisation).

### 6.19 `turnover@1`

For a rebalance from drifted pre-trade weights $w_0$ to post-trade weights $w$ (both fractions of the same pre-trade NAV):
$$\text{TO} = \tfrac12 \sum_i \lvert w_i - w_{0,i} \rvert$$

- One-way turnover: a full switch from one fully invested portfolio to a disjoint one gives 1.0. Cash is not counted as a position.
- Annualised turnover over a run with $K$ rebalances: $\frac{1}{Y}\sum_{k=1}^{K} \text{TO}_k$, with $Y$ the run length in calendar years (as in §6.2).
- $N_{min} = 1$ rebalance. Weights must be finite (`strict`).

### 6.20 `annualized_volatility_ac@1` — autocovariance-aware annualisation

$$\hat\sigma^{AC}_{ann} = \sqrt{\frac{N}{N-1}\; A\sum_{k=-L}^{L}\Big(1 - \frac{\lvert k\rvert}{A}\Big)\Big(1 - \frac{\lvert k\rvert}{L+1}\Big)\hat\gamma_{\lvert k\rvert}}, \qquad \hat\gamma_k = \frac{1}{N}\sum_{t=k+1}^{N}(r_t - \bar r)(r_{t-k} - \bar r)$$

- **Derivation.** The factor $(1 - \lvert k\rvert/A)$ is the exact aggregation weight from §4.2.1 with $q = A$. Lags beyond $L$ are truncated, and a Bartlett taper $(1 - \lvert k\rvert/(L+1))$ is applied (Newey & West, 1987).
- **Why the estimate is never negative.** Each weight sequence is positive definite, so their element-wise product is too (Schur product theorem). The biased estimates $\hat\gamma_k$ are a positive-semidefinite sequence. Their weighted sum is therefore $\ge 0$. Untapered truncation (Lo, 2002) can go negative in small samples, which is why it is not used here.
- **Consistency with `@1`.** The factor $N/(N-1)$ makes the result with $L = 0$ equal `annualized_volatility@1` exactly (tested).
- **Parameter $L$.** Default $L = \lfloor 4(N/100)^{2/9}\rfloor$ (Newey & West, 1994; the same rule as RV §7), capped at $\min(A - 1, N - 2)$. An explicit $L$ is allowed and recorded.
- **Assumptions.** Covariance stationarity over the window, and negligible autocorrelation beyond lag $L$. The Bartlett taper shrinks the correction towards the IID value when $L$ is small, so the estimate errs towards `@1`.
- **Minimum observations.** $N_{min} = \max(3, L + 2)$; `LOW_SAMPLE` below 30.
- **Edge cases.** A radicand below $10^{-24}$ (constant series) gives value 0. A tiny negative radicand from rounding ($\ge -10^{-12}\hat\gamma_0$) is clipped to 0; anything more negative is `INVALID_INPUT` (indicates a defect).
- **`details`.** $L$, $\hat\rho_1 \dots \hat\rho_L$, and the estimated variance ratio $(\hat\sigma^{AC}_{ann}/\text{annualized\_volatility@1})^2$.

### 6.21 `sharpe_ratio_ac@1` — serial-correlation-adjusted Sharpe ratio

$$SR^{AC} = \frac{A\,\bar e}{\hat\sigma^{AC}_{ann}(e)}, \qquad e_t = r_t - r^f_t$$

- This is Lo's (2002) adjusted annual Sharpe ratio $\eta(A)\,\widehat{SR}_p$, with $\eta(q) = q/\sqrt{q + 2\sum_{k}(q-k)\rho_k}$, using the tapered, truncated autocovariance estimate of §6.20.
- Risk-free treatment and $N_{min}$ as in §6.6 and §6.20; denominator $\le 10^{-12}$ → `ZERO_DENOMINATOR`.
- With $L = 0$ the result equals `sharpe_ratio@1` exactly.
- `details` include the adjustment ratio $SR^{AC}/SR$ and the §6.20 details.
- Inference: §6.6's standard error assumes independent returns. For dependent returns, confidence intervals come from the stationary bootstrap (RV §9) or HAC methods (RV §7), never from the IID formula.

### 6.22 `serial_correlation_diagnostics@1`

- Output table: sample autocorrelations $\hat\rho_k = \hat\gamma_k/\hat\gamma_0$ for $k = 1..L_d$.
- Ljung–Box statistic $Q = N(N+2)\sum_{k=1}^{L_d}\hat\rho_k^2/(N-k)$ and its $p$-value from $\chi^2_{L_d}$.
- Default $L_d = \min(10, \lfloor N/5\rfloor)$; $N_{min} = L_d + 2$; constant series → `ZERO_DENOMINATOR`.
- Shown in reports next to the Sharpe ratios. A small $p$-value is a warning that the √A-scaled values in §4.2.1 are unreliable.

### 6.23 Summary table

| Metric | Annualised | Uses rf | Uses benchmark | $N_{min}$ | Zero-denominator rule |
|---|---|---|---|---|---|
| `total_return@1` | no | no | no | 1 | — |
| `cagr@1` | calendar | no | no | 1 | — |
| `annualized_return@1` | periods | no | no | 1 | — |
| `annualized_volatility@1` | $\sqrt{A}$ | no | no | 2 | — |
| `downside_deviation@1` | $\sqrt{A}$ | MAR default rf | no | 2 | — |
| `sharpe_ratio@1` | $\sqrt{A}$ | yes | no | 2 | $s(e)$ |
| `sortino_ratio@1` | $\sqrt{A}$ | MAR default rf | no | 2 | downside deviation |
| `max_drawdown@1` | no | no | no | 1 | — |
| `drawdown_series@1` | no | no | no | 1 | — |
| `drawdown_episodes@1` | no | no | no | 1 | — |
| `max_drawdown_duration@1` | no | no | no | 1 | — |
| `recovery_duration@1` | no | no | no | 1 | — |
| `calmar_ratio@1` | via CAGR | no | no | 1 | $\lvert MDD \rvert$ |
| `omega_ratio@1` | no | threshold default rf | no | 2 | lower partial sum |
| `var_historical@1` | horizon $h$ | no | no | $\lceil 1/(1-\alpha) \rceil$ | — |
| `var_gaussian@1` | horizon $h$ | no | no | 2 | — |
| `var_cornish_fisher@1` | horizon $h$ | no | no | 4 | — |
| `cvar_historical@1` | horizon $h$ | no | no | $\lceil 1/(1-\alpha) \rceil$ | — |
| `cvar_gaussian@1` | horizon $h$ | no | no | 2 | — |
| `beta@1` | no | yes | yes | 3 | $\text{Var}(e^b)$ |
| `alpha@1` | $A$ (arithmetic) | yes | yes | 3 | $\text{Var}(e^b)$ |
| `tracking_error@1` | $\sqrt{A}$ | no | yes | 2 | — |
| `information_ratio@1` | $\sqrt{A}$ | no | yes | 2 | $s(a)$ |
| `skewness@1` | no | no | no | 3 | $m_2$ |
| `excess_kurtosis@1` | no | no | no | 4 | $m_2$ |
| `covariance_matrix@1` | optional $A$ | no | no | 2 | — |
| `correlation_matrix@1` | no | no | no | 2 | per-asset variance |
| `money_weighted_return@1` | calendar | no | no | 1 | — |
| `turnover@1` | per year (calendar) | no | no | 1 | — |
| `annualized_volatility_ac@1` | $A$-period aggregation, Bartlett-tapered autocovariances | no | no | $\max(3, L+2)$ | — |
| `sharpe_ratio_ac@1` | as above | yes | no | $\max(3, L+2)$ | $\hat\sigma^{AC}_{ann}(e)$ |
| `serial_correlation_diagnostics@1` | no | no | no | $L_d + 2$ | $\hat\gamma_0$ |

## 7. Shared estimators (`qeq.quant.estimators`)

Estimators are registered like metrics (`<id>@<n>`) and are the only covariance/correlation sources for the portfolio and risk engines.

| ID | Definition | Notes |
|---|---|---|
| `mu_sample@1` | Arithmetic mean of each column over the estimation window, per period | Never used implicitly by optimisers (PORT §3.1) |
| `cov_sample@1` | $S$ from §6.18 | Baseline |
| `cov_ledoit_wolf@1` | Ledoit & Wolf (2004) shrinkage towards a scaled identity: with demeaned $X$, $S_T = X^\top X / T$, $\mu = \text{tr}(S_T)/n$, $\delta^2 = \lVert S_T - \mu I\rVert^2$, $\bar\beta^2 = \frac{1}{T^2}\sum_t \lVert x_t x_t^\top - S_T\rVert^2$, $\beta^2 = \min(\bar\beta^2, \delta^2)$; $\hat\Sigma = \frac{\beta^2}{\delta^2}\mu I + \frac{\delta^2 - \beta^2}{\delta^2} S_T$, where $\lVert M \rVert^2 = \text{tr}(MM^\top)/n$ | Default for optimisation; shrinkage intensity $\beta^2/\delta^2$ reported. Uses the paper's $1/T$ normalisation by definition. |
| `cov_ewma@1` | $\hat\Sigma_t = \lambda \hat\Sigma_{t-1} + (1-\lambda) r_t r_t^\top$ (zero-mean), initialised with `cov_sample@1` over the first $n_0$ observations | Default $\lambda = 0.94$ for daily data (RiskMetrics, 1996); $n_0 = \max(30, n+1)$ |
| `corr_from_cov@1` | $C = D^{-1/2}\hat\Sigma D^{-1/2}$ for any estimator | Used by HRP (PORT §4.7) |

Conditioning diagnostics (minimum eigenvalue, condition number, effective rank) are computed by `qeq.quant.estimators.diagnose` and consumed by PORT §6.2.

### 7.1 Risk decompositions and concentration measures

Registered here so that the risk engine, portfolio diagnostics and reports share one implementation. Definitions are given in RISK §3.3, §4 and §9 and are **owned by this registry** (the risk specification documents their use; a change to any formula is a new version here).

| ID | Quantity |
|---|---|
| `risk_contributions@1` | Marginal, component and percent contributions to volatility from $(w, \hat\Sigma)$ |
| `component_es@1` | Component expected shortfall from a scenario matrix and weights |
| `concentration_hhi@1` | Herfindahl–Hirschman index of absolute exposures and $N_{eff}$ |
| `diversification_ratio@1` | $\sum_i \lvert w_i\rvert \sigma_i / \sigma_p$ |
| `absorption_ratio@1` | Share of variance explained by the top $k$ eigenvectors |
| `average_pairwise_correlation@1` | Mean of off-diagonal correlations |

### 7.2 Research and validation statistics

Defined in RV §4 and RV §10, implemented and versioned here: `signal_ic@1`, `signal_rank_ic@1`, `signal_icir@1`, `signal_quantile_returns@1`, `signal_turnover@1`, `probabilistic_sharpe_ratio@1`, `deflated_sharpe_ratio@1`, `pbo_cscv@1`. Inference procedures that are not single statistics (regressions, bootstrap, walk-forward orchestration) live in `qeq.validation` and call these registered functions.

## 8. Golden test cases

These hand-verifiable cases are the seed of `tests/golden/cases/`. Values were computed in double precision; tests use tolerance tier T1 unless stated. More cases (including edge cases for every status code) are added in P3.

**Case G1 — basic daily series.** $r = (0.05, -0.02, 0.03, -0.04, 0.01, 0.02)$, $A = 252$, no rf (`RF_ASSUMED_ZERO`), MAR = 0. All dispersion-, ratio- and moment-based results also carry `LOW_SAMPLE`.

| Metric | Expected |
|---|---|
| `total_return@1` | 0.04820295104 |
| `annualized_return@1` | 6.222804803 (warning `SHORT_WINDOW`) |
| `annualized_volatility@1` | 0.5256995339545 |
| `sharpe_ratio@1` | 3.994677309685 (warnings `RF_ASSUMED_ZERO`, `LOW_SAMPLE`) |
| `downside_deviation@1` | 0.2898275349238 |
| `sortino_ratio@1` | 7.245688373095 |
| `max_drawdown@1` | −0.04 (wealth 1.05987 → 1.0174752) |
| `drawdown_episodes@1` | (p=1, τ=2, q=3, depth −0.02); (p=3, τ=4, unrecovered, depth −0.04) |
| `max_drawdown_duration@1` | 3 periods, lower bound, `UNRECOVERED_DRAWDOWN` |
| `recovery_duration@1` | `UNDEFINED`, `details.lower_bound = 2` |
| `omega_ratio@1` ($\theta = 0$) | 1.833333333333 |
| `skewness@1` | −0.4258775637370 |
| `excess_kurtosis@1` | −0.8051477721011 |
| `var_historical@1` ($\alpha = 0.95$) | 0.04 ($k = 1$), `LOW_TAIL_SAMPLE` |
| `cvar_historical@1` ($\alpha = 0.95$) | 0.04 |
| `var_historical@1` ($\alpha = 0.5$) | −0.01 ($k = 3$; a gain) |
| `cvar_historical@1` ($\alpha = 0.5$) | 0.016666666667 |

**Case G2 — drawdown episodes with exact recovery.** $r = (0.10, -0.20, 0.25, -0.10, -0.10, 0.30)$. Wealth: 1, 1.1, 0.88, 1.1, 0.99, 0.891, 1.1583. Expected: episodes (p=1, τ=2, q=3, depth −0.20, duration 2, recovery 1) and (p=3, τ=5, q=6, depth −0.19, duration 3, recovery 1); MDD = −0.20; `max_drawdown_duration` = 3; `recovery_duration` = 1. This case checks the recovery tolerance $\epsilon_W$ because $0.88 \times 1.25$ is not exactly $1.1$ in binary floating point.

**Case G3 — exact linear relation.** $r^b = (0.01, -0.02, 0.015, 0.0, 0.005)$, $r^p = 2r^b + 0.001$, rf = 0, $A = 252$. Expected: `beta` = 2 (T1), per-period alpha = 0.001, `alpha@1` = 0.252, `tracking_error@1` = 0.2144527920079, `information_ratio@1` = 3.525251375473, $R^2$ = 1.

**Case G4 — Gaussian tail metrics.** Given $\hat\mu = 0.0005$, $\hat\sigma = 0.01$ (tested through the internal parametric function): VaR₀.₉₅ = 0.01594853627, CVaR₀.₉₅ = 0.02012712808, VaR₀.₉₉ = 0.02276347874, CVaR₀.₉₉ = 0.02615214220.

**Case G5 — CAGR in calendar time.** $V_0 = 100$ on 2020-01-01, $V_N = 121$ on 2022-01-01 (731 days, $Y = 2.001368925$): CAGR = 0.09992829153.

**Case G6 — serial correlation (proposed; values from a throwaway reference script run during the 2026-12-19 review, not yet independently re-derived).** Monthly returns $r = (0.020, 0.025, 0.015, 0.010, -0.005, -0.012, -0.008, 0.004, 0.012, 0.018, 0.009, -0.003)$, $A = 12$, rf = 0, $N = 12$, default $L = \lfloor 4(12/100)^{2/9}\rfloor = 2$. Sample autocorrelations $\hat\rho_1 = 0.6213578791$, $\hat\rho_2 = 0.0230362470$.

| Metric | Expected |
|---|---|
| `annualized_volatility@1` | 0.04118583163 |
| `annualized_volatility_ac@1` ($L = 2$) | 0.05482877387 |
| `annualized_volatility_ac@1` ($L = 0$) | equals `annualized_volatility@1` (T1) |
| `sharpe_ratio@1` | 2.063816527 |
| `sharpe_ratio_ac@1` ($L = 2$) | 1.550280883 |

With 12 observations this case only checks the arithmetic; it says nothing about statistical reliability.

**Case G7 — population variance ratios (closed form, for `details` and documentation tests).** AR(1) with $\rho_k = \phi^k$: VR(12) = 1.201646091 ($\phi = 0.1$), 1.755102095 ($\phi = 0.3$), 0.689814815 ($\phi = -0.2$); VR(252) = 1.221242406 ($\phi = 0.1$), 1.852283771 ($\phi = 0.3$).

**Edge cases (each one a test):** single observation (most metrics `INSUFFICIENT_DATA`); constant returns (Sharpe `ZERO_DENOMINATOR`, volatility 0); all-positive returns (Omega `ZERO_DENOMINATOR`, MDD 0, Sortino `ZERO_DENOMINATOR`); a return of −1 (`RUIN` handling); NaN under `strict` (`INVALID_INPUT`) and under `drop` (`MISSING_DROPPED`); misaligned benchmark length (`INVALID_INPUT`); zero-variance benchmark (beta `ZERO_DENOMINATOR`).

## 9. Versioning of metric definitions

- A definition change (formula, default parameter, edge-case rule, tolerance-relevant numerical method) → new version; the old version is frozen.
- Bug fixes that change outputs are also new versions; the defective version is marked `deprecated` with a note, never silently altered, so historical runs can be explained.
- **Pre-implementation corrections.** Before a definition is first implemented and accepted (P3 for metrics, P4 for allocation methods, P5 for fill models), defects in the draft may be corrected under the same ID. No implementation or result can depend on the draft, so no historical run needs explaining. Every such correction must be (a) listed in the owning document's change log, (b) listed in the corresponding review response, and (c) approved by the owner. The owner approved this rule on 2026-12-19 (OD-030). Silent edits are not allowed. From first implementation onwards, the versioning rules above apply without exception.
- Each run manifest records the registry version map (BT §11).

## 10. Derivative analytics (P12, specified now for boundary clarity)

Defined here so that risk, backtest and execution never implement their own pricing.

| ID | Model | Use |
|---|---|---|
| `price_bsm@1` | Black–Scholes–Merton with continuous dividend yield $q$: $C = S e^{-qT}\Phi(d_1) - K e^{-rT}\Phi(d_2)$, $d_{1,2} = \frac{\ln(S/K) + (r - q \pm \sigma^2/2)T}{\sigma\sqrt T}$; put by parity | European options on equities/indices |
| `price_black76@1` | Black (1976) on forward/futures price $F$: $C = e^{-rT}[F\Phi(d_1) - K\Phi(d_2)]$ | Options on futures |
| `price_american_binomial@1` | Cox–Ross–Rubinstein lattice, $n$ steps (default 500) with convergence check | American options |
| `implied_vol@1` | Brent root-finding on price over $\sigma \in [10^{-4}, 5]$; prices outside no-arbitrage bounds → `UNDEFINED` | Vol surfaces |
| `greeks@1` | $\Delta, \Gamma, \nu, \Theta, \rho$ analytic for BSM/Black-76, finite-difference for lattice | Risk |

Conventions: $T$ in years Act/365 from valuation time to expiry time; vega per 1 volatility point (0.01); theta per calendar day ($\partial V/\partial t / 365$); rates continuously compounded, derived from the declared rate series. Dividend treatment (continuous yield vs discrete dividends) is OD-015.

## 11. References

Sharpe (1994) *The Sharpe Ratio*; Sortino & Price (1994) *Performance Measurement in a Downside Risk Framework*; Keating & Shadwick (2002) *A Universal Performance Measure*; Mertens (2002) on the variance of the Sharpe ratio estimator; Lo (2002) *The Statistics of Sharpe Ratios*; Ledoit & Wolf (2004) *A Well-Conditioned Estimator for Large-Dimensional Covariance Matrices*; J.P. Morgan/Reuters (1996) *RiskMetrics — Technical Document*; Black & Scholes (1973); Merton (1973); Black (1976); Cox, Ross & Rubinstein (1979); Joanes & Gill (1998) on sample skewness and kurtosis estimators; Newey & West (1987, 1994) on HAC estimation and bandwidth selection; Ljung & Box (1978).

## 12. Change log

| Version | Change |
|---|---|
| 0.3.0 (2026-12-19) | OD-028 (deferral) and OD-030 (pre-implementation correction rule) recorded in §4.2.1 and §9. No metric formula, ID or count changed (still 32 metric IDs, 56 registered IDs) |
| 0.2.0 (2026-12-19) | §3.4 registry inventory added (32 metric IDs in §6, 56 registered IDs in total). §4.2.1 states the serial-correlation assumption behind √A scaling. New metrics `annualized_volatility_ac@1`, `sharpe_ratio_ac@1`, `serial_correlation_diagnostics@1` (§6.20–§6.22). Summary table renumbered to §6.23 and completed with `drawdown_series@1` and `drawdown_episodes@1`. Cases G6–G7 added. §9 pre-implementation correction rule added. **No existing `@1` formula changed**; assumption notes were added to §6.4 and §6.6 |
| 0.1.0 (2026-12-18) | Initial draft |
