# QEQ — Phase 0 Final Status (for the closing independent review)

| Field | Value |
|---|---|
| Status | **Phase 0 accepted by the owner on 2026-12-19**, on the independent reviewer's recommendation for v0.3.4, subject to the historical wording cleanup completed in v0.3.5. No implementation exists and no executable test has been run |
| Version | 1.5 (2026-12-19) — Phase 0 closeout |
| Documentation version | v0.3.5 |
| Prepared by | The author (who does not accept their own work) |

## 1. Findings 1–13: final status

| # | Finding | Final status | Remaining condition |
|---|---|---|---|
| 1 | HRP mathematical specification | **Resolved; owner decision OD-027.** `alloc_hrp@1` (distance of distances, single linkage) is the standard; `alloc_hrp_direct@1` is a separate comparison variant | The reading rests on secondary sources; a primary-source check is recommended in this review |
| 2 | Transaction-cost dimensional consistency | **Resolved.** Unit-consistent formulations; draft correction approved (OD-030); budget mode default with an explicit per-strategy budget (PD-01, provisional) | Budget values per strategy; cost calibration (OD-010) |
| 3 | Volatility targeting and leverage limits | **Resolved.** Exposure caps applied last; explicit policies with no silent substitution (PD-03); band 10 % (PD-02, provisional) | Band validated in P6/P7 |
| 4 | Serial-correlation-aware analytics | **Resolved for volatility and Sharpe**; further adjusted metrics **deferred** (OD-028); existing `@1` definitions unchanged | Reconsider in P3/P7 |
| 5 | Point-in-time availability confidence | **Resolved.** Availability classes, revision basis, PIT labels; categories provisionally accepted (OD-029) | Per-provider and per-dataset assessment before P2 |
| 6 | Daily execution information boundaries | **Resolved.** Field-level availability, fill price classes, canaries BC-13 to BC-17; participation 1 %/5 % provisional (PD-04, PD-05) | Calibration under OD-010; close/whole-session $\pi$ = 10 % not yet owner-reviewed |
| 7 | Documentation consistency (metric counts) | **Resolved.** Registry inventory: 32 metric IDs, 56 registered IDs; counts checked mechanically | — |
| 8 | Order state machine | **Resolved.** Execution-report journal, order-independent status derivation, recovery procedure | Broker-specific mappings in P9/P10 (OD-011) |
| 9 | Multi-asset architecture | **Resolved.** Asset-agnostic core types; equity assumptions removed; phases unchanged | Bonds depend on OD-002 |
| 10 | Process and deliverables | **Complied with.** Documentation only; response, decision record and this status file provided | Final review and owner acceptance |
| 11 | Resting limit fills from daily OHLCV (final review) | **Resolved.** Ex-post daily-range estimate; `LIMIT_FILL_ESTIMATED` warning; non-authoritative by default; owner-approved override flagged `LIMIT_FILL_ESTIMATED_APPROVED`; canary BC-21 (`PHASE0_FINAL_REVIEW_RESPONSE.md`) | Reviewer confirmed resolution of v0.3.1; manifest traceability of approvals added in v0.3.2. ID rename proposed as OD-031 (owner decision before P5) |
| 12 | Plan freeze vs. first-trial ordering | **Resolved.** The freeze is a distinct committed event before any trial start. Verification uses event sequence numbers (`recorded_seq < plan_frozen_seq < first_trial_start_seq`) plus hash checks; timestamps are audit evidence only; `EVENT_CLOCK_ANOMALY` blocks authoritative status | Reviewer-confirmed |
| 13 | Sequence allocation vs. commit order | **Resolved.** Every event append for an experiment locks the experiment row before drawing its sequence number and holds the lock until the event and chain update commit; DB checks reject out-of-order or mislinked appends; sequence order = commit order = chain order within an experiment; gaps allowed; experiments independent | Reviewer-confirmed (recommendation for acceptance of v0.3.4) |

## 2. Unresolved limitations

1. **No executable evidence yet.** No QEQ code or tests exist. Every guarantee in `PHASE0_OWNER_DECISIONS.md` §3.1 is specified, not demonstrated.
2. **Proposed golden values are unverified by tests.**
   - G1–G7, HRP-E3/E4 come from throwaway reference scripts.
   - VT-E1–E7 and PORT-E1 are hand arithmetic.
   - ES-01–ES-13 were derived by hand from the precedence rules.
   - All must be re-derived independently when test files are written (P3–P9).
