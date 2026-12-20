# QEQ — Risk Engine Specification

| Field | Value |
|---|---|
| Status | Accepted with Phase 0 (owner, 2026-12-19) — specification only, nothing implemented |
| Version | 0.3.0 (2026-12-19) — owner decisions recorded (PD-02, PD-03; see `PHASE0_OWNER_DECISIONS.md`) |
| Owning module | `qeq.risk` (formulas from `qeq.quant`) |
| Related | `QUANT_ENGINE_SPEC.md` §6.12–§6.13, §7; `EXECUTION_ENGINE_SPEC.md` §6; ADR-0007, ADR-0011 |

## 1. Purpose

Measure, monitor and **control** risk for simulated, paper and live portfolios: compute exposures and risk measures from holdings, run stress tests, evaluate limits, raise breaches and alerts, and provide the pre-trade checks that every order must pass.

`qeq.risk` orchestrates; every formula (VaR, CVaR, volatility, risk contributions, concentration indices) is a registered metric or estimator in `qeq.quant` (ADR-0007), so a VaR shown in a backtest report and a VaR used by a live limit are the same computation.

## 2. Operating modes

| Mode | Trigger | Input | Output |
|---|---|---|---|
| **Research / backtest** | Each rebalance and valuation in a run | Simulated holdings, PIT data | `RiskReport` per date; limit evaluations; vol-targeting scale |
| **Monitoring** (P9+) | Schedule (default: every 5 min during sessions, end of day) and on fills | Ledger positions, live/paper prices | `RiskReport`; breaches; alerts |
| **Pre-trade** (P9+) | Every order before submission | Order + current state | Approve / reject with reasons (§11) |

```mermaid
flowchart LR
    H["Holdings (ledger)"] --> EXP["Exposure engine<br/>(asset-class modules)"]
    PX["Prices, FX (PIT)"] --> EXP
    EXP --> MEAS["Risk measures<br/>(qeq.quant)"]
    COV["Estimators<br/>(qeq.quant §7)"] --> MEAS
    EXP --> STR["Stress & scenarios"]
    MEAS & STR & EXP --> LIM["Limit evaluation"]
    LIM -->|breach| BR["Breach record + alert + action"]
    LIM --> REP["RiskReport"]
    ORD["Proposed order"] --> PRE["Pre-trade checks"] --> LIM
```

## 3. Risk measures

Let $x_i$ be the base-currency **exposure** of position $i$ (delta-adjusted for options, notional for futures, $q P m X$ for cash instruments) and $w_i = x_i / \text{NAV}$.

### 3.1 Portfolio volatility (ex-ante)
$\sigma_p = \sqrt{A\, w^\top \hat\Sigma w}$ with $\hat\Sigma$ from a registered estimator (default `cov_ewma@1`, $\lambda = 0.94$, for monitoring; `cov_ledoit_wolf@1` for research reports). The estimator ID is part of every report.

### 3.2 Portfolio VaR and CVaR (ex-ante)

| Method | Construction | Formula source |
|---|---|---|
| Historical simulation (default) | Hypothetical returns $\tilde r_s = \sum_i w_i r_{i,s}$ for the past $M$ periods (default $M = 500$ sessions), using **current** weights and past instrument returns (data ≤ decision time) | `var_historical@1`, `cvar_historical@1` applied to $\tilde r$ |
| Parametric | $\hat\mu_p = w^\top\hat\mu$ (default 0), $\hat\sigma_p = \sqrt{w^\top\hat\Sigma w}$ | `var_gaussian@1`, `cvar_gaussian@1` |
| Cornish–Fisher | Moments of $\tilde r$ | `var_cornish_fisher@1` |
| Monte Carlo (P11+) | Simulated factor/asset returns; full revaluation for non-linear instruments | Same tail functions on simulated P&L |

- Instruments with insufficient history are mapped to a **proxy** (declared per instrument: sector ETF, index, peer) and flagged `PROXY_USED`.
- Horizons: 1 day and 10 days; 10-day historical uses non-overlapping 10-day returns where enough history exists, otherwise parametric scaling with `IID_SCALING`.
- **Backtesting VaR** (model validation): count exceptions where realised loss > VaR; Kupiec (1995) proportion-of-failures test and Christoffersen (1998) independence test, computed in `qeq.validation`.

### 3.3 Position-level decomposition

From registered decompositions (QUANT §7):

