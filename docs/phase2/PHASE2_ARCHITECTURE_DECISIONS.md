# QEQ — Phase 2 Architecture Decisions

| Field | Value |
|---|---|
| Status | **Planning record, awaiting planning review.** P2-D01 to P2-D25 were decided by the implementer under the owner's delegation of 2026-12-22. **None of them is an owner approval**, and nothing here has been reviewed by the owner or an independent reviewer. Items that only the owner can settle are in section 5 |
| Version | 0.1.0 (2026-12-22) |
| Related | [Implementation plan](PHASE2_IMPLEMENTATION_PLAN.md) · [Task breakdown](PHASE2_TASK_BREAKDOWN.md) · [Acceptance criteria](PHASE2_ACCEPTANCE_CRITERIA.md) · [Test strategy](PHASE2_TEST_STRATEGY.md) · `OPEN_DECISIONS.md` · `DATA_ARCHITECTURE.md` |

## 1. How to read this document

- **Authority.** The owner's Phase 2 brief (2026-12-22) delegates routine architecture and implementation decisions. Every decision below carries the label *Decided (delegated)*. The owner or a reviewer can overturn any of them in the planning review at no cost, because no Phase 2 code exists.
- **Format.** Each decision gives the alternatives, the selection, the reasons, the consequences, the migration implications and the tests it needs.
- **Specifications.** Where a decision changes an accepted Phase 0 document, section 4 lists the change. The document is amended in the increment that implements the change, through the process in the docs README, never silently.
- **ADRs.** Three decisions (P2-D03, P2-D04 and P2-D10) are architectural and get a new or amended ADR in the increment that implements them. By P1-D11 each stays *Proposed* until the owner accepts the phase.
- **Evidence labels.** "Probe" means a throwaway measurement that the implementer ran in a Linux cloud workspace on 2026-12-22. A probe informs the decision; it is not acceptance evidence, and the increment repeats it as a test or benchmark.

## 2. Summary

| ID | Decision | Selected | Implemented in |
|---|---|---|---|
| P2-D01 | Entering Phase 2 while Phase 1 is not accepted | Proceed on the owner's authorisation; record the open items | Planning |
| P2-D02 | Storage model | PostgreSQL for reference data and catalog, Parquet for bulk series (ADR-0004 kept) | P2-I01, I03, I07 |
| P2-D03 | Numeric type of stored prices | Exact `decimal128`, not `float64` | P2-I07 |
| P2-D04 | Clocks | `available_at` (world) and `recorded_at` (QEQ) on every fact | P2-I02 |
| P2-D05 | Keys, revisions and withdrawals | Append-only revisions; a withdrawn bar is a revision, not a deletion | P2-I07, I10 |
| P2-D06 | What a correction means | Three causes with different availability rules | P2-I10 |
| P2-D07 | Database stack | PostgreSQL 17, SQLAlchemy Core, Alembic, psycopg 3 | P2-I01, I03 |
| P2-D08 | PostgreSQL in CI | Same major version on Windows and Linux from official sources, on every pull request | P2-I01 |
| P2-D09 | Atomicity across files and database | Write, fsync, rename, then register in one transaction | P2-I07 |
| P2-D10 | Snapshot identity | Hash of logical content, not of file bytes | P2-I07, I16 |
| P2-D11 | Meaning of provider fields | Per-field declaration; undeclared means rejected | P2-I05 |
| P2-D12 | Modelled availability | One rule per dataset, never earlier than the provider's correction window | P2-I05, I12 |
| P2-D13 | Calendars (OD-013) | Own versioned tables with session phases and closing-price rules | P2-I04 |
| P2-D14 | Data sources (OD-004) | File import first; one network adapter only after the owner accepts its terms | P2-I08, I18 |
| P2-D15 | Dataset assessments (OD-029) | Unapproved datasets can be ingested but never support authoritative results | P2-I05, I16 |
| P2-D16 | Validation outcome | Detect, record, reject or flag; never repair | P2-I09, I11 |
| P2-D17 | Price adjustment | Derived on read, exact rational factors, three named methods | P2-I13 |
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
| Consequences | Two stores must be kept consistent (P2-D09). Parquet cannot enforce uniqueness, so QEQ must (P2-D05) |
| Migration | New schemas only; there is no existing data. Moving bars into PostgreSQL later stays possible because the logical row format (P2-D10) is independent of Parquet |
| Tests | Crash and recovery tests; uniqueness tests; benchmark against TESTING §8 |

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