3. **HRP primary source not read** by the author (OD-027 note).
4. **Point-in-time quality of real data is unknown.** Free historical sources will probably yield `PIT_MODELLED` or `PIT_RESTATED` runs. Delisted-instrument coverage is unknown until OD-004 is resolved.
5. **Execution realism with daily data is limited.** Opening-auction capacity is unknown, VWAP fills are ex-post estimates, and resting limit fills are daily-range estimates that cannot show volume at the limit or queue priority (they are non-authoritative by default; intraday data needed, P9/P11). Cost and participation parameters are uncalibrated.
6. **Statistical assumptions.**
   - The Sharpe standard error, PSR and DSR assume independent returns.
   - The autocorrelation adjustment uses a Bartlett taper, which shrinks the correction at small lags.
   - Short samples give unreliable estimates.
7. **Many numeric defaults are author proposals not reviewed by the owner** (`PHASE0_OWNER_DECISIONS.md` §3.4).
8. **Python 3.13 wheel availability** for every dependency on Windows and Linux is unverified (assumption A-09).
9. **Regulatory obligations** (OD-022) and broker capabilities (A-06, OD-011) are unresearched.
10. **Audit-log append ordering.** The audit log (SEC §6) uses a hash chain too. Its append serialisation has not been specified with the same precision as the experiment log's (finding 13). It should be aligned with the RV §6.1 protocol when SEC §6 is detailed for P9.
11. **The mechanical checks are review scripts in the author's workspace**, not QEQ tooling. They check references and counts, not mathematical correctness.

## 3. Outstanding risks

| Risk | Impact | Mitigation in the specification |
|---|---|---|
| Data incomplete (survivorship, restated history) | Biased research results | Availability classes, PIT labels, universe-completeness flag, per-dataset assessment (OD-029) |
| Provisional defaults read as calibrated values | False confidence in cost and execution realism | Explicit "provisional" labels; register in `OPEN_DECISIONS.md` §2; calibration in P5/P9 |
| Specification volume large for one developer | Slow delivery; drift between documents and code | Phase gates; docs and registry consistency checks in CI from P1/P3 |
| Over-specification before contact with real data | Rework in P2–P5 | Change process with logged corrections (OD-030 before implementation, versioning after) |
| HRP interpretation wrong | Mislabelled standard method | Both methods registered; primary-source check recommended |
| Python event-loop performance | NFR-005 missed | Benchmarks; targeted optimisation (TECH §5) |
| Live-trading safety | Financial loss | Six gates, kill switch, journal, reconciliation, paper track record, small pilot |
| Regulatory non-compliance | Legal exposure | OD-022 before P10 |

## 4. Documents changed

**v0.1.0 → v0.2.0 (independent review corrections).**
- Modified (19): the 15 top-level documents of v0.1.0, ADR-0005, ADR-0007, ADR-0010 and `adr/README.md`.
- Added (4): `PHASE0_REVIEW_RESPONSE.md`, ADR-0015, ADR-0016, ADR-0017.
- Details: `PHASE0_REVIEW_RESPONSE.md` §12.

**v0.2.0 → v0.3.0 (owner decisions).**

| File | Change |
|---|---|
| `OPEN_DECISIONS.md` | Decisions moved to a decided register (§2) with type and rationale; OD-018 split; open list and owner questions updated |
| `PORTFOLIO_ENGINE_SPEC.md` | Budget mode default for PORT §4.3 (was `penalty`) and PORT §4.4; per-strategy budget mandatory; OD-027 recorded |
| `RISK_ENGINE_SPEC.md` | Volatility policies made explicit (no implicit defaults, `initial_scale`); band labelled provisional; VT-E6 updated; VT-P8 added |
| `BACKTESTING_SPEC.md` | Participation defaults labelled provisional (1 %, 5 %) or not owner-reviewed (10 %) |
| `DATA_ARCHITECTURE.md` | OD-029 recorded as provisional, with per-dataset assessment |
| `QUANT_ENGINE_SPEC.md` | OD-028 and OD-030 recorded; no formula, ID or count changed |
| `TECH_STACK.md` | Python 3.13 decided (OD-001) |
| `DEVELOPMENT_ROADMAP.md` | P1 and P2 dependencies updated; no phase moved |
| `REPOSITORY_STRUCTURE.md` | Licence note (OD-018) |
| `README.md` | Status, version, reading order, OD-019 |
| `PHASE0_REVIEW_CHECKLIST.md` | Finding statuses; acceptance checklist added as its section 14 |
| `PHASE0_REVIEW_RESPONSE.md` | Addendum line pointing to later decisions (body unchanged as the v0.2.0 record) |
| `adr/0005-…`, `adr/0007-…`, `adr/0010-…` | Owner-decision notes; ADRs remain Proposed |
| **Added** | `PHASE0_OWNER_DECISIONS.md`, `PHASE0_FINAL_STATUS.md` |