| Quantity | Definition |
|---|---|
| Marginal contribution to risk | $MCR_i = (\hat\Sigma w)_i / \sigma_p^{(pp)}$, with per-period $\sigma_p^{(pp)} = \sqrt{w^\top\hat\Sigma w}$ |
| Component contribution | $CR_i = w_i\,MCR_i$, with $\sum_i CR_i = \sigma_p^{(pp)}$ |
| Percent contribution | $PCR_i = CR_i / \sigma_p^{(pp)}$, sums to 1 |
| Component ES (historical) | $CES_i = -\frac{1}{k}\sum_{s \in \mathcal{T}} w_i r_{i,s}$ over the $k$ worst hypothetical scenarios $\mathcal{T}$; $\sum_i CES_i = \text{CVaR}^{hist}$ |
| Incremental VaR | VaR(portfolio) − VaR(portfolio without $i$), by recomputation |
| Stand-alone | Each metric computed on the position alone |

## 4. Exposures and concentration

| Measure | Definition |
|---|---|
| Long / short exposure | $L = \sum_{x_i > 0} x_i$, $S = \sum_{x_i < 0} \lvert x_i\rvert$ |
| Gross / net | $G = L + S$, $N = L - S$; as fractions of NAV |
| By group | Same, aggregated by asset class, sector, industry, country, currency (PIT classifications) |
| Currency exposure | Net base-currency value of assets and cash denominated in each currency, after declared hedges |
| Largest position | $\max_i \lvert w_i\rvert$ |
| Top-$k$ concentration | Sum of the $k$ largest $\lvert w_i\rvert$ |
| Herfindahl–Hirschman index | $HHI = \sum_i \tilde w_i^2$ with $\tilde w_i = \lvert x_i\rvert /G$; effective number of positions $N_{eff} = 1/HHI$ |
| Liquidity horizon | Days to liquidate $= \lvert q_i\rvert / (\pi\,\overline{V}_i)$ with participation $\pi$ (same parameter as BT §6.4) |
| Issuer concentration | Exposures aggregated by issuer across instruments (equity, options, futures on single stocks) |

## 5. Drawdown and leverage monitoring

- **Current drawdown**: $DD_t = \text{NAV}_t / \max_{s \le t}\text{NAV}_s - 1$, computed on the time-weighted wealth index (QUANT §5, §6.8) so that deposits/withdrawals do not create false drawdowns.
- **Leverage**: gross leverage $G/\text{NAV}$, net leverage $N/\text{NAV}$; for futures, notional-based; for options, delta-adjusted notional (plus premium at risk).
- Thresholds are limits (§10), e.g. drawdown soft −10 %, hard −20 %; gross leverage hard 1.0 for cash accounts.

## 6. Stress testing and scenario analysis

### 6.1 Historical scenarios
Replay the instrument (or proxy) returns of a historical window on **current** holdings: P&L $= \sum_i x_i \big(\prod_{s \in \text{window}}(1 + r_{i,s}) - 1\big)$ for delta-one instruments; full revaluation for options (P12). Scenario windows are **data** (`configs/risk/scenarios/`), each with a name, start/end, markets and proxy rules. Initial library (dates to be confirmed against data in P6): global financial crisis (Sep 2008 – Mar 2009); COVID-19 crash (late Feb – late Mar 2020); 2013 "taper tantrum" (emerging-market sell-off); 2022 rate-shock drawdown; plus India-specific episodes chosen by the owner (OD-017).

### 6.2 Hypothetical scenarios
Declarative shocks: equity index −x %, sector shocks, FX moves, parallel rate shifts, volatility shocks (options), correlation shocks. Shocks propagate to instruments via:
- direct mapping (instrument ∈ shocked set), or
- **beta mapping**: $r_i = \beta_{i,f}\, \text{shock}_f$ using PIT betas from `beta@1` against the factor series, recorded.

### 6.3 Revaluation
Delta-one: linear. Options (P12): full revaluation with QUANT §10 models under shocked underlying, volatility and rates; delta-gamma approximation available only as a labelled fast approximation.

### 6.4 Outputs
Per scenario: P&L in base currency and % of NAV; contribution by position and group; post-scenario leverage and margin estimate; limit evaluation against scenario-loss limits.

## 7. Margin monitoring (P9 cash/short; P11 futures; P12 options)

- **Margin utilisation** $= \text{margin required} / \text{account equity}$.
- Requirement sources, in priority order: broker-reported values (paper/live) → asset-class margin model (simulation; e.g. exchange-style initial margin parameters for futures) → conservative defaults.
- Discrepancies between modelled and broker margin above a tolerance (default 10 %) raise a warning; broker figures prevail for live decisions.
- Limits: soft at 70 %, hard at 90 % utilisation (defaults, configurable); a hard breach blocks risk-increasing orders.

