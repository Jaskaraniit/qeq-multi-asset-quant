# QEQ — Phase 0 Owner Decision Record

| Field | Value |
|---|---|
| Status | Record of owner decisions, including the acceptance of Phase 0 (§7) |
| Version | 1.2 (2026-12-19) — §7 Phase 0 acceptance; §6 addendum for finding 11 |
| Decision-maker | Owner (Jaskaran Singh) |
| Documentation version | v0.3.0 |
| Register | `OPEN_DECISIONS.md` §2 holds the same decisions in register form |

## 1. Scope

This record contains every owner decision taken during Phase 0 up to 2026-12-19. For each decision it states:
- the decision, its type and its rationale;
- its conditions and follow-up;
- the documents changed to reflect it.

It also separates **specified technical guarantees** from **approved decisions** and from **provisional values** (§3), so that provisional values are not later read as commitments.

The rationale text summarises the reasoning presented to the owner in the review documents; it is the author's wording, not the owner's.

## 2. Decisions

### 2.1 Previously confirmed decisions

| ID | Decision | Type | Rationale | Conditions / follow-up | Documents changed |
|---|---|---|---|---|---|
| OD-001 | Python **3.13** | Approved | One current, supported interpreter keeps environments reproducible | P1 verifies Windows and Linux wheels for every dependency; a missing wheel triggers a new owner decision | `TECH_STACK.md` (0.2.0), `DEVELOPMENT_ROADMAP.md`, `OPEN_DECISIONS.md` |
| OD-018 (visibility) | Repository **private initially** | Approved | Work can mature before publication | The licence (OD-018 licence part) remains open until the repository is made public | `REPOSITORY_STRUCTURE.md`, `DEVELOPMENT_ROADMAP.md`, `OPEN_DECISIONS.md` |
| OD-019 | **No reuse** of previous QEQ work; no previous project artefacts are reused | Approved | Earlier implementations are untrusted; independent design is a project requirement | Any future reuse needs a separate evaluation and a new decision | `README.md`, `DEVELOPMENT_ROADMAP.md`, `OPEN_DECISIONS.md` |

### 2.2 Decisions on the independent-review outcomes

| ID | Decision | Type | Rationale | Conditions / follow-up | Documents changed |
|---|---|---|---|---|---|
| OD-027 | `alloc_hrp@1`, using the **distance-of-distances** method, is the standard HRP; `alloc_hrp_direct@1` is retained as a separate comparison variant; **single linkage** is the canonical default | Approved | Matches the published method as described in the secondary sources cited in `PHASE0_REVIEW_RESPONSE.md` §2. A separate variant ID prevents results that cluster on $d$ from being labelled standard HRP | The author has not read the primary paper; a primary-source check is recommended in the final independent review. Golden values HRP-E3/E4 must be re-derived independently in P4 | `PORTFOLIO_ENGINE_SPEC.md` §4.7 |
| OD-030 | Documented corrections to **draft** definitions under existing IDs are approved **before implementation**; all changes remain traceable through version history and change logs | Approved | No implementation or result depends on the drafts; logging keeps every correction visible | After a definition is first implemented, every change is a new version (QUANT §9) | `QUANT_ENGINE_SPEC.md` §9, `README.md` §5, ADR-0007 note |
| OD-029 | The proposed low/high **revision-risk categories** (DATA §5.2.3) are **provisionally** accepted | Approved — provisional | A conservative starting classification is needed to define which data can support authoritative results | Every actual provider and dataset must be assessed individually before P2 (availability class, revision basis, risk category), with evidence recorded in dataset metadata and owner approval; this is now a P2 entry condition | `DATA_ARCHITECTURE.md` §5.2.3, `DEVELOPMENT_ROADMAP.md` P2, ADR-0005 note |
| OD-028 | **Defer** adjusted Sortino, downside deviation, tracking error and information ratio; **preserve** the existing versioned metric definitions | Deferred | The volatility and Sharpe variants address the main overstatement risk; more IDs before P3 add untested surface | Reconsider in P3 or P7 | `QUANT_ENGINE_SPEC.md` §4.2.1, ADR-0007 note |

### 2.3 Approved provisional defaults

These values are owner-approved as **starting points**. They are not technical guarantees, and they are expected to change after calibration and validation. Each one is labelled "provisional" where it appears in the specifications.

