# QEQ — Phase 2 Acceptance Criteria

| Field | Value |
|---|---|
| Status | **Planning package approved in principle by the owner (2026-12-22)**, and merged by the pull request that carries this version (#17). No criterion has been evaluated |
| Version | 0.3.0 (2026-12-22) |
| Package | 19 increments (P2-I01 to P2-I19) · 25 decisions (P2-D01 to P2-D25) · 25 acceptance criteria (AC-P2-01 to AC-P2-25) · 14 data canaries (DC-01 to DC-14) |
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
| Planning-package consistency and design model (`tests/planning/`) | Planning (PR #17) |
| Data canaries (each from the increment that names it) | P2-I05 onwards |
| Dataset hash comparison across platforms | P2-I07 |
| Restore drill | P2-I19 |

Each runs on both platforms on every pull request and every push to `main` (P1-D09).

### 2.2 Named merge gates

These gates cover what planning could not show. **The pull request of the increment is not merged until its gate is met.** The design model in `tests/planning/` and the in-memory adapters never count as evidence for them. A gate that cannot be met is reported as a blocker; it is not waived, skipped or moved by the implementer.

| Gate | Increment | Not merged until |
|---|---|---|
| NG-1 NSE field semantics | P2-I08 | Each field that the NSE decoder reads, in **both** file formats, has an entry with adjustment basis, unit, session scope and source of the value, citing an official exchange document by reference and date. This covers at least open, high, low, close, last price, previous close, volume and traded value. A field without such a source stays `unspecified`, and the decoder refuses to map it to `bar_daily`. If one of open, high, low, close or volume stays unverified, the NSE decoder is not merged |
| NG-2 Real store: crash and altered file | P2-I07 | DC-08 and DC-09 pass on Windows and Linux with real PostgreSQL and real Parquet files |
| NG-3 Real store: concurrency and interruption | P2-I10 | DC-07 passes with two operating-system processes, and points 1 to 8 of the failure matrix pass, on both platforms with the real store. Point 9 belongs to P2-I17 |
| NG-4 Real store: snapshot proof | P2-I16 | AC-P2-18 passes on both platforms through PostgreSQL and Parquet, including a rebuild from raw files into an empty store and the wrong-and-incomplete control |

## 3. Phase-level acceptance criteria

A criterion passes only when **every** sentence in it holds. Each names an objective check: a test, a command, a committed value or a named record. File names are planned; the increment that creates a test may rename it and then updates this table.

| ID | Passes only when | Requirement | Verified by | Objective check |
|---|---|---|---|---|
| AC-P2-01 | Integration and migration tests pass on Windows and Linux, and both report PostgreSQL major version 17. With no server, the wrong major version, a non-loopback host or a wrong database name, the session exits with an error and zero skipped tests | NFR-010 | P2-I01 | CI logs of both jobs; `tests/integration/test_database_guard.py` |
| AC-P2-02 | The Phase 1 persistence contract suite passes against PostgreSQL with no change to its test functions. SQL `UPDATE`, `DELETE` and `TRUNCATE` as the application role fail on every append-only table | NFR-004 | P2-I01, I03 | `tests/contracts/persistence/`; diff of that folder; `tests/integration/test_append_only.py`, which reads the table list from the catalog |
| AC-P2-03 | Every stored fact has an event time, an `available_at` with class (empty only for `unknown`) and a `recorded_at`. For each row of the backfill table (P2-D04), the three stored values equal the expected ones. Zero backfilled rows are `OBSERVED` | FR-DATA-014 | P2-I02, I03, I04, I05, I10, I11 | `tests/integration/test_three_times.py` (one case per table row); DC-03, DC-06; database not-null and check constraints |
| AC-P2-04 | For the fixture with a reused ticker and a changed ISIN, every lookup returns the listed expected instrument, and an unresolved symbol gives one rejection and zero stored bars. At every distinct `available_at`, no identifier has two owners on one day | FR-DATA-002 | P2-I03, I09 | DC-10; `tests/property/data/test_identifier_history.py` |
| AC-P2-05 | The calendar tests give the expected session, phases, closing method and UTC times for: 2024-03-02 and 2026-02-01 (NSE, BSE); the sessions before, on and after 2026-08-03 and 2026-12-07 (NSE closing method); one half day and both clock changes (US); the US trade date before and after 2026-12-06; one holiday announced late. A day without a rule raises. An old calendar version still returns its old result | FR-DATA-007 | P2-I04 | `tests/integration/test_calendars.py`; `tools/check_calendars.py` reports 0 unexplained differences |
| AC-P2-06 | A changed raw file fails its checksum on reading. For every curated row of the end-to-end fixture, one query returns its raw checksum, mapping version and rule-set version, with zero rows missing any of them | FR-DATA-001 | P2-I06, I10 | `tests/integration/test_raw_store.py`; `tests/e2e/test_lineage.py` |
| AC-P2-07 | Registration of a `bar_daily` dataset fails when any one of open, high, low, close or volume is declared `split`, `split_and_dividend` or `unspecified`, has no entry, or is `raw` without a source. It succeeds when all five are `raw` with a source | FR-DATA-005 | P2-I05, I08 | DC-05: 5 fields × 5 defects, plus the passing case |
| AC-P2-08 | For each rule V01 to V12, the findings equal the defect manifest exactly: none missing, none extra. Accepted plus rejected rows equal input rows. Every accepted value equals its input value after the declared mapping | FR-DATA-003, FR-DATA-004 | P2-I09, I11 | `tests/integration/test_rules.py` against the manifest; `tests/property/test_row_accounting.py` |
| AC-P2-09 | Duplicate row identities are refused within a file, across files, across batches and from two processes at once. With a duplicate planted directly on disk, the reader raises and `verify` exits with an error | FR-DATA-004 | P2-I07, I10 | DC-07; `tests/integration/test_uniqueness.py` |
| AC-P2-10 | Ingesting the same file twice leaves row counts, logical hashes and batch count unchanged. A changed value adds exactly one revision with its cause. A withdrawn bar adds one revision, and the earlier value is still returned at earlier K. A mapping repair of an old vintage does not replace a newer provider correction | FR-DATA-006 | P2-I10, I12 | DC-02; `tests/integration/test_revisions.py` |
| AC-P2-11 | After an interruption at each of the nine points of the failure matrix, a read returns exactly the old or the new state, and re-running gives the same logical hash as an uninterrupted run | NFR-004 | P2-I06, I07, I10, I17 | DC-08; `tests/integration/faults/` (nine cases on each platform) |
| AC-P2-12 | For bars, corporate actions, listings, calendars, universes and FX: zero returned facts have `available_at` after K, and a read is bit-identical after any facts with later `available_at` are added. At least 1 000 generated examples per kind of fact | FR-DATA-006 | P2-I12, I14, I15 | DC-01, DC-06, DC-11; `tests/property/test_point_in_time.py`; comparison with the reference implementation |
| AC-P2-13 | For every registered availability rule and every session of the calendar fixture, `available_at` is not earlier than the documented publication time or the end of the correction window. A dataset without a rule cannot be registered | FR-DATA-014 | P2-I05, I12 | DC-12; `tests/integration/test_availability_rules.py` |
| AC-P2-14 | Every requested cell has exactly one outcome, and each of the seven reasons is produced by at least one test. The static check finds zero calls that fill, interpolate or replace missing prices in `src/qeq/data` and `src/qeq/infra` | FR-DATA-004 | P2-I12 | `tests/property/test_cell_status.py`; `tests/static/test_no_filling.py`, with a planted violation |
| AC-P2-15 | Each method version reproduces all its golden cases exactly before the final rounding to float. Raw rows have the same logical hash before and after. Passing an adjusted panel as raw fails type checking and at run time. Calling without a method fails. Each listed refusal raises its own error. No name, label or schema in `qeq.data` contains "total return" | FR-DATA-005 | P2-I13 | DC-13; `tests/golden/cases/adjustment/`; `tests/typing/`; `tests/static/test_no_total_return_label.py` |
| AC-P2-16 | The synthetic universe contains every instrument of the fixture that was later delisted, on every date before its delisting. Every universe read returns `complete`, `incomplete` or `unknown`. `complete` without evidence is refused. A future end date is hidden at K one microsecond before it is known and visible at that instant | FR-DATA-008 | P2-I12, I14 | DC-11, DC-14; `tests/integration/test_universe.py` |
| AC-P2-17 | Each FX fixing and rate has a source, event time, `available_at` and `recorded_at`. Converting without naming a fixing fails. The static check finds zero currency conversions in bar readers and adjustment | FR-DATA-009 | P2-I15 | `tests/golden/cases/fx/`; `tests/static/test_no_implicit_conversion.py` |
| AC-P2-18 | The snapshot ID of the end-to-end fixture equals one committed value on Windows and Linux; for any row order, file split and batch split; and after rebuilding from raw files and reference data into an empty store. Changing any one input changes it. The control snapshot with wrong prices and a missing year also rebuilds to a stable ID **and** is still labelled `incomplete` and `ASSESSMENT_PENDING`. The report states reproducibility, completeness, checks and approval separately | FR-DATA-013 | P2-I16 | `tests/golden/cases/snapshot/`; `tests/integration/test_snapshot_rebuild.py`; `tests/integration/test_snapshot_labels.py` |
| AC-P2-19 | The owner has ingested at least one real Indian and one real US dataset. For each there is a batch in state `committed`, a quality report with counts, a completeness value equal to the one the software computed, and an assessment with the owner's recorded, versioned approval naming the dataset, coverage and methodology. Opening a dataset for authoritative use raises an error when it is unapproved, when a material change has occurred, or when the approval covers other data | FR-DATA-001, FR-DATA-014 | Owner's run (files from P2-I10; network only if P2-I18 is started) | The owner's evidence pack; register entries; `tests/integration/test_authoritative_gate.py` for the last part |
| AC-P2-20 | Reading 500 listings × 10 years of daily bars at K takes at most 2.0 s: the median of five runs, each in a new process, on both CI runners and on the owner's machine. The machine is named | TESTING §8 | P2-I12, I19 | `benchmarks/pit_read.py` output in the evidence pack |
| AC-P2-21 | Each error class of P2-D22 leads to its stated action. After an interruption at every page, the stored rows equal an uninterrupted run. A search for the planted token in logs, errors, metadata, catalog and evidence finds zero matches | NFR-009 | P2-I17 | `tests/integration/test_fetch.py`; `tests/integration/test_secret_leaks.py` |
| AC-P2-22 | After restoring a backup into an empty environment, `verify` reports zero errors, and every snapshot ID equals its original | NFR-013 | P2-I19 | Restore drill in CI on both platforms |
| AC-P2-23 | A reviewer other than the implementer has answered every item of the scope checklist (section 5) with "yes", naming the reviewed commit | NFR-014 | Reviewer | Signed checklist with commit SHA |
| AC-P2-24 | Every Phase 2 golden case has status `verified`, and its `verified_by` entry names a person or independent method other than the implementer. Zero cases are `proposed` | TESTING §4 | Reviewer | Golden-case loader report |
| AC-P2-25 | The closeout lists every AC-P2 and every FR-DATA requirement of P2 exactly once, each with a link to evidence or marked open. Zero entries are missing, and no open item is described as met | NFR-014 | P2-I19 | `tests/planning/test_phase2_documents.py`, extended to the closeout |

**Who can close them.** AC-P2-19, AC-P2-23 and AC-P2-24 need people other than the implementer, and AC-P2-20 needs a run on the owner's machine. The implementer cannot mark these four met. For all others the implementer supplies evidence, a reviewer checks it, and the owner accepts.

**What they do not show.** All criteria except AC-P2-19 use synthetic data. Passing them shows that the software follows its rules, not that any provider's data are complete or right.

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
- [ ] No market rule applied outside its effective range, and no "current rule" lookup.
- [ ] No output that presents reproducibility as completeness or accuracy, and no "total return" label.
- [ ] No service, queue, scheduler or cloud component.

## Change log

| Version | Change |
|---|---|
| 0.3.0 (2026-12-22) | Named merge gates NG-1 to NG-4 (section 2.2). AC-P2-19 follows P2-D15 as approved. Count of criteria unchanged |
| 0.2.0 (2026-12-22) | Every criterion rewritten with measurable pass conditions and a named check (review condition 8). AC-P2-03 covers all three times, AC-P2-05 effective dates, AC-P2-10 mapping repairs, AC-P2-15 the total-return label, AC-P2-18 the difference between reproducible and correct. AC-P2-20 also needs the owner's machine. Count unchanged |
| 0.1.0 (2026-12-22) | Initial planning version |
