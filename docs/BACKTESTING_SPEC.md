# QEQ — Backtesting Engine Specification

| Field | Value |
|---|---|
| Status | Accepted with Phase 0 (owner, 2026-12-19) — specification only, nothing implemented |
| Version | 0.3.4 (2026-12-22) — configuration schema version stored with the configuration hash (P1-D25). 0.3.3 (2026-12-19) — sequence-based plan freeze and approval verification in the manifest (final review finding 12; see `PHASE0_FINAL_REVIEW_RESPONSE.md` §6) |
| Owning module | `qeq.backtest` (uses `qeq.accounting`, `qeq.execution.simulation`, `qeq.data` PIT reader) |
| Related | ADR-0005, ADR-0006, ADR-0008, ADR-0009, ADR-0010 |

## 1. Purpose

Simulate how a strategy would have behaved historically, **given only what was knowable and executable at each moment**, with accounting that matches how a real account would have been booked. Outputs are reproducible from a run manifest.

## 2. Architecture choice: hybrid, event-driven authoritative (ADR-0006)

| Option | Strengths | Weaknesses |
|---|---|---|
| Vectorised (matrix of positions × returns) | Very fast; easy parameter sweeps | Look-ahead mistakes are easy and invisible; cannot model partial fills, path-dependent constraints, cash, margin, corporate actions as events |
| Event-driven (sequential events through a clock) | Mirrors live trading; explicit timing; realistic accounting; same code path as paper trading | Slower in Python; more code |
| **Hybrid (chosen)** | Event-driven engine is the **only authoritative** source of results; a vectorised path exists for fast exploratory signal screening, reusing the same signal code and PIT data | Two paths to keep consistent → covered by a consistency test (§13) |

Daily-frequency workloads (NFR-005) are well within event-driven performance in Python because the number of events is driven by sessions × rebalances × trades, not by ticks.

## 3. Event model

### 3.1 Event types

| Event | Emitted by | Content |
|---|---|---|
| `SessionOpen` / `SessionClose` | Clock (from calendar) | Venue, session date, timestamps |
| `CorporateActionEffective` | Corporate-action feed (PIT) | Action details (DATA §4.8) |
| `OpeningPrint` | Execution view | Opening price of a listing for session $s$, at the open (§4.1) |
| `BarComplete` | Execution view (at close); decision view (at close + $\Delta_{avail}$) | Full bar for session $s$ (or a quote, P9/P11), with `available_at` and `availability_class` |
| `Decision` | Schedule | Decision time $t_d$ for a strategy |
| `TargetPortfolio` | Strategy + portfolio engine | `AllocationResult` |
| `OrderCreated` / `OrderCancelled` | Order generation (`qeq.execution.ems`) | Orders with decision timestamp |
| `Fill` | Fill model | Quantity, price, costs, timestamp |
| `CashFlow` | Accounting | Dividends, coupons, fees, financing, interest |
| `Valuation` | Clock | End-of-session mark-to-market |
| `RiskCheck` | Risk engine | Limit evaluation results |

### 3.2 Clock and schedules

- The clock walks the union of session events of all venues in the run's portfolio valuation calendar (DATA §9), in UTC order.
- Decision schedules are rules evaluated against the calendar **as known at the time** (e.g. "last session of each month" is determined using the calendar version available at that date, so an unexpected late holiday is handled like in reality).
- The run ends at the configured end date; open positions are valued but not liquidated unless `liquidate_at_end = true`.

### 3.3 Deterministic ordering within a timestamp

When events share a timestamp, they are processed in this order; ties within a type are broken by `(venue MIC, instrument_id, sequence number)`:

1. `SessionOpen`
2. `CorporateActionEffective` (ex-date actions take effect before the open)
3. `OpeningPrint`
4. `BarComplete`
5. `Fill` (orders executable at this instant; open-instant fills occur at the open timestamp, close and ex-post fills at the close timestamp)
6. `CashFlow`
7. `SessionClose` → `Valuation`
8. `Decision` → `TargetPortfolio` → `RiskCheck` → `OrderCreated` (decisions at the same timestamp as a close see the valued portfolio)

This ordering is part of the engine's versioned specification. Changing it after P5 implementation is a new engine version. Compared with the v0.1.0 draft, market data is split into `OpeningPrint` and `BarComplete`, and decisions now come after valuation (pre-implementation correction, §16).

## 4. Pipeline and timing