| ID | Default | Rationale | Calibration / validation | Where specified |
|---|---|---|---|---|
| PD-01 | Transaction-cost mode **`budget`** whenever a cost model is supplied (mean-variance and minimum-variance), with the budget $B$ set **explicitly per strategy**; no platform-wide default value; missing $B$ is a configuration error | No arbitrary risk/cost exchange rate; easy to interpret | Budget values revisited after cost calibration (OD-010) | PORT §4.3–§4.4; ADR-0010 note |
| PD-02 | Volatility-targeting rebalance band **10 %** | Limits turnover caused by small changes in the volatility estimate | Robustness analysis in P6/P7 | RISK §8.2 |
| PD-03 | Zero- and invalid-volatility handling through **explicit, configured policies only; no silent substitutions** | Any substituted scale must be a visible choice | Enforced by configuration validation and property VT-P8 | RISK §8.2, §8.4 |
| PD-04 | Opening participation **1 % of prior 20-session ADV** | Conservative stand-in for opening-auction capacity in daily data | OD-010: literature check in P5; calibration from paper fills in P9 | BT §6.4; ADR-0010 note |
| PD-05 | Resting-limit participation **5 % of session volume** | Volume traded at or through a limit is unknown in daily data | As PD-04 | BT §6.4; ADR-0010 note |

PD-03 is an approved behavioural rule rather than a numeric value. It is listed here because it was approved together with the defaults, but it is enforced as a requirement (§3.1, G-12).

## 3. Guarantees, decisions and provisional values

### 3.1 Specified technical guarantees

These are properties the design commits to and tests must demonstrate. They are not tunable by configuration. **None is implemented or tested yet.** Each will be demonstrated in the phase shown, and changing one requires an ADR and an owner decision.

| ID | Guarantee | Specification | Demonstrating tests | Phase |
|---|---|---|---|---|
| G-01 | Decision views never return data with knowledge time after the decision time | BT T1, DATA §5, ADR-0005 | BC-01, BC-02, PIT properties | P2, P5 |
| G-02 | Fill models read only fields available at their execution instant | BT §4.1, ADR-0015 | BC-13 to BC-17 | P5 |
| G-03 | Volatility targeting never breaches configured gross or net exposure limits | RISK §8.2 | VT-P1, VT-P2, VT-P6 | P6 |
| G-04 | No broker execution is lost; order status does not depend on report order or duplicates | EXEC §5.2–§5.3, ADR-0016 | ES-01 to ES-13, permutation and duplicate properties | P9 |
| G-05 | Live trading is disabled by default and possible only when all six gates hold | EXEC §10, ADR-0011 | Live-gate tests | P9, P10 |
| G-06 | No order reaches a broker adapter without a persisted, approved pre-trade risk decision | EXEC §2, §6 | No-bypass integration test | P9 |
| G-07 | One definition per metric; once implemented, a metric ID's definition never changes silently | QUANT §2, §9; ADR-0007 | Docs/registry consistency checks | P1, P3 |
| G-08 | Stored market data is never overwritten; corrections are new revisions | DATA §2 (D1), DATA §5.3 | Storage tests | P2 |
| G-09 | The ledger balances in every currency, and the NAV identity holds | BT §8.2, ADR-0008 | Accounting properties | P5 |
| G-10 | Reports never claim observed point-in-time accuracy unless the data supports it | DATA §5.2.4 | BC-18 to BC-20 | P2, P5 |
| G-11 | Optimisation objectives combine only terms in the same unit | PORT §3.4 | PORT-T1 | P4 |
| G-12 | No silent substitution in volatility targeting (PD-03) | RISK §8.2 | VT-P8 | P6 |

### 3.2 Approved decisions (changeable only by a new owner decision)

OD-001, OD-018 (visibility), OD-019, OD-027, OD-030, plus the architectural decisions in ADR-0001 to ADR-0017. The ADRs themselves remain **Proposed** until Phase 0 is accepted.

### 3.3 Provisional values and classifications

- PD-01 (cost mode and the per-strategy budget requirement — the budget values themselves are chosen per strategy), PD-02, PD-04, PD-05.
- OD-029 (revision-risk categories).

### 3.4 Proposed values not yet reviewed by the owner

Many numeric defaults in the specifications are **author proposals that the owner has not reviewed**. They must not be treated as approved. The main ones:

