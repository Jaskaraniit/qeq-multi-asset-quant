# QEQ — Phase 2 review report (P2-I01 to P2-I16)

| Field | Value |
|---|---|
| Status | **For joint review. Phase 2 is not accepted, and nothing is merged.** Written by the implementer; no independent review has taken place |
| Version | 0.1.0 (2026-12-23) |
| Compared | `main` at `24f567cd56745698b05410482faf57b107d7a829` with `phase-2/p2-i16-snapshots` at `3ca0ca6fc4d510efb743d74eb6497ee22008b5cf` |
| Related | `PHASE2_ACCEPTANCE_CRITERIA.md`, `PHASE2_TASK_BREAKDOWN.md`, `PHASE2_ARCHITECTURE_DECISIONS.md`, `PHASE2_REVIEW_FILES.md`, `evidence/` |

## Summary

- **P2-I01 to P2-I16 are implemented**, each in its own open pull request, except for the NSE file decoder of P2-I08. That decoder is blocked by merge gate NG-1.
- **The plan has 19 increments.** P2-I17 (network framework), P2-I18 (first network source, conditional) and P2-I19 (commands, integrity checks, restore drill, closeout) are not started. Phase 2 can therefore not be complete, whatever the review says.
- **Of 25 acceptance criteria, 17 pass in CI on both platforms, 5 fail or are incomplete, and 3 need you or a reviewer.** Section 6 lists them.
- **No provider or dataset is approved.** All data in tests are synthetic. Opening data for authoritative use raises an error without your recorded approval.
- **Phase 1 is not accepted either**, and Phase 2 cannot be accepted before it (P2-D01).

## 1. Increments

| Increment | What it adds | Differs from the plan or is open |
|---|---|---|
| P2-I01 | PostgreSQL 17 on both CI systems, migrations, database rights, append-only protection, test-database guard | Configuration schema version 2 needs your approval |
| P2-I02 | Three times for every fact: event, public, recorded. Corporate-action schema version 2 | – |
| P2-I03 | Instruments, listings, identifiers, provider codes and contract terms with history, in memory and on PostgreSQL | Two tables have no foreign key, because the Phase 1 contract stores in that order |
| P2-I04 | Calendars with session phases, closing-price rules and trading groups | Most calendar years have no official document. "Every irregular session cites a document" is **not met** |
| P2-I05 | Dataset declarations per field, availability rules, assessments, owner decisions | The status is worked out, never stored |
| P2-I06 | Raw files, stored once and never changed; batches and their events | Named by checksum, not by date and batch |
| P2-I07 | Bars as exact decimals in Parquet, registered in PostgreSQL; `qeq data verify` | – |
| P2-I08 | Provider interface; CSV, Parquet and zip import with a declared mapping | **NSE decoder missing: NG-1 not met** |
| P2-I09 | Rules N01, N02 and V01 to V05; reports, rejected rows, threshold | – |
| P2-I10 | Ingestion, corrections, withdrawals, lineage; `qeq data ingest` | A race found by DC-07 was fixed before review |
| P2-I11 | Corporate actions with history, exact factors, rules V06 to V12, quality report | Price bands must come from the caller |
| P2-I12 | Reading as known at K, with a reason for every empty cell | Speed limit missed on Windows in the last three runs |
| P2-I13 | Three named adjustment methods | Rights issues, spin-offs, mergers and returns of capital stop the calculation |
| P2-I14 | Universes and their completeness | Members are listings, not instruments |
| P2-I15 | FX fixings, rate series, explicit conversion | – |
| P2-I16 | Snapshots, rebuild from raw files, gate for authoritative use | New ADR-0021, status *Proposed* |

`PHASE2_TASK_BREAKDOWN.md`, "Implementation notes", has every difference. `evidence/` has one file for each increment.

## 2. Branches and pull requests

Each branch starts from the one before. All pull requests are open and none is merged. `main` is unchanged at `24f567cd56745698b05410482faf57b107d7a829`.

