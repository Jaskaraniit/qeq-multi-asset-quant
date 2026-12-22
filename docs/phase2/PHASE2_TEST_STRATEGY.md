# QEQ — Phase 2 Test Strategy

| Field | Value |
|---|---|
| Status | **Awaiting planning review.** No test described here exists or has been run |
| Version | 0.1.0 (2026-12-22) |
| Parent | `TESTING_STRATEGY.md`; this document specialises it for Phase 2 and keeps all of `PHASE1_TEST_STRATEGY.md` in force |
| Related | [Tasks](PHASE2_TASK_BREAKDOWN.md) · [Acceptance criteria](PHASE2_ACCEPTANCE_CRITERIA.md) · [Decisions](PHASE2_ARCHITECTURE_DECISIONS.md) |

## 1. Goals

1. Show that a read at knowledge time K cannot see the future, for every kind of fact.
2. Show that bad data are found and reported, and never changed or dropped silently.
3. Show that storage survives crashes, repeats and concurrency.
4. Show that the same inputs give the same dataset and snapshot on Windows and Linux.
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
- **Coverage.** At least: a split, a reverse split, a bonus issue, cash and special dividends, a same-day split and dividend, a rights issue, a ticker change, a reused ticker, a delisting, a suspension, a half day, a special weekend session, an unscheduled holiday, a provider correction, a withdrawn bar and a missing file.
- **Planted defects.** Defects are listed in a manifest written **before** the rules are run. Tests compare the findings with that manifest in both directions: nothing missed, nothing extra.
- **No provider data.** Files obtained from exchanges or vendors are never committed, even in part. Field names and formats may be described with their public source.

## 5. Data canaries

Each canary is a trap the platform must detect. If the trap goes unnoticed, the test fails. They complement BC-01 to BC-21 (TESTING §6); BC-04, BC-18, BC-19 and BC-20 get their data-layer part here.

| ID | Trap | Required outcome |
|---|---|---|
| DC-01 | Change every fact that becomes available after K | A read at K is bit-identical |
| DC-02 | The provider changes a closing price months later | The old value at earlier K, the new one from its receipt; one recorded revision |
| DC-03 | A 2015 history is ingested today | No row is `OBSERVED` |
| DC-04 | A bar on a day the calendar does not know | Rejected and reported as a possible missing session |
| DC-05 | A provider offers raw prices with split-adjusted volume | Registration refused |
| DC-06 | A split from 2015 is backfilled today | Visible at K after its modelled availability; invisible before |
| DC-07 | Two processes ingest the same file at the same time | One batch, one set of rows |
| DC-08 | The process dies between publishing a file and registering it | The file is invisible; a re-run completes |
| DC-09 | A registered file is altered on disk | The read stops with an integrity error |
| DC-10 | A ticker is reused by another company | Bars go to the right instrument on each date |
| DC-11 | A listing is delisted in 2021 | At K in 2018 its end date is not visible |
| DC-12 | A decision at 16:30 on data published at 20:00 | The bar is `NOT_YET_AVAILABLE` |
| DC-13 | A rights issue lies inside the adjustment range | The derivation stops and names the action |
| DC-14 | A universe built only from today's listings | Reported as `incomplete`, and it differs from the point-in-time universe |

## 6. Properties

| Area | Property |
|---|---|
| Point-in-time | For all fact sets F, additions G with `available_at` > K: read(F ∪ G, K) = read(F, K) |
| Point-in-time | The reader equals a simple exhaustive reference implementation written independently in the tests |
| Snapshots | For all later additions, reads from an existing snapshot do not change |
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
| 0.1.0 (2026-12-22) | Initial planning version |