```mermaid
sequenceDiagram
    participant C as Clock
    participant D as PIT data (decision view)
    participant S as Strategy
    participant P as Portfolio engine
    participant R as Risk engine
    participant O as Order generation
    participant F as Fill model (execution view)
    participant L as Ledger
    Note over C: session s close + Δ_avail = decision time t_d
    C->>S: Decision(t_d)
    S->>D: read(as_of = t_d)
    D-->>S: data with available_at ≤ t_d only
    S->>P: forecasts / scores
    P-->>S: AllocationResult
    S->>R: target portfolio
    R-->>O: approved / clipped / rejected
    O->>O: weights → quantities (lots, min notional)
    Note over C: next session s+1 open = t_e > t_d
    C->>F: orders eligible at t_e
    F-->>L: fills + costs (price data at t_e only)
    C->>L: valuation at session close
```

**Timing rules (enforced, not conventions):**

| Rule | Enforcement |
|---|---|
| T1. Strategies see only data with `available_at` ≤ $t_d$ | `PitReader` filters by knowledge time; no other data access path exists for strategies |
| T2. Execution time $t_e > t_d$ strictly | Engine raises `LookAheadError` if a fill timestamp ≤ the order's decision timestamp |
| T3. A fill model reads only fields available at its execution instant (§4.1). Ex-post fields (high, low, volume, VWAP, typical price) are readable only by models whose execution window ends at the session close, and those fills are booked at the close | Execution view with field-level availability; registration-time validation; run-time `LookAheadError` |
| T4. Adjusted prices used in signals are computed as-of $t_d$ (corporate actions recorded after $t_d$ are invisible) | DATA §8 PIT adjustment |
| T5. Default availability lag $\Delta_{avail}$ for daily bars = 30 min after close (DATA §5.2) | Configurable, recorded in manifest |
| T6. Each decision-view read is counted by availability class; the run's PIT confidence label is derived from the counts (DATA §5.2.4) | `PitReader` accounting; label in manifest and report |

### 4.1 Information boundaries: decision view, execution view and field-level availability

Two read paths exist. Neither can be bypassed.

- The **decision view** (`PitReader`) serves strategies, allocation and risk at decision time $t_d$. A record is visible only when its `available_at` ≤ $t_d$ (DATA §5.2). For daily bars this is the whole record, after session close + $\Delta_{avail}$.
- The **execution view** serves fill models. Visibility is decided **per field** and per execution instant $t_e$. A field can be read only once it has become available at or before $t_e$.

**Field-level availability of a daily bar for session $s$** (dataset metadata, DATA §4.5; defaults below):

| Field | Kind | Available to execution view at | Available to decision view at |
|---|---|---|---|
| `open` | **Executable observation**: opening-auction or first-trade price | Session open + $\delta_{open}$ (default 0) | Session close + $\Delta_{avail}$ (whole record) |
| `close` | **Executable observation**: closing-auction or last-trade price | Session close | Session close + $\Delta_{avail}$ |
| `high`, `low` | **Ex-post range**: known only once the session has ended | Session close | Session close + $\Delta_{avail}$ |
| `volume`, `turnover` | **Ex-post aggregate** | Session close | Session close + $\Delta_{avail}$ |
| `vwap` (provider) | **Ex-post estimate** of the session-average price | Session close | Session close + $\Delta_{avail}$ |
| Typical price $(H+L+C)/3$ | **Derived ex-post proxy** (estimate of an estimate) | Session close | Not served |
| `open_interest` | End-of-day publication | Close + $\Delta_{oi}$ | Close + $\Delta_{oi}$ |

Decision views never receive a partial bar in P5. Decisions at the open of $s+1$ that use $O_{s+1}$ need a dataset that declares an `OBSERVED` or `PROVIDER_REPORTED` open time, or intraday data (P11).

**Fill-model declarations.** Every fill model registers its execution instant (or window), the fields it reads, and the classification of the price it produces. Registration is rejected when any declared field becomes available after the model's execution instant. At run time, every field access goes through the execution view, which raises `LookAheadError` if the field is not yet available at the access instant.

**Implied facts.** These are the only permitted uses of later information at an earlier instant. Each is a logical consequence that is exactly true about the earlier instant. They are listed and tested; no others are allowed:

| ID | Fact | Used for |
|---|---|---|
| IF-1 | $V_s = 0$ ⇒ no trade occurred at any instant of session $s$, including the open | Denying an open fill on a session with no trading |
| IF-2 | Missing bar together with an exchange-confirmed suspension for $s$ ⇒ not tradable throughout $s$ | Denying any fill in $s$ |

The converse of IF-1 ($V_s > 0$ ⇒ a trade at the open) is **not** implied and is never used; an open print is required.