### 3.4 P2-D04 — Two clocks on every fact

| Item | Content |
|---|---|
| Question | Which time decides whether a past decision may see a fact? |
| Defect found | `CorporateAction` has one knowledge field, `recorded_at`, defined as when QEQ recorded the action. DATA §8 filters adjustments by `recorded_at` ≤ K. A 2015 split loaded in 2027 would therefore be invisible to every simulated decision before 2027, and unadjusted prices would be used without any error. The same applies to backfilled listings, identifiers, calendars and memberships. DATA §5.2.1 already describes the right rule for corporate actions (announcement date, or the session before the ex-date), but the record has nowhere to store the result |
| Alternatives | (a) Overwrite `recorded_at` with a modelled time. (b) Two separate clocks. (c) Ignore knowledge time for reference data |
| Selected | (b). `available_at` with an `availability_class` says when the world could have known the fact, and **decides visibility** at knowledge time K. `recorded_at` says when QEQ stored it, and **decides snapshot membership** |
| Reasons | (a) destroys the audit trail. (c) is look-ahead. With two clocks, a historical read stays reproducible (snapshot) and honest (availability) at the same time |
| Consequences | `CorporateAction` gets schema version 2 with both fields. Version 1 still decodes, with class `UNKNOWN`, because its availability was never stated. Reference tables carry both columns. Corporate actions with `UNKNOWN` availability make a run non-authoritative (DATA §5.2.3) |
| Migration | No stored version 1 data exists outside tests. The version 1 golden cases stay, and version 2 gets its own |
| Tests | Canary: an action backfilled today is visible at a past K after its modelled availability, and invisible before it. Snapshot test: a later backfill does not change an earlier snapshot |

### 3.5 P2-D05 — Keys, revisions and withdrawals

| Item | Content |
|---|---|
| Question | What identifies a bar, and how is it changed? |
| Selected | Key: `(dataset_id, listing_id, session_date)`. Row identity: the key plus `revision`, starting at 0 (DATA §4.5). Rows are never updated or deleted. If a provider stops serving a bar that QEQ holds, the next revision has status `withdrawn` and no values |
| Alternatives | (a) Overwrite. (b) Delete withdrawn bars. (c) Key without the dataset |
| Reasons | (a) and (b) are silent provider revisions. (c) would merge two providers' bars for one listing; choosing between sources must be explicit |
| Uniqueness | Enforced three times: (1) at commit, under a lock per dataset and partition, new keys are checked against registered files; (2) the reader raises on a repeated row identity, and never picks one; (3) the integrity command scans all partitions |
| Consequences | Repository revisions of reference records still start at 1 (`PERSISTENCE_CONTRACT.md`). The two numberings are never compared |
| Migration | None |
| Tests | Duplicate within a file, across files, across batches and under concurrent commits; withdrawal followed by reappearance |

### 3.6 P2-D06 — What a correction means

| Cause | Example | `available_at` of the new revision |
|---|---|---|
| `provider_correction` | A later download returns a different close | Receipt time of the changed value. Class `OBSERVED` only if the previous successful check was within the dataset's contemporaneity window; otherwise `MODELLED`, because the receipt is then only an upper bound |
| `mapping_correction` | QEQ read volume in lots as shares | Same as the revision it replaces: the world knew the right value all along. Only snapshots taken afterwards include it |
| `manual_correction` | The owner corrects a value from an exchange document | Stated by the owner with a source reference; otherwise as `mapping_correction`. Always listed in the quality report |

