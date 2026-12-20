# QEQ — Portfolio Construction Engine Specification

| Field | Value |
|---|---|
| Status | Accepted with Phase 0 (owner, 2026-12-19) — specification only, nothing implemented |
| Version | 0.3.0 (2026-12-19) — owner decisions recorded (OD-027, PD-01; see `PHASE0_OWNER_DECISIONS.md`) |
| Owning module | `qeq.portfolio` |
| Related | `QUANT_ENGINE_SPEC.md` §7, ADR-0012, ADR-0010 |

## 1. Purpose

Turn forecasts and risk estimates into **target weights** that satisfy explicit constraints, with deterministic, recorded behaviour when the optimisation cannot be solved as posed. The engine is pure: no I/O, no trading, no data access.

## 2. Pipeline

```mermaid
flowchart LR
    U["Eligible universe<br/>(PIT, tradable, data-complete)"] --> EST["Estimation<br/>μ (input or BL), Σ (QUANT §7)"]
    EST --> COND["Covariance diagnostics<br/>& repair (§6.2)"]
    COND --> PRE["Feasibility pre-checks (§6.3)"]
    PRE --> SOLVE["Method (§4) + constraints (§5)"]
    SOLVE --> VER["Post-solve verification (§6.5)"]
    VER -->|pass| OUT["AllocationResult (§7)"]
    VER -->|fail| FB["Fallback policy (§6.4)"]
    PRE -->|infeasible| DIAG["Infeasibility report"] --> FB
    FB --> OUT
```

## 3. Inputs

### 3.1 Expected returns $\mu$

- Supplied explicitly by the caller: a strategy's forecasts (RV §3), the Black–Litterman posterior (§4.8), or a registered estimator.
- `mu_sample@1` (historical arithmetic mean, QUANT §7) is available but **never used implicitly**; using it adds the warning `MU_HISTORICAL_MEAN` because sample means are extremely noisy.
- Units: per-period arithmetic expected returns at the rebalancing horizon, in the portfolio base currency.

### 3.2 Covariance $\Sigma$