## 8. Volatility targeting overlay

Scales the target exposure weights $w^{target}_t$ (exposure basis per asset-class module, PORT §8) by one non-negative scalar $s_t$ so that ex-ante volatility approaches a target $\sigma^*$, **without ever breaching the gross or net exposure limits**. The v0.1.0 rule $s_t = \min(L_{max}, \sigma^*/\hat\sigma_t)$ capped the *scale*, not the *gross exposure*. For a target that is already levered (gross $G_0 > 1$) it could breach the limit: in example VT-E3, $s = 1.5$ produced 240 % gross against a 200 % limit. That rule is withdrawn.

### 8.1 Definitions

- Gross and net exposure of the target: $G_0 = \sum_i \lvert w^{target}_i\rvert$, $N_0 = \sum_i w^{target}_i$, any non-negative values (initial gross above 100 % is supported).
- $\hat\sigma_t$: annualised ex-ante volatility of $w^{target}_t$ from §3.1 (default), or realised EWMA volatility of the strategy's returns (configurable; data ≤ $t_d$). Ex-ante volatility is homogeneous of degree one, so the scaled portfolio has volatility $s_t\hat\sigma_t$ exactly. For the realised-volatility option this holds only approximately.
- Limits (from the active limit set, §10): $G_{max} > 0$ (required), optional $N_{max} > 0$, optional $s_{max} > 0$ (e.g. $s_{max} = 1$ for "scale down only"), and any other exposure limit $b_j$ on a measure $g_j$ that is homogeneous of degree one in $w$ (group gross or net, single-position weight).

### 8.2 Algorithm (deterministic)

1. **Validate.** $w^{target}$ must be finite, else `INVALID_INPUT` (no output weights). $\sigma^* > 0$, $G_{max} > 0$, $N_{max} > 0$ and $s_{max} > 0$ are configuration invariants checked at load time (`ConfigurationError`).
2. **No exposure.** If $G_0 \le 10^{-12}$: $w^{final} = 0$, status `NO_EXPOSURE`.
3. **Volatility-implied scale.**
   - If $\hat\sigma_t$ is valid and $> 10^{-12}$: $s^{vol} = \sigma^*/\hat\sigma_t$.
   - If $0 \le \hat\sigma_t \le 10^{-12}$: warning `ZERO_VOL_ESTIMATE`, then the configured `zero_vol_policy`: `hold_previous` uses $s_{t-1}$, or the configured `initial_scale` if there is no previous scale; `unscaled` uses 1.0; `fail` raises.
   - If $\hat\sigma_t$ is invalid (non-finite, negative, or its estimator status ≠ `OK`): warning `VOL_ESTIMATE_INVALID`, then the configured `invalid_vol_policy`: `hold_previous` behaves as above; `flat` uses 0; `fail` raises.
   - **No implicit policy (owner decision PD-03).** Both policies, and `initial_scale` when `hold_previous` is chosen, must be set explicitly in the strategy's configuration. A missing setting is a `ConfigurationError` at load time. Every application of a policy is recorded on the result (policy name, substituted scale, reason), so no substitution is silent.
   - No branch can produce $\pm\infty$ or NaN.
4. **Band.** If $s_{t-1}$ exists and $\lvert s^{vol}/s_{t-1} - 1\rvert \le b$ (provisional default $b = 10\,\%$, owner decision PD-02, subject to later validation), set $s^{cand} = s_{t-1}$; otherwise $s^{cand} = s^{vol}$.
5. **Exposure caps (always applied last, after the band).**
$$s^{cap} = \min\Big(s_{max},\; \frac{G_{max}}{G_0},\; \frac{N_{max}}{\lvert N_0\rvert}\Big|_{\lvert N_0\rvert > 10^{-12}},\; \min_j \frac{b_j}{g_j(w^{target})}\Big|_{g_j > 10^{-12}}\Big), \qquad s_t = \min(s^{cand}, s^{cap})$$
   A cap whose denominator is ≤ $10^{-12}$ is not binding (the measure stays 0 at any scale).