| Value | Where |
|---|---|
| Close/whole-session participation $\pi$ = 10 %; impact coefficient $Y = 1.0$; spread by liquidity bucket | BT §6.3–§6.4 (OD-010) |
| Daily-bar availability lag $\Delta_{avail}$ = 30 min | DATA §5.2.1, BT T5 |
| Staleness thresholds (5 and 20 sessions), carry and delisting policies | BT §6.6, §7 |
| Covariance window 252 sessions, EWMA $\lambda$ = 0.94, conditioning thresholds | PORT §3.2, §6.2; QUANT §7 |
| VaR window 500 sessions; margin utilisation 70 %/90 %; fat-finger ±5 %; kill-switch timers | RISK §3.2, §7, §11; EXEC §11 |
| Walk-forward, bootstrap and research-gate thresholds (e.g. DSR ≥ 0.95, PBO ≤ 0.2) | RV §8–§10 |
| Annualisation factors (252/260/365) | QUANT §4.2 (OD-006) |

They are reviewed in the phase that implements them, at the latest.

### 3.5 Deferred items

OD-028 (adjusted Sortino, downside deviation, tracking error and information ratio), plus the deferrals listed in `PHASE0_FINAL_STATUS.md` §7.

## 4. Consistency check of the decisions against the documentation

Each decision was compared with every document that mentions it. These contradictions were found and corrected in v0.3.0:

| Contradiction found | Correction |
|---|---|
| PORT §4.3 made `penalty` the default cost mode for mean-variance, which conflicts with PD-01 | `budget` is the default in PORT §4.3 and PORT §4.4; $B$ is mandatory per strategy; `penalty` is opt-in |
| PORT §4.4 gave 5 bps as if it were a default budget | Marked as an illustration only; no platform default |
| RISK §8.2 had implicit `hold_previous` defaults, with a hidden fallback to 1.0, which conflicts with PD-03 | Policies and `initial_scale` must be configured explicitly; every application is recorded; VT-E6 updated; VT-P8 added |
| TECH_STACK said "proposed 3.13" | Records 3.13 as decided (OD-001) |
| ROADMAP P1 listed OD-001 and OD-018 as unresolved | Records the decisions; the licence part of OD-018 remains open and does not block P1 |
| DATA §5.2.3 called the categories "owner-confirmable" | Records provisional acceptance and the per-dataset assessment requirement (also a P2 entry condition) |
| BT §6.4 presented 1 %, 5 % and 10 % alike | 1 % and 5 % labelled owner-approved provisional; 10 % labelled not yet owner-reviewed |
| PORT §4.7 asked the owner to check the HRP reading | Records OD-027, and states that the primary-source check has still not been done by the author |

No metric formula, metric ID or registered-ID count changed: 32 metric IDs and 56 registered IDs, as in v0.2.0. No phase moved.

## 5. What these decisions do not do

- They do not accept Phase 0.
- They do not change any ADR's status from Proposed.
- They do not start Phase 1.
- They do not convert any provisional value into a guarantee.

## 6. Addendum (v0.3.1, 2026-12-19) — final review finding 11

The final independent review found that range-inferred resting limit fills could be read as evidence of executable liquidity. The specification now treats them as estimates (BT §6.2). **No owner decision recorded above was changed.**
- PD-05 keeps its value (5 %). The specification now states explicitly that the 5 % applies to total session volume and is not observed volume at the limit price.
- New open decision OD-031 proposes renaming `fill_limit_conservative@1` before implementation. The ID stays unchanged until the owner decides.
- New specified guarantee:

| ID | Guarantee | Specification | Demonstrating tests | Phase |
|---|---|---|---|---|
| G-13 | A run containing range-inferred resting limit fills always carries `LIMIT_FILL_ESTIMATED`, and is authoritative only with a recorded owner approval | BT §6.2, BT §11 | BC-21 | P5 |

## 7. Phase 0 acceptance (2026-12-19)

| Item | Record |
|---|---|
| Decision | The owner **accepted Phase 0**, following the independent reviewer's recommendation for documentation v0.3.4, subject to a historical wording cleanup in `PHASE0_FINAL_REVIEW_RESPONSE.md` |
| Condition | Completed in v0.3.5 (`PHASE0_CLOSEOUT_REPORT.md` §2) |
| Preserved | OD-001, OD-018 (visibility), OD-019, OD-027–OD-030, PD-01–PD-05 and all specifications, unchanged |
| Still open | OD-031 (limit-fill model rename, before P5) and every open decision in `OPEN_DECISIONS.md` §3; the audit-log ordering limitation (`PHASE0_FINAL_STATUS.md` §2, item 10); the HRP primary-source check |
| Not covered by this acceptance | Authorisation of Phase 1 implementation; change of any ADR from **Proposed** to Accepted (proposed as a Phase 1 decision, `phase1/PHASE1_ARCHITECTURE_DECISIONS.md`); any executable test result (none exist) |