| Increment | Branch | Base branch | Head commit | PR | Commits | Files, lines |
|---|---|---|---|---|---|---|
| P2-I01 | `phase-2/p2-i01-postgres-platform` | `main` | `298158d8e283eecc5681ed4b8d7409d3f8229eae` | #18 | 6 | 58, +3,329 −93 |
| P2-I02 | `phase-2/p2-i02-three-times` | `phase-2/p2-i01-postgres-platform` | `ba36a863ecb1da7077731e3db47c04cb821e3621` | #19 | 1 | 24, +912 −75 |
| P2-I03 | `phase-2/p2-i03-reference-data` | `phase-2/p2-i02-three-times` | `07276a0a31502544951384404d3054c14da4faec` | #20 | 2 | 37, +2,644 −286 |
| P2-I04 | `phase-2/p2-i04-calendars` | `phase-2/p2-i03-reference-data` | `8a5da047f230e9f84ab4e870257bcc5543a3ab5e` | #21 | 3 | 46, +6,254 −28 |
| P2-I05 | `phase-2/p2-i05-dataset-declarations` | `phase-2/p2-i04-calendars` | `9b25c95da81890b6381dc0d442b09fcf8dec88b9` | #22 | 1 | 35, +2,389 −14 |
| P2-I06 | `phase-2/p2-i06-raw-store` | `phase-2/p2-i05-dataset-declarations` | `3f61d847111408cd2bdd0f50f799dbf8935abeda` | #23 | 1 | 32, +1,404 −13 |
| P2-I07 | `phase-2/p2-i07-curated-store` | `phase-2/p2-i06-raw-store` | `c2ba800e4b16d53540988aa48617bc3374c2334d` | #24 | 1 | 43, +2,119 −62 |
| P2-I08 | `phase-2/p2-i08-providers` | `phase-2/p2-i07-curated-store` | `27dc6374071c05ffc4b46d31572aa96d7063e51e` | #25 | 1 | 23, +1,137 −19 |
| P2-I09 | `phase-2/p2-i09-validation` | `phase-2/p2-i08-providers` | `77680beed2d9ebad7b6a4a7dadb491185399fc74` | #27 | 1 | 32, +1,959 −12 |
| P2-I10 | `phase-2/p2-i10-ingestion` | `phase-2/p2-i09-validation` | `d08bc79ae1fb8da86185c4d54e6366cb31fcce5f` | #28 | 4 | 43, +2,818 −51 |
| P2-I11 | `phase-2/p2-i11-corporate-actions` | `phase-2/p2-i10-ingestion` | `5bb28bdf4a16b2bfcafbe04a0c36cb81d3567779` | #29 | 4 | 39, +2,845 −160 |
| P2-I12 | `phase-2/p2-i12-point-in-time` | `phase-2/p2-i11-corporate-actions` | `0b05715ddbd4e09e12aca342e2af85486bb293cc` | #30 | 1 | 31, +2,188 −75 |
| P2-I13 | `phase-2/p2-i13-adjustment` | `phase-2/p2-i12-point-in-time` | `38a65980d30b19a7d2345680f77acbc630ca233b` | #31 | 1 | 30, +1,725 −12 |
| P2-I14 | `phase-2/p2-i14-universes` | `phase-2/p2-i13-adjustment` | `4aa8f0bad6b179b5b9847f477155187c98baaf7d` | #32 | 1 | 33, +1,846 −17 |
| P2-I15 | `phase-2/p2-i15-fx-rates` | `phase-2/p2-i14-universes` | `1c57f6dd62985fc1057365c1ecd26324e3999759` | #33 | 1 | 42, +2,235 −177 |
| P2-I16 | `phase-2/p2-i16-snapshots` | `phase-2/p2-i15-fx-rates` | `3ca0ca6fc4d510efb743d74eb6497ee22008b5cf` | #34 | 3 | 52, +4,410 −105 |

