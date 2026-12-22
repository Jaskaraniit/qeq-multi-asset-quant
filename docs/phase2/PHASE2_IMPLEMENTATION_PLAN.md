# QEQ — Phase 2 Implementation Plan

| Field | Value |
|---|---|
| Status | **Planning package approved in principle by the owner (2026-12-22)**, and merged by the pull request that carries this version (#17). P2-I01 is in review; P2-I02 to P2-I16 are being implemented on stacked, unmerged branches |
| Version | 0.3.1 (2026-12-22) |
| Package | 19 increments (P2-I01 to P2-I19) · 25 decisions (P2-D01 to P2-D25) · 25 acceptance criteria (AC-P2-01 to AC-P2-25) · 14 data canaries (DC-01 to DC-14) |
| Phase | P2 — Market data infrastructure v1 |
| Baseline | `main` at `6eff5f80bc06cec5b8048e783dec240f84f9a675` |
| Companion documents | [Task breakdown](PHASE2_TASK_BREAKDOWN.md) · [Acceptance criteria](PHASE2_ACCEPTANCE_CRITERIA.md) · [Test strategy](PHASE2_TEST_STRATEGY.md) · [Architecture decisions](PHASE2_ARCHITECTURE_DECISIONS.md) |

## 1. Objective

Build a reliable, provider-neutral foundation for **daily equity and ETF data in India and the US**. After Phase 2, QEQ can:
- take a provider's file or response and keep it unchanged;
- turn it into exact, validated, unadjusted bars with full provenance;
- answer "what was known at time K?" for prices, corporate actions, listings, calendars and universes;
- derive adjusted prices without look-ahead;
- pin all of it in a snapshot that can be rebuilt to the same ID. That shows the inputs are the same, not that they are complete or right.

Phase 2 contains no metrics, portfolio construction, backtesting, strategies or trading.

## 2. Baseline and entry conditions

| Entry condition (ROADMAP §1, P2) | State on 2026-12-22 |
|---|---|
| Written authorisation | Given by the owner's Phase 2 brief |
| P1 accepted | **Not met.** Phase 1 is merged, and its final CI run (50923428740) passed on Windows and Linux. The owner has not accepted it. Work proceeds on the owner's authorisation (P2-D01), and Phase 2 cannot be accepted before Phase 1 |
| OD-013 calendar source | Decided under delegation (P2-D13) |
| OD-024 base currency | Phase 2 made independent of it (P2-D21); the owner's default is still open for P5 |
| OD-003 dataframes | Decided for Phase 2 under delegation (P2-D20) |
| OD-004 data sources | File import decided under delegation (P2-D14). **Network provider, account and terms: owner** |
| OD-029 dataset assessments | **Amended by the owner on 2026-12-22 (P2-D15).** A revision-risk assessment and a versioned owner approval are mandatory before *authoritative use* of each dataset. Infrastructure and non-authoritative testing may proceed. **No provider or dataset is approved yet** |

## 3. Scope

### 3.1 In scope

| # | Area | Content | Increments |
|---|---|---|---|
| 1 | Platform | PostgreSQL 17 gate on both CI platforms, migrations, database configuration | P2-I01 |
| 2 | Time semantics | Three separate times on every fact: event, public knowledge, QEQ's record; corporate-action schema version 2 | P2-I02 |
| 3 | Reference data | Instruments, listings, identifiers, contract specifications and provider symbols in PostgreSQL | P2-I03 |
| 4 | Calendars | NSE, BSE and US venues; session phases; effective-dated closing-price and market rules; versions | P2-I04 |
| 5 | Dataset declarations | Meaning and adjustment of each field, availability rules, capabilities, assessments | P2-I05 |
| 6 | Raw store | Immutable landing with checksums and receipt metadata; batch lifecycle | P2-I06 |
| 7 | Curated store | Exact decimal Parquet, write-then-register, logical hashes, recovery | P2-I07 |
| 8 | Providers | Adapter interface, generic file import, NSE end-of-day decoder | P2-I08 |
| 9 | Quality | Rules V01 to V12, rejections, thresholds, reports | P2-I09, P2-I11 |
| 10 | Ingestion | Idempotent pipeline, revisions, withdrawals | P2-I10 |
| 11 | Corporate actions | Storage, reconciliation with prices, point-in-time adjustment by named, versioned methods | P2-I11, P2-I13 |
| 12 | Point-in-time reads | `PitReader`, execution view, missing-data reasons, availability profile | P2-I12 |
| 13 | Universes | Point-in-time membership, completeness | P2-I14 |
| 14 | FX and rates | Fixings and risk-free series | P2-I15 |
| 15 | Snapshots | Manifest, identity, reconstruction | P2-I16 |
| 16 | Network providers | Framework; one adapter if the owner selects it | P2-I17, P2-I18 |
| 17 | Operation | CLI, integrity check, backup drill, benchmark, evidence, closeout | P2-I19 |

### 3.2 Out of scope

- Portfolio construction, metrics, backtesting, strategy research, paper or live trading, brokers.
- Futures, options, FX instruments and digital assets as traded instruments. FX *rates* are in scope as reference series.
- Intraday bars, trades, quotes and streaming data.
- Fundamentals, sector classifications and shares outstanding. They need dated releases that no assessed source provides yet.
- Applying corporate actions to positions (P5); the delisting return assumption (P5).
- Schedulers, daemons, job queues and APIs (P8). Phase 2 commands are run by hand or by the operating system's scheduler.
- Microservices, message brokers and cloud storage.

## 4. Architecture

### 4.1 Flow

```mermaid
flowchart LR
    SRC["Provider file or response"] --> RAW["Raw store<br/>unchanged bytes + SHA-256 + receipt time"]
    RAW --> DEC["Decoder<br/>bytes to provider rows"]
    DEC --> NORM["Normalisation<br/>declared mapping, IDs as of the date, exact decimals"]
    NORM --> VAL["Validation<br/>V01 to V12"]
    VAL -->|"file defect"| Q["Quarantine"]
    VAL -->|"row defect"| REJ["Rejection table"]
    VAL --> CUR["Curated store<br/>append-only revisions"]
    CUR --> CAT["Catalog registration<br/>one transaction"]
    CAT --> SNAP["Snapshot"]
    REF["Reference data<br/>listings, calendars, corporate actions, universes"] --> SNAP
    SNAP --> PIT["PitReader(K)"]
    PIT --> RAWV["Raw bars + reasons for gaps"]
    PIT --> ADJ["Adjusted series<br/>named method"]
```

**PostgreSQL and Parquet.** Observations in bulk (bars, FX fixings, rates) live only in Parquet. Facts about instruments and markets, and the catalog of what exists and counts, live only in PostgreSQL. P2-D02 has the full table.

### 4.2 Modules

All existing import contracts stay as they are (P2-D23).

| Module | Phase 2 content |
|---|---|
| `qeq.core.analytics` | Exact columnar decimal-to-float conversion; exact ratio-to-float conversion |
| `qeq.core.errors` | `DataError` family: provider, validation, integrity and quarantine errors with stable codes |
| `qeq.data.model` | The three times, corporate action version 2, sessions, dataset declarations, FX and rate records |
| `qeq.data.ports` | `ProviderAdapter`, `RawStore`, `CuratedStore`, `Catalog`, `PitReader`, further repositories |
| `qeq.data.providers` | Pure decoders and mappings |
| `qeq.data.ingest`, `qeq.data.validate` | Normalisation, rules, rule sets |
| `qeq.data.calendars`, `qeq.data.corporate_actions`, `qeq.data.universe`, `qeq.data.fx`, `qeq.data.pit` | As named in REPO §3 |
| `qeq.infra.db`, `qeq.infra.store`, `qeq.infra.http` | PostgreSQL adapters; raw and curated file stores; HTTP transport |
| `qeq.app.market_data` | Use cases: register dataset, ingest, verify, snapshot, report |
| `qeq.cli` | `qeq data …` commands |
| `migrations/` | Alembic migrations |
| `configs/venues/` | Calendar and venue seed files with source references |

### 4.3 Core interfaces (planned shape)

Names and signatures are proposals. The increment that introduces one fixes it.

```python
class ProviderAdapter(Protocol):
    """One provider. Pure: receives bytes, returns rows. Transport is separate."""

    def capabilities(self) -> ProviderCapabilities: ...
    def plan(self, request: FetchRequest, cursor: Cursor | None) -> Sequence[FetchStep]: ...
    def decode(self, payload: RawPayload) -> DecodedBatch: ...


class CuratedStore(Protocol):
    def stage(self, rows: BarTable) -> StagedFile: ...
    def publish(self, staged: StagedFile) -> CuratedFileRef: ...
    def read(self, files: Sequence[CuratedFileRef], columns: Sequence[str]) -> BarTable: ...


class PitReader(Protocol):
    """Every read names its knowledge time. There is no 'latest' default."""

    def bars(
        self, listings: Sequence[ListingId], sessions: SessionRange, *, as_of: datetime
    ) -> BarPanel: ...
    def adjusted(self, panel: BarPanel, *, method: AdjustmentMethod) -> AdjustedPanel: ...
    def corporate_actions(
        self, instrument: InstrumentId, *, as_of: datetime
    ) -> Sequence[CorporateAction]: ...
    def members(self, universe: UniverseId, on: SessionDate, *, as_of: datetime) -> Universe: ...
```

### 4.4 Database (planned tables)

| Schema | Tables |
|---|---|
| `ref` | `currency`, `exchange`, `trading_calendar`, `session`, `session_phase`, `closing_price_rule`, `trading_group_member`, `instrument`, `listing`, `instrument_identifier`, `provider_symbol`, `contract_spec`, `corporate_action`, `universe`, `universe_member`, `universe_completeness` |
| `catalog` | `provider`, `dataset`, `dataset_assessment`, `raw_object`, `ingest_batch`, `batch_event`, `batch_raw_object`, `curated_file`, `quality_issue`, `row_rejection`, `provider_cursor`, `snapshot`, `snapshot_file`, `snapshot_reference` |

Main constraints:
- `raw_object`: unique by dataset and SHA-256, so the same file is never landed twice for one dataset.
- `ingest_batch`: unique by dataset, set of raw checksums and mapping version. A second run returns the first batch.
- `curated_file`: unique path; a foreign key to its batch; row count, key range, checksum and logical hash required.
- `instrument_identifier`, `provider_symbol` and `listing`: append-only history of revisions. A current-state table for each holds the latest revision only and carries the exclusion constraint on scheme, value, venue and validity range (P2-D07).
- `session_phase`, `closing_price_rule` and `trading_group_member`: effective range required; ranges of one rule may not overlap in the current state.
- `corporate_action`: unique by ID and revision; type-specific checks repeat the kernel's rules.
- Every fact table: the event time is never null; `available_at` is null exactly when the class is `unknown`; `recorded_at` is never null and is set by QEQ.

## 5. How the plan enforces the non-negotiable rules

| Rule in the brief | Mechanism | Decision | Proof |
|---|---|---|---|
| No look-ahead | Every read names K; visibility only by `available_at`; provider-specific availability rules; future facts hidden; market rules used only from their effective date | P2-D04, D06, D12, D13, D18 | AC-P2-03, AC-P2-05, AC-P2-12, AC-P2-13 |
| No survivorship bias | Delisted history kept; completeness recorded and shown | P2-D18 | AC-P2-16 |
| No silent missing-data substitution | A reason for every missing cell; no filling anywhere | P2-D16, D19 | AC-P2-14 |
| No mixing of adjusted and unadjusted prices | Declared basis per field; separate types; named method | P2-D11, D17 | AC-P2-07, AC-P2-15 |
| No implicit currency conversion | Readers never convert; conversions name a fixing | P2-D21 | AC-P2-17 |
| No time-zone ambiguity | UTC instants; `session_date` is the exchange's trade date; IANA zones | P2-D13 | AC-P2-05 |
| No duplicate bars | Commit check, reader check, integrity scan | P2-D05 | AC-P2-09 |
| No silent provider revisions | Overlap re-reads; new revisions; withdrawals | P2-D05, D06 | AC-P2-10 |
| No unrecorded transformations | Versioned mappings, rules and methods in lineage and manifest | P2-D10, D16, D17 | AC-P2-06, AC-P2-15, AC-P2-18 |
| No assumption that provider data is right | Validation, rejection, assessment gate, cross-source check | P2-D11, D15, D16 | AC-P2-07, AC-P2-08, AC-P2-19 |

## 6. Delivery approach

- **Increments.** Nineteen, each in its own pull request from a branch `phase-2/<increment>`. P2-I18 is conditional on the owner.
- **Order.** Platform and semantics (I01–I05), storage (I06–I07), ingestion (I08–I11), point-in-time use (I12–I16), network (I17–I18), closeout (I19).
- **Per increment.** The implementer builds and tests it, writes its evidence note, and opens a pull request. Windows and Linux CI must pass. The change is then reviewed, and merged only with the owner's authorisation, given per pull request or as a standing instruction. The implementer reports its own checks as its own, never as an independent review.
- **Stacking.** Pull requests are kept unstacked where possible. If one must be stacked, `main` is merged into it after its base is squash-merged; history is never rewritten.
- **Gates.** Every Phase 1 gate stays. New gates are listed in `PHASE2_ACCEPTANCE_CRITERIA.md` §2.1. Four named merge gates (`PHASE2_ACCEPTANCE_CRITERIA.md` §2.2) cover what planning could not show: NSE field semantics (P2-I08) and the real store (P2-I07, P2-I10, P2-I16).
- **Dependencies.** Each is added in the first increment that uses it, with its reason, licence and Windows and Linux wheel check for Python 3.13 (section 7).
- **Specification changes** follow `PHASE2_ARCHITECTURE_DECISIONS.md` §4.

## 7. New dependencies

Wheel availability for CPython 3.13 on Windows and Linux was checked on PyPI on 2026-12-22 for the versions shown. The lock file is updated only in the increments named.

| Package | Checked version | Licence | Use | Increment |
|---|---|---|---|---|
| `sqlalchemy` | 2.1.10 | MIT | SQL construction, connections | P2-I01 |
| `alembic` | 1.20.1 | MIT | Migrations | P2-I01 |
| `psycopg[binary]` | 3.3.10 | LGPL-3.0-only | PostgreSQL driver | P2-I01 |
| `pyarrow` | 27.0.0 | Apache-2.0 | Parquet, columnar data | P2-I07 |
| `httpx` | 0.29.0 | BSD-3-Clause | HTTP client | P2-I17 |
| `exchange-calendars` | 4.13.4 | Apache-2.0 | Development only: calendar cross-check (brings pandas) | P2-I04 |

`pyarrow` 27.0.0 was released on 2026-12-21. P2-I07 checks the current release and its audit result again before locking a version.

Not added: pandas at run time, Polars, DuckDB, an ORM, a retry library, Testcontainers, a validation framework.

## 8. Risks

| Risk | Effect | Response |
|---|---|---|
| No real dataset is approved in time | Phase cannot show real data | All increments work on synthetic data. Real data are needed only for the owner's acceptance run (AC-P2-19) |
| Free US data lack delisted securities | Biased research | Completeness flag and label; owner question 4 |
| Indian corporate-action data are incomplete or inconsistent | Wrong adjustments | V09 reconciles prices with actions; unsupported types stop the derivation |
| Exchange rules keep changing (two NSE closing changes and US 23-hour trading in the second half of 2026) | Wrong session or close meaning | Effective-dated session phases and closing rules, seeded from circulars |
| Provider terms restrict automated download or storage | Legal exposure | Terms are reviewed by the owner before use; manual files first; no provider data in the repository |
| PostgreSQL on Windows CI changes version or fails to start | Gate failure | Version guard; the workaround is a deliberate change, never a skip |
| The full Nox run needs a local database | Friction for the owner | One setup page for the official installer and Docker; clear error text |
| CI minutes grow (database, larger tests) | Budget pressure on a private repository | Small synthetic datasets; the time per session is reported in each evidence note. P1-D09 forbids dropping Windows |
| Hashing or validation in Python is too slow for full history | Long backfills | Measured in P2-I07 and P2-I10 before optimising |
| Phase 1 defects surface | Rework | Separate correction pull requests; golden cases are still unverified |

## 9. Indicative size

The roadmap sizes P2 as L. The first milestone that shows a full path from file to point-in-time read is P2-I12, the twelfth increment.

## 10. Conditions for starting P2-I01

1. The owner has reviewed the revised planning package. **Met on 2026-12-22:** approved in principle, with P2-D15 decided.
2. The planning pull request is merged. The owner authorised the merge on 2026-12-22, after a final consistency check and green CI.

**First increment: P2-I01 — PostgreSQL platform and migration harness.** It depends on no open owner decision.

## Change log

| Version | Change |
|---|---|
| 0.3.1 (2026-12-22) | Status: P2-I01 in review. No other change |
| 0.3.0 (2026-12-22) | Package approved in principle and P2-D15 approved by the owner. Merge gates referenced. Scope, increments and order unchanged |
| 0.2.0 (2026-12-22) | Owner's review conditions on PR #17: three times, PostgreSQL and Parquet ownership, effective-dated rules, P2-D15 shown as proposed, limits of snapshot determinism. Scope and increments unchanged |
| 0.1.0 (2026-12-22) | Initial planning version |
