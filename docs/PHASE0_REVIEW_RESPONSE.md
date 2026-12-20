# QEQ — Phase 0 Independent Review: Response and Resolutions

| Field | Value |
|---|---|
| Status | Historical record of the first independent-review response (v0.2.0). Phase 0 was accepted by the owner on 2026-12-19 (`PHASE0_CLOSEOUT_REPORT.md`) |
| Version | 1.0 (2026-12-19) |
| Responds to | "QEQ — Phase 0 Independent Review Corrections" (findings 1–10) |
| Documentation version | v0.1.0 (2026-12-18) → v0.2.0 (2026-12-19) |
| Later addendum | After this response, the owner decided OD-027, OD-028, OD-029 (provisional), OD-030 and provisional defaults PD-01–PD-05 on 2026-12-19 (documentation v0.3.0). The "owner action needed" entries below are kept as the record of v0.2.0; current status is in `PHASE0_OWNER_DECISIONS.md` and `PHASE0_FINAL_STATUS.md` |

## 1. Summary

| # | Finding | Resolution status | Owner action needed |
|---|---|---|---|
| 1 | HRP mathematical specification | **Partly disputed, specification corrected.** The distance-of-distances step is retained as the standard method, because the published method includes it. The clustering-on-$d$ form is registered as a distinct variant. | Yes — OD-027 (confirm against the primary source; choose the default) |
| 2 | Transaction-cost dimensional consistency | Resolved | Yes — OD-030 (pre-implementation correction rule); default cost budget |
| 3 | Volatility targeting and leverage limits | Resolved | Confirm defaults (band, zero/invalid-volatility policies) |
| 4 | Serial-correlation-aware analytics | Resolved for volatility and Sharpe; other adjusted metrics deferred | Yes — OD-028 |
| 5 | Point-in-time availability confidence | Resolved | Yes — OD-029 (revision-risk categories) |
| 6 | Daily execution information boundaries | Resolved | Calibration defaults under OD-010 |
| 7 | Documentation consistency (metric counts) | Resolved | — |
| 8 | Order state machine | Resolved | — |
| 9 | Multi-asset architecture | Resolved; phases unchanged | — |
| 10 | Process and deliverables | Complied with; see §12–§14 | — |

## 2. Finding 1 — HRP mathematical specification (PORTFOLIO_ENGINE_SPEC §4.7)

**What was wrong or incomplete.**
- v0.1.0 PORT §4.7 gave the distance-of-distances step ($\tilde d$) and single linkage in a single sentence. It did not:
  - state that many widely used implementations cluster on $d$ directly, which is a different algorithm;
  - define the bisection split for odd-length lists, the leaf ordering or tie handling;
  - give validity conditions for the selectable linkages — `ward` was offered without conditions;
  - provide deterministic tests or worked examples.

**On the reviewer's premise.** The finding suggests that $\tilde d$ may be an "additional distance transformation" beyond the original method. On the evidence available in this review, it is not:
- Descriptions of López de Prado's (2016) procedure compute $d_{ij} = \sqrt{\tfrac12(1-\rho_{ij})}$. They then compute the Euclidean distance between pairs of **columns** of $D$ and cluster on that.
- The paper's reference code passes the square matrix $D$ to a clustering routine as observation vectors. That routine computes the same Euclidean distances between rows (equal to the columns, since $D$ is symmetric).

Sources consulted in this session:
- Cota, King & Chung (2016), Rcpp Gallery, *Hierarchical Risk Parity Implementation in Rcpp and OpenMP* — https://gallery.rcpp.org/articles/hierarchical-risk-parity
- arXiv:2305.17523, section 2.2.1 — https://arxiv.org/pdf/2305.17523
- arXiv:2412.08756, section C — https://arxiv.org/pdf/2412.08756

**The primary paper itself was not read in this session**, so OD-027 asks the owner or reviewer to confirm against it.

**What changed.**
- PORT §4.7 now states the standard method `alloc_hrp@1` step by step:
  - $d$, then $\tilde d$, then single linkage;
  - leaf order without optimal reordering;
  - bisection with the first half equal to $\lfloor m/2\rfloor$ assets;
  - inverse-variance cluster variance.