**Price classification of each fill**, recorded on the fill and summarised in reports:

| Class | Meaning |
|---|---|
| `EXECUTABLE` | Price observed at the execution instant (opening or closing print, or a quote in P9/P11) |
| `EX_POST_ESTIMATE` | Session-average price for an order worked across the whole session; booked at session close |
| `EX_POST_RANGE` | Resting limit order whose fill is inferred from the session's range; booked at session close. An estimate: daily data cannot show volume at the limit or queue priority (§6.2) |
| `UNREALISTIC` | Research-only same-bar fills |

## 5. Bias controls

| Bias | Structural control | Automated test (TESTING_STRATEGY §6) |
|---|---|---|
| **Look-ahead** | T1–T6 above; PIT corporate actions, universe, classifications, fundamentals; `available_at` modelling | *Future-perturbation test*: randomly perturb all data after date $d$; every order and fill dated ≤ $d$ must be unchanged. *Peeking canary*: a strategy that reads `close[t+1]` must raise. |
| **Survivorship** | PIT universe membership including delisted instruments; delisting handling (§7); run-level universe completeness flag | *Delisting canary*: synthetic universe where all delisted names lose 100 %; a run that excludes them must differ from one that includes them, and the engine must use the PIT version |
| **Data leakage** | Estimation windows end at $t_d$; normalisation statistics (z-scores, ranks, winsorisation bounds) computed only on data ≤ $t_d$; model fitting only on training folds (RV §8); regime models use filtered, never smoothed, probabilities | *Leakage canary*: label-leaking feature must be detected by walk-forward evaluation as producing out-of-sample collapse |
| **Unrealistic execution** | No fills outside the bar's [low, high]; participation caps computed only from information available at the execution instant; no fills on zero-volume, suspended or locked sessions; limit orders fill only if the price trades through the limit; short sales require borrow availability; lot/tick sizes; fees, taxes, spread, impact; settlement-aware cash | *Execution canaries*: order larger than the cap must partially fill; limit at the exact low must not fill under the conservative rule; trading on a halted day must not fill |
| **Intraday look-ahead in daily execution** | Field-level availability in the execution view (§4.1); fill-model declarations validated at registration; implied facts limited to IF-1 and IF-2; fill price class recorded | BC-13 to BC-17 (TESTING_STRATEGY §6): reading a future field raises; perturbing $H$, $L$, $C$, $V$, VWAP of $s+1$ leaves open fills unchanged; band locks at the open use $O$; ex-post fills are booked at the close |
| **Same-bar execution** | Forbidden by default. A research-only fill model `fill_same_close@1` exists solely to measure the bias; it marks the run `UNREALISTIC_EXECUTION`, which makes it non-authoritative | Test that such runs cannot be promoted to reports without the flag |
| **Rebalance timing luck** | Optional offset sweep (e.g. rebalancing on the k-th session of the month, k = 1..5) reported as robustness (RV §11) | — |
| **Selection / data snooping** | All trials recorded; deflated Sharpe and PBO (RV §10) | — |

## 6. Execution simulation (`qeq.execution.simulation`, shared with paper trading)

### 6.1 Order types in simulation

Market, limit, market-on-open, market-on-close; time in force DAY, GTC (with expiry after N sessions), IOC. Stop orders are simulated only with intraday data (P11).

### 6.2 Fill models

| ID | Execution instant / window | Fields read (session $s+1$ unless stated) | Price and class | Fill timestamp | Quantity cap (§6.4) |
|---|---|---|---|---|---|
| `fill_next_open@1` (**default**) | Open of $s+1$ | `open`; prior-session $\sigma_d$, ADV (data ≤ $t_d$); reference data (suspension, price band); IF-1 | $O_{s+1}$ + costs, `EXECUTABLE` | Open | $\pi_{open}\cdot\overline{V}_{prior}$ |
| `fill_next_close@1` | Close of $s+1$ (market-on-close) | `close`, `volume` (both known at the close) | $C_{s+1}$ + costs, `EXECUTABLE` | Close | $\pi\cdot V_{s+1}$ |
| `fill_next_vwap_proxy@1` | Whole session $s+1$; the order must exist before the open | `vwap` if provided, else `high`, `low`, `close` for the typical price; `volume` | Provider VWAP + costs, `EX_POST_ESTIMATE`. Typical price + costs, `EX_POST_ESTIMATE` with `TYPICAL_PRICE_PROXY` | Close | $\pi\cdot V_{s+1}$ |
| `fill_limit_conservative@1` | Open, then resting through session $s+1$ | `open`; then `high`/`low`, `volume` at the close | If the open crosses the limit (buy: $O \le$ limit; sell: $O \ge$ limit): $O$, `EXECUTABLE`, at the open. Otherwise, if the range trades **through** the limit by at least one tick (buy: $L <$ limit; sell: $H >$ limit): the limit price, `EX_POST_RANGE` — an **ex-post daily-range estimate**, not evidence of executable liquidity — at the close, with warning `LIMIT_FILL_ESTIMATED`. A limit at exactly the low/high does not fill | Open or close | Open part: $\pi_{open}\cdot\overline{V}_{prior}$; resting part: $\pi_{limit}\cdot V_{s+1}$ |
| `fill_same_close@1` | Close of the **decision** session | `close` | `UNREALISTIC` | Close | — |