The blocked NSE decoder is draft pull request #26 (`blocked/ng-1-nse-decoder`, head `349fb15a3bc12687089a39e3cc57247da8d2d1b0`, base `phase-2/p2-i08-providers`). It is outside the chain. This report is on `phase-2/review-report`, based on P2-I16.

All commits have your configured identity. History was not rewritten, and no branch was force-pushed. Fixes to a lower branch were merged forward, which gives three merge commits.

## 3. Changed files

379 files changed, 39502 insertions(+), 487 deletions(-). `PHASE2_REVIEW_FILES.md` lists every file with the increments that touched it.

**New packages.** `uv.lock` gained these; no version that was locked before changed.

| Use | Packages (licence from the package metadata) |
|---|---|
| Run time | sqlalchemy 2.1.10, alembic 1.20.1 and its mako 1.4.3 (MIT); markupsafe 3.0.4 (BSD-3-Clause); psycopg and psycopg-binary 3.3.10 (LGPL-3.0-only); pyarrow 27.0.0 (Apache-2.0) |
| Development only | exchange-calendars 4.13.4 (Apache-2.0), which brings pandas 3.1.2, python-dateutil 4.0.0 and toolz 1.2.0 (BSD-3-Clause), and korean-lunar-calendar 0.4.0 and pyluach 2.3.0 (MIT) |

The I04 and I07 evidence does not list these licences, although gate IG2-6 asks for it; this table closes that gap. Wheels for both systems are shown by every CI run, which installs from the lock file.

## 4. CI evidence

Each run is that of the branch's final commit. "a + b + c" means tests without a database, tests on PostgreSQL, and migration tests. Both systems always ran the same number of tests. None failed, was skipped or was marked as an expected failure.

| Increment | Run | Linux | Windows |
|---|---|---|---|
| P2-I01 | [51141443771](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/51141443771) | 1,729 + 90 + 19 (4 min) | 1,729 + 90 + 19 (10 min) |
| P2-I02 | [51170376245](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/51170376245) | 1,761 + 90 + 19 (4 min) | 1,761 + 90 + 19 (7 min) |
| P2-I03 | [51178268871](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/51178268871) | 1,793 + 133 + 19 (6 min) | 1,793 + 133 + 19 (11 min) |
| P2-I04 | [51184504823](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/51184504823) | 1,851 + 160 + 19 (13 min) | 1,851 + 160 + 19 (23 min) |
| P2-I05 | [51184801135](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/51184801135) | 1,944 + 169 + 19 (14 min) | 1,944 + 169 + 19 (23 min) |
| P2-I06 | [51186782883](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/51186782883) | 1,964 + 214 + 19 (9 min) | 1,964 + 214 + 19 (23 min) |
| P2-I07 | [51190041519](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/51190041519) | 2,017 + 238 + 19 (15 min) | 2,017 + 238 + 19 (23 min) |
| P2-I08 | [51192062781](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/51192062781) | 2,098 + 238 + 19 (11 min) | 2,098 + 238 + 19 (14 min) |
| P2-I09 | [51194640567](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/51194640567) | 2,123 + 253 + 19 (17 min) | 2,123 + 253 + 19 (28 min) |
| P2-I10 | [51211896139](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/51211896139) | 2,154 + 308 + 19 (16 min) | 2,154 + 308 + 19 (31 min) |
| P2-I11 | [51211904444](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/51211904444) | 2,169 + 356 + 19 (21 min) | 2,169 + 356 + 19 (33 min) |
| P2-I12 | [51212431060](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/51212431060) | 2,270 + 363 + 19 (31 min) | 2,270 + 363 + 19 (43 min) |
| P2-I13 | [51213708235](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/51213708235) | 2,366 + 368 + 19 (24 min) | 2,366 + 368 + 19 (42 min) |
| P2-I14 | [51215296670](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/51215296670) | 2,384 + 425 + 19 (23 min) | 2,384 + 425 + 19 (62 min) |
| P2-I15 | [51219690438](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/51219690438) | 2,470 + 487 + 19 (37 min) | 2,470 + 487 + 19 (57 min) |
| P2-I16 | [51229723316](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/51229723316) | 2,486 + 626 + 19 (24 min) | 2,486 + 626 + 19 (67 min) |

