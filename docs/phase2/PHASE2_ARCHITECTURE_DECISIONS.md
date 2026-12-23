# QEQ — Phase 2 Architecture Decisions

| Field | Value |
|---|---|
| Status | **Planning package approved in principle by the owner (2026-12-22)**, and merged by the pull request that carries this version (#17). **P2-D15 is an owner decision.** The other 24 were decided by the implementer under the owner's delegation of 2026-12-22; approval of the package in principle does not turn them into individual owner approvals. No independent review of the package has been recorded. Items that only the owner can settle are in section 5 |
| Version | 0.3.1 (2026-12-22) |
| Package | 19 increments (P2-I01 to P2-I19) · 25 decisions (P2-D01 to P2-D25) · 25 acceptance criteria (AC-P2-01 to AC-P2-25) · 14 data canaries (DC-01 to DC-14) |
| Related | [Implementation plan](PHASE2_IMPLEMENTATION_PLAN.md) · [Task breakdown](PHASE2_TASK_BREAKDOWN.md) · [Acceptance criteria](PHASE2_ACCEPTANCE_CRITERIA.md) · [Test strategy](PHASE2_TEST_STRATEGY.md) · `OPEN_DECISIONS.md` · `DATA_ARCHITECTURE.md` |

## 1. How to read this document

- **Authority.** The owner's Phase 2 brief (2026-12-22) delegates routine architecture and implementation decisions. Every decision below carries the label *Decided (delegated)*, except P2-D15, which is *Approved*: the owner decided it on 2026-12-22, because it amends an owner decision. The owner can still overturn any delegated decision. That costs least before the increment that implements it.
- **Format.** Each decision gives the alternatives, the selection, the reasons, the consequences, the migration implications and the tests it needs.
- **Specifications.** Where a decision changes an accepted Phase 0 document, section 4 lists the change. The document is amended in the increment that implements the change, through the process in the docs README, never silently.
- **ADRs.** Three decisions (P2-D03, P2-D04 and P2-D10) are architectural and get a new or amended ADR in the increment that implements them. By P1-D11 each stays *Proposed* until the owner accepts the phase.
- **Design model.** `tests/planning/test_phase2_design_model.py` is a small executable model of the rules for time, ranges, calendars, adjustment and snapshots. It runs in CI on Windows and Linux. It shows that the rules are consistent and that rejected alternatives fail. It is not production code, and it is not acceptance evidence.
- **Evidence labels.** "Probe" means a throwaway measurement that the implementer ran in a Linux cloud workspace on 2026-12-22. A probe informs the decision; it is not acceptance evidence, and the increment repeats it as a test or benchmark.

## 2. Summary

| ID | Decision | Selected | Implemented in |
|---|---|---|---|
| P2-D01 | Entering Phase 2 while Phase 1 is not accepted | Proceed on the owner's authorisation; record the open items | Planning |
| P2-D02 | Storage model | PostgreSQL for reference data and catalog, Parquet for bulk series (ADR-0004 kept) | P2-I01, I03, I07 |
| P2-D03 | Numeric type of stored prices | Exact `decimal128`, not `float64` | P2-I07 |
| P2-D04 | Times of a fact | Three, modelled separately: when it happened or takes effect, when it became publicly knowable, when QEQ recorded it | P2-I02, I03, I11 |
| P2-D05 | Keys, revisions and withdrawals | Append-only revisions; a withdrawn bar is a revision, not a deletion | P2-I07, I10 |
| P2-D06 | What a correction means | Three causes with different availability rules; the latest knowable vintage wins, not the highest revision number | P2-I10, I12 |
| P2-D07 | Database stack | PostgreSQL 17, SQLAlchemy Core, Alembic, psycopg 3 | P2-I01, I03 |
| P2-D08 | PostgreSQL in CI | Same major version on Windows and Linux from official sources, on every pull request | P2-I01 |
| P2-D09 | Atomicity across files and database | Write, fsync, rename, then register in one transaction | P2-I07 |
| P2-D10 | Snapshot identity | Hash of logical content per partition, independent of files and batches; no claim about completeness or accuracy | P2-I07, I16 |
| P2-D11 | Meaning of provider fields | Adjustment declared for each field on its own; undeclared means rejected | P2-I05 |
| P2-D12 | Modelled availability | One rule per dataset, never earlier than the provider's correction window | P2-I05, I12 |
| P2-D13 | Calendars (OD-013) | Own versioned tables; every market rule has an effective date and is never applied outside it | P2-I04 |
| P2-D14 | Data sources (OD-004) | File import first; one network adapter only after the owner accepts its terms | P2-I08, I18 |
| P2-D15 | Dataset assessments (OD-029) — **approved by the owner** | Revision-risk assessment and a versioned owner approval, specific to dataset, coverage and methodology, are mandatory before authoritative use | P2-I05, I16 |
| P2-D16 | Validation outcome | Detect, record, reject or flag; never repair | P2-I09, I11 |
| P2-D17 | Price adjustment | Derived on read by a named, versioned method; raw observations never change; no total-return label | P2-I13 |
| P2-D18 | Survivorship and hidden future facts | Whole-market files preferred; readers mask facts not yet known | P2-I12, I14 |
| P2-D19 | Missing data | The reader returns a reason, never a filled value | P2-I12 |
| P2-D20 | Dataframe and query engine (OD-003) | PyArrow and NumPy only; pandas and DuckDB deferred | P2-I07, I12 |
| P2-D21 | Currency and FX (OD-024) | Data stay in trading currency; conversion only by explicit fixing | P2-I15 |
| P2-D22 | Network access | httpx, in-house retry and rate-limit policy, secrets from the environment | P2-I17 |
| P2-D23 | Module placement | Decoding is pure (`qeq.data`); all I/O is in `qeq.infra` | P2-I01 onwards |
| P2-D24 | Retention, backup and integrity | Raw and curated data kept indefinitely; integrity command and restore drill | P2-I19 |
| P2-D25 | Frequencies, trades and quotes | Daily bars only in Phase 2 | All |

## 3. Decisions

### 3.1 P2-D01 — Entering Phase 2 while Phase 1 is not accepted

| Item | Content |
|---|---|
| Question | ROADMAP §1 rule 2 lets a phase start only when its dependencies are accepted. Phase 1 is merged but not accepted |
| Alternatives | (a) Wait for Phase 1 acceptance. (b) Treat the owner's Phase 2 brief as acceptance. (c) Proceed as authorised and record the exception |
| Selected | (c) |
| Reasons | The owner authorised beginning Phase 2 in writing. The brief does not mention Phase 1 acceptance, so reading it as acceptance would invent an approval |
| Consequences | Phase 1's open items stay open: AC-P1-02, AC-P1-17, the reviewer checks of AC-P1-14 and AC-P1-18, and the `proposed` golden cases. A defect found in Phase 1 is fixed in its own pull request, not hidden inside a Phase 2 increment |
| Migration | None. The owner's Phase 1 evidence run should use commit `6eff5f8`, because later commits need a database for the full Nox run (P2-D08) |
| Tests | None |

### 3.2 P2-D02 — Storage model

| Item | Content |
|---|---|
| Question | Where do bars, reference data and lineage live? The brief asks for PostgreSQL to be evaluated |
| Alternatives | (a) PostgreSQL for everything. (b) PostgreSQL plus Parquet (ADR-0004). (c) Parquet only. (d) TimescaleDB or ClickHouse |
| Selected | (b) |
| Reasons | (a) has one real advantage: a unique index would enforce "no duplicate bars" natively. But bars then become mutable rows, snapshots need copies or long-lived version predicates, and backups grow with history. Immutable files make a snapshot a list of files. (c) loses constraints on reference data. (d) adds an extension or server without a measured need: DATA §12 estimates about 6×10⁷ daily rows |
| Consequences | Two stores must be kept consistent (P2-D09). Parquet cannot enforce uniqueness, so QEQ must (P2-D05). Each kind of data has exactly one home, given in the table below |
| Migration | New schemas only; there is no existing data. Moving bars into PostgreSQL later stays possible because the logical row format (P2-D10) is independent of Parquet |
| Tests | Crash and recovery tests; uniqueness tests; benchmark against TESTING §8 |

**Who owns what.** Each kind of data has one authoritative home. Nothing is copied from one store to the other, except the references named here.

| Store | Is authoritative for | Never holds |
|---|---|---|
| Raw file store | The exact bytes received from a provider, and their receipt metadata | Anything derived |
| Parquet (curated) | **Observations in bulk:** daily bars, FX fixings and rate series, with their three times, revision, status and flags | Instruments, listings, corporate actions, calendars, universes, approvals, or whether a file counts |
| PostgreSQL `ref` | **Facts about instruments and markets:** instruments, listings, identifiers, contract specifications, corporate actions, calendars, market rules, universes, each with its history | Bar, fixing or rate values |
| PostgreSQL `catalog` | **Which data exist and count:** datasets, declarations, assessments, raw checksums, batches, registered files, snapshots, issues and rejections | Accepted bar values. A rejected row is kept here as raw text, because it was never accepted |

- A Parquet file refers to PostgreSQL only through IDs (`listing_id`, `dataset_id`, `batch_id`).
- PostgreSQL refers to a Parquet file only through path, key range, row count and hashes.
- PostgreSQL decides whether a file exists for QEQ. The file decides what the values are. A disagreement is an integrity error and is never resolved by picking one.

### 3.3 P2-D03 — Numeric type of stored prices

| Item | Content |
|---|---|
| Question | DATA §4.5 specifies `float64` columns. The kernel uses exact `Decimal` (ADR-0020), and the Phase 2 brief requires Decimal financial values |
| Alternatives | (a) `float64` as specified. (b) Exact `decimal128`. (c) Text. (d) Scaled 64-bit integers |
| Selected | (b): `decimal128(38, 9)` for equity and ETF datasets. The scale is part of the dataset schema, so a later asset class can declare another one |
| Reasons | Stored values are a record of what the provider published, and `float64` cannot hold `0.1`. Nine decimals cover sub-penny prices and leave 29 integer digits for turnover. A value with more digits is refused, not rounded. (c) is large and slow to filter. (d) hides the scale outside the type |
| Probe | 1.26 million rows with four price columns: 10.9 MB as decimal against 10.3 MB as float (zstd). Values survive a write and read exactly, and PyArrow refuses a value that would lose digits |
| Conversion | Engines still receive `float64`, produced only in `qeq.core.analytics`. **PyArrow's own decimal-to-float cast must not be used.** In the probe it differed from the correctly rounded value for 71 975 of 300 000 random decimals of up to 19 digits. Dividing the unscaled integer by a power of ten is exact to the last bit when that integer is at most 2⁵³, with a slow exact path otherwise; it had no mismatch on the same values and converted 1.26 million rows × 5 columns in 0.05 s |
| Consequences | DATA §4.5 and ADR-0003/ADR-0004 wording change (section 4). The static rule FLOAT-BOUNDARY is extended to PyArrow casts to floating types |
| Migration | None now. A later change of scale is a new dataset schema version, rewritten with a recorded transformation (SEC §9) |
| Tests | Property test: columnar conversion equals `float(Decimal)` bit for bit. Rejection of excess digits. Negative test for the extended static rule |

### 3.4 P2-D04 — Three times on every fact

| Item | Content |
|---|---|
| Question | Which time decides whether a past decision may see a fact? |
| Defect found | `CorporateAction` has one knowledge field, `recorded_at`, defined as when QEQ recorded the action. DATA §5.1 uses `recorded_at` as the knowledge time of all reference data and corrections, and DATA §8 filters adjustments by it. A 2015 split loaded in 2026 would therefore be invisible to every simulated decision before 2026, and unadjusted prices would be used without any error. The same holds for backfilled listings, identifiers, calendars and memberships |
| Alternatives | (a) Overwrite `recorded_at` with a modelled time. (b) Model the three times separately. (c) Ignore knowledge time for reference data. (d) Keep one row with one `available_at` for a whole validity range |
| Selected | (b), with the definitions below |
| Reasons | (a) destroys the audit trail. (c) is look-ahead. (d) cannot work: the start and the end of a listing become known years apart. With three times, a historical read is both honest (public knowledge) and reproducible (snapshot) |
| Consequences | `CorporateAction` gets schema version 2 with `available_at` and its class. Version 1 still decodes, with class `UNKNOWN`, because its availability was never stated. Phase 1's instrument, listing and identifier records keep their encoding; their three times are stored beside them. A closed range loaded today becomes at least two revisions. Records of class `UNKNOWN` are not eligible for authoritative results (DATA §5.2.3) |
| Migration | No stored version 1 data exists outside tests. The version 1 golden cases stay, and version 2 gets its own |
| Tests | DC-01, DC-03, DC-06, DC-10, DC-11; one table-driven test per row of the backfill table; snapshot test: a later backfill does not change an earlier snapshot |

**The three times**

| Time | Question it answers | Field | Set by | Used for |
|---|---|---|---|---|
| Event time | When did it happen, or from when does it apply? | `session_date` and `event_time` for bars; `ex_date` for corporate actions; `valid_from` and `valid_to` for reference data; the fixing time for FX | The provider or exchange document | Placing the fact on the time axis. **Never** used as knowledge time |
| Public knowledge | When could anyone first have known it? | `available_at`, `availability_class`, and the ID and version of the rule that set it | Observation, provider timestamp or documented rule (DATA §5.2.1) | **The only** test of visibility at knowledge time K |
| QEQ's record | When did QEQ store it? | `recorded_at` | QEQ's clock, never a provider or an importer's input | Audit, and which facts existed when a snapshot was built. **Never** used for visibility at K |

**Order of the times**
- For an `OBSERVED` fact, `available_at` is not later than `recorded_at`.
- A bar, a fixing or a rate is never available before its event time.
- A corporate action, a listing change or a holiday may be available *before* its event time, because it is announced in advance.
- `recorded_at` years after the other two is normal. It marks a backfill and changes nothing about visibility.

**Applied to each kind of record, including backfills**

| Record | Event time | `available_at` when backfilled | `recorded_at` |
|---|---|---|---|
| Daily bar | Session date; official close | The dataset's rule (P2-D12), class `MODELLED` | Import time |
| Corporate action | Ex-date (record and pay dates are kept too) | End of the announcement date in the venue's time zone; if unknown, the close of the session before the ex-date. Class `MODELLED` | Import time |
| Changed or cancelled corporate action | Ex-date of the changed action | When the change was announced. It is a new revision, and the earlier terms stay visible before that | Import time |
| Correction of a bar | **Unchanged:** the original session | By cause (P2-D06) | When QEQ stored the correction |
| Start of a listing, symbol or ISIN | `valid_from` | Announcement if documented; otherwise the start of the effective date | Import time |
| End of a listing, symbol or ISIN | `valid_to` | **Its own revision**, with its own announcement; otherwise the effective date itself | Import time |
| Contract specification (lot, tick, settlement) | Effective date | As for a listing change | Import time |
| Session, holiday, market rule | The day or effective date concerned | Date of the circular; if unknown, the start of the day concerned | Import time |
| Universe membership | Membership date | Announcement; otherwise the effective date | Import time |

When no announcement date is documented, QEQ uses a time close to the event, not an earlier guess. That can delay knowledge that was public, but it never invents foresight.

**Worked example.** A 2-for-1 split is announced on 2015-05-20, takes effect on 2015-06-10, and is loaded into QEQ on 2026-12-22.

| Read at K | Visible? | Why |
|---|---|---|
| 2015-05-19 | No | Not yet public |
| 2015-05-21 | Yes, as a future action | Public; prices before the ex-date are not adjusted yet, because no later session exists at K |
| 2015-06-10, after the close | Yes, and applied | The ex-date session is in the data |
| Any K, using a snapshot built before 2026-12-22 | No | QEQ did not have the record. The snapshot stays as it was |

### 3.5 P2-D05 — Keys, revisions and withdrawals

| Item | Content |
|---|---|
| Question | What identifies a bar, and how is it changed? |
| Selected | **Raw observations are immutable.** Key: `(dataset_id, listing_id, session_date)`. Row identity: the key plus `revision`, starting at 0 (DATA §4.5). Rows are never updated or deleted, and no adjusted value is ever written to them. If a provider stops serving a bar that QEQ holds, the next revision has status `withdrawn` and no values |
| Alternatives | (a) Overwrite. (b) Delete withdrawn bars. (c) Key without the dataset |
| Reasons | (a) and (b) are silent provider revisions. (c) would merge two providers' bars for one listing; choosing between sources must be explicit |
| Uniqueness | Enforced three times: (1) at commit, under a lock per dataset and partition, new keys are checked against registered files; (2) the reader raises on a repeated row identity, and never picks one; (3) the integrity command scans all partitions |
| Consequences | Repository revisions of reference records still start at 1 (`PERSISTENCE_CONTRACT.md`). The two numberings are never compared |
| Migration | None |
| Tests | Duplicate within a file, across files, across batches and under concurrent commits; withdrawal followed by reappearance |

### 3.6 P2-D06 — What a correction means

| Cause | Example | Event time | `available_at` of the new revision | `recorded_at` |
|---|---|---|---|---|
| `provider_correction` | A later download returns a different close | Unchanged | Receipt time of the changed value. Class `OBSERVED` only if the previous successful check was within the dataset's contemporaneity window; otherwise `MODELLED`, because the receipt is then only an upper bound | Now |
| `mapping_correction` | QEQ read volume in lots as shares | Unchanged | Same as the vintage it repairs: the world knew the right value all along | Now |
| `manual_correction` | The owner corrects a value from an exchange document | Unchanged | Date of the document, with its reference. Without a dated document the correction is refused | Now |

| Item | Content |
|---|---|
| Selection rule | At K, the reader takes the visible revision with the **latest `available_at`**. If several share that time, it takes the highest revision number |
| Defect corrected | Version 0.1.0 of this document and DATA §5.1 take the highest revision number. That fails when QEQ repairs its own mapping of an old value after the provider has already corrected it: the repaired *old* value has the highest number and would replace the provider's newer one. The design model shows both outcomes |
| Alternatives | One rule for all causes (DATA §5.3 describes only the first); highest revision number; re-issuing every later vintage after each mapping repair |
| Reasons | Treating QEQ's own mapping error as new market information would leave the wrong value in every historical decision |
| Detecting silent revisions | Every incremental fetch re-reads an overlap window (default 30 sessions). A full re-verification, run by command, compares history. Differences become revisions and quality issues, never replacements. EODHD, for example, [documents](https://eodhd.com/help/methodology) that corrections overwrite earlier values and are not versioned |
| Consequences | `LATEST_ONLY` sources become partly vintaged from the day QEQ starts observing them. Earlier history stays `LATEST_ONLY`: corrections made before QEQ's first download cannot be recovered, and the label says so |
| Migration | DATA §5.1 and DATA §5.3 are amended before any data exist |
| Tests | One case per cause at K before, at and after the correction; the mapping repair after a provider correction; an unchanged re-fetch writes nothing |

### 3.7 P2-D07 — Database stack

| Item | Content |
|---|---|
| Selected | PostgreSQL **17**; SQLAlchemy 2 Core (no ORM); Alembic; psycopg 3 with binary wheels |
| Alternatives | PostgreSQL 16 or 18; raw SQL; an ORM; asyncpg or pg8000; SQLite |
| Reasons | Version: 17 is the major version preinstalled on GitHub's Windows runner today (17.12), so both CI platforms can match it without third-party builds (P2-D08). Core keeps SQL explicit, and domain records stay the frozen dataclasses of ADR-0018. An ORM's identity map and change tracking work against append-only data. SQLite was rejected in ADR-0004 |
| Schema rules | Schemas `ref` and `catalog`. Exact `numeric`, `date`, `timestamptz`, `uuid`; no float columns. Validity ranges use `daterange`. Foreign keys everywhere |
| Overlapping ranges | History tables are append-only and hold every revision, so ranges of *old* revisions may overlap legitimately (a listing without an end, and its later revision with one). An exclusion constraint on the history would refuse valid data. The constraint (extension `btree_gist`) therefore sits on a **current-state table** that holds only the latest revision of each range. It is written in the same transaction, can be rebuilt from the history, and is the only table the application may update. The adapter also checks that no earlier knowledge time had two owners for one identifier |
| Record of truth | Each reference record is stored as its canonical bytes and content hash (ADR-0019) plus typed columns derived from it by one function. The integrity command re-derives and compares them |
| Append-only | The application role has `INSERT` and `SELECT` on append-only tables, no `UPDATE`, `DELETE` or `TRUNCATE` (the current-state tables are the named exception). Triggers refuse those statements for other roles too. Migrations run under a separate role |
| Transactions | Serialisable isolation. Serialisation failures are retried by the application service, at most three times, for idempotent operations only |
| Licences | SQLAlchemy and Alembic MIT; psycopg LGPL-3.0-only, used unmodified as a library. The owner should note it when choosing QEQ's licence (OD-018) |
| Consequences | QEQ needs a running server from P2-I03 on. Two representations of a reference record must agree, so the integrity command compares them. Forward-only migrations mean that recovery is a restore |
| Migration | Forward-only migrations, each tested on an empty and on a seeded database |
| Tests | The Phase 1 persistence contract suite against PostgreSQL; constraint and permission tests that bypass the adapter |
| Details fixed by P2-I01 | Encoding UTF8 and the built-in locale `C.UTF-8` are required, because libc and ICU collations differ between Windows and Linux. The roles `qeq_app` and `qeq_migrator` cannot log in; logins are members of them. Migrations are numbered `0001`, `0002`, …, and a merged one is fixed by its SHA-256 in `migrations/checksums.json`. `catalog.make_append_only(table)` applies the protection. A statement-level trigger refuses even a change of zero rows, and also when `session_replication_role` is `replica`. The owner of a table and a superuser can still drop it, or remove the trigger, on purpose |

### 3.8 P2-D08 — PostgreSQL in CI on both platforms

| Item | Content |
|---|---|
| Question | P1-D09 (owner decision) requires every mandatory gate on Windows and Linux on every pull request. GitHub [service containers](https://docs.github.com/en/actions/tutorials/use-containerized-services/create-postgresql-service-containers) run only on Linux. The preinstalled versions differ: [17.12 on Windows](https://github.com/actions/runner-images/blob/main/images/windows/Windows2025-VS2026-Readme.md), [18.7 on Ubuntu 26.04](https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2604-Readme.md) |
| Alternatives | (a) Linux on every push and Windows nightly, as TESTING §3 says. (b) The preinstalled servers as they are. (c) A server bundled in a Python wheel. (d) Unofficial prebuilt binaries. (e) The preinstalled server on Windows and the official `postgres:17` image, pinned by digest, on Linux |
| Selected | (e) |
| Reasons | (a) breaks P1-D09, which is newer than TESTING §3 and wins. (b) tests two major versions while claiming one. (c) was probed: `pixeltable-pgserver` 0.7.2 bundles PostgreSQL 16.15 without `btree_gist`, so the exclusion constraints cannot be created. (d) adds a supply-chain risk for no gain |
| Guard | The `integration` session reads the server's major version first and fails if it is not 17. If GitHub changes the Windows image, CI fails visibly and the upgrade becomes a deliberate change |
| No silent skip | A missing `QEQ_TEST_DATABASE_URL` is an **error** with setup instructions, not a skip. The URL must point to a loopback host and a database whose name ends in `_test`, because the tests drop objects |
| Owner's machine | Needs PostgreSQL 17, from the official Windows installer or Docker Desktop. This is a new prerequisite of `uv run nox`, documented in P2-I01 |
| Tests | Tests of the guard itself: wrong major version, non-loopback host, wrong name, missing URL |
| Details fixed by P2-I01 | On Windows, CI uses the preinstalled PostgreSQL 17 **programs** with a new cluster in the runner's temporary folder, not the preinstalled service. That gives a known encoding and locale, SCRAM passwords and a random password per run. The tests connect as a superuser, create databases and logins with random names, and drop them. `QEQ_TEST_DATABASE_URL` is permitted by the owner's clarification of P1-D20 (2026-12-22), for the test harness only |
| Consequences | CI gets a few platform-specific set-up steps, and the owner needs a local server. Minor versions may differ between the platforms; only the major version is guaranteed equal |
| Migration | None |

### 3.9 P2-D09 — Atomicity across files and database

| Item | Content |
|---|---|
| Selected | 1. Write the Parquet file to `staging/`. 2. Flush and fsync it, then read it back and check its hashes. 3. Rename it into `curated/` with a name never used before. 4. In one transaction, register the file and record the batch as committed. Readers use only registered files |
| Alternatives | Distributed transactions; file bytes in the database; directory listing as the source of truth |
| Reasons | Every crash point leaves either an unregistered file (invisible, collected later) or a complete commit |
| Recovery | A recovery command lists unregistered files older than 24 hours and staging leftovers, and removes them only with an explicit flag. A registered file that is missing or fails its checksum is an integrity error that stops reads of that dataset. It is never skipped |
| Windows | Renaming within one volume is atomic on both platforms, so staging and curated must share a volume (checked at start-up). Windows has no directory fsync; the read-back check and checksums cover that gap |
| Consequences | Daily increments create many small files. Compaction is not in Phase 2. It is considered if the PIT read misses its target |
| Migration | None |
| Tests | Fault injection after each numbered step, followed by recovery and re-ingestion |

### 3.10 P2-D10 — Snapshot identity and determinism

| Item | Content |
|---|---|
| Question | DATA §5.4 hashes file IDs and checksums. File IDs are random, and Parquet bytes depend on the writer version, so rebuilding identical data from raw files would give a new ID |
| Alternatives | (a) As specified. (b) A hash of logical content per curated file. (c) A hash of logical content per partition |
| Selected | (c). For each partition, SHA-256 over all rows the snapshot contains, in key and revision order, each in canonical encoding (ADR-0019), whatever files they are in. `snapshot_id` is the content hash of a canonical manifest |
| Defect corrected | Version 0.1.0 hashed each file. The same raw data ingested in one batch or in two would then have had two IDs. The per-file hash stays, but only as an integrity check |
| In the ID | Dataset and schema version; partition hashes (values, event time, `available_at`, class, revision, status, flags); knowledge ceiling; hash of the reference records used (instruments, listings, identifiers, specifications, calendars, market rules, corporate actions, memberships); versions of the availability rules, mappings and rule set; sorted raw-file checksums; assessment status; completeness; availability profile |
| Stored beside it, not in the ID | Batch IDs, file names, file checksums, `recorded_at` values, build time, library versions. They are lineage. None of them changes what a read returns |
| Reasons | The ID answers "is this the same data under the same rules?". It survives a PyArrow upgrade, a different batch split and a restore |
| Limits | Rebuilding needs the same reference data, because internal IDs are generated once. Raw files plus a reference backup are therefore the minimum for reconstruction |
| Consequences | Rows are hashed again when a snapshot is built, which costs time on long histories. Losing the reference data means losing reproducibility, so it belongs in every backup |
| Migration | Amends DATA §5.4 before any snapshot exists |
| Tests | Fixed expected ID on Windows and Linux; same ID for any row order, file split or batch split, and after a rebuild from raw; a different ID when any single input changes; the wrong-and-incomplete control below |

**Why the ID is deterministic**
1. The manifest is a function of a *set* of rows, a set of reference records and a set of versions. Sorting by a unique key removes any order.
2. The canonical encoding gives each value exactly one byte form (ADR-0019). No float, local time or platform path enters it.
3. Everything that varies between runs is kept out of the ID and listed above.

**What was shown in planning.** The design model computes the ID of a small synthetic snapshot. The expected value was calculated separately from hand-typed JSON, and both CI platforms must reproduce it. Hypothesis varies row order and batch split. This proves the *rule* on synthetic rows. The proof for the real store, including Parquet, PostgreSQL and rebuild from raw, is AC-P2-18 and does not exist yet.

**What determinism does not show.** A stable ID means "the same data again". It does **not** mean that the data are complete, accurate, unbiased or approved. Wrong prices and missing years rebuild to a stable ID just as well, and a control test in the design model shows that. Four statements are therefore always reported separately and never derived from one another:

| Statement | Source |
|---|---|
| Reproducible | Rebuild gives the same ID |
| Complete | `complete`, `incomplete` or `unknown` per venue and year (P2-D18) |
| Checked | Rule-set version, issues and rejections (P2-D16). Passing the rules means "no known defect found", not "correct" |
| Approved | Owner's assessment status (P2-D15) |

### 3.11 P2-D11 — Declared meaning of provider fields

| Item | Content |
|---|---|
| Question | What does a provider's "volume", "close" or "unadjusted" mean? |
| Selected | Every dataset has a versioned declaration with one entry **per field**: open, high, low, close, volume, and every other field that is read. An entry gives the adjustment basis (`raw`, `split`, `split_and_dividend` or `unspecified`), unit and scale, currency rule, session scope, price source, reported or derived, and the document that says so |
| Rule 1 | **A label for a whole dataset proves nothing about a field.** "Unadjusted" on a product page is recorded as a claim and never copied to the fields |
| Rule 2 | A field enters `bar_daily` only if its own entry is `raw` **with a source**. `split`, `split_and_dividend`, `unspecified` or a missing entry is refused at registration |
| Rule 3 | Other attributes may be `unspecified`, for example the session scope. The dataset can then be ingested, but the gap is listed in its assessment, and the owner decides about it (P2-D15) |
| Rule 4 | Provider-adjusted fields may go only to a separate `adjusted_by_provider` dataset, which cannot feed authoritative results |
| Check against data | A declaration can be wrong. V09 and V11 compare prices and volume around ex-dates, per field. A field that behaves as adjusted although declared raw raises an issue on the declaration |
| Undoing an adjustment | Not done automatically. Turning a split-adjusted volume back to raw needs the provider's exact split list. If ever done, it is a derived dataset with its own transformation record |
| Alternatives | One adjusted/unadjusted flag per dataset; prose documentation |
| Reasons | The table below: two providers call their open, high, low and close raw, but treat volume differently |
| Consequences | A new provider needs real assessment work before its first row |
| Migration | None |
| Tests | DC-05 for each of the five fields; a missing entry; `unspecified`; raw without a source; a planted mismatch between declaration and data |

**What the candidate providers document.** Pages read on 2026-12-22. "Not stated" is recorded as such and never filled in. These are findings for the assessments, not approved declarations.

| Field | [EODHD](https://eodhd.com/help/methodology) | [Tiingo end-of-day](https://www.tiingo.com/documentation/end-of-day) | NSE end-of-day file |
|---|---|---|---|
| `open` | Raw | Raw | **Not verified.** Merge gate NG-1 of P2-I08 |
| `high` | Raw | Raw | As above |
| `low` | Raw | Raw | As above |
| `close` | Raw | Raw | As above. The closing method depends on the date (P2-D13) |
| `volume` | **Adjusted for splits**, not for dividends | Raw | As above |
| Adjusted close | Split and dividend | `adjClose`: split and dividend | None known |
| Adjusted open, high, low | Not in the end-of-day feed; the page describes how to derive them | `adjOpen`, `adjHigh`, `adjLow`: split and dividend | None known |
| Adjusted volume | Not a separate field | `adjVolume`: **method not stated** | None known |
| Dividend | Separate data | `divCash`, on the ex-date | Not in the price file |
| Split | Separate data | `splitFactor`: also used when a company "pays a distribution", so it is **not always a share split** | Not in the price file |
| Session scope | US: regular session. Other markets: not stated | Not stated | **Not verified.** Merge gate NG-1 of P2-I08 |
| Source of the close | Not stated | Not stated | Closing-price rule by date (P2-D13) |

Two consequences for later work. EODHD's volume cannot enter `bar_daily`. Tiingo's `splitFactor` must not be turned into a `split` record without a second source, because the field also covers distributions.

### 3.12 P2-D12 — Modelled availability per dataset

| Item | Content |
|---|---|
| Question | DATA §5.2.1 models daily bars as available 30 minutes after the close |
| Evidence | [Tiingo documents](https://www.tiingo.com/documentation/end-of-day) that most US prices are ready around 17:30 Eastern, 90 minutes after the close, and that exchange corrections may arrive until 20:00 Eastern. With the default, a backtest would trade at 16:30 on values that did not exist |
| Selected | Each dataset has its own named, versioned rule. The rule itself has an effective range, because publication times change. The rule is never earlier than the provider's documented publication time **or** the end of its same-day correction window, because the stored value may already contain those corrections. Without documentation, the rule is the open of the next session |
| Alternatives | Keep one global default; one lag per venue |
| Reasons | A value cannot have been known before its provider published it. One lag for all providers is wrong for at least one of them, and the error always favours the backtest |
| Consequences | The 30-minute default remains only as a lower bound. Decisions based on such data are timed in the evening or before the next open, which still allows next-open execution (BT §4). BT's timing rule T5 already reads the lag from configuration, so no backtest rule changes |
| Migration | Changing a rule creates new snapshots, never edits old ones: `available_at` is stored in the row |
| Tests | Rule tests across daylight-saving changes, half days and special sessions; a dataset without a rule cannot be registered |

### 3.13 P2-D13 — Calendars and market rules (resolves OD-013 under delegation)

| Item | Content |
|---|---|
| Selected | QEQ's own tables, seeded from exchange publications, each entry citing its source document. `exchange-calendars` (Apache-2.0) is used as a **test-only** cross-check. Every disagreement must be listed with an explanation, or the check fails |
| Alternatives | Use the library as the source; buy a vendor calendar; store only today's opening hours per venue |
| Evidence | Probe of `exchange-calendars` 4.13.4: it has a BSE calendar (`XBOM`) but none for NSE. The BSE calendar reports no session on 2024-03-02 and 2026-02-01, when NSE and BSE did trade ([NSE circular](https://nsearchives.nseindia.com/content/circulars/MSD60929.pdf), [NSE circular](https://nsearchives.nseindia.com/content/circulars/FAOP72352.pdf)). Using it as the source would reject real bars |
| Effective dates | Every schedule and market rule has a range `[effective_from, effective_to)`: regular hours, session phases, closing-price method, trading groups, price bands, settlement cycle, and the time zone rule used. A session on day D uses the rule in force **on D** |
| No retroactive use | There is no "current rule" lookup. A day with no rule, or with two, raises an error. QEQ never falls back to the nearest or latest rule. Seeds start only where a source document exists, and earlier years are `unverified` |
| Two different questions | "Which rule governed D?" uses the effective range. "Was that rule already announced at K?" uses `available_at` (P2-D04). Both are asked: a decision at K may only use future hours that were announced by K |
| Stored instants | Each session stores its opening and closing instants in UTC, computed once with a named time zone database version. A later change to that database cannot move old sessions silently |
| Session phases | A session has several named phases (pre-open, continuous, closing auction, post-close), not only an open and a close |
| US session date | Since 6 December 2026 Nasdaq and NYSE Arca trade 23 hours a day. [Trades from 21:00 to midnight Eastern carry the next day's trade date](https://www.nyse.com/publicdocs/nyse/NYSE_Extended_Hours_Trading_FAQ.pdf). `session_date` is therefore the exchange's **trade date**, never a date computed from a timestamp. The new rule applies only from its effective date |
| Versions | `CalendarRef(calendar_id, version)` pins content (P1-D21). Any change creates a new version, and old versions stay readable. A late holiday carries its own `available_at` |
| Outside a session | `session_open` and `session_close` raise `NotFoundError` for a day that is not a session. An empty range returns an empty sequence; a reversed range raises |
| Reasons | In 2026 alone the NSE close changed its method once and its time twice. Applying today's rule to 2025 would give every bar a wrong close time and a wrong meaning |
| Consequences | QEQ carries the work of maintaining calendars, including each new circular. In return, a wrong session is a data correction with a source, not a hidden library change |
| Migration | None |
| Tests | Named special sessions, half days, daylight saving; the day before, on and after each rule change; a day without a rule; late holidays at K before and after the announcement; an old calendar version returns old results; explained cross-check differences |

**Example of effective dating: closing price of NSE stocks that have futures and options**

| Effective from | Effective to | Method | Determined between (India time) | Source status |
|---|---|---|---|---|
| Start of the seeded history | 2026-08-03 | Average price of the last 30 minutes | 15:00 and 15:30 | Broker page; circular needed |
| 2026-08-03 | 2026-12-07 | Closing auction | [15:15 and 15:35](https://www.kotakneo.com/bulletins/closing-auction-session-explained/) | Broker page; circular needed |
| 2026-12-07 | Open | Closing auction | [15:30 and 15:40](https://support.zerodha.com/category/trading-and-markets/trading-faqs/general/articles/closing-auction-session) | Broker page; circular needed |

Other NSE stocks keep the 30-minute average, so the rule also depends on the stock's trading group on that date. If the group is unknown, the method is `unspecified`, and availability uses the latest possible time. P2-I04 seeds from the SEBI and exchange circulars, not from these pages.

### 3.14 P2-D14 — Data sources (OD-004)

| Item | Content |
|---|---|
| Selected | Stage 1: local file import with a declared mapping, plus a provider-specific decoder for NSE's end-of-day "bhavcopy" files that the owner downloads. Stage 2: a provider-neutral network framework tested against a local fake server. Stage 3 (conditional): one US adapter, with **Tiingo as the candidate** |
| Alternatives | Start with a paid vendor; scrape websites; unofficial wrappers such as `yfinance`; wait for a full vendor decision |
| Reasons | Files work without a decision that belongs to the owner, and whole-market files control survivorship. The rows below compare the candidates |
| Why files first | They need no account, key or network, work for any vendor the owner later picks, and meet FR-DATA-001 |
| Why NSE daily files | One file covers every security that traded that day, including those delisted later, so a full archive is free of survivorship bias for its dates (P2-D18) |
| Why Tiingo as candidate | It documents raw prices, dividends and split factors as separate fields, and has a free plan. [Its terms](https://api.tiingo.com/documentation) allow internal and personal use without redistribution. Limits: the free plan covers [500 symbols a month](https://businessquant.com/resources/eod-stock-data-apis) according to a third-party comparison, and [delisted data exist only for tickers that were not reused](https://api.tiingo.com/documentation/appendix/symbology), so it is **not** survivorship-free |
| Why not EODHD now | Paid; split-adjusted volume; splits and dividends only for [delistings after 2018](https://eodhd.com/financial-apis/delisted-stock-companies-data-2) |
| Why not `yfinance` or scraping | No documented contract, no licence for the data, and silent changes |
| Not decided here | Accepting any provider's terms, creating an account, and any payment belong to the owner (section 5). NSE's published [data policy](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/NSE_Data_Sharing%26Usage_Policy.pdf) does not address website downloads directly, and the website's terms of use could not be read during planning. QEQ will not automate downloads from NSE unless the owner confirms that the terms allow it |
| Consequences | Real data depend on files the owner supplies. US coverage starts late or incomplete, and FR-DATA-001 is met without any network provider |
| Migration | Adapters are additive |
| Tests | One provider contract suite for every adapter. Fixtures are synthetic; no provider data is committed |

### 3.15 P2-D15 — Dataset approval rule (**approved by the owner, 2026-12-22**)

| Item | Content |
|---|---|
| Status | **Approved by the owner on 2026-12-22, with the four clarifications below.** It amends the timing in OD-029, which is also an owner decision |
| Question | OD-029 (2026-12-19) required an owner-approved assessment of every provider and dataset *before P2*. No real dataset had been chosen when Phase 2 began |
| Alternatives | (a) Keep OD-029 as written and block all of Phase 2. (b) Assess and approve on the owner's behalf. (c) Make approval mandatory before authoritative use of each dataset |
| Selected | (c) |
| Reasons | (a) blocks infrastructure that needs no real data. (b) would invent an approval. (c) keeps the substance of OD-029 and moves only its timing |
| Consequences | Infrastructure and non-authoritative testing may proceed now. No dataset may support an authoritative result yet, because none has been approved |
| Migration | The approval ID and version are part of the snapshot manifest, so an approval produces new snapshots and never changes old ones |
| Tests | Table-driven: each status and each missing assessment part against each use; each material change below resets the status; no code path sets `owner_approved` without a reference; approvals cannot be updated or deleted; the label reaches every snapshot and report |

**The owner's clarifications (2026-12-22)**
1. An approval is specific to an identifiable provider and dataset, its coverage and its methodology.
2. Material changes trigger a reassessment and a renewed owner approval.
3. An approval must be versioned and auditable.
4. This decision does **not** approve any particular provider or dataset.

**Rule**
- **Both are mandatory** before a dataset is used for authoritative research, analytics or backtesting: a completed **revision-risk assessment**, and the **owner's recorded approval** of it. One without the other is not enough.
- **Allowed without an approved dataset:** building infrastructure; synthetic data; ingesting, inspecting and quality-checking a real dataset; exploratory output that is marked non-authoritative.
- **Authoritative** means any result that is reported, compared, used to choose a strategy or a parameter, or kept as evidence. If in doubt, it is authoritative.

| Status | Set by | Ingest and inspect | Non-authoritative tests | Authoritative use |
|---|---|---|---|---|
| None | — | No (registration needs a draft) | Synthetic data only | **Refused** |
| `proposed` | Implementer | Yes | Yes, labelled `ASSESSMENT_PENDING` | **Refused** |
| `owner_approved` | Owner's recorded decision | Yes | Yes | Allowed, within the limits of DATA §5.2.3 |
| `reassessment_required` | Software or implementer, on a material change | Yes | Yes, labelled `ASSESSMENT_PENDING` | **Refused** for data under the changed terms |
| `rejected` | Owner's recorded decision | No new batches | No | **Refused** |

**How the clarifications are carried out.** The details in this part are the implementer's, under delegation.

| Clarification | Implementation |
|---|---|
| Identifiable subject | An approval names provider, product or feed, dataset ID, coverage (venues, instrument types, first session, open or fixed end, delisted coverage) and methodology (declaration, mapping and availability-rule versions, revision basis) |
| Material change | Any change of provider, product or delivery route; wider coverage, such as a new venue, instrument type or earlier history; a changed field declaration, adjustment basis, unit, mapping, availability rule or revision basis; a documented change of the provider's method; changed licence terms; a newly found defect that affects accepted values. **If in doubt, the change is material** |
| Not material | New sessions added inside an approved coverage with an open end, and corrections recorded as revisions under unchanged methods |
| Versioned | Each approval has an ID and a version. A renewed approval is a new version and never edits the old one. A snapshot pins the version it was built under |
| Auditable | An append-only record holds the exact subject, assessment version and its content hash, decision, date and a reference to the owner's entry in `OPEN_DECISIONS.md`. A withdrawal is also a new record, and it blocks authoritative use of older snapshots too |

- **Assessment content:** availability class and rule; revision basis; revision-risk category with reasons; field declarations and gaps (P2-D11); delisted coverage; corporate-action coverage; licence limits; evidence links; known defects.
- **What an approval does not say:** that the data are complete or correct. It also does not replace the high-risk waiver of DATA §5.2.3.
- **Enforcement:** opening a snapshot for authoritative use raises an error unless every dataset in it has a valid approval for exactly its coverage and methodology.
- **Limit of the enforcement:** software can check that a reference exists, not that the owner wrote it. Review of the register entry covers that.

### 3.16 P2-D16 — Validation outcomes

| Item | Content |
|---|---|
| Question | One bad row in a file of 2 500: reject the row or the file? |
| Alternatives | Reject the whole file always; accept valid rows silently; correct the data |
| Selected | Rules have a **scope**. File-scope failures (schema, encoding, wrong date, truncated file) quarantine the batch. Row-scope blocking failures reject the row: it is stored in the rejection table with its raw text, rule and reason, and the reader reports `REJECTED` for that key. If rejected rows exceed a threshold (default 1 %, per dataset, versioned), the whole batch is quarantined |
| Reasons | A strict whole-file rule would stop ingestion each time a new security is listed. DATA §6.3 already makes an unresolved identifier blocking *for that row*. Recording every rejection keeps this from being silent |
| Never | Fill, interpolate, clip, swap high and low, drop a duplicate because it "looks the same", or change a sign. An exact duplicate row within one file is reported and rejected, since it shows a file defect. The same file ingested twice does nothing (P2-D09) |
| Bars outside the calendar | V04 rejects them, and the report groups them as *possible missing session* when many listings share the date. This is how an unrecorded special session surfaces |
| Statistics | Outlier rules (V07 to V11) compute on analytics floats obtained through the one boundary. They set flags and issues; their numbers are never stored as prices |
| Consequences | A committed batch may be incomplete by a known, listed number of rows. Anyone using it can see that through the report, the reader's status and the snapshot |
| Migration | Rule sets are versioned. Re-running a newer set adds issues and flags to new snapshots only |
| Tests | Seeded defects per rule, with a clean twin that must not trigger; threshold boundaries; every rejected row is found in the report |

### 3.17 P2-D17 — Price adjustment

| Item | Content |
|---|---|
| Selected | Raw observations stay as received (P2-D05). An adjusted value exists only as the output of a **named, versioned method**, computed on read from raw bars and the corporate actions visible at K. The caller must name the method; there is **no default** |
| Arithmetic | Factors are exact rationals. Products are exact, and the adjusted price is rounded **once**, to `float64`, inside `qeq.core.analytics`. The kernel's Decimal context refuses inexact division (ADR-0020), and rounding each factor would make the result depend on the order of actions |
| Type safety | An adjusted series is a different type from a raw one. It carries method, version, K and snapshot ID, and cannot be passed where raw prices are expected. This prevents mixing |
| Refusals | The derivation stops with an error if: a visible action of an unsupported type (rights, spin-off, merger) has an ex-date in the range; the dividend currency differs from the price currency; the previous close is missing; D ≥ P; or a split and a dividend share an ex-date and the dividend's share basis is not stated |
| Alternatives | Provider-adjusted prices; stored adjusted prices (both rejected in ADR-0009); additive adjustment; approximating rights issues |
| Reasons | A name and a version make two series comparable. A stored or unnamed "adjusted close" changes meaning without notice |
| Consequences | Adjusted prices are computed on each read and never stored as facts. Some series cannot be adjusted at all until their action type is supported, and that is reported as an error |
| Migration | A changed formula is a new method version. Old versions stay available |
| Tests | Hand-computed golden cases for each method and combination; raw rows are byte-identical before and after; order independence; K before and after each action; DC-13; a static test that no name, label or schema in `qeq.data` contains "total return" |

**Methods in Phase 2**

| Method | Version | Actions applied | Factor for earlier prices | Volume | Output label |
|---|---|---|---|---|---|
| `adj_none` | 1 | None | 1 | Unchanged | Raw price |
| `adj_split` | 1 | Split, reverse split, bonus issue, stock dividend | d/n for n new shares per d old | Divided by the same factor | Split-adjusted price |
| `adj_split_dividend` | 1 | As `adj_split`, plus cash and special dividends | also (P − D)/P, with P the last raw close before the ex-date and D the gross dividend | Split factors only | Split- and dividend-adjusted price. **Not a total return** |

**Why dividend-adjusted prices are not labelled total return**
- Example: previous close 100, dividend 2, ex-date close 99. The adjusted series rises by 99/98 − 1 = 1.0204 %. A holder who keeps the cash earned (99 + 2)/100 − 1 = 1.0000 %.
- The adjusted figure equals one specific policy: the gross dividend is reinvested on the ex-date at the price P − D, without tax or cost. Nobody can trade at that price, and the cash arrives only on the pay date.
- DATA §8 called this factor a "total-return" adjustment. That wording is corrected in this pull request.

**What a total-return method would have to state** before QEQ may use that label. None exists in Phase 2. It belongs to return construction (QUANT §5) in P3 or to the simulated cash flows of P5.
1. When cash counts: ex-date or pay date
2. Whether, when and at which price it is reinvested
3. Gross or net of withholding tax, and for whom
4. Costs of reinvestment, and fractional shares
5. Return on cash between ex-date and pay date
6. Currency of the dividend and the conversion used
7. Treatment of special dividends, returns of capital, rights and spin-offs

### 3.18 P2-D18 — Survivorship and hidden future facts

| Item | Content |
|---|---|
| Survivorship | Delisted instruments stay in the store with their full history. Each universe records completeness per venue and year: `complete`, `incomplete` or `unknown`. `complete` needs evidence, such as an uninterrupted archive of whole-market files. The snapshot carries the worst value, and anything but `complete` gives `UNIVERSE_INCOMPLETE` |
| Universes | Rule-based universes computed from point-in-time data (for example, listings that traded on a date, or the most liquid N by trailing turnover) need no constituent data. Index constituents can be imported from files and are high revision risk (DATA §5.2.3) |
| Hidden future facts | Reference data can leak the future. `valid_to` of a listing, a `delisted` status or a later ISIN tells a 2018 decision that a company disappears in 2021. The decision view returns such a field as open-ended until the fact is available at K |
| Alternatives | Filter only prices by K; leave masking to strategies |
| Reasons | Filtering prices alone would let any strategy that reads `valid_to` avoid every failure |
| Consequences | Free US data will probably be `incomplete`. That is reported, not repaired |
| Migration | None |
| Tests | A synthetic universe in which delisted names lose everything; a masking test at K one instant before and after a delisting announcement |

### 3.19 P2-D19 — Missing data

| Item | Content |
|---|---|
| Selected | For each requested listing and session, the reader returns a bar or exactly one reason: `NOT_A_SESSION`, `NOT_LISTED`, `NOT_YET_AVAILABLE`, `NO_OBSERVATION`, `REJECTED`, `WITHDRAWN` or `UNKNOWN_AVAILABILITY`. Panels are NumPy arrays plus a status array of the same shape. Missing cells hold NaN and are never readable without the status |
| Alternatives | Omit missing rows; forward-fill; zero |
| Reasons | A suspended stock, a data gap and a holiday need different treatment downstream (QUANT §4.6), and only the data layer can tell them apart |
| Leak check | A status must not reveal later events. It is computed only from the calendar and rules known at K and from facts visible at K. `NOT_YET_AVAILABLE` means that the dataset's rule time for that session is after K; `NO_OBSERVATION` means that this time has passed and nothing is visible. Whether a hidden value exists never changes the status |
| Consequences | Callers must handle a status for every cell. No later phase can forget that a value was missing |
| Migration | None |
| Tests | One test per reason; a property test that every requested cell has exactly one outcome |

### 3.20 P2-D20 — Dataframe and query engine (resolves OD-003 for Phase 2 under delegation)

| Item | Content |
|---|---|
| Selected | PyArrow for Parquet and columnar filters, NumPy for the point-in-time selection. pandas is a development dependency only, brought in by the calendar cross-check. DuckDB is not added |
| Alternatives | pandas in the pipeline (TECH §2); Polars; DuckDB SQL (DATA §5.1) |
| Reasons | The brief asks for no unnecessary dependencies, and ADR-0003 keeps kernels free of dataframes. pandas can turn integers into floats when values are missing. DuckDB would be useful, but a probe of the TESTING §8 case (500 listings × 10 years, 1.26 million rows plus corrections) took 0.25 s with PyArrow and NumPy (recently written files, so probably cached by the operating system), against a target of 2 s |
| Consequences | OD-003 stays open for research use, which P3 or P7 decides. DuckDB stays allowed by ADR-0004 and is adopted if a measured read misses its target |
| Migration | None: Parquet files are readable by all of them |
| Tests | The benchmark runs in CI's environment and is reported in the evidence pack; a contract rule forbids pandas imports in `src/qeq` |

### 3.21 P2-D21 — Currency and FX (OD-024)

| Item | Content |
|---|---|
| Selected | Bars and corporate actions stay in their own currency. Phase 2 has no base currency and no conversion inside any reader. FX fixings are stored as dated records (`FxRate`, source, fixing time, `available_at`), and rate series with their day-count and quoting basis. Conversion is an explicit call that names the fixing and returns it with the result |
| OD-024 | The register's recommendation (base currency per portfolio) is adopted. Nothing in Phase 2 depends on the owner's personal default, so OD-024 no longer blocks P2. The owner's default is still wanted before P5 |
| Cross rates | Computed only on request, marked derived, with both input fixings recorded |
| Rates as fractions | A yield quoted in per cent is stored as published, with its basis. Conversion to a per-period return belongs to QUANT §4.4 |
| Sources | File import. Candidates to assess: official USD/INR reference rates, US Treasury bill rates and Indian Treasury bill yields |
| Alternatives | Convert at ingestion; a global base currency |
| Reasons | A hidden conversion mixes two price movements in one number and hides which rate was used. Keeping the trading currency loses nothing |
| Consequences | Multi-currency users convert explicitly from P5 on. Phase 2 needs no default from the owner |
| Migration | None |
| Tests | No reader converts; a fixing published after K is invisible; an FX holiday returns the last fixing only through an explicit staleness limit |

### 3.22 P2-D22 — Network access

| Item | Content |
|---|---|
| Selected | `httpx` (BSD), synchronous, added only in P2-I17. Retry, backoff and rate limiting are a small in-house policy on the injected `Clock` and `RandomSource` ports |
| Alternatives | Standard library `urllib`; `requests`; `tenacity` for retries |
| Reasons | httpx has separate connect and read timeouts and an in-process test transport. `tenacity` reads the clock and random source itself, which QEQ's static rules forbid |
| Error classes | `transient` (timeouts, connection errors, HTTP 5xx, and 429 with its `Retry-After`): retried with bounded backoff. `authentication` (401, 403) and `not_entitled`: never retried. `quota_exhausted`: stop, keep the cursor. `not_found`: a recorded result, not an empty series. `invalid_request`, `malformed_payload` and `contract_drift` (unknown or missing fields): stop, quarantine the payload |
| Incremental state | A cursor per dataset and request group advances only in the transaction that commits the data. Pagination is complete only when the provider's end condition is met; a short page is not taken as the end |
| Secrets | `SecretStr` settings read from the environment (the operating system's key store from P9, SEC §4). Tokens go in headers, never in URLs. They are removed from logs, raw metadata, errors and fixtures. Redirects to another host are refused |
| Limits | HTTPS only, TLS verification always on, a host allow-list per adapter, and size limits on responses and decompressed archives |
| Consequences | QEQ maintains a small retry policy of its own. Fetching is sequential and slow by design, to respect provider limits |
| Migration | None |
| Tests | Fake server for every error class; a planted token never appears in any output; interruption at each page resumes without loss or duplicates |

### 3.23 P2-D23 — Module placement

| Item | Content |
|---|---|
| Selected | `qeq.data` stays free of I/O: ports, records, decoders from bytes, mappings, rules, point-in-time selection and adjustment. `qeq.infra` holds PostgreSQL, file stores and HTTP. `qeq.app` orchestrates and owns transactions. `qeq.cli` calls `qeq.app`. `qeq.bootstrap` wires them |
| Alternatives | Provider adapters with I/O in `qeq.data.providers` (REPO §3) |
| Reasons | Decoders become pure functions that are easy to test with bytes. The Phase 1 rule that only `qeq.infra` touches files, network and databases stays true |
| Contracts | Contract C11 since P2-I01. No existing import contract changes. New contracts forbid `sqlalchemy`, `alembic`, `psycopg`, `httpx` and `pandas` outside their allowed packages, closing a gap listed in REPO §4. `pyarrow` is allowed in `qeq.data` (tables in memory) and `qeq.infra` |
| Consequences | REPO §3 changes: transport code moves out of the planned `qeq.data.providers`. Adding a provider touches two packages |
| Migration | REPO §3 is amended as modules are created |
| Tests | A deliberate violation of each new contract fails the check |

### 3.24 P2-D24 — Retention, backup and integrity

| Item | Content |
|---|---|
| Retention | Raw and curated files, catalog and reference data: indefinite. Quarantine: one year (DATA §3). Staging leftovers and unregistered files: removable after 24 hours. Files referenced by a snapshot are never removed. If a licence requires deletion, a recorded purge marks the affected snapshots `NOT_RECONSTRUCTABLE` |
| Integrity | `qeq data verify` checks file presence and checksums, logical hashes, key uniqueness, canonical bytes against columns, foreign keys to raw files and snapshot manifests. It reports and never repairs |
| Backup | `pg_dump` plus a checksum-verified copy of immutable files (SEC §10). Phase 2 delivers the documented procedure and one restore drill in CI on synthetic data |
| Alternatives | Automatic repair; time-based deletion of raw data |
| Reasons | Reproducing an old result needs the old inputs. A repair that runs by itself could hide the defect it repairs |
| Consequences | Storage only grows. Deletion for licence reasons is possible, but it is visible in every affected snapshot |
| Migration | None |
| Tests | One corruption per check must be reported; restore drill reproduces snapshot IDs |

### 3.25 P2-D25 — Frequencies, trades and quotes

| Item | Content |
|---|---|
| Selected | Phase 2 ingests **daily** bars of equities and ETFs only. A `BarFrequency` value is part of each dataset declaration, with `daily` as its only accepted member. Trades and quotes are not ingested. `QuoteObservation` stays a value type without storage (OD-005) |
| Kept open | Intraday bars will be another dataset type with interval start and end. Futures, FX and digital assets reuse listing keys, per-dataset scale, explicit non-positive prices and calendars with a daily cut. No table, class or branch for them is added now |
| Alternatives | Build intraday storage now; add empty placeholders |
| Reasons | The brief asks for extensibility without early implementation. Unused code cannot be shown to be correct |
| Consequences | Strategies that need intraday data must wait for P11. Dataset declarations already name their frequency, so none has to be reinterpreted then |
| Migration | New dataset types are additive |
| Tests | Registration refuses other frequencies and other asset classes |

## 4. Specification changes these decisions require

| Document | Change | Decision | Increment |
|---|---|---|---|
| DATA §4.5 | Price, volume and turnover columns become exact decimals; `status`, `recorded_at` and `revision_cause` added | P2-D03, D05, D06 | P2-I07 |
| DATA §4.8, §5.1, §5.2, §8 | Three separate times; visibility uses `available_at` for reference data and corporate actions too; own revision for the end of a range | P2-D04 | P2-I02 (**done**) |
| DATA §5.1 | Latest knowable vintage instead of highest revision | P2-D06 | P2-I12 |
| DATA §8 | The dividend factor is no longer called "total-return" | P2-D17 | **Done in this pull request** (wording only) |
| DATA §8 | Named methods, exact factors and refusal conditions | P2-D17 | P2-I13 |
| DATA §4.2, §9 | Effective-dated rules without fallback, session phases, closing-price rules, trade-date definition | P2-D13 | P2-I04 |
| DATA §5.2.1 | Availability rule per dataset; 30 minutes is only a lower bound | P2-D12 | P2-I05 |
| DATA §5.2.3, ROADMAP P2, ADR-0005 | OD-029's approval is needed before authoritative use of each dataset | P2-D15 | **Done in this pull request** |
| DATA §5.3 | Correction causes | P2-D06 | P2-I10 |
| DATA §5.4 | Snapshot identity from logical partition hashes; determinism separated from completeness, checks and approval | P2-D10 | P2-I16 (**done**; new ADR-0021) |
| DATA §6.1, §6.2, §7 | A batch may hold several raw files; adapters split into decoder and transport; rule scope and rejection threshold | P2-D14, D16, D23 | P2-I06, I08, I09 |
| TECH §2 | PostgreSQL 17; pandas and DuckDB not in Phase 2 | P2-D07, D20 | P2-I01 (**done**) |
| TESTING §3, §11 | Integration tests on Windows and Linux on every pull request | P2-D08 | P2-I01 (**done**) |
| REPO §3, §4 | New modules; third-party import contracts | P2-D23 | Each |
| ADR-0003, ADR-0004, ADR-0005 | Amendments for P2-D03 and P2-D04; a new ADR for P2-D10 | P2-D03, D04, D10 | P2-I02, I07, I16 |

## 5. Decisions only the owner can make

The rule in question 3 was decided on 2026-12-22. None of the open questions blocks the first increments. "Needed before" names the first point that cannot pass without an answer.

| # | Question | Why it is the owner's | Needed before |
|---|---|---|---|
| 1 | Which real datasets will be used? Do you hold, or may you download, NSE end-of-day files under NSE's terms? | Terms of use and data access are in your name | Real Indian data in P2-I08; phase acceptance |
| 2 | Do you accept Tiingo's terms and want to create an account (free plan), or prefer another US source? | Account, terms and any payment | P2-I18 |
| 3 | Approve or reject each dataset assessment under P2-D15. The rule itself is **approved (2026-12-22)**; no provider or dataset is approved yet | OD-029 and P2-D15 reserve it to you | Authoritative use of that dataset |
| 4 | Is incomplete US delisted coverage acceptable for R1, labelled as such, or is a paid survivorship-free source wanted? | Cost against research validity | Phase acceptance |
| 5 | Phase 1 acceptance and your Windows evidence (AC-P1-02, AC-P1-17) | Only you can produce and decide it | Phase 2 acceptance |
| 6 | Your default base currency (OD-024) | Personal preference | P5 |

## Change log

| Version | Change |
|---|---|
| 0.3.1 (2026-12-22) | Implementation details of P2-I01 recorded in P2-D07, P2-D08 and P2-D23. No decision changed |
| 0.3.0 (2026-12-22) | **P2-D15 approved by the owner** with four clarifications, and rewritten to carry them out. NSE field semantics marked as not verified, with a merge gate. Package approved in principle; the other 24 decisions keep their delegated label |
| 0.2.0 (2026-12-22) | Owner's review conditions on PR #17. **Changed:** P2-D02 (ownership table), P2-D04 (three times, separate revision for the end of a range), P2-D05, P2-D06 (selection rule corrected), P2-D07 (overlap constraint moved to a current-state table), P2-D10 (hash per partition; determinism separated from completeness and accuracy), P2-D11 (per-field findings), P2-D12, P2-D13 (effective dates, no fallback), P2-D15 (from decided to **proposed**), P2-D17 (method table, no total-return label), P2-D19 (status rule). No decision added or removed |
| 0.1.0 (2026-12-22) | Initial planning version |