Treatment of daily VWAP and typical price:
- A provider's daily VWAP is an **ex-post estimate** of what a full-session, volume-tracking order would achieve. It is never an executable price at any instant.
- Typical price is a cruder proxy. It is allowed in authoritative runs only if the strategy configuration sets `allow_typical_price_proxy = true`, and the run then carries the flag. Otherwise runs that use it are exploratory.
- Neither may feed back into decisions before the close: they are execution-view fields only.

**Resting limit fills are ex-post daily-range estimates (final review finding 11).** The resting part of `fill_limit_conservative@1` infers a fill only because the session's range traded through the limit. Daily OHLCV data cannot establish:
- how much volume traded **at or through the limit price**;
- the order's **queue priority** at that price;
- whether **executable liquidity** existed when the price was there.

The quantity cap $\pi_{limit}\cdot V_{s+1}$ (5 %, PD-05) is a fraction of **total session volume**. It is not observed volume at the limit, and it is not a guarantee that the quantity could have been executed. The word "conservative" in the model ID refers only to the price rule: a trade-through of at least one tick is required, and a touch is not enough. It does not describe the quantity estimate. A rename to remove that ambiguity is proposed separately as OD-031; the ID is unchanged until the owner decides.

Rules:
- Every range-inferred resting fill carries price class `EX_POST_RANGE`. Any run that contains one carries the warning **`LIMIT_FILL_ESTIMATED`** in its manifest flags and at the top of its report, together with the number of such fills and their share of traded value.
- **Runs with range-inferred resting fills are non-authoritative by default.**
- They become eligible for authoritative status only if the strategy configuration sets `allow_estimated_limit_fills = true` **and** the experiment plan (RV §6) records owner approval *before results are seen*, with a stated reason. The run manifest identifies the plan snapshot and the approval record (`experiment.plan_hash`, `approvals[]`, §11), so a reviewer can trace each approved run to its approval. Such runs keep the `LIMIT_FILL_ESTIMATED` warning and also carry the flag `LIMIT_FILL_ESTIMATED_APPROVED`. The override never removes the warning.
- Fills at the open print when the open crosses the limit are `EXECUTABLE` and are not affected by these rules.
- Realistic price-level modelling of resting orders (volume at price, queue position, time of trade-through) requires intraday trade and quote data. It is planned for the quote-driven fill models in P11 (OD-005) and the paper broker in P9.

**Pre-implementation correction.** v0.1.0 let `fill_next_open@1` use the participation cap $\pi V_{s+1}$ and a close-based price-band rule. Both read information that does not exist at the open. Both are replaced above and in §6.4–§6.5. The other four models now state their execution instants and fields explicitly. See §16.

### 6.3 Cost model

Per fill of quantity $Q$ (units) at reference price $P$, signed by side ($+1$ buy, $-1$ sell), the execution price and explicit costs are:

$$P^{exec} = P\,(1 + \text{side}\cdot(\tfrac{s}{2} + I)), \qquad I = Y\,\sigma_d \sqrt{\frac{Q}{V_d}}$$

- $s$: proportional bid-ask spread. Source priority: quote data → configured spread by liquidity bucket (by ADV decile per venue) → an OHLC-based estimator (e.g. Corwin & Schultz, 2012), recorded.
- $I$: square-root market impact (Almgren et al., 2005; Tóth et al., 2011); $\sigma_d$ daily volatility (EWMA, past data only), $V_d$ average daily volume over the prior 20 sessions (past data only), $Y$ impact coefficient (default 1.0, calibration is OD-010).
- **Explicit costs**: brokerage, exchange/regulatory fees and taxes from the versioned `fee_schedule` (DATA §4.2), each posted as its own ledger entry with its component name (e.g. separate statutory components for Indian equities).
- **Implementation shortfall** per order is recorded against the decision-time reference price, decomposed into delay, spread, impact and fees.