- A verification note explains the code/paper equivalence.
- `alloc_hrp_direct@1` (clustering on $d$) is registered as a **distinct, non-default comparison variant**, so results from libraries using that form are never labelled as standard HRP.
- A linkage-validity table was added:
  - `single` is the default;
  - `complete` and `average` are allowed;
  - `ward` is allowed only where the input is Euclidean (always for $\tilde d$; for $d$ only after a PSD check);
  - `centroid`, `median` and `weighted` are rejected.
- Deterministic tie handling: assets are sorted by instrument ID before clustering.
- New status `INVALID_LINKAGE` and tag `HRP_NONSTANDARD_LINKAGE`.
- PORT §9.1 adds examples HRP-E1 to HRP-E4 and PORT §9.2 adds tests HRP-T1 to HRP-T7. PORT §10 adds the references.

**Why the new specification is correct.**
- Two-asset and uncorrelated cases reduce analytically to the inverse-variance portfolio (HRP-E1, HRP-E2; the proof is given in the table).
- The block example HRP-E3 was checked by hand: cluster variances 0.01312 and 0.025304 give $\alpha = 0.65854$.
- HRP-E4 is a five-asset matrix on which the two methods give materially different weights, which shows they are distinct algorithms.
- The linkage rules follow known properties:
  - Ward's criterion requires Euclidean input (Murtagh & Legendre, 2014).
  - Centroid and median linkage can produce inversions (Müllner, 2011).
  - $d = \tfrac12\lVert u_i - u_j\rVert$ for unit vectors with Gram matrix $C$, so $d$ is Euclidean exactly when $C$ is positive semi-definite.

**What remains unresolved.**
- Confirmation of the primary-source reading, and the owner's choice of default (OD-027).
- The HRP-E3 and HRP-E4 values come from a throwaway reference script (§14) and must be re-derived independently when the golden case files are written in P4.

**Status.** Specification corrected; premise partly disputed; **requires owner approval (OD-027)**.

## 3. Finding 2 — Transaction-cost dimensional consistency (PORT §4.3–§4.4, §5.5)

**What was wrong or incomplete.**
- v0.1.0 PORT §4.4 minimised $w^\top\Sigma w + \text{TC}(w - w_0)$, adding a variance (squared return) to a cost (return) with an implicit exchange rate of one. The optimum therefore depended on arbitrary choices:
  - Expressing returns in per cent multiplies the variance term by $10^4$ but costs by $10^2$.
  - Moving from daily to monthly $\Sigma$ multiplies the variance term by about 21 while costs are unchanged.
- PORT §4.3 had no horizon definition (per-period $\mu$, $\Sigma$ against one-off costs) and no units for $\delta$.
- No cost-penalty coefficient was defined.

**What changed.**
- New PORT §3.4 units table, with every term over the rebalancing horizon $H$: $\mu_H$ in R, $\Sigma_H$ in R², TC in R, $\delta$ in 1/R, $\kappa$ dimensionless, budget $B$ in R. Scaling to $H$ under IID is flagged `IID_SCALING`.
- PORT §4.3: the objective is the certainty-equivalent return over one interval net of costs. `cost_mode` is one of `penalty`, `budget` or `none`. The `target_return` variant uses a net-of-cost target; the `target_risk` variant subtracts the costs from the objective.
- PORT §4.4: the v0.1.0 objective is **withdrawn**. It is replaced by:
  - `none`;
  - `budget` (**default when a cost model is supplied**): minimise variance subject to $\text{TC} \le B$;
  - `penalty`: $\tfrac{\delta}{2}w^\top\Sigma_H w + \kappa\text{TC}$, which is PORT §4.3 with $\mu = 0$.
- The effect of each mode is documented: equivalence when the budget is slack, the meaning of the dual $\lambda_B$, infeasibility from mandatory trades and the `budget_excludes_mandatory` option, continuity of the penalty mode, path dependence, and convexity.
- PORT §5.5 now has a units table, shows that the 3/2-power impact term follows from the backtest's per-unit impact, and adds worked example PORT-E1.
- Tests PORT-T1 to PORT-T6 added.
- The solver order adds power-cone handling (Clarabel, then SCS).