| Item | Content |
|---|---|
| Alternatives | One rule for all causes (DATA §5.3 describes only the first) |
| Reasons | Treating QEQ's own mapping error as new market information would leave the wrong value in every historical decision |
| Detecting silent revisions | Every incremental fetch re-reads an overlap window (default 30 sessions). A scheduled full re-verification compares history. Differences become revisions and quality issues, never replacements. EODHD, for example, [documents](https://eodhd.com/help/methodology) that corrections overwrite earlier values and are not versioned |
| Consequences | `LATEST_ONLY` sources become partly vintaged from the day QEQ starts observing them. Earlier history stays `LATEST_ONLY` |
| Migration | None |
| Tests | One case per cause at K before, at and after the correction; an unchanged re-fetch writes nothing |

### 3.7 P2-D07 — Database stack

| Item | Content |
|---|---|
| Selected | PostgreSQL **17**; SQLAlchemy 2 Core (no ORM); Alembic; psycopg 3 with binary wheels |
| Alternatives | PostgreSQL 16 or 18; raw SQL; an ORM; asyncpg or pg8000; SQLite |
| Reasons | Version: 17 is the major version preinstalled on GitHub's Windows runner today (17.12), so both CI platforms can match it without third-party builds (P2-D08). Core keeps SQL explicit, and domain records stay the frozen dataclasses of ADR-0018. An ORM's identity map and change tracking work against append-only data. SQLite was rejected in ADR-0004 |
| Schema rules | Schemas `ref` and `catalog`. Exact `numeric`, `date`, `timestamptz`, `uuid`; no float columns. Validity ranges use `daterange` with exclusion constraints (extension `btree_gist`), so overlapping identifiers are refused by the database as well as the adapter. Foreign keys everywhere |
| Record of truth | Each reference record is stored as its canonical bytes and content hash (ADR-0019) plus typed columns derived from it by one function. The integrity command re-derives and compares them |
| Append-only | The application role has `INSERT` and `SELECT` on append-only tables, no `UPDATE`, `DELETE` or `TRUNCATE`. Triggers refuse those statements for other roles too. Migrations run under a separate role |
| Transactions | Serialisable isolation. Serialisation failures are retried by the application service, at most three times, for idempotent operations only |
| Licences | SQLAlchemy and Alembic MIT; psycopg LGPL-3.0-only, used unmodified as a library. The owner should note it when choosing QEQ's licence (OD-018) |
| Consequences | QEQ needs a running server from P2-I03 on. Two representations of a reference record must agree, so the integrity command compares them. Forward-only migrations mean that recovery is a restore |
| Migration | Forward-only migrations, each tested on an empty and on a seeded database |
| Tests | The Phase 1 persistence contract suite against PostgreSQL; constraint and permission tests that bypass the adapter |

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

### 3.10 P2-D10 — Snapshot identity

| Item | Content |
|---|---|
| Question | DATA §5.4 hashes file IDs and checksums. File IDs are random, and Parquet bytes depend on the writer version, so rebuilding identical data from raw files would give a new ID |
| Alternatives | (a) As specified. (b) A hash of logical content. (c) Both in one ID |
| Selected | (b). Each curated file has a **logical hash**: SHA-256 over its rows in key order, each in canonical encoding, with values, `available_at`, class, revision, status and flags. Batch IDs, `recorded_at` and file names are left out. `snapshot_id` is the content hash of a canonical manifest |
| Manifest content | Dataset and schema version; sorted partition hashes; knowledge ceiling; hash of the reference records used (instruments, listings, identifiers, calendars, corporate actions, memberships); availability-rule, mapping and rule-set versions; raw-file checksums; assessment status; availability profile |
| Physical integrity | File checksums are kept in the catalog and verified separately |
| Reasons | The ID then answers "is this the same data?", not "is this the same file?". It survives a PyArrow upgrade and a restore |
| Limits | Rebuilding needs the same reference data, because internal IDs are generated once. Raw files plus a reference backup are therefore the minimum for reconstruction |
| Consequences | Every curated row is hashed once at ingestion, which costs time on large backfills. Losing the reference data means losing reproducibility, so it belongs in every backup |
| Migration | Amends DATA §5.4 before any snapshot exists |
| Tests | Golden manifest and ID, equal on Windows and Linux; same ID after rebuilding from raw; a different ID when any single value, time, flag or rule version changes |

### 3.11 P2-D11 — Declared meaning of provider fields

| Item | Content |
|---|---|
| Question | What does a provider's "volume" or "close" mean? |
| Evidence | [EODHD's methodology page](https://eodhd.com/help/methodology) says its open, high, low and close are raw, but its volume is split-adjusted. "This provider is unadjusted" would be true for prices and false for volume |
| Selected | Every dataset has a versioned declaration, and it states for **each field**: adjustment basis (raw, split, split and dividend); unit and scale; currency rule; session scope (regular session, or including extended and overnight trading); price source (auction, last trade, consolidated, average); and whether the value is reported or derived |
| Rule | `bar_daily` accepts only fields declared raw. A field with any other or no declaration is refused at registration. Provider-adjusted fields may go to a separate `adjusted_by_provider` dataset, which cannot feed authoritative results |
| Undoing an adjustment | Not done automatically. Dividing a split-adjusted volume back to raw needs the provider's exact split list. If ever done, it is a derived dataset with its own transformation record |
| Alternatives | One adjusted/unadjusted flag per dataset; prose documentation |
| Consequences | A new provider needs real assessment work before its first row |
| Migration | None |
| Tests | Registration refuses undeclared and adjusted fields; a statistical check flags volume that jumps by exactly the split ratio on ex-dates |

### 3.12 P2-D12 — Modelled availability per dataset

| Item | Content |
|---|---|
| Question | DATA §5.2.1 models daily bars as available 30 minutes after the close |
| Evidence | [Tiingo documents](https://www.tiingo.com/documentation/end-of-day) that most US prices are ready around 17:30 Eastern, 90 minutes after the close, and that exchange corrections may arrive until 20:00 Eastern. With the default, a backtest would trade at 16:30 on values that did not exist |
| Selected | Each dataset has its own named, versioned rule. The rule is never earlier than the provider's documented publication time **or** the end of its same-day correction window, because the stored value may already contain those corrections. Without documentation, the rule is the open of the next session |
| Alternatives | Keep one global default; one lag per venue |
| Consequences | The 30-minute default remains only as a lower bound. Decisions based on such data are timed in the evening or before the next open, which still allows next-open execution (BT §4). BT's timing rule T5 already reads the lag from configuration, so no backtest rule changes |
| Migration | Changing a rule creates new snapshots, never edits old ones: `available_at` is stored in the row |
| Tests | Rule tests across daylight-saving changes, half days and special sessions; a dataset without a rule cannot be registered |

### 3.13 P2-D13 — Calendars and closing prices (resolves OD-013 under delegation)

| Item | Content |
|---|---|
| Selected | QEQ's own bitemporal tables, seeded from exchange publications, each session citing its source document. `exchange-calendars` (Apache-2.0) is used as a **test-only** cross-check. Every disagreement must be listed with an explanation, or the check fails |
| Alternatives | Use the library as the source; buy a vendor calendar |
| Evidence | Probe of `exchange-calendars` 4.13.4: it has a BSE calendar (`XBOM`) but none for NSE. The BSE calendar reports no session on 2024-03-02 and 2026-02-01, when NSE and BSE did trade ([NSE circular](https://nsearchives.nseindia.com/content/circulars/MSD60929.pdf), [NSE circular](https://nsearchives.nseindia.com/content/circulars/FAOP72352.pdf)). Using it as the source would reject real bars |
| Session phases | A session has several named phases (pre-open, continuous, closing auction, post-close), not only an open and a close |
| Closing-price rule | Reference data by venue, trading group and effective date. NSE needs this now. The close was the average price of the last 30 minutes. From 3 August 2026, stocks with futures and options closed by auction [between 15:15 and 15:35](https://www.kotakneo.com/bulletins/closing-auction-session-explained/). From 7 December 2026 the auction runs [between 15:30 and 15:40](https://support.zerodha.com/category/trading-and-markets/trading-faqs/general/articles/closing-auction-session). One series therefore contains three kinds of close. When a listing's group on a date is unknown, the method is `unspecified` and the latest possible time is used. These broker pages are leads; P2-I04 seeds from the SEBI and exchange circulars |
| US session date | Since 6 December 2026 Nasdaq and NYSE Arca trade 23 hours a day. [Trades from 21:00 to midnight Eastern carry the next day's trade date](https://www.nyse.com/publicdocs/nyse/NYSE_Extended_Hours_Trading_FAQ.pdf). `session_date` is therefore the exchange's **trade date**, never a date computed from a timestamp. Regular hours and the closing auction are unchanged |
| Versions | `CalendarRef(calendar_id, version)` pins content (P1-D21). Any change creates a new version. A late holiday carries its own `available_at` |
| Outside a session | `session_open` and `session_close` raise `NotFoundError` for a day that is not a session. An empty range returns an empty sequence; a reversed range raises |
| Consequences | QEQ carries the work of maintaining calendars, including each new circular. In return, a wrong session is a data correction with a source, not a hidden library change |
| Migration | None |
| Tests | Named special sessions, half days, daylight saving, late holidays at K before and after the announcement, explained cross-check differences |

### 3.14 P2-D14 — Data sources (OD-004)

| Item | Content |
|---|---|
| Selected | Stage 1: local file import with a declared mapping, plus a provider-specific decoder for NSE's end-of-day "bhavcopy" files that the owner downloads. Stage 2: a provider-neutral network framework tested against a local fake server. Stage 3 (conditional): one US adapter, with **Tiingo as the candidate** |
| Alternatives | Start with a paid vendor; scrape websites; unofficial wrappers such as `yfinance`; wait for a full vendor decision |
| Why files first | They need no account, key or network, work for any vendor the owner later picks, and meet FR-DATA-001 |
| Why NSE daily files | One file covers every security that traded that day, including those delisted later, so a full archive is free of survivorship bias for its dates (P2-D18) |
| Why Tiingo as candidate | It documents raw prices, dividends and split factors as separate fields, and has a free plan. [Its terms](https://api.tiingo.com/documentation) allow internal and personal use without redistribution. Limits: the free plan covers [500 symbols a month](https://businessquant.com/resources/eod-stock-data-apis) according to a third-party comparison, and [delisted data exist only for tickers that were not reused](https://api.tiingo.com/documentation/appendix/symbology), so it is **not** survivorship-free |
| Why not EODHD now | Paid; split-adjusted volume; splits and dividends only for [delistings after 2018](https://eodhd.com/financial-apis/delisted-stock-companies-data-2) |
| Why not `yfinance` or scraping | No documented contract, no licence for the data, and silent changes |
| Not decided here | Accepting any provider's terms, creating an account, and any payment belong to the owner (section 5). NSE's published [data policy](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/NSE_Data_Sharing%26Usage_Policy.pdf) does not address website downloads directly, and the website's terms of use could not be read during planning. QEQ will not automate downloads from NSE unless the owner confirms that the terms allow it |
| Consequences | Real data depend on files the owner supplies. US coverage starts late or incomplete, and FR-DATA-001 is met without any network provider |
| Migration | Adapters are additive |
| Tests | One provider contract suite for every adapter. Fixtures are synthetic; no provider data is committed |

### 3.15 P2-D15 — Dataset assessments (OD-029)

| Item | Content |
|---|---|
| Question | OD-029 requires an owner-approved assessment of every provider and dataset. The owner has not made one, and it cannot be delegated away silently |
| Alternatives | (a) Block all of Phase 2. (b) Assess and approve on the owner's behalf. (c) Build against synthetic data and gate real datasets in the software |
| Selected | (c). Each dataset has an assessment record (availability class and rule, revision basis, revision risk, delisted coverage, licence, evidence links) with status `proposed`, `owner_approved` or `rejected`. Only the owner's recorded decision sets `owner_approved` |
| **Conflict with an owner decision** | OD-029 asks for the approved assessments *before P2*. This decision applies the condition per dataset, before authoritative use, because no real dataset has been chosen yet and the owner has since authorised Phase 2 to begin. The substance (owner approval of each dataset) is unchanged, but its timing moves. **The owner is asked to confirm this** (section 5, question 3) |
| Consequences | An unapproved dataset can be ingested and inspected. Its snapshots carry `ASSESSMENT_PENDING` and cannot support authoritative results. The brief is met without inventing an approval |
| Migration | The status is part of the snapshot manifest, so approval produces new snapshots |
| Tests | No code path sets `owner_approved` without an approval reference; pending datasets are labelled through to the snapshot |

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
| Selected | Adjusted series are derived on read from raw bars and corporate actions visible at K. Three methods, each with version 1: `adj_none`, `adj_split` (splits, reverse splits, bonus issues, stock dividends) and `adj_split_dividend` (also cash dividends). The caller must name one; there is **no default** |
| Arithmetic | Factors are exact rationals. The split factor is d/n, and the dividend factor is (P − D)/P with decimal P and D. Products are exact, and the adjusted price is rounded **once**, to `float64`, inside `qeq.core.analytics`. The kernel's Decimal context refuses inexact division (ADR-0020), and rounding each factor would make the result depend on the order of actions |
| Not a total return | The dividend factor of DATA §8 uses only information known before the ex-date open, which suits signals. But it is not an exact total return. With a previous close of 100, a dividend of 2 and an ex-date close of 99, the adjusted series returns 99/98 − 1 = 1.0204 %, while the holder earned (99 + 2)/100 − 1 = 1.0000 %. DATA §8 calls the factor a "total-return" adjustment, and P2-I13 corrects that wording. Exact total returns must be built from raw prices and dividends. That is return construction (QUANT §5) and belongs to P3 |
| Type safety | An adjusted series is a different type from a raw one. It carries method, version, K and snapshot ID, and cannot be passed where raw prices are expected. This prevents mixing |
| Refusals | The derivation stops with an error if: a visible action of an unsupported type (rights, spin-off, merger) has an ex-date in the range; the dividend currency differs from the price currency; the previous close is missing; D ≥ P; or a split and a dividend share an ex-date and the dividend's share basis is not stated |
| Alternatives | Provider-adjusted prices; stored adjusted prices (both rejected in ADR-0009); additive adjustment; approximating rights issues |
| Volume | Divided by split factors only. Dividends never change volume |
| Consequences | Adjusted prices are computed on each read and never stored as facts. Some series cannot be adjusted at all until their action type is supported, and that is reported as an error |
| Migration | A new formula is a new method version |
| Tests | Hand-computed golden cases for each method and combination; order independence; across an ex-date the adjusted price ratio equals P_e/(P_{e−1} − D) for a dividend and P_e·n/(P_{e−1}·d) for a split; K before and after each action |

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
| Leak check | At a past K, `REJECTED`, `WITHDRAWN` and `NOT_YET_AVAILABLE` must not reveal later events: each status is computed from facts available at K. A value that exists but is not yet available is reported as `NOT_YET_AVAILABLE` only when the calendar says a bar is due; otherwise as `NO_OBSERVATION` |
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
| Contracts | No existing import contract changes. New contracts forbid `sqlalchemy`, `alembic`, `psycopg`, `httpx` and `pandas` outside their allowed packages, closing a gap listed in REPO §4. `pyarrow` is allowed in `qeq.data` (tables in memory) and `qeq.infra` |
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
| DATA §4.8, §5.1, §5.2, §8 | Two clocks; adjustment visibility uses `available_at` | P2-D04 | P2-I02 |
| DATA §8 | Exact factors and refusal conditions; the dividend factor is no longer described as a total return | P2-D17 | P2-I13 |
| DATA §4.2, §9 | Session phases, closing-price rules, trade-date definition | P2-D13 | P2-I04 |
| DATA §5.2.1 | Availability rule per dataset; 30 minutes is only a lower bound | P2-D12 | P2-I05 |
| DATA §5.3 | Correction causes | P2-D06 | P2-I10 |
| DATA §5.4 | Snapshot identity from logical hashes | P2-D10 | P2-I16 |
| DATA §6.1, §6.2, §7 | A batch may hold several raw files; adapters split into decoder and transport; rule scope and rejection threshold | P2-D14, D16, D23 | P2-I06, I08, I09 |
| TECH §2 | PostgreSQL 17; pandas and DuckDB not in Phase 2 | P2-D07, D20 | P2-I01 |
| TESTING §3, §11 | Integration tests on Windows and Linux on every pull request | P2-D08 | P2-I01 |
| REPO §3, §4 | New modules; third-party import contracts | P2-D23 | Each |
| ADR-0003, ADR-0004, ADR-0005 | Amendments for P2-D03 and P2-D04; a new ADR for P2-D10 | — | P2-I02, I07 |

## 5. Decisions only the owner can make

Question 3 asks for a confirmation in the planning review. None of the others blocks the first increments. "Needed before" names the first point that cannot pass without an answer.

| # | Question | Why it is the owner's | Needed before |
|---|---|---|---|
| 1 | Which real datasets will be used? Do you hold, or may you download, NSE end-of-day files under NSE's terms? | Terms of use and data access are in your name | Real Indian data in P2-I08; phase acceptance |
| 2 | Do you accept Tiingo's terms and want to create an account (free plan), or prefer another US source? | Account, terms and any payment | P2-I18 |
| 3 | Confirm that OD-029's approval may come before *authoritative use* of each dataset instead of before the phase (P2-D15). Later: approve or reject each assessment | OD-029 is your decision | Confirmation: planning review. Approval: authoritative use of a real dataset |
| 4 | Is incomplete US delisted coverage acceptable for R1, labelled as such, or is a paid survivorship-free source wanted? | Cost against research validity | Phase acceptance |
| 5 | Phase 1 acceptance and your Windows evidence (AC-P1-02, AC-P1-17) | Only you can produce and decide it | Phase 2 acceptance |
| 6 | Your default base currency (OD-024) | Personal preference | P5 |

## Change log

| Version | Change |
|---|---|
| 0.1.0 (2026-12-22) | Initial planning version |