- Always from a registered estimator in QUANT §7; default `cov_ledoit_wolf@1` on the trailing estimation window (default 252 daily observations, configurable).
- Estimation uses data with knowledge time ≤ decision time only (enforced by the caller's PIT data view).
- Units must match $\mu$ (same horizon).

### 3.3 Eligibility

An instrument is eligible at decision time $t$ if: member of the PIT universe; tradable (not suspended/delisted as known at $t$); has ≥ the minimum estimation history (default 80 % of the window with no gap > 5 sessions); passes liquidity screens configured by the strategy. Ineligible instruments with existing holdings are targeted to zero unless the strategy specifies otherwise. Trades forced by ineligibility are **mandatory trades** (relevant to the cost budget, §5.5).

### 3.4 Units and horizon

All optimisation terms are expressed over one **rebalancing horizon** $H$ (the planned number of periods between rebalances, e.g. $H = 21$ sessions for monthly rebalancing). Writing R for "return over $H$, as a fraction of pre-trade NAV":

| Symbol | Meaning | Unit |
|---|---|---|
| $w$, $w_0$, $\Delta w$ | Post-trade, drifted pre-trade weights, trade | fraction of NAV (dimensionless) |
| $\mu_H$ | Expected arithmetic return over $H$ | R |
| $\Sigma_H$ | Return covariance over $H$ | R² |
| $\text{TC}(\Delta w)$ | Cost of executing $\Delta w$ once (§5.5) | R (fraction of NAV, incurred once per rebalance) |
| $\delta$ | Risk aversion | 1/R |
| $\kappa$ | Cost-penalty multiplier | dimensionless |
| $B$ | Cost budget per rebalance | R |

$\mu_H$, $\Sigma_H$ are either estimated from returns aggregated to horizon $H$ or scaled from per-period estimates as $\mu_H = H\mu$, $\Sigma_H = H\Sigma$; the second option assumes serially uncorrelated returns (QUANT §4.2) and is recorded as `IID_SCALING` in the result. Every objective below is a quantity in R (or R² for pure variance objectives that contain no other term), so solutions do not depend on whether returns are expressed as fractions or percentages, or on the data frequency.

## 4. Allocation methods

Notation: $w \in \mathbb{R}^n$ target weights (fraction of NAV), $w_0$ current (drifted) weights, $\Sigma$ covariance, $\mu$ expected returns, $r_f$ per-period risk-free rate, $\mathbf{1}$ vector of ones.

### 4.1 `alloc_equal_weight@1`
$w_i = 1/n$ over eligible instruments (scaled to the configured net exposure). No optimisation; constraints other than budget are verified, not enforced — a violation is reported and handled by §6.4.

### 4.2 `alloc_market_cap@1`
$w_i = \dfrac{\text{cap}_i}{\sum_j \text{cap}_j}$, with $\text{cap}_i$ = PIT price × PIT shares (float-adjusted shares if available; which variant is used is recorded). Caps known only after $t$ are never used. Missing caps → instrument excluded with a warning.

### 4.3 `alloc_mean_variance@1`
$$\max_w\; \mu_H^\top w - \frac{\delta}{2} w^\top \Sigma_H w - \kappa\,\text{TC}(w - w_0) \quad \text{s.t. } w \in \mathcal{C}$$
- Every term is in R (§3.4): the objective is the **certainty-equivalent return over one rebalancing interval, net of the one-off cost of getting there**. $\delta > 0$ (required) converts variance (R²) into R; $\kappa \ge 0$ is dimensionless — $\kappa = 1$ charges modelled costs at face value, $\kappa > 1$ deliberately over-penalises costs (e.g. to allow for cost-model error), $\kappa = 0$ ignores costs.
- `cost_mode`: `budget` (**default when a cost model is supplied**: drop the cost term from the objective and add $\text{TC}(w - w_0) \le B$), `penalty` (the objective above; opt-in) or `none`. The budget $B$ must be set **explicitly per strategy**; there is no platform-wide default value, and a strategy that supplies a cost model without $B$ is rejected at configuration time (`ConfigurationError`). Owner decision PD-01 (provisional default, 2026-12-19); v0.2.0 had `penalty` as the default.
- Variant `target_return`: $\min_w w^\top \Sigma_H w$ s.t. $\mu_H^\top w - \text{TC}(w - w_0) \ge \mu^*$ (a **net-of-cost** return target; both sides in R), $w \in \mathcal{C}$, optionally $\text{TC} \le B$.
- Variant `target_risk`: $\max_w \mu_H^\top w - \kappa\,\text{TC}(w - w_0)$ s.t. $w^\top\Sigma_H w \le \sigma_H^{*2}$, $w \in \mathcal{C}$ (second-order cone).
- Efficient frontier: solve `target_return` over a grid of $\mu^*$ between the minimum-variance return and the maximum feasible return, reusing the compiled problem with CVXPY parameters.

### 4.4 `alloc_min_variance@1`
The method does not use $\mu$. Three cost modes, selected explicitly:

| `cost_mode` | Problem | Parameters | Objective unit |
|---|---|---|---|
| `none` | $\min_w w^\top\Sigma_H w$ s.t. $w \in \mathcal{C}$ | — | R² |
| `budget` (**default when a cost model is supplied**; PD-01) | $\min_w w^\top\Sigma_H w$ s.t. $w \in \mathcal{C}$, $\text{TC}(w - w_0) \le B$ | $B$ in R, **required, set explicitly per strategy** (e.g. $B = 0.0005$, 5 bps of NAV per rebalance, is an illustration only) | R² |
| `penalty` | $\min_w \tfrac{\delta}{2} w^\top\Sigma_H w + \kappa\,\text{TC}(w - w_0)$ s.t. $w \in \mathcal{C}$ | $\delta$ (1/R), $\kappa$ | R |

The v0.1.0 draft objective $w^\top\Sigma w + \text{TC}(w - w_0)$ is **withdrawn**: it added a variance (R²) to a cost (R) with an implicit exchange rate of one, so the risk/cost trade-off changed with the units and the horizon. For example, re-expressing returns in per cent multiplies the variance term by $10^4$ but the cost term by $10^2$; moving from daily to monthly $\Sigma$ multiplies the variance term by about 21 while leaving costs unchanged. The `penalty` mode is the same problem as §4.3 with $\mu_H = 0$, so $\delta$ has the same meaning in both methods.

Effect of each formulation:
- `budget`: if the cost-free minimum-variance portfolio can be reached for at most $B$, the solution equals it. If the budget binds, the solution is the lowest-variance portfolio reachable for cost $B$. The dual variable $\lambda_B \ge 0$ of the budget constraint (unit R²/R = R) is reported: it is the marginal variance reduction per additional unit of cost. If the mandatory trades alone (§3.3) cost more than $B$, the problem is infeasible and handled by §6.3–§6.4. The pre-check reports the mandatory cost, and the policy `budget_excludes_mandatory = true` applies the budget only to discretionary trades.
- `penalty`: trades are made while the marginal certainty-equivalent risk reduction exceeds the marginal cost. The solution is continuous in $\delta$ and $\kappa$ and is never infeasible because of costs.
- Both modes reduce turnover relative to `none` and make the solution depend on $w_0$ (path dependence). Both remain convex (§5.5).

### 4.5 `alloc_max_sharpe@1`
$$\max_w \frac{\mu^\top w - r_f}{\sqrt{w^\top\Sigma w}} \quad \text{s.t. } \mathbf{1}^\top w = 1,\; w \in \mathcal{C}$$
Non-convex as stated; solved through the standard homogenisation: with $y = \kappa w$, $\kappa > 0$,
$$\min_{y,\kappa}\; y^\top\Sigma y \quad \text{s.t. } (\mu - r_f\mathbf{1})^\top y = 1,\; \mathbf{1}^\top y = \kappa,\; A y \le b\,\kappa,\; \kappa \ge 0,$$
then $w = y/\kappa$. Requirements and edge cases:
- Only linear constraints that can be homogenised ($A w \le b$) are allowed; turnover and transaction-cost terms are **not** supported in `@1` (use §4.3 with a frontier search instead).
- If no feasible portfolio has positive expected excess return (e.g. long-only and $\max_i(\mu_i - r_f) \le 0$), status `UNDEFINED_NO_POSITIVE_EXCESS` → §6.4.
- Budget must be 1 (fully invested); for long-short budgets other than 1, use §4.3.

### 4.6 `alloc_risk_parity@1` (equal or budgeted risk contribution)
Risk contribution of asset $i$: $RC_i(w) = w_i (\Sigma w)_i$, with $\sum_i RC_i = w^\top\Sigma w$. Target: $RC_i = b_i\, w^\top\Sigma w$ with risk budgets $b_i > 0$, $\sum b_i = 1$ (default $b_i = 1/n$).
Solved via the convex formulation (Spinu, 2013; Maillard, Roncalli & Teïletche, 2010):
$$y^* = \arg\min_{y > 0}\; \tfrac12 y^\top\Sigma y - \sum_i b_i \ln y_i, \qquad w = y^*/\mathbf{1}^\top y^*$$
- Long-only, fully invested. Unique solution when $\Sigma$ is positive definite.
- Verification: $\max_i \lvert RC_i / (w^\top\Sigma w) - b_i \rvert \le 10^{-6}$.
- Additional constraints (bounds, groups) are not native: `@1` rejects them with `UNSUPPORTED_CONSTRAINT`. A constrained variant (`@2`, OD-008) would minimise $\sum_i (RC_i/(w^\top\Sigma w) - b_i)^2$ (non-convex, local solver, flagged).

### 4.7 Hierarchical Risk Parity — `alloc_hrp@1` (standard) and `alloc_hrp_direct@1` (variant)

**Standard method, `alloc_hrp@1`, follows López de Prado (2016).** Inputs: covariance $\hat\Sigma$ from a registered estimator, and $C$ = `corr_from_cov@1`$(\hat\Sigma)$.

1. **Correlation distance.** $d_{ij} = \sqrt{\tfrac12(1 - C_{ij})}$, so $d_{ij} \in [0, 1]$, $d_{ii} = 0$. Let $D = [d_{ij}]$.
2. **Distance between distance vectors.** $\tilde d_{ij} = \sqrt{\sum_{k=1}^{n}(d_{ki} - d_{kj})^2}$, the Euclidean distance between columns $i$ and $j$ of $D$. Two assets are close when they have similar correlation profiles against the whole universe, not only against each other.
3. **Tree clustering.** Agglomerative clustering on $\tilde d$ with **single linkage** (nearest point). Single linkage is what the original method specifies.
4. **Quasi-diagonalisation.** Order assets by the leaf order of the resulting dendrogram, without optimal leaf reordering.
5. **Recursive bisection.** Start with $w_i = 1$ for all $i$ and one list $L$ = the ordered assets. Repeat until every list is a single asset:
   - Split each list of length $m > 1$ into $L_1$ = the first $\lfloor m/2 \rfloor$ assets and $L_2$ = the rest.
   - For each half, compute the cluster variance $V_k = \tilde w_k^\top \Sigma_{L_k}\tilde w_k$, where $\tilde w_k$ is the inverse-variance portfolio of the half: $\tilde w_{k,i} = \sigma_i^{-2}/\sum_{j \in L_k}\sigma_j^{-2}$.
   - Set $\alpha = 1 - V_1/(V_1 + V_2)$. Multiply the weights in $L_1$ by $\alpha$ and those in $L_2$ by $1 - \alpha$.

The result is long-only and sums to 1. It never inverts $\hat\Sigma$, so it tolerates a singular covariance matrix, but every diagonal entry must be positive (zero-variance assets are excluded first, §6.2).

*Verification note.* Step 2 is part of the published method; it is not a QEQ addition. The paper defines $\tilde d$ as the Euclidean distance between column vectors of $D$ and then clusters on $\tilde d$. The paper's reference code passes the square matrix $D$ to a clustering routine as if it were a matrix of observations. That routine computes Euclidean distances between the rows of $D$, which equal its columns because $D$ is symmetric, so the code also clusters on $\tilde d$. Many later open-source implementations instead pass $D$ as a precomputed (condensed) distance matrix. That clusters on $d$ directly and is a different algorithm. **Owner decision OD-027 (2026-12-19):** `alloc_hrp@1` (distance of distances, single linkage) is confirmed as the standard method, and `alloc_hrp_direct@1` is retained as a separate comparison variant. The author has not read the primary paper; the reading rests on the secondary sources cited in `PHASE0_REVIEW_RESPONSE.md` §2. A primary-source check is recommended during the final independent review.

**Variant `alloc_hrp_direct@1`.** Identical except that step 2 is skipped and clustering runs on $d$ itself. It is registered as a **distinct, non-default comparison variant**, so that results are never mislabelled as standard HRP when a library that clusters on $d$ is used. Reports display the variant ID. Example HRP-E4 (§9.1) shows the two methods can give materially different weights.

**Linkage methods.** The linkage is a recorded parameter. Any non-default choice tags the result `HRP_NONSTANDARD_LINKAGE`.

| Linkage | Status | Reason |
|---|---|---|
| `single` | **Default** for both methods | Original specification; valid for any dissimilarity; merge heights are monotone |
| `complete`, `average` | Allowed (research) | Valid for any dissimilarity; monotone (no dendrogram inversions) |
| `ward` | Allowed with conditions | Ward's criterion is defined for squared Euclidean distances between points (Murtagh & Legendre, 2014). For `alloc_hrp@1` it is valid, because $\tilde d$ is a Euclidean distance between points (the columns of $D$); the implementation must use a Ward update that is correct for Euclidean input (computed from the vectors, or from the Euclidean distance matrix with the Ward Lance–Williams coefficients). For `alloc_hrp_direct@1`, $d$ is Euclidean-embeddable ($d_{ij} = \tfrac12\lVert u_i - u_j\rVert$ for unit vectors $u_i$ with Gram matrix $C$) only if $C$ is positive semi-definite. Ward is therefore allowed only after the PSD check passes (minimum eigenvalue $\ge -10^{-12}$); otherwise the call is rejected with `INVALID_LINKAGE` |
| `centroid`, `median`, `weighted` | Not allowed (`INVALID_LINKAGE`) | Centroid and median linkage can produce inversions (non-monotone merge heights) and assume Euclidean geometry. Weighted linkage adds a parameter with no clear benefit |

**Determinism.** Before clustering, assets are sorted by `instrument_id`. Tied merge distances are then resolved by the clustering routine's deterministic rule for that input order, and the library name and version are recorded. Weights are invariant to the input order of the caller. They can depend on tie-breaking only when assets are exactly tied, and for exchangeable assets (e.g. a diagonal $\Sigma$, example HRP-E2) the weights are provably tie-independent.

**Constraints.** Box constraints are applied by an iterative clip-and-redistribute post-process (at most 100 iterations), recorded as `POST_PROCESSED_BOUNDS`. Group constraints are unsupported in `@1` (`UNSUPPORTED_CONSTRAINT`).

### 4.8 `alloc_black_litterman@1` (Black & Litterman, 1992; He & Litterman, 1999)
Produces posterior expected returns and covariance, which are then passed to §4.3 (default) or §4.5.
- Equilibrium returns: $\pi = \delta\,\Sigma\, w_{mkt}$, with $w_{mkt}$ PIT market-cap weights of the universe and $\delta$ either given or estimated as $(\bar r_m - r_f)/\sigma_m^2$ from a declared window.
- Views: $P \in \mathbb{R}^{k\times n}$, $Q \in \mathbb{R}^k$; uncertainty $\Omega$ default $\text{diag}(P\,\tau\Sigma\,P^\top)$; alternative: Idzorek (2005) confidence-based $\Omega$.
- $\tau$: required parameter (default 0.05); the value is recorded.
- Posterior:
$$M = \left[(\tau\Sigma)^{-1} + P^\top\Omega^{-1}P\right]^{-1}, \qquad \mu_{BL} = M\left[(\tau\Sigma)^{-1}\pi + P^\top\Omega^{-1}Q\right], \qquad \Sigma_{BL} = \Sigma + M$$
- Computed with linear solves (Cholesky), never explicit inverses of ill-conditioned matrices; $\Omega$ must be positive definite (a zero-uncertainty view is rejected with `INVALID_INPUT`).
- With no views, $\mu_{BL} = \pi$ and the unconstrained MVO with the same $\delta$ returns $w_{mkt}$ — used as a consistency test.

## 5. Constraints

The constraint set $\mathcal{C}$ is a declarative `ConstraintSet` stored with the strategy version. All constraints below are convex unless stated.

### 5.1 Budget and exposure

| Mode | Constraints |
|---|---|
| Long-only, fully invested | $\mathbf{1}^\top w = 1$, $w \ge 0$ |
| Long-only with cash | $\mathbf{1}^\top w \le 1$, $w \ge 0$ (cash = $1 - \mathbf{1}^\top w$) |
| Long-short | net: $\mathbf{1}^\top w = N^*$ (e.g. 0 for market-neutral, 1 for 130/30); gross: $\lVert w \rVert_1 \le G^*$ (e.g. 1.6 for 130/30) |
| Beta-neutral (optional) | $\beta^\top w = \beta^*$ using PIT betas from `beta@1` |

### 5.2 Position bounds
$\ell_i \le w_i \le u_i$, per instrument or by default per asset class; short positions only where $\ell_i < 0$ is permitted **and** the asset-class module's `short_sale_rule` allows it as of $t$ (borrow availability and venue rules for equities/ETFs; symmetric for futures and FX; venue rules for digital assets — SYSTEM_ARCHITECTURE §8.1).

### 5.3 Group exposure
For group $g$ (sector, industry, country, currency, asset class) with membership vector $m_g$ (PIT classification): $L_g \le m_g^\top w \le U_g$. Gross group limits use $m_g^\top |w|$ via auxiliary variables.

### 5.4 Turnover
One-way turnover $\tfrac12\lVert w - w_0\rVert_1 \le T^*$, where $w_0$ are the **drifted** current weights at decision time and turnover is the registered metric `turnover@1` (QUANT §6.19). Per-instrument trade limits $|w_i - w_{0,i}| \le t_i$ (e.g. from liquidity: $t_i = \phi\,\text{ADV}_i / \text{NAV}$).

### 5.5 Transaction-cost model in weight space
Uses the **same cost model parameters** as the backtester and paper trading (BT §6.3, ADR-0010), expressed in weight space for a trade $\Delta w_i = w_i - w_{0,i}$:
$$\text{TC}(\Delta w) = \sum_i \Big[(s_i/2 + f_i)\,\lvert\Delta w_i\rvert + Y\,\sigma_i \sqrt{\tfrac{\text{NAV}}{\text{ADV}^{\$}_i}}\;\lvert\Delta w_i\rvert^{3/2}\Big]$$

| Symbol | Meaning | Unit |
|---|---|---|
| $s_i$ | Quoted bid–ask spread | fraction of price |
| $f_i$ | Proportional fees and taxes | fraction of traded value |
| $\sigma_i$ | Daily return volatility (past data only) | fraction per session |
| $\text{NAV}/\text{ADV}^{\$}_i$ | Portfolio value over average daily traded value, both in base currency | dimensionless |
| $Y$ | Impact coefficient (BT §6.3; calibration OD-010) | dimensionless |
| $\text{TC}$ | Cost of the rebalance | fraction of pre-trade NAV (R), incurred once |

The impact term follows from the per-unit impact $I_i = Y\sigma_i\sqrt{Q_i/V_i}$ in BT §6.3 with $Q_i/V_i = \lvert\Delta w_i\rvert\,\text{NAV}/\text{ADV}^{\$}_i$. Multiplying by the traded fraction $\lvert\Delta w_i\rvert$ gives the $3/2$ power. The model assumes each trade executes within one session; multi-session execution under participation caps (BT §6.4) is charged in simulation but not modelled in the optimiser, and the result records this.

**How costs enter the optimiser.** Costs are a one-off quantity in R and are only ever combined with other quantities in R:
- as a **penalty** $\kappa\,\text{TC}$ next to $\mu_H^\top w$ and $\tfrac{\delta}{2}w^\top\Sigma_H w$ (§4.3, §4.4 `penalty`), with dimensionless $\kappa$;
- as a **budget** $\text{TC} \le B$ with $B$ in R (§4.3 and §4.4 `budget`);
- inside a **net-of-cost return target** (§4.3 `target_return`).

Costs are never added to a pure variance objective. $\text{TC}$ is convex: the absolute-value term is linear-representable, and the $3/2$ power is a power-cone constraint. Every formulation above therefore stays convex. Problems with the power-cone term need Clarabel or SCS (§6.1).

**Worked example (PORT-E1).** NAV = 10,000,000; one asset with $\text{ADV}^{\$} = 50{,}000{,}000$, $\sigma = 2\,\%$ per day, $s = 10$ bps, $f = 3$ bps, $Y = 1$; trade $\Delta w = 0.05$ (500,000 traded).
- Spread and fees: $0.05 \times (0.0005 + 0.0003) = 4.0\times10^{-5}$ of NAV.
- Impact: $1 \times 0.02 \times \sqrt{0.2} \times 0.05^{3/2} = 1.0\times10^{-4}$ of NAV, which equals the BT §6.3 per-unit impact $0.02\sqrt{500{,}000/50{,}000{,}000} = 20$ bps times the 5 % traded.
- Total: $\text{TC} = 1.4\times10^{-4}$ of NAV (1.4 bps of NAV; 28 bps of traded value).

With $B = 5$ bps, this trade uses 28 % of the rebalance budget. With $\delta = 4$ and $\kappa = 1$ in §4.3, the trade must improve the certainty-equivalent return over the horizon by at least $1.4\times10^{-4}$ to be worthwhile.

- Fixed per-order costs are non-convex and excluded from the optimiser (they are still charged in simulation); the omission is recorded.
- A **no-trade band** may be configured: trades with $\lvert\Delta w_i\rvert < \epsilon_{trade}$ are suppressed after optimisation and the result is re-verified.

### 5.6 Non-convex constraints (deferred, OD-008)
Cardinality (max number of holdings), minimum position size if held, and round-lot feasibility require mixed-integer optimisation. Until OD-008 is resolved they are handled **outside** the optimiser: cardinality by pre-selection (top-$k$ by signal) and lot rounding at order generation (§8), both recorded.

## 6. Failure handling

No failure is silent: every path below sets a status, writes diagnostics into the `AllocationResult` and is counted in backtest reports.

### 6.1 Solver status mapping

| Solver outcome | QEQ status | Action |
|---|---|---|
| optimal | `OK` | Verify (§6.5) |
| optimal_inaccurate | `OK_INACCURATE` | Accept only if verification passes at the standard tolerance; else re-solve with next solver |
| infeasible | `INFEASIBLE` | Infeasibility report (§6.3), then fallback (§6.4) |
| unbounded | `UNBOUNDED` | Treated as a configuration error (a missing constraint); fallback and loud warning |
| solver error / time limit | `SOLVER_ERROR` | Retry with the next solver in the problem-class order; then fallback |

Solver order: QP/SOCP → Clarabel, then OSQP (QP only), then SCS; problems with the power-cone cost term (§5.5) → Clarabel, then SCS. Each attempt is logged with solver name, version, wall time, iterations and residuals. Time limit per solve: default 30 s.

### 6.2 Unstable or invalid covariance

Diagnostics on every $\Sigma$ (from `qeq.quant.estimators.diagnose`): symmetry error, minimum eigenvalue $\lambda_{min}$, condition number $\kappa = \lambda_{max}/\lambda_{min}$, effective rank.

| Condition | Rule | Action |
|---|---|---|
| Asymmetry | $\lVert\Sigma - \Sigma^\top\rVert_\infty > 10^{-12}$ | Symmetrise $(\Sigma + \Sigma^\top)/2$, record |
| Not PSD | $\lambda_{min} < -10^{-10}\,\text{tr}(\Sigma)/n$ | Eigenvalue clipping to floor $\epsilon = 10^{-10}\,\text{tr}(\Sigma)/n$, rescale to preserve the diagonal, record `COV_REPAIRED_PSD` |
| Ill-conditioned | $\kappa > 10^{6}$ (configurable) | Warning `COV_ILL_CONDITIONED`; if the estimator is `cov_sample`, switch to `cov_ledoit_wolf` per policy and record |
| Too few observations | $T < n + 1$ | `cov_sample` is rejected for optimisation; shrinkage estimator required |
| Zero-variance asset | diag entry $\le 10^{-12}$ | Exclude asset from optimisation, record |

### 6.3 Infeasible constraints

1. **Pre-checks** (cheap, before solving): $\sum_i \ell_i \le$ budget $\le \sum_i u_i$; group bounds compatible with instrument bounds; required trades to reach any feasible point vs. turnover limit (lower bound via the closest feasible point in $\ell_1$ distance); shortability vs. negative bounds.
2. **Elastic diagnosis** on solver infeasibility: re-solve with non-negative slack $s_j$ on each relaxable constraint family (bounds, groups, turnover, exposure), minimising $\sum_j \omega_j s_j$ (priority weights). The **InfeasibilityReport** lists constraints with non-zero slack and the minimal relaxation amounts.
3. The report is returned; the relaxed solution is **not** used as the allocation unless the fallback policy explicitly selects `relax_minimally`.

### 6.4 Fallback policy

Configured per strategy version; default for research is `fail`.

| Policy | Behaviour |
|---|---|
| `fail` | Raise `AllocationError`; the backtest records a failed rebalance and holds current positions for that decision only if `on_failure = hold` is also set; otherwise the run aborts |
| `hold_current` | Target = drifted current weights (no trades) |
| `fallback_method` | Ordered chain of methods, e.g. `max_sharpe → min_variance → equal_weight`; maximum chain length 3 |
| `relax_minimally` | Use the elastic solution from §6.3 |

The result carries `fallback_used`, `fallback_reason` and the original failure status. Backtest reports show the count and dates of fallbacks; if fallbacks exceed a threshold (default 5 % of rebalances) the run is flagged `UNSTABLE_ALLOCATION`.

### 6.5 Post-solve verification

Every solution is checked against every constraint with tolerance $10^{-6}$ (weights) before acceptance; budget and exposure identities are checked to $10^{-8}$. Weights with $|w_i| < 10^{-8}$ are set to zero only if the result still verifies. Verification failure is treated as `SOLVER_ERROR`.

## 7. Output contract: `AllocationResult`

| Field | Content |
|---|---|
| `weights` | Mapping `instrument_id → w` (float64), including explicit zeros for exited holdings |
| `status` | `OK`, `OK_INACCURATE`, `FALLBACK_USED`, `INFEASIBLE`, `UNBOUNDED`, `SOLVER_ERROR`, `UNDEFINED_NO_POSITIVE_EXCESS`, `UNSUPPORTED_CONSTRAINT`, `INVALID_LINKAGE`, `INVALID_INPUT` |
| `method` | `alloc_…@n` and resolved parameters |
| `estimators` | IDs@versions of $\mu$ and $\Sigma$ sources, window, shrinkage intensity |
| `ex_ante` | Expected return, volatility, Sharpe (as model values, not performance), risk contributions, turnover, estimated cost, cost mode and $\lambda_B$ when a budget is used |
| `constraints` | Each constraint: value, bound, slack, binding flag |
| `diagnostics` | Covariance diagnostics and repairs, solver attempts, infeasibility report, warnings |
| `fallback` | Original failure and the policy applied, if any |
| `input_hash` | Hash of all inputs, for reproducibility and caching |

## 8. From weights to orders

Target weights become orders in `qeq.execution.ems` (EXEC §7), identically for backtest, paper and live. Weights are fractions of NAV of the instrument's **exposure**, and each asset-class module defines both the exposure basis and the conversion to a tradable quantity (SYSTEM_ARCHITECTURE §8.1):

$$q_i^{target} = \texttt{AssetClassModule.quantity\_for\_exposure}\big(w_i \cdot \text{NAV},\; \text{price}_i,\; X_i,\; \text{ContractSpec}_i\big)$$

| Asset class | Exposure basis | Quantity unit | Conversion (exposure $E$ in base currency) |
|---|---|---|---|
| Equity, ETF | Market value | Shares/units | $q = E / (P \cdot X)$ |
| Futures | Notional | Contracts | $q = E / (F \cdot m \cdot X)$, with $F$ the futures price in quote convention and $m$ the multiplier |
| FX spot / forward | Base-currency notional | Units of base currency | $q = E / X_{base}$ |
| Digital assets | Market value | Asset units (fractional per spec) | $q = E / (P \cdot X)$ |
| Options | Delta-adjusted notional | Contracts | $q = E / (\Delta \cdot S \cdot m \cdot X)$; premium-based sizing is a separate, explicit option |
| Bonds (if adopted, OD-002) | Market value incl. accrued interest | Face amount | $q = E / ((P_{clean}+AI)/100 \cdot X)$ |

Rows for classes not yet implemented record the interface contract; implementation follows the roadmap (P11, P12). Quantities are rounded **toward zero** to the lot size or minimum increment in `ContractSpec` (configurable: nearest). Trades below the minimum notional are dropped, and the resulting weight drift is reported. Fractional quantities are allowed only where `ContractSpec` permits.

## 9. Testing requirements (detail in TESTING_STRATEGY)

### 9.1 Worked HRP examples (proposed golden cases)

Reference values were computed in this review session with a throwaway NumPy/SciPy script written independently of any QEQ code (single linkage; first half of each split = $\lfloor m/2 \rfloor$ assets). They are **proposed** golden values. Nothing in QEQ has been tested against them; they must be re-derived independently when the tests are written in P4.

| ID | Input | Expected |
|---|---|---|
| HRP-E1 | Two assets, $\sigma_1^2 = 0.04$, $\sigma_2^2 = 0.01$, $\sigma_{12} = 0.006$ | $w = (0.2, 0.8)$, the inverse-variance portfolio, for any correlation (each half is one asset, so $\alpha = \sigma_2^2/(\sigma_1^2+\sigma_2^2)$). Same for both methods |
| HRP-E2 | Diagonal $\Sigma = \text{diag}(0.04, 0.01, 0.09, 0.0225)$ | $w = (0.1384615385, 0.5538461538, 0.0615384615, 0.2461538462)$, exactly the inverse-variance portfolio. Proof: for uncorrelated assets the inverse-variance cluster variance is $1/\sum_{i \in L_k}\sigma_i^{-2}$, so each split allocates in proportion to the halves' summed inverse variances, whatever the leaf order |
| HRP-E3 | $\sigma = (0.10, 0.20, 0.15, 0.25)$; $C_{12} = 0.8$, $C_{34} = 0.6$, all other off-diagonal 0.1 | Leaf order (1, 2, 3, 4); $w = (0.5268286357, 0.1317071589, 0.2510766216, 0.0903875838)$; both methods agree. Hand check: cluster variances 0.01312 and 0.025304 give $\alpha = 0.65854$; within the first block $\alpha = 0.8$, so $w_1 = 0.65854 \times 0.8 = 0.52683$ |
| HRP-E4 | $\sigma = (0.10, 0.15, 0.20, 0.25, 0.30)$; correlation rows (1, −0.50, 0.03, −0.17, −0.37), (−0.50, 1, 0.04, −0.50, 0.43), (0.03, 0.04, 1, 0.60, −0.75), (−0.17, −0.50, 0.60, 1, −0.71), (−0.37, 0.43, −0.75, −0.71, 1) | `alloc_hrp@1`: leaf order (2, 5, 1, 3, 4), $w = (0.6014455361, 0.1944091162, 0.0948433345, 0.0606997341, 0.0486022790)$. `alloc_hrp_direct@1`: leaf order (1, 3, 4, 2, 5), $w = (0.4143521938, 0.2780301284, 0.1035880485, 0.1345220973, 0.0695075321)$. Demonstrates that the two methods are distinct |

### 9.2 Required tests

- **Analytical cases:** two-asset minimum variance $w_1 = \frac{\sigma_2^2 - \sigma_{12}}{\sigma_1^2 + \sigma_2^2 - 2\sigma_{12}}$; ERC with diagonal $\Sigma$ gives $w_i \propto 1/\sigma_i$; BL with no views returns $\pi$; HRP-E1 to HRP-E4.
- **HRP-specific tests:**
  - HRP-T1: permuting the input order (with the same instrument IDs) leaves the weight assigned to each instrument unchanged.
  - HRP-T2: scaling $\Sigma$ by $c > 0$ leaves weights unchanged.
  - HRP-T3: weights are positive and sum to 1 (T1 tolerance).
  - HRP-T4: `centroid` and `median` are rejected, and `ward` on the direct variant with a non-PSD $C$ is rejected (`INVALID_LINKAGE`).
  - HRP-T5: a non-default linkage carries `HRP_NONSTANDARD_LINKAGE`.
  - HRP-T6: the two methods give the HRP-E4 results and are never reported under each other's ID.
  - HRP-T7: an independent textbook-style implementation, used only in tests, matches on 100 seeded random PSD correlation matrices for each method.
- **Cost-formulation tests:**
  - PORT-T1: unit invariance. Expressing all returns in per cent (μ ×100, Σ ×10⁴, TC ×100, B ×100, δ ÷100) leaves the `penalty` and `budget` solutions unchanged.
  - PORT-T2: with a non-binding budget, `budget` equals `none`.
  - PORT-T3: with a binding budget, realised $\text{TC} = B$ within T4 tolerance and $\lambda_B > 0$ is reported.
  - PORT-T4: if mandatory trades cost more than $B$, the result is `INFEASIBLE` with mandatory cost in the report (unless `budget_excludes_mandatory`).
  - PORT-T5: $\kappa = 0$ in `penalty` equals the cost-free mean-variance solution.
  - PORT-T6: the PORT-E1 cost value.
- **Properties:** weights satisfy constraints; permutation of asset order permutes weights; scaling $\Sigma$ by $c > 0$ leaves min-variance (`none`), ERC and HRP weights unchanged.
- **Failure paths:** deliberately infeasible bounds produce the expected InfeasibilityReport; singular $\Sigma$ triggers the documented repair; each fallback policy is exercised.
- **Cross-checks:** CVXPY results vs. closed form within T4 tolerance.

## 10. References

Markowitz (1952); Black & Litterman (1992); He & Litterman (1999); Idzorek (2005); Maillard, Roncalli & Teïletche (2010); Spinu (2013); López de Prado (2016) *Building Diversified Portfolios that Outperform Out of Sample*, Journal of Portfolio Management 42(4); López de Prado (2018) *Advances in Financial Machine Learning*, ch. 16; Müllner (2011) *Modern hierarchical, agglomerative clustering algorithms*; Murtagh & Legendre (2014) *Ward's Hierarchical Agglomerative Clustering Method: Which Algorithms Implement Ward's Criterion?*, Journal of Classification; Almgren et al. (2005) on square-root market impact.

## 11. Change log

| Version | Change |
|---|---|
| 0.3.0 (2026-12-19) | Default `cost_mode` for §4.3 changed from `penalty` to `budget` and the budget made mandatory per strategy in §4.3–§4.4 (owner decision PD-01, provisional). OD-027 recorded in §4.7. No formula or ID changed |
| 0.2.0 (2026-12-19) | §3.4 added (units and horizon). §4.3 rewritten with explicit units, `cost_mode` and net-of-cost targets. §4.4 v0.1.0 objective withdrawn (it mixed variance and cost) and replaced by `none`/`budget`/`penalty` modes. §4.7 rewritten: the standard HRP steps are stated exactly, `alloc_hrp_direct@1` is added as a distinct variant, linkage validity rules and determinism are specified. §5.5 units and worked example added. §5.2 short-sale permission and §8 sizing delegated to asset-class modules. §9 examples and tests added. None of these definitions has been implemented, so these are pre-implementation corrections (QUANT §9), recorded here and in `PHASE0_REVIEW_RESPONSE.md` |
| 0.1.0 (2026-12-18) | Initial draft |