v0.2.0 → v0.3.0 totals: 15 modified, 2 added.

**v0.3.0 → v0.3.1 (final review finding 11).** Modified: `BACKTESTING_SPEC.md`, `TESTING_STRATEGY.md`, `RESEARCH_AND_VALIDATION_SPEC.md`, `OPEN_DECISIONS.md`, `DEVELOPMENT_ROADMAP.md`, `README.md`, `PHASE0_REVIEW_CHECKLIST.md`, `PHASE0_OWNER_DECISIONS.md` (addendum), `PHASE0_FINAL_STATUS.md`, `adr/0015-…`. Added: `PHASE0_FINAL_REVIEW_RESPONSE.md`.

**v0.3.1 → v0.3.2 (manifest provenance clarification).** Modified: `BACKTESTING_SPEC.md` (BT §6.2, BT §11), `RESEARCH_AND_VALIDATION_SPEC.md` (RV §6, new RV §6.1), `TESTING_STRATEGY.md` (BC-21), `adr/0015-…`, `README.md`, `PHASE0_REVIEW_CHECKLIST.md`, `PHASE0_FINAL_STATUS.md`, `PHASE0_FINAL_REVIEW_RESPONSE.md`. No file added.

**v0.3.2 → v0.3.3 (finding 12).** Modified: `RESEARCH_AND_VALIDATION_SPEC.md` (RV §6.1), `BACKTESTING_SPEC.md` (BT §11), `TESTING_STRATEGY.md` (BC-21), `adr/0015-…`, `README.md`, `PHASE0_REVIEW_CHECKLIST.md`, `PHASE0_FINAL_STATUS.md`, `PHASE0_FINAL_REVIEW_RESPONSE.md`. No file added. Unchanged since v0.2.0: `PRD.md`, `SYSTEM_ARCHITECTURE.md`, `EXECUTION_ENGINE_SPEC.md`, `RESEARCH_AND_VALIDATION_SPEC.md`, `TESTING_STRATEGY.md`, `SECURITY_AND_RELIABILITY.md`, and ADRs other than those listed.

**v0.3.3 → v0.3.4 (finding 13).** Modified: `RESEARCH_AND_VALIDATION_SPEC.md` (RV §6.1), `TESTING_STRATEGY.md` (BC-21), `adr/0015-…`, `README.md`, `PHASE0_REVIEW_CHECKLIST.md`, `PHASE0_FINAL_STATUS.md`, `PHASE0_FINAL_REVIEW_RESPONSE.md`. No file added.

**v0.3.4 → v0.3.5 (closeout).** Historical wording in `PHASE0_FINAL_REVIEW_RESPONSE.md` §6 marked superseded and aligned with the v0.3.4 event-ordering design; status lines of all documents updated to reflect owner acceptance; `README.md`, `PHASE0_REVIEW_CHECKLIST.md`, `PHASE0_OWNER_DECISIONS.md`, `OPEN_DECISIONS.md`, `DEVELOPMENT_ROADMAP.md` and this file updated; `PHASE0_CLOSEOUT_REPORT.md` added. No definition, ID, decision or architecture changed. Full list in `PHASE0_CLOSEOUT_REPORT.md` §3.

## 5. Checks actually executed

All of these were run by the author with review scripts in the author's workspace. None is a QEQ test.