### 6.4 Partial fills and participation

- The quantity cap depends on the fill model's execution instant (table in §6.2). It uses only information available at that instant:
  - Open fills: $\pi_{open}\cdot\overline{V}_{prior}$, with $\overline{V}_{prior}$ the 20-session average volume up to $t_d$. Default $\pi_{open} = 1\,\%$ — an owner-approved **provisional** default (PD-04), a conservative stand-in for opening-auction capacity, to be calibrated and validated (OD-010).
  - Close and whole-session fills: $\pi\cdot V_{s+1}$ (proposed default $\pi = 10\,\%$; **not yet owner-reviewed**, open under OD-010), since $V_{s+1}$ is known at the close.
  - Resting limit fills: $\pi_{limit}\cdot V_{s+1}$ (default 5 %, owner-approved **provisional** default PD-05, to be calibrated under OD-010). The 5 % applies to **total session volume**, because the volume traded at or through the limit is unknown. It is an assumption, not observed liquidity at the limit (§6.2).
- Remainder policy: `carry` (default; re-attempt next session, up to `max_carry_sessions = 5`, then cancel) or `cancel`.
- Fills are generated per order in deterministic order (§3.3); total participation across orders in the same instrument is capped jointly.

### 6.5 Constraints at execution

- Lot size and tick size rounding.
- **Price-band / circuit-limit rule**, evaluated at the fill model's execution instant with the price observable then:
  - An open fill is refused if $O_{s+1}$ is at the band limit in the order's direction (locked at the open). The close is never used for this.
  - A close fill is refused if $C_{s+1}$ is at the limit in the order's direction.
  - Whole-session and resting fills are refused if the session closed locked in the order's direction, with `BAND_LOCK_EX_POST` recorded.
- A short sale requires borrow availability from reference data (default for instruments with unknown availability: not shortable).
- Settlement-aware buying power (§8.3).

### 6.6 Missing and untradable data

- No bar for an instrument in session $s+1$ (holiday mismatch, suspension, missing data) → no fill; the order follows its TIF and remainder policy.
- Zero-volume session: an open fill is refused through implied fact IF-1 (§4.1). A missing `open` value is treated as no open print.
- Valuation with a missing price uses the last valid price with a staleness counter. Staleness > 5 sessions raises `STALE_VALUATION` in run warnings; > 20 sessions requires an explicit policy (`write_down`, `hold_last`), recorded.
- Zero returns are never fabricated for missing data in the NAV series; NAV is computed from positions and (possibly stale, flagged) prices.

## 7. Corporate actions in simulation (ADR-0009)

Prices in the simulation are **raw**; corporate actions are events (DATA §8):

| Action | Effect at ex-date (before open) | Later effects |
|---|---|---|
| Split / bonus $n{:}d$ | Quantity × $n/d$; cost basis per unit × $d/n$; open orders adjusted (quantity × $n/d$, limit ÷ $n/d$) or cancelled per policy | — |
| Cash dividend $D$ | Long: dividend receivable $q \cdot D$; short: dividend payable | Pay date: receivable → cash, less withholding tax if configured |
| Stock dividend | Quantity increase per ratio | — |
| Spin-off | New position in the spun-off instrument per ratio; cost basis allocated per configured method | — |
| Cash merger | Position closed at the cash consideration | Cash on pay date |
| Stock merger | Conversion into acquirer shares per ratio; fractional shares cashed out | — |
| Rights issue | Rights credited as a separate instrument if data exist; otherwise blocking issue | — |
| Delisting | Position closed at the last traded price, or at a configured **delisting return assumption** when no post-delisting price exists; flagged `DELISTING_ASSUMED` | — |

## 8. Accounting, cash, margin and financing (`qeq.accounting`, ADR-0008)

### 8.1 Ledger

- Double-entry ledger with `Decimal` amounts; every economic event posts balanced entries (sum of debits = sum of credits per currency).
- Account types: `cash:<ccy>`, `position:<instrument>` (carrying basis defined by the asset-class module: cost for cash instruments, zero-cost with variation-margin postings for futures, premium for options — SYSTEM_ARCHITECTURE §8.1), `receivable:<type>`, `payable:<type>`, `income:dividend`, `expense:fees:<component>`, `expense:tax:<component>`, `expense:financing`, `expense:borrow`, `pnl:realised`, `equity:contributed`.
- Lot accounting for realised P&L: FIFO by default; method configurable per account (tax-lot choice is a reporting concern, not a performance one).
- Unrealised P&L is not posted; it is computed at valuation.
- The **same ledger code** books backtest, paper and live activity (only the event sources differ).

