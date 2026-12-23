# QEQ — Phase 0 Documentation Set

| Field | Value |
|---|---|
| Project | QEQ — Independent Quantitative Research & Trading Platform |
| Phase | 0 — Product Definition & Technical Architecture |
| Document status | **Phase 0 accepted by the owner on 2026-12-19** (v0.3.4 on the independent reviewer's recommendation; wording cleanup completed in v0.3.5). Specifications only — nothing is implemented. Phase 1 (P1-I01 to P1-I16) is merged into `main` (2026-12-21) but not accepted. Phase 2 is planned; its first increment, P2-I01, is in review (2026-12-22) |
| Version | 0.3.10 (2026-12-22): P2-I01 in review. 0.3.9 (2026-12-22): Phase 2 planning approved in principle. 0.3.8 (2026-12-22): Phase 2 planning documents, phase status. 0.3.7 (2026-12-20): contributor guide added to the document list; Phase 1 status. 0.3.6: section-reference abbreviations (§4.1), Phase 1 status. 0.3.5: Phase 0 closeout |
| Date | 2026-12-19 (closeout in v0.3.5; serialised event appends in v0.3.4 (finding 13); plan-freeze ordering fixed in v0.3.3 (finding 12); manifest provenance clarification in v0.3.2; final review finding 11 addressed in v0.3.1; owner decisions recorded in v0.3.0; v0.2.0 review revision and v0.1.0 of 2026-12-18 superseded) |
| Owner / decision-maker | Jaskaran Singh |

## 1. Purpose

This directory is the complete Phase 0 output for QEQ. It defines **what** the platform must do and **how** it will be structured, before any production code exists. Every later phase is built against these documents; changes to them go through the change process in §5.

**Implementation status: nothing described here is implemented.** Every capability in this set is a specification or a plan. Where a document uses "the system does X", read it as "the system shall do X".

## 2. Independence statement

QEQ is designed from first principles using the Phase 0 brief and general, published engineering and quantitative-finance knowledge (textbook formulas and peer-reviewed methods, cited by author and year where relevant). No existing codebase, documentation set, UI, project structure or naming scheme was used as a source or template. Earlier QEQ work is also not treated as a source: the owner decided on 2026-12-19 that no previous QEQ artefact is reused (OD-019).

## 3. Reading order

| # | Document | What it answers |
|---|---|---|
| 1 | [PRD.md](PRD.md) | What are we building, for whom, and what counts as done? |
| 2 | [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md) | How is the system decomposed, and how do the parts interact? |
| 3 | [TECH_STACK.md](TECH_STACK.md) | Which technologies, why, and at what cost? |
| 4 | [REPOSITORY_STRUCTURE.md](REPOSITORY_STRUCTURE.md) | How is the code organised, and which imports are allowed? |
| 5 | [DATA_ARCHITECTURE.md](DATA_ARCHITECTURE.md) | Canonical data model, storage, point-in-time reproducibility |
| 6 | [QUANT_ENGINE_SPEC.md](QUANT_ENGINE_SPEC.md) | The central mathematical specification for every metric |
| 7 | [PORTFOLIO_ENGINE_SPEC.md](PORTFOLIO_ENGINE_SPEC.md) | Allocation methods, constraints, estimation, failure handling |
| 8 | [BACKTESTING_SPEC.md](BACKTESTING_SPEC.md) | Simulation architecture, accounting, bias controls |
| 9 | [RISK_ENGINE_SPEC.md](RISK_ENGINE_SPEC.md) | Risk measures, stress testing, limits and breaches |
| 10 | [RESEARCH_AND_VALIDATION_SPEC.md](RESEARCH_AND_VALIDATION_SPEC.md) | Strategy research, experiment tracking, statistical validation |
| 11 | [EXECUTION_ENGINE_SPEC.md](EXECUTION_ENGINE_SPEC.md) | OMS/EMS, broker adapters, paper and live trading gates |
| 12 | [TESTING_STRATEGY.md](TESTING_STRATEGY.md) | How correctness is demonstrated |
| 13 | [SECURITY_AND_RELIABILITY.md](SECURITY_AND_RELIABILITY.md) | Security, secrets, audit, backup, fault tolerance |
| 14 | [DEVELOPMENT_ROADMAP.md](DEVELOPMENT_ROADMAP.md) | Phases, dependencies, acceptance criteria |
| 15 | [OPEN_DECISIONS.md](OPEN_DECISIONS.md) | What is still undecided, and the working assumptions |
| 16 | [adr/](adr/README.md) | Architecture Decision Records |
| 17 | [PHASE0_REVIEW_CHECKLIST.md](PHASE0_REVIEW_CHECKLIST.md) | Traceability from every Phase 0 requirement to where it is met |
| 18 | [PHASE0_REVIEW_RESPONSE.md](PHASE0_REVIEW_RESPONSE.md) | Each independent-review finding and its resolution (record as of v0.2.0) |
| 19 | [PHASE0_OWNER_DECISIONS.md](PHASE0_OWNER_DECISIONS.md) | Complete record of owner decisions, and which items are permanent guarantees, approved decisions or provisional defaults |
| 20 | [PHASE0_FINAL_STATUS.md](PHASE0_FINAL_STATUS.md) | Final status for the closing independent review: findings, limitations, risks, checks run and not run, deferred items |
| 21 | [PHASE0_FINAL_REVIEW_RESPONSE.md](PHASE0_FINAL_REVIEW_RESPONSE.md) | Final independent review finding 11 (resting limit fills) and its resolution |
| 22 | [PHASE0_CLOSEOUT_REPORT.md](PHASE0_CLOSEOUT_REPORT.md) | Phase 0 acceptance, closeout changes, final inventory and what remains open |
| — | [CONTRIBUTOR_GUIDE.md](CONTRIBUTOR_GUIDE.md) | How to work in the code: errors, logging, correlation IDs, secret redaction (grows with each Phase 1 increment) |
| — | [phase1/](phase1/PHASE1_IMPLEMENTATION_PLAN.md) | Phase 1 planning documents, evidence and [closeout](phase1/PHASE1_CLOSEOUT.md) — merged, not accepted by the owner |
| — | [phase2/](phase2/PHASE2_IMPLEMENTATION_PLAN.md) | Phase 2 (market data) planning documents — approved in principle by the owner (2026-12-22); P2-I01 to P2-I16 in review, see the [review report](phase2/PHASE2_REVIEW_REPORT.md) |

`RESEARCH_AND_VALIDATION_SPEC.md`, `PHASE0_REVIEW_CHECKLIST.md`, `PHASE0_REVIEW_RESPONSE.md`, `PHASE0_OWNER_DECISIONS.md`, `PHASE0_FINAL_STATUS.md`, `PHASE0_FINAL_REVIEW_RESPONSE.md` and `PHASE0_CLOSEOUT_REPORT.md` are additions beyond the fifteen required deliverables: the brief's modules F (Strategy Research) and G (Statistical Validation) needed a home of their own, the checklist exists to make independent review easier, and the review response records how review findings were handled.

## 4. Document conventions

- **Normative words.** "Shall/must" = required. "Should" = expected unless a documented reason exists. "May" = optional.
- **Identifiers.** Requirements: `FR-<AREA>-<NNN>` (functional) and `NFR-<NNN>` (non-functional), defined in `PRD.md`. Metrics: `<metric_id>@<version>`, defined only in `QUANT_ENGINE_SPEC.md`. Open decisions: `OD-<NNN>`. ADRs: `ADR-<NNNN>`. Phases: `P0`–`P13`, defined only in `DEVELOPMENT_ROADMAP.md`.
- **Single source of truth.** A formula, a state machine or a phase definition lives in exactly one document; all others link to it. If two documents disagree, the owning document wins and the other is a defect.
- **Mathematics** uses GitHub-flavoured LaTeX (`$…$`, `$$…$$`). Diagrams use Mermaid.
- **Time.** All stored timestamps are UTC. "Session date" means the exchange-local trading date.
- **Python names** (`qeq.quant`, `MetricResult`) are proposals for Phase 1 and may be refined there; module boundaries are binding.

### 4.1 Section-reference abbreviations

A reference such as `QUANT §6.4` means section 6.4 of the document below. A bare `§n` refers to the document it appears in. Any document can also be named by its file stem (for example `SYSTEM_ARCHITECTURE §5.2`). The documentation checker (`tools/check_docs.py`, TESTING_STRATEGY §9) reads this table and fails on a reference to a section that does not exist.

| Abbreviation | Document |
|---|---|
| `ARCH` | [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md) |
| `BT` | [BACKTESTING_SPEC.md](BACKTESTING_SPEC.md) |
| `DATA` | [DATA_ARCHITECTURE.md](DATA_ARCHITECTURE.md) |
| `EXEC` | [EXECUTION_ENGINE_SPEC.md](EXECUTION_ENGINE_SPEC.md) |
| `PORT` | [PORTFOLIO_ENGINE_SPEC.md](PORTFOLIO_ENGINE_SPEC.md) |
| `QUANT` | [QUANT_ENGINE_SPEC.md](QUANT_ENGINE_SPEC.md) |
| `REPO` | [REPOSITORY_STRUCTURE.md](REPOSITORY_STRUCTURE.md) |
| `RISK` | [RISK_ENGINE_SPEC.md](RISK_ENGINE_SPEC.md) |
| `ROADMAP` | [DEVELOPMENT_ROADMAP.md](DEVELOPMENT_ROADMAP.md) |
| `RV` | [RESEARCH_AND_VALIDATION_SPEC.md](RESEARCH_AND_VALIDATION_SPEC.md) |
| `SEC` | [SECURITY_AND_RELIABILITY.md](SECURITY_AND_RELIABILITY.md) |
| `TECH` | [TECH_STACK.md](TECH_STACK.md) |
| `TESTING` | [TESTING_STRATEGY.md](TESTING_STRATEGY.md) |

## 5. Change process

1. Propose a change as a pull request against `docs/`, with a new or superseding ADR if it alters an architectural decision.
2. Update every document that references the changed item (the consistency check in `TESTING_STRATEGY.md` §9 enforces cross-references mechanically from Phase 1).
3. Independent review, then owner sign-off. The author of a change never marks it accepted.
4. Revised documents carry a version in their header and a change log at the end. Before a definition is first implemented, defects may be corrected under the same ID only through this logged process (QUANT §9, OD-030); after implementation, every definition change is a new version.

## 6. Glossary (short)

| Term | Meaning |
|---|---|
| As-of / point-in-time (PIT) | Data as it was known at a given knowledge time, excluding later corrections |
| Bitemporal | Recording both when a fact was true (valid time) and when it was known (knowledge time) |
| Decision time | The instant at which a strategy is allowed to form a decision; only data with knowledge time ≤ decision time is visible |
| Fill model | The rule set that turns an order plus market data into simulated executions |
| Instrument | A tradable economic object (a share class, a futures contract, an option series, a currency pair) |
| Listing | An instrument's presence on a specific venue under a specific symbol |
| NAV | Net asset value of a portfolio in its base currency |
| Run manifest | The record that pins code version, data snapshot, configuration and seeds for a reproducible run |
| Snapshot | An immutable, content-addressed version of a dataset |