- **Final commit of P2-I16:** 3,131 tests on each system. PostgreSQL 17.12. Total coverage 99 %; no floor missed in 132 files. 28 import contracts kept.
- **The speed test does not turn CI red.** A shared runner can be slow, so the evidence pack records a miss (exit status 0) and this report states it.
- **Failed runs before the final ones:** two of P2-I01, one of P2-I03, two of P2-I10 and one of P2-I11. The one that matters is run 51206311580 of P2-I10, where DC-07 failed on Windows (section 8). The first runs of P2-I10 and P2-I11 stopped at the time limit of 30 minutes, which is now 120.
- **Cost:** a run takes up to 37 minutes on Linux and 67 on Windows, because the suite runs three times: tests, coverage and evidence pack. The final runs alone took 269 Linux and 497 Windows minutes. The repository is private, so check your Actions quota before merging 16 pull requests, each with a further run on `main`.

Runs on the implementer's machine used PostgreSQL 16 for debugging only. They are not evidence.

## 5. Evidence by subject

| Subject | What was shown | Where |
|---|---|---|
| Database | Update, delete and truncate fail on every append-only table, also for the table owner. Two writers never both commit. Typed columns agree with the stored bytes | `test_append_only.py`, `test_fx.py`, `test_snapshot_rebuild.py` and others |
| Migrations | 13 forward-only revisions: empty database, seeded database, three at once, failing migration, no schema drift | `tests/integration/migrations/` |
| Interruption | A process killed at points 1 to 8 leaves the old or the new state; the same command then gives the uninterrupted result. Point 9 belongs to P2-I17 | `tests/integration/faults/` |
| Two processes | One batch, one commit, one set of rows, in 20 rounds | DC-07 |
| Data quality | Rules V01 to V12 find exactly the planted defects. Accepted plus rejected rows equal the input | `test_rules.py`, `test_statistics.py`, `test_row_accounting.py` |
| Raw data | A changed file is refused. Every stored row leads to its raw file, mapping and rules | DC-09, `test_lineage.py` |
| Point in time | Later facts change nothing at K, for bars, listings, calendars, corporate actions, memberships and fixings, with 1,000 generated examples each. Five wrong readers are caught | `test_point_in_time.py`, DC-01, DC-06, DC-11, DC-12 |
| Survivorship | A list of today's survivors lacks exactly the company that disappeared, and is reported `incomplete` | DC-14 |
| Missing data | Seven reasons, never a filled value. A static check finds no filling | `test_cell_status.py`, `test_no_filling.py` |
| Adjustment | 14 hand-worked cases; raw rows unchanged; no label "total return" | DC-13, `tests/golden/cases/adjustment/` |
| Reproducibility | One committed snapshot ID on both systems, for every batch split and after a rebuild from raw files | `test_snapshot_rebuild.py` |

**Reading speed.** Limit: 2.0 s for 500 listings over ten years, median of five runs.

| Commit of | Linux runner | Windows runner |
|---|---|---|
| P2-I12 | 1.30 s | 1.76 s |
| P2-I13 | 0.82 s | 1.71 s |
| P2-I14 | 0.81 s | **2.31 s, over the limit** |
| P2-I15 | 1.47 s | **2.19 s, over the limit** |
| P2-I16 | 0.73 s | **2.04 s, over the limit** |

### Merge gates

The reviewer decides these. The implementer's view:

| Gate | State |
|---|---|
| NG-1 NSE field semantics | **Not met.** No official document states the adjustment basis of open, close and volume, or the unit of volume |
| NG-2 Crash and altered file | Tests pass on both systems in the P2-I07 run |
| NG-3 Concurrency and interruption | Tests pass on both systems in the P2-I10 run. One earlier failure on Windows has no proven cause |
| NG-4 Snapshot proof | Tests pass on both systems in the P2-I16 run |

