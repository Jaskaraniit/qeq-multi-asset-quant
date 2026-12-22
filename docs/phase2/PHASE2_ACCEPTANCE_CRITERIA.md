# QEQ — Phase 2 Acceptance Criteria

| Field | Value |
|---|---|
| Status | **Awaiting planning review.** No criterion has been evaluated |
| Version | 0.1.0 (2026-12-22) |
| Related | [Plan](PHASE2_IMPLEMENTATION_PLAN.md) · [Tasks](PHASE2_TASK_BREAKDOWN.md) · [Test strategy](PHASE2_TEST_STRATEGY.md) · [Decisions](PHASE2_ARCHITECTURE_DECISIONS.md) · `TESTING_STRATEGY.md` §12–§13 |

## 1. Principles

- A criterion is met only by evidence that was actually produced. A planned test is not evidence.
- The implementer prepares evidence, a reviewer checks it, and **the owner accepts**. The implementer never records acceptance, and never calls its own check an independent review.
- Results on synthetic data are reported as such. They show that the software behaves as specified, not that any provider's data are right.
- Phase 2 cannot be accepted before Phase 1 is accepted (P2-D01).

## 2. General increment gate

| ID | Criterion | Evidence |
|---|---|---|
| IG2-1 | The increment is within the authorised sequence, and its decisions are recorded with the right label (approved or delegated) | Register entries |
| IG2-2 | CI passes on Windows and Linux on the pull request's final commit, with every gate introduced so far. No gate is removed, skipped, weakened or allowed to fail | CI run links; workflow diff |
| IG2-3 | Tests named in the task breakdown exist and ran. Counts and any skip, with its reason, are reported per platform | JUnit summaries |
| IG2-4 | Coverage floors met (section 4) | Coverage report |
| IG2-5 | No behaviour from later phases (section 5) | Scope checklist |
| IG2-6 | New dependencies have a reason, a licence and a Windows and Linux wheel check; `uv.lock` changes only for them | Dependency table |
| IG2-7 | Specification changes listed in `PHASE2_ARCHITECTURE_DECISIONS.md` §4 for this increment are made in the same pull request | Diff |
| IG2-8 | Review comments are resolved before merging, and the merge is authorised by the owner | Pull request |
| IG2-9 | The owner's local Windows run, when the owner produces it, uses the same commit. Its absence is reported as open | Owner's evidence pack |

### 2.1 Quality gates

All fifteen Nox sessions of Phase 1 and the gitleaks scan remain mandatory. Phase 2 adds:

| Gate | Introduced by |
|---|---|
| Integration tests against PostgreSQL 17 | P2-I01 |
| Migration tests: empty database, seeded database, no schema drift | P2-I01 |
| Third-party import contracts | P2-I01 |
| Persistence contract suite against PostgreSQL | P2-I03 |
| Calendar cross-check with explained differences | P2-I04 |
| FLOAT-BOUNDARY for PyArrow casts | P2-I07 |
| Provider contract suite | P2-I08 |
| Data canaries (each from the increment that names it) | P2-I05 onwards |
| Dataset hash comparison across platforms | P2-I07 |
| Restore drill | P2-I19 |

Each runs on both platforms on every pull request and every push to `main` (P1-D09).

## 3. Phase-level acceptance criteria