6. **Apply and verify.** $w^{final} = s_t\,w^{target}$. If floating-point rounding gives $\sum_i\lvert w^{final}_i\rvert > G_{max}$, multiply $s_t$ by $G_{max}/\sum_i\lvert w^{final}_i\rvert$ and recompute. Then assert every cap.
7. **Report.** Status `OK`, or `CAPPED_BY_<LIMIT>` naming the binding cap, plus the achieved ex-ante volatility $s_t\hat\sigma_t$ against $\sigma^*$. If $G_0 > G_{max}$, add warning `TARGET_EXCEEDS_LIMIT`.

**Downstream guarantees.** Quantity rounding toward zero (PORT §8) can only reduce $\lvert q_i\rvert$, so gross exposure cannot increase. If `nearest` rounding is configured, gross is re-verified after rounding and lots are removed from the largest positions until the limit holds. Pre-trade checks (§11) enforce the same limits independently in paper and live trading.

**Leverage and cash.** $s_t < 1$ on a long-only target leaves cash $1 - s_tG_0$. A final gross above 1 requires borrowing or margin and is possible only if the account's $G_{max} > 1$; cash accounts use $G_{max} = 1$.

### 8.3 Worked examples (proposed golden cases)

Values below are simple arithmetic and were checked by hand. They are proposed test cases; no QEQ test has been run against them.

| ID | Target $w^{target}$ | $G_0$, $N_0$ | $\hat\sigma$, $\sigma^*$ | Limits | Result |
|---|---|---|---|---|---|
| VT-E1 long-only, de-lever | (0.6, 0.4) | 1.0, 1.0 | 20 %, 10 % | $G_{max} = 1$ | $s^{vol} = 0.5$, $s^{cap} = 1$ → $s = 0.5$; $w = (0.30, 0.20)$, 50 % cash, gross 0.5, vol 10 %, `OK` |
| VT-E2a long-only, cash account | (0.6, 0.4) | 1.0, 1.0 | 5 %, 10 % | $G_{max} = 1$ | $s^{vol} = 2$, $s^{cap} = 1$ → $s = 1$, vol 5 %, `CAPPED_BY_GROSS` |
| VT-E2b long-only, margin account | (0.6, 0.4) | 1.0, 1.0 | 5 %, 10 % | $G_{max} = 1.5$ | $s = 1.5$; $w = (0.9, 0.6)$, gross 1.5, vol 7.5 %, `CAPPED_BY_GROSS` |
| VT-E3 130/30 long-short | (0.8, 0.5, −0.3) | 1.6, 1.0 | 8 %, 12 % | $G_{max} = 2.0$, $N_{max} = 1.5$ | $s^{vol} = 1.5$; caps $2.0/1.6 = 1.25$, $1.5/1.0 = 1.5$ → $s = 1.25$; $w = (1.0, 0.625, -0.375)$, gross 2.0, net 1.25, vol 10 %, `CAPPED_BY_GROSS`. (The withdrawn v0.1.0 rule gave $s = 1.5$ and gross 2.4.) |
| VT-E4 market-neutral, initial gross 200 % | (0.5, 0.5, −0.5, −0.5) | 2.0, 0 | 4 %, 6 % | $G_{max} = 2.5$, $N_{max} = 0.1$ | $s^{vol} = 1.5$; gross cap 1.25; net cap not binding ($N_0 = 0$) → $s = 1.25$, gross 2.5, net 0, vol 5 % |
| VT-E5 target above limit | gross 1.6 (any signs) | 1.6, — | 10 %, 10 % | $G_{max} = 1.2$ | $s^{vol} = 1$, $s^{cap} = 0.75$ → $s = 0.75$, gross 1.2, `CAPPED_BY_GROSS` + `TARGET_EXCEEDS_LIMIT` |
| VT-E6 zero volatility, first decision | (1.0) | 1, 1 | 0, 10 % | $G_{max} = 1$; configured `zero_vol_policy = hold_previous`, `initial_scale = 1.0` | `ZERO_VOL_ESTIMATE`; no history, so the configured `initial_scale` 1.0 is used and recorded; $s = 1$. Without a configured policy the strategy is rejected at load time |
| VT-E7 band vs cap | gross 1.25 | 1.25, 1.25 | $s^{vol} = 1.05$, previous $s = 1.0$ | $G_{max} = 1.0$, $b = 10\,\%$ | Band keeps $s^{cand} = 1.0$; cap $1.0/1.25 = 0.8$ → $s = 0.8$ (the cap overrides the band) |

### 8.4 Property tests (proposed; Hypothesis)