## 6. Acceptance criteria

**Pass** means that each sentence of the criterion is shown by tests that passed in CI on both systems. It does not mean reviewed or accepted.

| Criterion | Result | Basis |
|---|---|---|
| AC-P2-01 PostgreSQL 17 on both systems | **Pass** | Server version in both logs; `test_database_guard.py` |
| AC-P2-02 Persistence contract, append-only | **Pass** | Test functions unchanged; only the list of stores grew |
| AC-P2-03 Three times | **Pass** | `test_three_times.py`, DC-03, database checks |
| AC-P2-04 Reused ticker, changed ISIN | **Pass** | DC-10, `test_identifier_history.py` |
| AC-P2-05 Calendar cases | **Pass** | `test_calendars.py`, golden cases C001 to C003. It shows that the seeds are applied. Many entries of the seeds are unverified |
| AC-P2-06 Raw checksum and lineage | **Pass** | `test_raw_store.py`, `test_lineage.py` |
| AC-P2-07 Declarations per field | **Pass** | DC-05 |
| AC-P2-08 Rules V01 to V12 | **Pass** | `test_rules.py`, `test_statistics.py`, `test_row_accounting.py` |
| AC-P2-09 Duplicates | **Pass** | DC-07, `test_uniqueness.py` |
| AC-P2-10 Repeats and corrections | **Pass** | DC-02, `test_revisions.py` |
| AC-P2-11 Nine interruption points | **Fail: incomplete** | Points 1 to 8 pass. Point 9 needs P2-I17 |
| AC-P2-12 Nothing from the future | **Pass** | `test_point_in_time.py`, DC-01, DC-06, DC-11 |
| AC-P2-13 Availability rules | **Pass** | DC-12, `test_availability_rules.py` |
| AC-P2-14 Reasons for missing data | **Pass** | `test_cell_status.py`, `test_no_filling.py` |
| AC-P2-15 Adjustment methods | **Pass** | DC-13, 14 golden cases, typing test |
| AC-P2-16 Universes | **Pass** | DC-11, DC-14, `test_universe.py` |
| AC-P2-17 FX and rates | **Pass** | `test_fx.py`, golden cases, `test_no_implicit_conversion.py` |
| AC-P2-18 Snapshots | **Pass** | `test_snapshot_rebuild.py`, `test_snapshot_labels.py` |
| AC-P2-19 Two real datasets, approved | **Owner required** | None exists. Only its last sentence, the refusal without a valid approval, is tested |
| AC-P2-20 Reading in 2.0 s | **Fail** | Met on Linux. Over the limit on Windows in the runs of P2-I14, P2-I15 and P2-I16; the last one took 2.04 s, after a speed-up. The run on your machine is missing |
| AC-P2-21 Network errors and secrets | **Fail: not started** | P2-I17 |
| AC-P2-22 Restore drill | **Fail: not started** | P2-I19 |
| AC-P2-23 Scope checklist | **Reviewer required** | – |
| AC-P2-24 Golden cases verified | **Reviewer required** | All 107 golden cases of the repository are `proposed` |
| AC-P2-25 Closeout | **Fail: not started** | P2-I19. This report is not the closeout |

## 7. Decisions

| State | Decisions |
|---|---|
| **Approved by you** | P2-D15 with your four clarifications. P1-D20 with `QEQ_TEST_DATABASE_URL`, for the test harness only. The Phase 1 decisions that `OPEN_DECISIONS.md` marks as approved |
| **Approved, provisional** | OD-029, the revision-risk categories |
| **Decided by the implementer under your delegation** | P2-D01 to P2-D14 and P2-D16 to P2-D25. You have not reviewed them one by one |
| **Proposed** | Configuration schema version 2. Golden case S011 and all other golden cases. ADR-0001 to ADR-0021, among them the amendments of ADR-0004 and ADR-0005 and the new ADR-0021. The two dataset assessments |
| **Deferred** | A network source until you accept its terms (P2-D14, P2-I18). A dataframe library for research use (OD-003). Intraday data, trades and quotes (P2-D25) |
| **Outstanding** | Approval of configuration schema version 2. Approval of any dataset; no register entry `P2-A…` exists. Your default base currency (OD-024, before P5). Acceptance of Phase 1 |

