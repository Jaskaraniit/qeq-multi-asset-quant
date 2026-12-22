# QEQ — Phase 2 Test Strategy

| Field | Value |
|---|---|
| Status | **Planning package approved in principle by the owner (2026-12-22)**, and merged by the pull request that carries this version (#17). Of the product tests described here, those of the increments on open pull requests exist (in review, not accepted) |
| Version | 0.3.1 (2026-12-22) |
| Package | 19 increments (P2-I01 to P2-I19) · 25 decisions (P2-D01 to P2-D25) · 25 acceptance criteria (AC-P2-01 to AC-P2-25) · 14 data canaries (DC-01 to DC-14) |
| Parent | `TESTING_STRATEGY.md`; this document specialises it for Phase 2 and keeps all of `PHASE1_TEST_STRATEGY.md` in force |
| Related | [Tasks](PHASE2_TASK_BREAKDOWN.md) · [Acceptance criteria](PHASE2_ACCEPTANCE_CRITERIA.md) · [Decisions](PHASE2_ARCHITECTURE_DECISIONS.md) |

## 1. Goals

1. Show that a read at knowledge time K cannot see the future, for every kind of fact.
2. Show that bad data are found and reported, and never changed or dropped silently.
3. Show that storage survives crashes, repeats and concurrency.
4. Show that the same inputs give the same dataset and snapshot on Windows and Linux, and never present that as proof that the data are complete or right.
5. Show that no secret and no provider data reach the repository, logs or evidence.

## 2. Test levels

| Level | Phase 2 use | Location | Runs |
|---|---|---|---|
| Unit | Records, mappings, rules, factors, retry policy | `tests/unit/` | Both platforms, every pull request |
| Property | Point-in-time laws, exact conversion, round-trips, row accounting | `tests/property/` | Same |
| Golden | Adjustment, manifests, logical hashes, conversions | `tests/golden/cases/` | Same |
| Persistence contract | In-memory and PostgreSQL adapters, one suite | `tests/contracts/persistence/` | Same |
| Provider contract | Every adapter, one suite | `tests/contracts/providers/` | Same |
| Integration | PostgreSQL, file stores, pipeline, fake HTTP server | `tests/integration/` | Same |
| Migration | Every revision | `tests/integration/migrations/` | Same |
| Fault injection | Crash points, disk errors, connection loss | `tests/integration/faults/` | Same |
| Planning | Consistency of the five planning documents; design model of the rules | `tests/planning/` | Same |
| Data canaries | Deliberate traps (section 5) | `tests/data_canaries/` | Same |
| Static | Architecture rules | `tests/static/`, `tools/` | Same |
| End to end | File to adjusted series from a snapshot | `tests/e2e/` | Same |
| Benchmark | Point-in-time read, hashing, ingestion | `benchmarks/` | Evidence session |

TESTING §3 places Windows integration tests in a nightly run. P1-D09 is stricter and newer, so they run on every pull request (P2-D08).

## 3. Determinism and isolation

- The Phase 1 controls stay: injected clock, IDs and randomness; derandomised Hypothesis in CI; no network in tests.
- **Database.** Each test module gets its own database, created from a migrated template. Tests refuse to start unless the host is loopback and the name ends in `_test`.
- **Socket guard.** `pytest-socket` blocks Python sockets, but the PostgreSQL driver opens its own through a C library and bypasses that guard. The loopback check on the URL is therefore tested separately. The fake HTTP provider runs in process, without a socket.
- **Files.** Every test uses its own temporary data root. Tests never read `QEQ_DATA_ROOT` from the environment.
- **Row order.** Results are compared only after ordering by key. A test runs reads with files registered in different orders.
- **Time zones.** The database session, the operating system and the exchange zones are set to different values in a dedicated test, so an accidental local time fails.

## 4. Test data

- **Synthetic only.** A generator in `tests/fixtures/market_data/` builds two invented markets with invented companies. It is seeded and produces the same bytes on both platforms.
- **Coverage.** At least: a split, a reverse split, a bonus issue, cash and special dividends, a same-day split and dividend, a rights issue, a ticker change, a reused ticker, a delisting, a suspension, a half day, a special weekend session, an unscheduled holiday, a provider correction, a repaired mapping, a withdrawn bar, a missing file, and a change of closing rule and trading hours.
- **Planted defects.** Defects are listed in a manifest written **before** the rules are run. Tests compare the findings with that manifest in both directions: nothing missed, nothing extra.
- **No provider data.** Files obtained from exchanges or vendors are never committed, even in part. Field names and formats may be described with their public source.

## 5. Data canaries

Each canary is a data trap that the platform must detect. The test fails if any part of the expected outcome is missing. They complement BC-01 to BC-21 (TESTING §6); BC-04, BC-18, BC-19 and BC-20 get their data-layer part here.

| ID | Trap | Test set-up | Expected outcome | Test in `tests/data_canaries/` | Increment | Design model |
|---|---|---|---|---|---|---|
| DC-01 | Facts that become public after K are added or changed | Generate bars, actions, listings, sessions, memberships and fixings; read at K; add facts with `available_at` > K; read again | Both reads are bit-identical, including every status | `test_dc_01_later_facts.py` | P2-I12 | Yes |
| DC-02 | The provider changes a closing price months later | Close 101.50 seen on 2026-03-03, changed to 101.05 in a download on 2026-07-01 | 101.50 for K before 2026-07-01, 101.05 from the receipt on; one new revision, cause `provider_correction`; `session_date` unchanged | `test_dc_02_provider_correction.py` | P2-I10 | Yes |
| DC-03 | A 2015 history is ingested today | Import a 2015 file with a clock set to 2026 | 0 rows `OBSERVED`; all `MODELLED`; `recorded_at` in 2026 | `test_dc_03_backfill_class.py` | P2-I10 | Yes |
| DC-04 | A bar on a day the calendar does not know | Bars of several listings on Saturday 2024-03-02, with that session removed from the calendar | 0 bars stored for that day; every row rejected by V04; exactly one *possible missing session* entry | `test_dc_04_unknown_session.py` | P2-I09 | Yes |
| DC-05 | A provider offers raw prices with split-adjusted volume | Declare open, high, low and close `raw`, volume `split`; then repeat for each field and each defect of AC-P2-07 | Registration fails and names the field; no dataset is created | `test_dc_05_adjusted_volume.py` | P2-I05 | Yes |
| DC-06 | A split from 2015 is backfilled today | Announced 2015-05-20, ex-date 2015-06-10, recorded 2026-12-22 | Invisible one microsecond before its `available_at`, visible from that instant; an older snapshot does not contain it | `test_dc_06_backfilled_split.py` | P2-I12 | Yes |
| DC-07 | Two processes ingest the same file at the same time | Two operating-system processes released by a barrier, 20 repetitions | 1 committed batch, 1 set of rows; the other process reports "already ingested" or retries to that result | `test_dc_07_concurrent_ingest.py` | P2-I10 | No |
| DC-08 | The process dies between publishing a file and registering it | Kill the process at step 6 of the failure matrix | A read returns the old state; `recover` lists 1 unregistered file; a re-run gives the uninterrupted logical hash | `test_dc_08_crash_before_register.py` | P2-I07 | No |
| DC-09 | A registered file is altered on disk | Flip one byte; separately, delete the file | The read raises an integrity error that names the file; no partial result; `verify` exits with an error | `test_dc_09_altered_file.py` | P2-I07 | No |
| DC-10 | A ticker is reused by another company | "ABC" is company A until 2021-06-30 and company B from 2022-01-03 | Bars go to A, to B, and are rejected on dates between; at no K do both own the ticker on one day | `test_dc_10_reused_ticker.py` | P2-I09 | Yes |
| DC-11 | A listing is delisted in 2021 | End date 2021-07-01, announced 2021-05-14, all loaded today | At K in 2018 the end date is empty and the listing looks active; from 2021-05-14 it is visible | `test_dc_11_future_delisting.py` | P2-I12 | Yes |
| DC-12 | A decision at 16:30 on data published at 20:00 New York time | One winter and one summer session, so the UTC offset differs | `NOT_YET_AVAILABLE` at 16:30, with or without a stored value; the bar at 20:00 | `test_dc_12_early_decision.py` | P2-I12 | Yes |
| DC-13 | A rights issue lies inside the adjustment range | Same series with the rights issue inside, then outside, the range | Inside: error naming the action, no series returned. Outside: normal result | `test_dc_13_rights_issue.py` | P2-I13 | Yes |
| DC-14 | A universe is built only from today's listings | Company C traded in 2018 and was delisted in 2021 | The 2018 universe contains C; the list built from today's listings is `incomplete`, and the difference is exactly {C} | `test_dc_14_survivor_universe.py` | P2-I14 | Yes |

**Design model.** Eleven canaries already run as design-level tests in `tests/planning/test_phase2_design_model.py`, on both CI platforms. They test the *rules* with a small model, not the product, and never count for the merge gates NG-1 to NG-4 (`PHASE2_ACCEPTANCE_CRITERIA.md` §2.2). DC-07, DC-08 and DC-09 concern concurrency, crashes and files, which a model cannot show; they need the real store. All fourteen product tests are still to be written, in the increments named.

**Each canary must be able to fail.** Its test is first run against a deliberately wrong variant (for example, a reader that filters by `recorded_at`), and the evidence note records that the variant was caught.

## 6. Properties

| Area | Property |
|---|---|
| Point-in-time | For all fact sets F, additions G with `available_at` > K: read(F ∪ G, K) = read(F, K) |
| Point-in-time | Visibility never depends on `recorded_at`: changing only `recorded_at` changes no read from a given set of facts |
| Revisions | The reader returns the visible revision with the latest `available_at`, then the highest revision; repairing an old vintage never hides a newer one |
| Point-in-time | The reader equals a simple exhaustive reference implementation written independently in the tests |
| Snapshots | For all later additions, reads from an existing snapshot do not change |
| Snapshots | The ID is the same for every permutation of rows and every split into files and batches |
| Market rules | For every day, the rule used has an effective range that contains the day; adding a rule from a later date changes no earlier session |
| Adjustment | Raw rows have the same logical hash before and after any adjustment |
| Rows | Rows in = accepted + rejected, for any generated file |
| Idempotency | Ingesting any sequence twice equals ingesting it once |
| Decimals | Write then read returns equal values; a value that does not fit raises |
| Float boundary | Columnar conversion equals `float(Decimal)` bit for bit |
| Adjustment | Factors do not depend on input order; across an ex-date the adjusted price ratio equals P_e/(P_{e−1} − D) for a dividend and P_e·n/(P_{e−1}·d) for a split. The ratio is **not** compared with the total return, which differs (P2-D17) |
| Calendars | `sessions(a, c)` = `sessions(a, b)` + `sessions(b + 1 day, c)`; open < close; consecutive sessions do not overlap |
| Validity ranges | At most one instrument per identifier, venue and date |
| Status | Every requested cell has exactly one outcome |

## 7. Database and migration tests

- Upgrade from empty to the latest revision, and from each earlier revision with seeded rows.
- After upgrading, the database matches the declared metadata, so no manual change is hidden.
- Released migrations are immutable: a stored hash of each merged migration file is compared in CI.
- Constraint tests write through SQL directly, because an adapter may hide a missing constraint.
- Permission tests connect as the application role.
- Down-migrations are not provided (forward-only, SEC §9). The recovery path is a restore, which the drill tests.
- Failure tests: connection lost before and during commit; serialisation failure; statement timeout; pool exhausted.

## 8. Failure and recovery matrix

The pipeline is interrupted after each step below. After a restart, the checks are the same: only complete data are visible, `verify` reports no error, and re-running gives the same logical hash as an uninterrupted run.

1. Raw bytes partly written
2. Raw file complete, not yet in the catalog
3. Batch landed, not decoded
4. Validation finished, nothing stored
5. Curated file in staging
6. Curated file published, not registered
7. Registration transaction started, not committed
8. Committed, response lost
9. Between two pages of a network fetch

## 9. Security tests

- A token assembled at run time is planted in settings. Logs, error text, raw metadata, catalog rows, evidence files and command output are searched for it.
- Path traversal, reserved names, oversized and nested archives, and spreadsheet formula text in CSV cells (kept as data, never evaluated).
- SQL parameters are always bound. A static check forbids building SQL from strings outside migrations.
- Redirects to other hosts, plain HTTP and disabled TLS verification are refused.
- `pip-audit`, gitleaks and the locked install continue to cover all new packages.

## 10. Golden cases

- Format and rules are those of P1-D10. Expected values come from hand calculation with the working shown, never from the code.
- New areas: `adjustment`, `fx`, `snapshot`, `calendar`.
- Every case starts as `proposed`. Only an independent person or method can make it `verified`. Phase 1's cases are still `proposed`, and Phase 2 does not change that.
- Comparing with a library or a vendor's adjusted series is a cross-check. A difference is investigated against the specification, never resolved by copying.

## 11. Evidence

Each increment adds `docs/phase2/evidence/I<nn>-evidence.md` with:
- the commit, CI run links for both platforms, and test counts per level;
- skipped tests with reasons;
- coverage per module, benchmark figures with the machine named, and session durations;
- what was **not** tested.

The `evidence` session gains the database version, migration revision, canary table, dataset hashes and benchmark results. Reports separate local runs, CI runs and the owner's runs.

## 12. Exit conditions

- Every criterion in `PHASE2_ACCEPTANCE_CRITERIA.md` §3 has evidence or is listed as open.
- All canaries and the whole failure matrix pass on both platforms.
- There is no unexplained skip or expected failure.
- The closeout names what synthetic data cannot show.

## Change log

| Version | Change |
|---|---|
| 0.3.1 (2026-12-22) | Status: P2-I01 in review. No other change |
| 0.3.0 (2026-12-22) | Merge gates referenced; the design model does not count towards them. Canaries unchanged |
| 0.2.0 (2026-12-22) | Canaries now give set-up, exact expected outcome, test file and increment (review condition 8). Properties added for the three times, vintage selection, effective dates, raw immutability and batch-independent snapshot IDs. Planning tests described |
| 0.1.0 (2026-12-22) | Initial planning version |