### 8.2 Valuation and invariants

$$\text{NAV}_t = \sum_c \text{cash}_{c,t}\,X_{c,t} + \sum_i q_{i,t}\,P_{i,t}\,m_i\,X_{i,t} + \text{receivables}_t - \text{payables}_t$$

(futures: $P \cdot m$ replaced by accumulated variation margin, §9). Invariants checked at every valuation in debug mode and at every session in normal mode:

1. Ledger balanced in every currency.
2. Position quantities change only via fills or corporate actions.
3. NAV change between valuations = P&L (price + FX) + income − costs + external flows, to `Decimal` precision before conversion.
4. Cash in any currency is ≥ 0 unless margin borrowing is enabled for the account.

### 8.3 Cash management

- Settlement cycles from `trading_rule` (e.g. T+1); cash is tracked as *settled* and *unsettled*. Buying power rule per account type: `cash_account` (only settled cash plus same-day sale proceeds where the venue permits) or `margin_account` (§8.5).
- Idle cash interest: configurable (`none` default, or rate series minus spread), posted daily.
- External flows (deposits/withdrawals) are explicit scheduled events and enter return construction as $F_t$ (QUANT §5).

### 8.4 Multi-currency

- Cash is held per currency; buying an instrument in a non-base currency requires cash in that currency: policy `auto_fx` (convert at the execution-time FX fixing with a configured FX cost) or `explicit_fx` (strategy must generate FX trades).
- P&L in base currency decomposes into local price P&L and FX translation:
$$\Delta(qPX) = q\,\Delta P\,X_{t-1} + q\,P_t\,\Delta X$$
  reported separately.

### 8.5 Margin and financing

- **Short equity:** proceeds credited and held as collateral (not usable as buying power unless configured); borrow fee accrued daily $= |q| P\,\text{fee}/360$ (day-count per currency convention); dividends payable on ex-date.
- **Margin borrowing:** negative cash accrues interest at the account's financing rate; initial and maintenance margin requirements are computed by the asset-class margin model (SYSTEM_ARCHITECTURE §8). A maintenance breach emits `MarginCall`; policy `liquidate_proportional` (default) or `liquidate_largest_loser`, executed at the next eligible fill time.
- **Futures** (P11): initial margin reserved; daily variation margin settled in cash at the settlement price.

## 9. Asset-class specifics

| Asset class | Phase | Simulation specifics |
|---|---|---|
| Equities, ETFs | P5 | As above; ETF distributions treated as dividends |
| Futures | P11 | Positions in actual contracts; rolls generated as paired trades per roll rule; daily variation margin; expiry handling (cash settlement or forced close before first notice); continuous series used only for signals |
| FX | P11 | Spot positions as two-currency balances; rollover/swap points accrued daily |
| Digital assets | P11 | 24×7 clock with conventional daily cut; fractional quantities; fees possibly in the asset; perpetual funding payments as cash flows |
| Options | P12 | Premium accounting; expiry: automatic exercise if in-the-money by ≥ threshold (configurable), cash- or physical settlement; assignment for short positions; valuation by mid or model (QUANT §10) |

## 10. Benchmark comparison and attribution

- Benchmark: a total-return series (index or a reference portfolio run through the same engine), aligned with the run's valuation calendar; all comparison metrics come from QUANT §6.14–§6.16.
- **Brinson–Fachler** attribution per period for group $g$ (portfolio weight $w^p_g$, benchmark weight $w^b_g$, returns $R^p_g$, $R^b_g$, total benchmark return $R^b$):
  - Allocation: $(w^p_g - w^b_g)(R^b_g - R^b)$
  - Selection: $w^b_g (R^p_g - R^b_g)$
  - Interaction: $(w^p_g - w^b_g)(R^p_g - R^b_g)$
  - Multi-period linking by the Cariño (1999) logarithmic method; residual reported.
- **Cost attribution:** gross vs. net returns; cost by component (fees, taxes, spread, impact, borrow, financing).
- **Factor attribution:** returns-based regression on declared factor series (RV §7).

## 11. Reproducibility: the run manifest

Every run writes a manifest (JSON, stored in `backtest_run.run_manifest` and in `runs/<run_id>/manifest.json`):