**Why the new specification is correct.** Every objective is now a sum of terms in the same unit, or a pure variance objective with costs only in a constraint. Test PORT-T1 makes this checkable: expressing all returns in per cent (with $\delta$ rescaled accordingly) must leave solutions unchanged. The budget form needs no exchange rate between risk and cost; its dual variable gives one *ex post*. The penalty form uses the same $\delta$ as mean-variance, so the trade-off has one meaning across methods.

**What remains unresolved.**
- The default budget $B$ and multiplier $\kappa$ (proposed defaults: $B$ configured per strategy, $\kappa = 1$).
- Cost calibration (OD-010).
- Approval of correcting the draft under the same ID (OD-030).

**Status.** Resolved; **owner approval required for OD-030 and the defaults**.

## 4. Finding 3 — Volatility targeting and leverage limits (RISK §8)

**What was wrong or incomplete.** v0.1.0 capped the *scale*, $s = \min(L_{max}, \sigma^*/\hat\sigma)$, not the resulting *gross exposure*. For a target already above 100 % gross this could breach the limit: in VT-E3 the old rule gives $s = 1.5$ and 240 % gross against a 200 % limit. Zero and invalid volatility handling was partial, and there were no examples or property tests.

**What changed.** RISK §8 was rewritten:
- definitions for any initial gross $G_0$ and net $N_0$;
- a deterministic algorithm: validate → no-exposure case → volatility-implied scale with `zero_vol_policy` and `invalid_vol_policy` → band → **exposure caps applied last** (gross, net, maximum scale, and any degree-one-homogeneous limit) → apply and verify, with rounding protection;
- downstream guarantees covering lot rounding and pre-trade checks;
- examples VT-E1 to VT-E7 (long-only, long-short 130/30, market-neutral with 200 % initial gross, target above limit, zero volatility, band versus cap);
- property tests VT-P1 to VT-P7.

**Why the new specification is correct.** Every limit used is homogeneous of degree one in the weights, so $g(s\,w) = s\,g(w)$. Choosing $s \le b_j/g_j(w)$ for every limit therefore guarantees $g_j(s\,w) \le b_j$. Applying caps after the band means the band can never carry an old scale past a new limit (VT-E7). The verification step guards against floating-point rounding, and rounding toward zero can only reduce exposure. Ex-ante volatility is also degree-one homogeneous, so whenever no cap binds the achieved volatility equals the target exactly.

**What remains unresolved.**
- Default band (10 %).
- Default policies (`hold_previous`).
- For the realised-volatility option, the scaled volatility is only approximately proportional (documented).

**Status.** Resolved; **defaults subject to owner confirmation**.

## 5. Finding 4 — Serial-correlation-aware analytics (QUANT §4.2, QUANT §6.4–§6.6)

**What was wrong or incomplete.** The IID (serially uncorrelated) assumption behind √A scaling was not stated. No autocorrelation-aware alternative existed. The Mertens standard error's independence assumption was not explicit.

**What changed.**
- New QUANT §4.2.1 states the assumption and gives the exact aggregation identity $\text{Var}(\sum_{t=1}^q r_t) = q\gamma_0\,\text{VR}(q)$ (Lo, 2002), with AR(1) examples.
- Notes on the assumption were added to QUANT §6.4 and QUANT §6.6, and to PSR/DSR (RV §10.2).
- **Decision: new versioned metrics, not calculation options**:
  - `annualized_volatility_ac@1` (QUANT §6.20): exact aggregation weights $(1 - |k|/A)$ times a Bartlett taper, truncated at the Newey–West lag, with an $N/(N-1)$ factor so that $L = 0$ reproduces `@1`;
  - `sharpe_ratio_ac@1` (QUANT §6.21): Lo's adjusted Sharpe with the same estimator;
  - `serial_correlation_diagnostics@1` (QUANT §6.22): autocorrelations and Ljung–Box.
- Reports show the IID and adjusted Sharpe side by side (BT §12, RV §12).
- New golden cases G6 (worked series) and G7 (closed-form variance ratios).
- **No existing `@1` formula was changed.**

**Why the new specification is correct.**
- The aggregation identity is exact for covariance-stationary series.
- The estimator is never negative. The biased sample autocovariances form a positive-semidefinite sequence, and the weight sequence is the element-wise product of two Bartlett (triangular) sequences, which is positive definite by the Schur product theorem.
- Separate IDs avoid one ID producing different numbers depending on a hidden switch.