**Configuration schema version 2 is not approved.** Your approval of the environment variable did not cover it, and P1-D25 does not either. S011 is unchanged and `proposed`.

## 8. Deviations, limits and risks

**Most important**

1. **No real data has been through the system.** Thresholds, rules and speed are tested on invented data only.
2. **Calendars rest on few documents.** Verified: NSE 2018 and 2025 to 2027, and the NYSE venues 2025 to 2027. All other years, all of BSE, Nasdaq and Cboe BZX, and the closing-price rules are `unverified`.
3. **No NSE decoder.** NSE files can be read only with a mapping whose five price and volume fields each have a source that says "raw". No such source was found.
4. **DC-07 failed once on Windows** and the cause is not proven. The likely one is another program that briefly held a new file. Writes on Windows now retry for about two seconds, and the test shows both processes' messages if it happens again.
5. **Reading is too slow on Windows.** The last three Windows runs took 2.04 to 2.31 s against a limit of 2.0 s. P2-I16 made two steps faster, which was not enough. Reading the files in parallel is the next thing to try; P2-I19 repeats the measurement.
6. **Approvals cover datasets only.** Instruments, listings and calendars are reference data. A mistake there affects results, and no approval gate checks it.

**Behaviour that may surprise**

- A file with the same bytes as an earlier one is the same batch and changes nothing (P2-D09). If a source returns to exactly an earlier state, its file must differ in some way.
- A listing with a rights issue, spin-off, merger or return of capital in the range has no adjusted series.
- From 3 August 2026, the closing method of an Indian listing is `unspecified` until its trading group is recorded.
- A whole-market list is never `complete` without evidence, because QEQ cannot miss a company that it never heard of.
- Restated values of a high-risk dataset are refused for authoritative use. There is no waiver yet.

**Not built yet**

- Commands for registering datasets, universes and series, for the quality report and for snapshots. Clean-up of unregistered files. All belong to P2-I19.
- Merging small Parquet files. Daily files therefore make later imports slower.
- Completeness reads all batch reports for each venue and year. With thousands of batches this will be slow; it was not measured.

**Later changes to earlier increments**

- P2-I16 changed one rule of P2-I12: if a batch ran twice, only its last run says which days were refused.
- P2-I16 added the BSE case C003, because AC-P2-05 names BSE and no test covered those two days.

## 9. What needs you

**Before merging**

1. Do you approve configuration schema version 2? It affects P2-I01, the first pull request.
2. Who reviews? AC-P2-23 and AC-P2-24 need a person other than the implementer: the scope checklist and the golden cases, S011 among them.
3. Do you accept gates NG-2, NG-3 and NG-4 on this evidence?
4. In which order should merging happen? The chain merges from #18 to #34, and each merge needs your authorisation.

**Before authoritative use of any data**

5. Name real datasets, one Indian and one US, whose terms you accept. For each, approve or reject its assessment in `OPEN_DECISIONS.md`, with coverage and methodology.
6. For NSE files, find an official document on the meaning of the fields (`assessments/NSE-EOD.md` lists what is missing), or name another source.
7. Decide whether incomplete US coverage of delisted companies is acceptable for R1.

**Before Phase 2 can be accepted**

8. Accept Phase 1, with your own Windows evidence (AC-P1-02, AC-P1-17).
9. Run `benchmarks/pit_read.py` on your machine (AC-P2-20).
10. Authorise P2-I17 and P2-I19, and decide on P2-I18.