| ID | Criterion | Requirement | Verified by |
|---|---|---|---|
| AC-P2-01 | The same PostgreSQL major version passes integration and migration tests on Windows and Linux; a missing or wrong server fails the gate | NFR-010 | P2-I01 |
| AC-P2-02 | The unmodified Phase 1 persistence contract suite passes against PostgreSQL; append-only tables refuse update, delete and truncate below the adapter | NFR-004 | P2-I01, I03 |
| AC-P2-03 | Every stored fact carries `available_at` with a class, and `recorded_at`; no historical backfill is `OBSERVED` | FR-DATA-014 | P2-I02, I05, I10 |
| AC-P2-04 | Symbols resolve as of a date; reused tickers and changed ISINs give the right instrument; an unresolved symbol is rejected, never guessed | FR-DATA-002 | P2-I03, I09 |
| AC-P2-05 | Calendars for NSE, BSE and the US venues are versioned and sourced; special sessions, half days, late holidays, both 2026 NSE closing changes and the US overnight trade date are covered by tests | FR-DATA-007 | P2-I04 |
| AC-P2-06 | Raw files are unchanged and re-checked on reading; every curated row leads to a raw checksum, a mapping version and a rule-set version | FR-DATA-001 | P2-I06, I10 |
| AC-P2-07 | A field that is not declared raw cannot enter `bar_daily` | FR-DATA-005 | P2-I05, I08 |
| AC-P2-08 | Each rule V01 to V12 finds its seeded defects and stays silent on clean twins; accepted plus rejected rows equal input rows; no rule changes a value | FR-DATA-003, FR-DATA-004 | P2-I09, I11 |
| AC-P2-09 | No duplicate row identity can be registered, including under concurrent ingestion; if one is planted, the reader and the integrity check both stop | FR-DATA-004 | P2-I07, I10 |
| AC-P2-10 | Re-ingesting a file changes nothing; a changed provider value becomes a new revision with a recorded cause; a withdrawn bar stays in history | FR-DATA-006 | P2-I10 |
| AC-P2-11 | After a crash at any step, the store holds either the old or the new complete state, and a re-run finishes the work | NFR-004 | P2-I07, I10 |
| AC-P2-12 | No read at K returns a fact with `available_at` after K; later facts never change an earlier read; this holds for bars, corporate actions, listings, calendars, universes and FX | FR-DATA-006 | P2-I12, I14, I15 |
| AC-P2-13 | Modelled availability is never earlier than the provider's documented publication and correction window | FR-DATA-014 | P2-I05, I12 |
| AC-P2-14 | Every requested cell is a bar or exactly one stated reason; nothing in `src/qeq` fills, interpolates or zeroes prices | FR-DATA-004 | P2-I12 |
| AC-P2-15 | Adjusted series match hand-worked cases, use only actions known at K, name their method and cannot be passed as raw prices; unsupported actions stop the derivation | FR-DATA-005 | P2-I13 |
| AC-P2-16 | Universes include instruments that were later delisted; completeness is stated for every read; future delisting is not visible before it is known | FR-DATA-008 | P2-I12, I14 |
| AC-P2-17 | FX and rate series carry source, fixing time and availability; no reader converts currency; conversions name their fixing | FR-DATA-009 | P2-I15 |
| AC-P2-18 | A snapshot ID is identical on Windows and Linux and after a rebuild from raw files and reference data; it changes when any input changes | FR-DATA-013 | P2-I16 |
| AC-P2-19 | At least one real Indian and one real US dataset, chosen and assessed by the owner, have been ingested **by the owner**, with a quality report and an honest completeness label | FR-DATA-001, FR-DATA-014 | Owner's run (files from P2-I10; network only if P2-I18 is started) |
| AC-P2-20 | Reading 500 listings × 10 years of daily bars at K takes at most 2 s on the CI runner and on the owner's machine | TESTING §8 | P2-I12, I19 |
| AC-P2-21 | Network fetching classifies every error, resumes after interruption without loss or duplicates, and never exposes a secret | NFR-009 | P2-I17 |
| AC-P2-22 | A backup restored into an empty environment reproduces the snapshot IDs | NFR-013 | P2-I19 |
| AC-P2-23 | No later-phase behaviour (section 5) | NFR-014 | Reviewer checklist |
| AC-P2-24 | All Phase 2 golden cases are `verified` by someone other than the implementer or by an independent method | TESTING §4 | Reviewer |
| AC-P2-25 | The closeout traces every criterion and FR-DATA requirement to evidence, and lists limitations and open items | NFR-014 | P2-I19 |

AC-P2-19, AC-P2-23 and AC-P2-24 need people other than the implementer. The implementer cannot mark them met.

## 4. Coverage floors

| Modules | Line | Branch |
|---|---|---|
| `qeq.data.pit`, `qeq.data.corporate_actions`, `qeq.data.validate`, `qeq.data.ingest`, `qeq.data.calendars` | ≥ 95 % | ≥ 90 % |
| `qeq.data.model`, `qeq.data.providers`, `qeq.data.universe`, `qeq.data.fx` | ≥ 90 % | ≥ 80 % |
| `qeq.infra.*`, `qeq.app.market_data`, `qeq.cli`, `tools/` | ≥ 85 % | ≥ 75 % |

Phase 1 floors stay. A floor is not a goal: a module without its property, golden or fault tests is not accepted whatever its coverage.

## 5. Scope checklist for reviewers

- [ ] No metric, estimator, optimiser, ledger, valuation, backtest, strategy, order or broker code.
- [ ] No futures, options, FX-instrument, digital-asset, intraday, trade or quote ingestion.
- [ ] No file, network or database access outside `qeq.infra`, `tools/` and `migrations/`.
- [ ] No read of market or reference data for decisions except through `PitReader`.
- [ ] No default for knowledge time, adjustment method, currency or missing-data policy.
- [ ] No filling, clipping, swapping or rounding of provider values outside a declared, recorded mapping.
- [ ] No float in stored prices, volumes, dividends or rates.
- [ ] No provider data, key or account detail in the repository, logs or evidence.
- [ ] No assessment marked approved without the owner's recorded decision.
- [ ] No service, queue, scheduler or cloud component.

## Change log

| Version | Change |
|---|---|
| 0.1.0 (2026-12-22) | Initial planning version |