**What remains unresolved.**
- Adjusted variants of downside deviation, Sortino, tracking error and information ratio (OD-028).
- The Bartlett taper's downward bias at small $L$ is documented, not removed.

**Status.** Resolved for volatility and Sharpe; **remaining variants require an owner decision (OD-028)**.

## 6. Finding 5 — Point-in-time availability confidence (DATA §5.1–§5.4, §11)

**What was wrong or incomplete.** v0.1.0 assigned *modelled* availability times to historical backfills but stored and reported them like any other `available_at`. Readers could take results as genuinely point-in-time. Restated histories (latest-only data) were not distinguished at all.

**What changed.** DATA §5.2 was rewritten:
- **Availability classes** `OBSERVED`, `PROVIDER_REPORTED`, `MODELLED`, `UNKNOWN`, with exact definitions. Historical downloads are never `OBSERVED`; undocumented provider times are downgraded.
- **Revision basis** `VINTAGED`, `FIRST_RELEASE`, `LATEST_ONLY`, `UNKNOWN`.
- An **eligibility table** for authoritative results:
  - `UNKNOWN` availability is ineligible;
  - high-revision-risk `LATEST_ONLY` data is restricted to recorded owner waivers;
  - modelled and low-risk restated data are eligible with mandatory warnings.
- **Placement** in Parquet rows, batches, snapshot availability profiles, run manifests and report sections.
- **Run-level PIT confidence labels** with fixed report wording. The phrase "point-in-time" may be used without qualification only for `PIT_OBSERVED` runs.
- DATA §5.3 (corrections) and DATA §11 (lineage: derived records inherit the worst class) updated.
- Backtest manifest and authoritative-run conditions (BT §11), canaries BC-18 to BC-20, and ADR-0005 amendment 1.

**Why the new specification is correct.** Each label is derived only from recorded evidence. A modelled time is never presented as observed, and data whose history may have been restated is labelled as such. Authoritative status is withheld exactly when the source cannot establish availability (`UNKNOWN`) or when restatement risk is high and unwaived.

**What remains unresolved.**
- The revision-risk categorisation (OD-029).
- Which real sources fall into which class (OD-004).

**Status.** Resolved; **requires owner input on OD-029 before P2**.

## 7. Finding 6 — Daily execution information boundaries (BT §3–§6)

**What was wrong or incomplete.**
- v0.1.0 treated the execution session's bar as a single unit. As a result:
  - `fill_next_open@1` capped quantities with the **same session's full-day volume**;
  - price-band locks were checked with the **close**.
- Both are information that does not exist at the open.
- VWAP and typical-price fills were not distinguished from executable prices, and there was no test for accidental use of future OHLC fields.

**What changed.**
- Events: `MarketData` split into `OpeningPrint` and `BarComplete`; decisions now ordered after valuation.
- New BT §4.1:
  - decision view vs. execution view;
  - a **field-level availability** table (open and close executable at their instants; high, low, volume and VWAP ex-post at the close; typical price a derived proxy);
  - fill-model declarations validated at registration and checked again at run time;
  - two listed **implied facts** (IF-1, IF-2) as the only permitted inferences from later fields;
  - fill **price classes** (`EXECUTABLE`, `EX_POST_ESTIMATE`, `EX_POST_RANGE`, `UNREALISTIC`).
- BT §6.2: every fill model restated with its execution instant, fields read, price class, timestamp and cap:
  - next-open caps use prior average volume;
  - VWAP and typical-price fills are booked at the close as ex-post estimates, and typical price is exploratory unless explicitly allowed;
  - limit orders fill at the open print if crossed, otherwise ex-post from the range.
- BT §6.4–§6.6: participation, band rule and zero-volume rule rewritten for execution instants.
- Timing rule T3 rewritten and T6 added.
- Canaries BC-13 to BC-17, including the future-intraday perturbation test.
- ADR-0015 (new) and ADR-0010 amendment.