| Field | Purpose |
|---|---|
| `run_id` | UUIDv7 |
| `code.commit`, `code.dirty` | Git commit; dirty working trees produce **non-authoritative** runs |
| `env.lock_hash`, `env.python`, `env.platform` | Dependency lock hash, interpreter, OS |
| `strategy_version_id`, `config`, `config_hash`, `config_schema_version` | Fully resolved configuration; its hash is stored with the configuration schema version (P1-D25) |
| `experiment.experiment_id`, `experiment.trial_id`, `experiment.fold_id` | The experiment, trial and walk-forward fold the run belongs to (RV §6). `null` only for ad-hoc runs, which are never authoritative |
| `experiment.plan_version`, `experiment.plan_hash` | The experiment's frozen plan snapshot: version number and SHA-256 of its canonical JSON, including its approval records (RV §6.1) |
| `experiment.plan_frozen_seq`, `experiment.plan_frozen_at` | `event_seq` of the `PLAN_FROZEN` event (the ordering key) and its UTC commit time with microsecond precision (audit evidence only) |
| `experiment.first_trial_start_seq`, `experiment.first_trial_started_at` | `event_seq` and commit time of the experiment's first `TRIAL_STARTED` event |
| `experiment.event_chain_hash` | Hash of the experiment event log entry for the first trial start, for chain verification |
| `approvals[]` | One entry per approval the run relies on: `approval_id`, `type` (`estimated_limit_fills`, `restricted_data_waiver`, `typical_price_proxy`), `plan_hash` of the snapshot that introduced it, `approved_by`, `reason`, `recorded_seq` and `recorded_at` (sequence number and commit time of that snapshot's creation event), and `verified_before_results`. The last is true only if RV §6.1 verification rules 1–5 hold, including $\texttt{recorded\_seq} < \texttt{plan\_frozen\_seq} < \texttt{first\_trial\_start\_seq}$. Ordering is decided by sequence numbers, never by timestamps |
| `data.snapshots` | Snapshot IDs for every dataset (DATA §5.4) and the calendar/reference-data `recorded_at` ceiling |
| `data.availability_rules` | $\Delta_{avail}$ values used |
| `data.availability_profile`, `data.pit_confidence`, `data.waivers` | Decision-view rows by availability class and revision basis, the run's PIT confidence label, and any recorded waivers (DATA §5.2.4) |
| `execution.field_availability` | Field-availability rules of each execution dataset and the fill-model declarations (§4.1) |
| `registry.metrics` | Metric ID@version map (QUANT §9) |
| `models` | Fill, cost, margin model IDs@versions |
| `engine.version` | Including event-ordering version (§3.3) |
| `seeds` | All random seeds |
| `flags` | e.g. `UNREALISTIC_EXECUTION`, `RESTATEMENT_MODE`, `UNIVERSE_INCOMPLETE` |

A run is **authoritative** only if: clean code; pinned snapshots; no `UNREALISTIC_EXECUTION` or `RESTATEMENT_MODE` flags; PIT confidence is not `PIT_UNVERIFIED`, and restricted datasets are used only under a recorded waiver (DATA §5.2.3); no typical-price fills unless explicitly allowed (§6.2); and no range-inferred resting limit fills (`LIMIT_FILL_ESTIMATED`) unless `allow_estimated_limit_fills` is set with owner approval recorded in the experiment plan (§6.2). For that approval to count, the manifest must contain an `approvals[]` entry of type `estimated_limit_fills` whose `plan_hash` equals `experiment.plan_hash` (the experiment's frozen snapshot, matching the stored snapshot's recomputed hash), and whose `verified_before_results` is true under RV §6.1. If any of these fails, or the run carries `EVENT_CLOCK_ANOMALY` without a recorded review, the run stays non-authoritative. The same trace rule applies to `restricted_data_waiver` and `typical_price_proxy` approvals. Re-running a manifest must reproduce outputs bit-for-bit on the same platform (NFR-002).

## 12. Outputs

Stored under `runs/<run_id>/` (Parquet) with summaries in PostgreSQL:

- NAV series (base currency, `Decimal` → float64 at export), return series, external flows.
- Positions per session; orders, order events, fills, ledger entries.
- Allocation results per rebalance; risk reports per rebalance; limit breaches.
- Metric results (full `MetricResult` objects), attribution tables, cost breakdowns.
- Warnings and data-quality summary (stale valuations, fallbacks, delisting assumptions, partial-fill statistics).
- **Point-in-time confidence** section (DATA §5.2.4) and **fill price classes** (count and traded value by `EXECUTABLE`, `EX_POST_ESTIMATE`, `EX_POST_RANGE`). A run with any `EX_POST_RANGE` fill shows the `LIMIT_FILL_ESTIMATED` warning prominently at the top of the report, plus `LIMIT_FILL_ESTIMATED_APPROVED` where an override applies.
- Sharpe ratio shown as `sharpe_ratio@1` next to `sharpe_ratio_ac@1`, with `serial_correlation_diagnostics@1` (QUANT §4.2.1).

## 13. Vectorised research path (exploratory only)

- Purpose: fast screening of signals and parameter ranges.
- Constraints: uses the same `PitReader` and signal code; positions applied with at least a one-period lag; returns from close-to-close (or open-to-open) series; costs linear in turnover using the same spread/fee parameters.
- Results are labelled `EXPLORATORY_VECTORISED`, never stored as authoritative runs and never shown as final metrics.
- **Consistency test:** for a cost-free, fully divisible, no-corporate-action synthetic dataset, the vectorised and event-driven paths must produce identical NAV series (tolerance T2).

## 14. Testing requirements

Detailed in `TESTING_STRATEGY.md` §6. Minimum set for P5 acceptance: all bias canaries, including the daily-execution canaries BC-13 to BC-17; accounting invariants under Hypothesis-generated event sequences; corporate-action scenarios (split, bonus, dividend, delisting) with hand-computed ledgers; fill-model unit tests; manifest reproduction test; performance benchmark against NFR-005.

## 15. References

Almgren, Thum, Hauptmann & Li (2005) *Direct Estimation of Equity Market Impact*; Tóth et al. (2011) on the square-root impact law; Corwin & Schultz (2012) high-low spread estimator; Brinson, Hood & Beebower (1986); Brinson & Fachler (1985); Cariño (1999) on linking attribution; Shumway (1997) on delisting returns; Bailey, Borwein, López de Prado & Zhu (2014) on backtest overfitting.

## 16. Change log

| Version | Change |
|---|---|
| 0.3.4 (2026-12-22) | §11: `config_schema_version` added next to `config_hash` (owner requirement, P1-D25) |
| 0.3.3 (2026-12-19) | §11: `plan_frozen_seq`, `first_trial_start_seq`, `first_trial_started_at`, `event_chain_hash` and `approvals[].recorded_seq` added. `verified_before_results` is defined by RV §6.1 (sequence ordering plus hash checks), replacing the v0.3.2 timestamp inequality that could not be satisfied. `EVENT_CLOCK_ANOMALY` blocks authoritative status. Approval rule, warnings, PD-05 and fill models are unchanged |
| 0.3.2 (2026-12-19) | §11 manifest gains `experiment.*` provenance (experiment, trial, fold, plan version, plan hash, freeze time) and `approvals[]`. The authoritative-run rule now requires a traceable, verified approval record for estimated limit fills, waivers and typical-price fills. §6.2 references the trace. The approval rule, warnings, PD-05 and fill-model behaviour are unchanged |
| 0.3.1 (2026-12-19) | §6.2: range-inferred resting limit fills are defined as ex-post daily-range estimates, with warning `LIMIT_FILL_ESTIMATED`. They are non-authoritative by default, with an owner-approved override flagged `LIMIT_FILL_ESTIMATED_APPROVED`. Intraday data is stated as the requirement for price-level modelling. A rename of the ID is proposed as OD-031 (ID unchanged). §4.1, §6.4, §11 and §12 updated. PD-05's value is unchanged; only its basis (total session volume) is clarified |
| 0.3.0 (2026-12-19) | §6.4: participation defaults labelled — $\pi_{open}$ 1 % and $\pi_{limit}$ 5 % owner-approved provisional (PD-04, PD-05); $\pi$ 10 % still a proposal under OD-010. No value changed |
| 0.2.0 (2026-12-19) | `MarketData` event split into `OpeningPrint` and `BarComplete`; decisions now ordered after valuation (§3). §4.1 added: decision view vs. execution view, field-level availability, fill-model declarations, implied facts IF-1/IF-2, fill price classes. T3 rewritten and T6 added. §6.2 fill models restated with execution instants and fields; `fill_next_open@1` no longer uses same-session volume or close-based band checks; VWAP/typical-price treatment specified. §6.4–§6.6 rewritten accordingly. Manifest, authoritative-run conditions and reports extended (§11–§12). Ledger carrying basis delegated to asset-class modules (§8.1). All are pre-implementation corrections (QUANT §9) |
| 0.1.0 (2026-12-18) | Initial draft |