Generators: $n \in [1, 50]$ weights in $[-5, 5]$, including exact zeros and all-zero vectors; $\hat\sigma$ drawn from $\{0, 10^{-15}, \text{NaN}, +\infty, -0.1\} \cup (10^{-6}, 5)$; $\sigma^* \in (10^{-4}, 1)$; $G_{max} \in (10^{-3}, 10)$; optional $N_{max}$ and $s_{max}$; band $b \in [0, 0.5]$; random previous scale or none.

| ID | Property |
|---|---|
| VT-P1 | $\sum_i\lvert w^{final}_i\rvert \le G_{max}(1 + 10^{-12})$ for every generated case that does not raise |
| VT-P2 | $\lvert\sum_i w^{final}_i\rvert \le N_{max}(1 + 10^{-12})$ when $N_{max}$ is set |
| VT-P3 | $s_t$ is finite and $\ge 0$; no output is NaN or infinite |
| VT-P4 | With a valid $\hat\sigma$ and the band inactive: $s_t \le \sigma^*/\hat\sigma$, so ex-ante volatility never exceeds the target |
| VT-P5 | With no binding cap and the band inactive: ex-ante volatility of $w^{final}$ equals $\sigma^*$ (T2 tolerance) |
| VT-P6 | Stateful: over random sequences of targets, volatility estimates and limit changes with the band active, VT-P1 to VT-P3 hold at every step |
| VT-P7 | Rounding toward zero after sizing never increases gross exposure |
| VT-P8 | A configuration lacking `zero_vol_policy`, `invalid_vol_policy`, or `initial_scale` (when `hold_previous` is chosen) raises `ConfigurationError`; every policy application appears in the result's records |

- The overlay's effect (scale series, binding-cap counts, turnover it caused) is reported separately in backtests.

## 9. Correlation-breakdown analysis

| Diagnostic | Definition |
|---|---|
| Rolling vs. long-run correlation | Difference matrix $C^{(short)}_t - C^{(long)}_t$ (e.g. 63 vs. 252 sessions), summarised by mean absolute change and largest pair changes |
| Average pairwise correlation | $\bar\rho_t = \frac{2}{n(n-1)}\sum_{i<j} C_{ij,t}$ |
| Absorption ratio | Fraction of total variance explained by the top $k$ eigenvectors of $\hat\Sigma_t$ (Kritzman, Li, Page & Rigobon, 2011), default $k = \lceil n/5 \rceil$; rising values indicate tighter coupling |
| Diversification ratio | $DR = \dfrac{\sum_i \lvert w_i\rvert \sigma_i}{\sigma_p}$ (Choueifaty & Coignard, 2008) |
| Stressed-correlation scenario | Replace off-diagonal correlations with $\max(C_{ij}, \rho_{stress})$ (default 0.8 for same-asset-class pairs), repair to PSD (PORT §6.2), recompute VaR/CVaR |

These are registered in QUANT §7 and reported as time series with thresholds that may be configured as soft limits.

## 10. Risk limits and breaches

### 10.1 Limit model

| Attribute | Values |
|---|---|
| Scope | `global` → `account` → `portfolio` → `strategy` → `instrument` / `group` (a tighter limit at a lower scope always applies in addition) |
| Measure | Any measure in §3–§9 (e.g. `gross_leverage`, `var_historical@1:0.99:1d`, `max_position_weight`, `sector_net_exposure:<sector>`, `drawdown`, `margin_utilisation`, `daily_loss`, `order_notional`, `orders_per_minute`) |
| Thresholds | `soft` (warn) and `hard` (block/act); direction (`max`/`min`) |
| Action on hard breach | `block_risk_increasing` (default), `block_all`, `reduce_to_limit` (generate reducing orders, manual approval unless automated mode allows), `kill_switch` |
| Validity | `effective_from`/`effective_to`; versioned; every change audited with author and reason |

### 10.2 Breach lifecycle

```mermaid
stateDiagram-v2
    [*] --> Normal
    Normal --> SoftBreach : soft threshold crossed
    Normal --> HardBreach : hard threshold crossed
    SoftBreach --> Normal : back within limit
    SoftBreach --> HardBreach : hard threshold crossed
    HardBreach --> Acknowledged : operator acknowledges
    Acknowledged --> Normal : back within limit
    Acknowledged --> HardBreach : worsens beyond acknowledged level
```

- Every transition is persisted (`risk_breach` with measure value, limit version, timestamps) and written to the audit log.
- Acknowledging a breach never disables the limit; it only records that a human has seen it.
- Alerts (P9+): in-app and WebSocket `risk.breaches`; external channels (email/messaging) are OD-020.