**Why the new specification is correct.** Each field has an explicit availability instant, and each fill model may read only fields available at its instant. This is enforced twice, at registration and at run time. The only exceptions are logically implied facts that are exactly true at the earlier instant. BC-14 turns the guarantee into a test: perturbing everything about session $s+1$ except its open must leave every open fill bit-identical.

**What remains unresolved.**
- The opening-participation default ($\pi_{open}$ = 1 % of prior ADV) and resting-limit participation (5 %) are conservative placeholders (OD-010).
- Decisions at the open that use $O_{s+1}$ need observed or provider-reported open times, or intraday data (P11).

**Status.** Resolved; **calibration defaults under OD-010**.

## 8. Finding 7 — Documentation consistency (metric counts)

**What was wrong or incomplete.**
- The v0.1.0 documents never stated how many metric IDs were registered. The "19" in the v0.1.0 checklist referred to **Mermaid diagrams**; that count was correct and is still 19.
- My Phase 0 summary message described the analytics as "all 19 metrics". That referred to the **19 metric items named in the brief**, but it read as a count of registered metrics, which was misleading.
- The v0.1.0 summary table (QUANT §6.20 at the time) had **27 rows**, as the reviewer says.
- This review also found that `drawdown_series@1` and `drawdown_episodes@1` were defined in QUANT §6.8–§6.9 but **missing from that table**. v0.1.0 therefore actually defined 29 metric IDs.

**What changed.**
- New QUANT §3.4 **registry inventory**:
  - 32 metric IDs in QUANT §6 (27 + 2 omitted + 3 new);
  - 5 estimators, 6 decompositions, 8 research statistics, 5 derivative analytics;
  - **56 registered IDs in total**, plus an explicit mapping explanation (19 brief items → 32 metric IDs).
- The summary table (now QUANT §6.23) includes all 32.
- Two new checks in the docs consistency checker: inventory counts must match defined IDs, and stated counts must match computed ones (TESTING §9 items 7–8).
- The checklist now cites the inventory.
- Requirement traceability: five requirements added to the PRD (FR-DATA-014, FR-QUANT-005, FR-BT-009, FR-EXEC-010, FR-PLAT-006); FR-PORT-003 and FR-RISK-005 clarified; roadmap acceptance criteria updated to match.
- All cross-references were re-checked (§14).

**Why the new specification is correct.** The counts were produced mechanically from the specification text (§14) and are now stated where future checks will catch drift.

**What remains unresolved.** The automated count check is specified for P1 (docs checker) and P3 (code registry). In Phase 0 it was run only as the review script described in §14.

**Status.** Resolved.

## 9. Finding 8 — Order state machine (EXEC §5)

**What was wrong or incomplete.**
- v0.1.0 applied broker reports as transitions in arrival order. It had:
  - no path for a fill before acknowledgement;
  - no path for a partial fill before acknowledgement;
  - no handling of a send that may or may not have happened before a crash (`PendingSubmit` at restart).
- It re-opened cancelled orders to an active status on late fills.
- It specified duplicates and ordering only loosely.
- Recovery was one line. A report arriving in an unexpected state could be lost.

**What changed.**
- EXEC §5.2: an **execution-report journal** written before any processing:
  - deduplication keys;
  - deterministic synthetic execution IDs for brokers without them;
  - orphan handling;
  - ledger posting exactly once per unique fill, whatever the status.
- EXEC §5.3: order status is a **deterministic projection** with a precedence table:
  - overfill or contradiction → `Anomalous`;
  - $F = Q$ → `Filled`;
  - cancel/expire/reject handling;
  - cancel pending;
  - partially filled or acknowledged;
  - local statuses otherwise.
- Stated properties: order independence; no lost executions; terminal statuses never revert to active ones; $F$ decreases only through `trade_bust`; cumulative-quantity cross-check.
- Updated state diagram.
- EXEC §5.4: scenarios ES-01 to ES-13 — fill before ack, partial fill before ack, duplicates, a missing fill detected through cumulative quantity, out-of-order fills, cancel/fill races, late fills, a rejected cancel, overfill, orphan, trade bust, and a permutation property.
- EXEC §5.6: a nine-step restart recovery procedure, with statuses rebuilt from the journal.
- EXEC §5.1 quantity and price units; EXEC §13 and EXEC §14 updated.
- ADR-0016 (new).