| When | Check | Result |
|---|---|---|
| v0.1.0 | Reference computation of golden cases G1–G5 (NumPy/SciPy script) | Values recorded in QUANT §8 |
| v0.1.0, v0.2.0, v0.3.0 | Cross-reference check: relative links, ADR/OD/PD/FR/NFR/phase IDs, versioned IDs, section references | v0.3.0: 0 problems |
| v0.1.0, v0.2.0, v0.3.0 | Mermaid parse with the Mermaid 11 parser | v0.3.0: 19 diagrams, 0 failures |
| v0.2.0 | Reference computation of HRP-E1 to HRP-E4 and G6/G7 | Values recorded as proposed |
| v0.2.0, v0.3.0 | Registry inventory recount from the specification text | 32 / 5 / 6 / 8 / 5 = 56 |
| v0.3.0 | Text sweep for superseded wording contradicting owner decisions (old defaults, "proposed 3.13", unresolved-decision phrasing) | Contradictions found and fixed (`PHASE0_OWNER_DECISIONS.md` §4); only the historical v0.2.0 response text remains, marked by an addendum |
| v0.2.0, v0.3.0, v0.3.1 | Scan for control characters and for any mention of the excluded project | None found |
| v0.3.1–v0.3.5 | Cross-reference check and Mermaid parse re-run | 0 problems; 19 diagrams, 0 failures |
| v0.3.1 | Text search for every use of `fill_limit_conservative`, `EX_POST_RANGE` and the 5 % participation rate, to make the estimate wording consistent | All uses updated or consistent |

## 6. Checks not executed

- Any QEQ unit, property, golden, integration, end-to-end, performance or security test (no code exists).
- Independent re-derivation of the proposed golden values.
- Execution of scenarios ES-01 to ES-13, properties VT-P1 to VT-P8, canary BC-21 or the RV §6.1 lifecycle example.
- A primary-source check of HRP.
- Visual rendering of the documents on the target platform (LaTeX and Mermaid rendering were not checked visually; Mermaid was only parsed).
- Python 3.13 dependency-wheel verification.
- Provider, licence, broker or regulatory assessments.
- An independent reviewer pass over v0.3.0.

## 7. Items deferred to later phases

| Item | Phase | Reference |
|---|---|---|
| Wheel verification; tooling; core types and multi-asset readiness tests | P1 | OD-001, FR-PLAT-006 |
| Licence choice | Before publication | OD-018 (licence) |
| Data provider selection; calendar source; base currency; per-dataset availability and revision-risk assessment | P2 | OD-004, OD-013, OD-024, OD-029 |
| Annualisation defaults; adjusted Sortino, downside deviation, tracking error, information ratio | P3 (or P7) | OD-006, OD-028 |
| Mixed-integer constraints; HRP golden re-derivation | P4 | OD-008, OD-027 |
| Cost and participation calibration (literature defaults), valuation calendar, run retention; limit-fill model rename | P5 | OD-010, OD-007, OD-016, OD-031 |
| Stress scenarios (India-specific) | P6 | OD-017 |
| PIT fundamentals; Bayesian optimisation | P7 | OD-009, OD-021 |
| Frontend libraries | P8 | OD-014 |
| Broker and real-time data APIs; cost recalibration from paper fills; tax lots; live-replay storage; quote-driven limit fills in paper trading | P9 | OD-011, OD-010, OD-023, OD-025 |
| Regulatory obligations; hosting; alert channels | P10 | OD-022, OD-012, OD-020 |
| Bonds and commodities; intraday data, including price-level resting-limit modelling | P11 | OD-002, OD-005 |
| Option dividends and American pricing | P12 | OD-015 |
| Multi-user scope | P13 | OD-026 |

## 8. Compliance with the Phase 0 restrictions

- Documentation only. No production code, no trading application, no broker or market-data integration, and no infrastructure were created.
- Phase 1 has not begun.
- No metric formula or ID was changed silently. Every draft correction is logged under OD-030, and v0.3.0 changes no formula.
- The independent QEQ design is preserved; no earlier QEQ or external project artefact was used (OD-019).
- The author did not mark Phase 0 approved. The **owner accepted Phase 0 on 2026-12-19** on the independent reviewer's recommendation for v0.3.4, subject to the historical wording cleanup completed in v0.3.5 (`PHASE0_CLOSEOUT_REPORT.md`). Acceptance does not authorise Phase 1 implementation.