## 11. Pre-trade risk checks (P9; shared by paper and live)

Every order passes through these checks **in this order** before reaching a broker adapter; the first hard failure rejects the order with a reason code. Checks fail closed: if a check cannot be evaluated (missing price, stale data, risk service error), the order is rejected.

| # | Check | Example rule |
|---|---|---|
| 1 | Kill switch / trading state | Reject if kill switch active or account not armed (live) |
| 2 | Instrument eligibility | Known, active, tradable now; allowed by account authorisation (EXEC §10) |
| 3 | Session state | Venue open for the order type; not in a halt |
| 4 | Order validity | Lot size, tick size, quantity > 0, supported order type/TIF |
| 5 | Price reasonableness (fat finger) | Limit price within ±x % (default 5 %) of the reference price; market orders require a fresh reference price (age ≤ 60 s live) |
| 6 | Price-band rules | Limit within venue price band when known |
| 7 | Order size | Order notional from the asset-class module (SYSTEM_ARCHITECTURE §8.1) ≤ max order notional; quantity ≤ max % ADV |
| 8 | Rate limits & duplicates | ≤ N orders per minute per account; reject identical orders within T seconds unless the idempotency key matches (then return the original) |
| 9 | Position limits (post-trade) | Resulting position within instrument and group limits |
| 10 | Exposure & leverage (post-trade) | Gross/net/leverage limits |
| 11 | Short-sale permission | Per the asset-class module's `short_sale_rule`: borrow located/available for equities and ETFs; not applicable to futures and FX; venue rules for digital assets |
| 12 | Buying power / margin | Sufficient settled cash or margin headroom (broker figures in live) |
| 13 | Loss limits | Daily loss and drawdown hard limits not breached (risk-reducing orders still allowed) |

**Risk-reducing exemption:** an order that strictly reduces absolute exposure in the instrument and its groups bypasses checks 9, 10 and 13, but never 1–8, 11 or 12.

All decisions (approve/reject, inputs, rule versions) are recorded in the audit log (EXEC §12).

## 12. Outputs

`RiskReport`: timestamp, portfolio, holdings snapshot hash, exposures (§4), risk measures with `MetricResult` objects (§3), decompositions, stress results (§6), margin (§7), correlation diagnostics (§9), limit evaluations and breaches (§10), data-quality warnings (proxies, stale prices).

## 13. Testing requirements

- Decomposition identities: $\sum CR_i = \sigma_p$; $\sum CES_i = \text{CVaR}$; percent contributions sum to 1 (T1/T2 tolerances).
- Stress P&L for a single-instrument portfolio equals position × scenario return exactly.
- Volatility targeting: examples VT-E1 to VT-E7 and properties VT-P1 to VT-P7 (§8.3–§8.4); synthetic constant-volatility series → scale equals $\sigma^*/\sigma$ unless a cap binds.
- Limit engine: table-driven tests for each limit type, scope interaction and breach transition.
- Pre-trade: one test per check and per reason code; fail-closed tests (each dependency unavailable → reject); risk-reducing exemption cannot bypass checks 1–8, 11, 12.
- VaR back-testing on simulated Gaussian data: exception rates consistent with $1-\alpha$ (Kupiec test does not reject at 5 % in ≥ 90 % of seeds).

## 14. References

Kupiec (1995); Christoffersen (1998); Kritzman, Li, Page & Rigobon (2011) *Principal Components as a Measure of Systemic Risk*; Choueifaty & Coignard (2008) *Toward Maximum Diversification*; Litterman (1996) on hot spots and risk decomposition; J.P. Morgan/Reuters (1996) *RiskMetrics*.

## 15. Change log

| Version | Change |
|---|---|
| 0.3.0 (2026-12-19) | §8.2: volatility policies no longer have implicit defaults; they and `initial_scale` must be configured explicitly, and every application is recorded (PD-03). Band 10 % recorded as a provisional default (PD-02). VT-E6 updated; VT-P8 added |
| 0.2.0 (2026-12-19) | §8 rewritten. The v0.1.0 scale cap $L_{max}$ is replaced by exposure caps applied after the band. Targets with initial gross above 100 % are supported. Zero-volatility and invalid-input behaviour is defined. Examples VT-E1 to VT-E7 and property tests VT-P1 to VT-P7 added. Pre-trade checks 7 and 11 use asset-class module notional and short-sale rules (finding 9). Pre-implementation correction (QUANT §9) |
| 0.1.0 (2026-12-18) | Initial draft |