**Why the new specification is correct.** Rules 1–8 depend only on the set of unique reports and on sums. The result therefore cannot depend on arrival order (ES-13), and duplicates have no effect. Facts (fills) are stored and booked independently of status, so no status, however unexpected, can cause an execution to be dropped. Because the status table is recomputable from the journal, any crash point is recoverable.

**What remains unresolved.**
- Broker-specific mapping of report types and sequence numbers is adapter work (P9/P10, OD-011).
- Journal retention follows OD-022.

**Status.** Resolved.

## 10. Finding 9 — Multi-asset architecture

**What was wrong or incomplete.**
- Core types were listed (`Money`, `Currency`, `ContractSpec`) but not specified.
- The review found equity-specific assumptions in v0.1.0:
  - sizing as $q = wN/(P m X)$ for every class (PORT §8);
  - positions always booked "at cost" (BT §8.1);
  - unspecified quantity and price units and implicit order notional (EXEC §5.1);
  - borrow-based short selling for every class (PORT §5.2, RISK §11).

**What changed.**
- SYSTEM_ARCHITECTURE §8.1 specifies the asset-agnostic types: `Currency` with precision, `Money`, `FxRate`, `Quantity` with units, `Price` with quote conventions, `ContractSpec`, `SettlementSpec`, `ExposureBasis`, and the `MarginModel` port.
- It also specifies the extended module interface (exposure, quantity-for-exposure, order notional, carrying basis, settlement and valuation postings, short-sale rule), records the review of equity assumptions, and lists the fixes:
  - PORT §8 exposure-basis table;
  - BT §8.1 carrying basis from the module;
  - EXEC §5.1 units and module notional;
  - RISK §11 checks 7 and 11;
  - PORT §5.2;
  - DATA §4.3 `contract_spec` entity;
  - REPO core files.
- Readiness tests in P1 use synthetic future, FX, option and fractional digital-asset specifications (FR-PLAT-006).
- ADR-0017 (new).

**Why the new specification is correct.** Every quantity that differs between classes is now data in `ContractSpec` or behaviour behind the module interface, and engines no longer compute them with class-specific formulas. The P1 readiness tests check that the types can represent all planned classes before any engine depends on them.

**What remains unresolved.**
- Bond support depends on OD-002.
- Option exposure for sizing (delta-adjusted vs. premium) is a strategy-level choice recorded per order.

**Status.** Resolved. **The asset-class phases are unchanged**: futures, FX and digital assets stay in P11, and options in P12.

## 11. New or revised mathematical examples and proposed test cases

| Area | Examples | Tests | Location |
|---|---|---|---|
| HRP | HRP-E1 to HRP-E4 | HRP-T1 to HRP-T7 | PORT §9.1–§9.2 |
| Costs | PORT-E1 | PORT-T1 to PORT-T6 | PORT §5.5, §9.2 |
| Volatility targeting | VT-E1 to VT-E7 | VT-P1 to VT-P7 | RISK §8.3–§8.4 |
| Serial correlation | G6, G7 | $L = 0$ equivalence and non-negativity properties | QUANT §8; TESTING §5 |
| Point-in-time classes | — | BC-18 to BC-20 | TESTING §6 |
| Daily execution boundaries | — | BC-13 to BC-17 | TESTING §6 |
| Order status | ES-01 to ES-13 | Permutation, duplicate, no-loss properties | EXEC §5.4, §14 |

All values are **proposed** golden values. No QEQ test exists or was run (§14).

## 12. Modified files

**Modified (19): 15 top-level documents and 4 files in `adr/`:**
- `README.md`, `PRD.md`, `SYSTEM_ARCHITECTURE.md`, `REPOSITORY_STRUCTURE.md`
- `DATA_ARCHITECTURE.md`, `QUANT_ENGINE_SPEC.md`, `PORTFOLIO_ENGINE_SPEC.md`, `BACKTESTING_SPEC.md`, `RISK_ENGINE_SPEC.md`, `RESEARCH_AND_VALIDATION_SPEC.md`, `EXECUTION_ENGINE_SPEC.md`
- `TESTING_STRATEGY.md`, `DEVELOPMENT_ROADMAP.md`, `OPEN_DECISIONS.md`, `PHASE0_REVIEW_CHECKLIST.md`
- `adr/0005-bitemporal-point-in-time-data.md`, `adr/0007-single-metric-registry.md`, `adr/0010-shared-fill-and-cost-models.md`, `adr/README.md`

**Added (4):**
- `PHASE0_REVIEW_RESPONSE.md` (this file)
- `adr/0015-field-level-execution-information-availability.md`
- `adr/0016-execution-report-journal-and-derived-order-status.md`
- `adr/0017-asset-agnostic-core-financial-types.md`

**Unchanged:**
- `TECH_STACK.md`, `SECURITY_AND_RELIABILITY.md`
- ADRs 0001–0004, 0006, 0008, 0009 and 0011–0014

How each modified file records its changes:
- The ten modified specifications and the roadmap carry version 0.2.0 in their header and a change-log section at the end.
- `PRD.md`, `OPEN_DECISIONS.md` and `README.md` summarise their changes in the version line of the header.
- `PHASE0_REVIEW_CHECKLIST.md` records them in its header and in §13.
- The three ADRs record them in amendment sections.

## 13. ADR changes

| ADR | Change | Reason |
|---|---|---|
| ADR-0005 | Amendment 1: availability classes, revision basis, PIT confidence labels | Finding 5 |
| ADR-0007 | Amendment 1: variants as separate IDs, pre-implementation corrections, registry inventory | Findings 4, 7 |
| ADR-0010 | Amendment 1: unit-consistent use of shared costs; instant-dependent participation caps | Findings 2, 6 |
| ADR-0015 (new) | Field-level information availability for execution models | Finding 6 |
| ADR-0016 (new) | Execution-report journal with derived order status | Finding 8 |
| ADR-0017 (new) | Asset-agnostic core financial types | Finding 9 |

All ADRs remain **Proposed**.

## 14. What was and was not executed

| Activity | Executed? | Detail |
|---|---|---|
| QEQ unit, property, golden or integration tests | **No** | No QEQ code exists; none was written |
| Reference calculations for HRP-E1 to HRP-E4 and G6/G7 | Yes | A throwaway NumPy/SciPy script, written independently of any QEQ code and not part of the deliverables. Values are proposed and must be re-derived independently in P3/P4 |
| VT-E1 to VT-E7, PORT-E1, the HRP-E3 hand check | Hand arithmetic | Not machine-verified beyond the reference script for HRP-E3 |
| ES-01 to ES-13 outcomes | Derived by applying the precedence rules by hand | Not executed |
| Registry counts (§8) | Yes | Counted by a script from the specification text |
| Cross-reference check | Yes | A review script checked links, ADR/OD/FR/NFR/phase IDs, versioned IDs and section references across all documents. Result: 0 problems |
| Mermaid diagrams | Yes | All 19 diagrams parsed with the Mermaid 11 parser; 0 failures |
| Primary-source check of HRP | **No** | Secondary sources only (§2); OD-027 |

## 15. Compliance with the review instructions

- Only Markdown documentation and ADRs were changed. No production code, trading application, broker or data-provider integration, or new infrastructure was introduced.
- No existing metric formula was silently changed:
  - existing `@1` metrics are unchanged, with assumption notes only;
  - the corrected draft definitions (min-variance cost objective, volatility-targeting cap, fill-model fields, order-status rules) are listed in change logs and in this response, and are subject to OD-030.
- The independent-design requirements are preserved: designs rest on cited published methods and first principles only.
- Phase 0 is **not** marked approved.

## 16. Owner decisions requested

1. OD-027 — confirm the HRP reading against the primary source; choose the default method.
2. OD-030 — approve (or reject) correcting draft definitions under the same IDs before implementation.
3. OD-029 — confirm the revision-risk categories (needed before P2).
4. OD-028 — scope of further autocorrelation-adjusted metrics.
5. Confirm defaults:
   - cost mode and budget $B$;
   - volatility-targeting band and policies;
   - $\pi_{open}$ and $\pi_{limit}$ (OD-010).
6. Then decide whether to accept Phase 0 (v0.2.0), together with the previously listed Phase 1 decisions (OD-001, OD-018, OD-019, OD-024).
