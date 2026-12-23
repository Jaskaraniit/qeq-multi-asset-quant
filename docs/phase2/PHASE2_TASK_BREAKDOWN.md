# QEQ — Phase 2 Task Breakdown

| Field | Value |
|---|---|
| Status | **Planning package approved in principle by the owner (2026-12-22)**, and merged by the pull request that carries this version (#17). P2-I01 to P2-I16 are being implemented on stacked, unmerged branches, as the owner asked on 2026-12-22. None is accepted. Section "Implementation notes" records what an increment fixed or changed |
| Version | 0.18.0 (2026-12-22) |
| Package | 19 increments (P2-I01 to P2-I19) · 25 decisions (P2-D01 to P2-D25) · 25 acceptance criteria (AC-P2-01 to AC-P2-25) · 14 data canaries (DC-01 to DC-14) |
| Related | [Plan](PHASE2_IMPLEMENTATION_PLAN.md) · [Acceptance criteria](PHASE2_ACCEPTANCE_CRITERIA.md) · [Test strategy](PHASE2_TEST_STRATEGY.md) · [Decisions](PHASE2_ARCHITECTURE_DECISIONS.md) |

Every increment also passes the general gate in `PHASE2_ACCEPTANCE_CRITERIA.md` §2. "Evidence" lists only what the increment adds to it. Module and class names are proposals until the increment fixes them. The canaries DC-01 to DC-14 are defined in `PHASE2_TEST_STRATEGY.md` §5.

## Overview

| ID | Increment | Depends on | Decisions |
|---|---|---|---|
| P2-I01 | PostgreSQL platform and migration harness | Planning review | P2-D02, D07, D08, D23 |
| P2-I02 | The three times and corporate actions, version 2 | Planning review | P2-D04 |
| P2-I03 | Reference data in PostgreSQL | I01, I02 | P2-D02, D04, D05, D07 |
| P2-I04 | Calendars, session phases and closing-price rules | I03 | P2-D13 |
| P2-I05 | Dataset declarations, availability rules and assessments | I04 | P2-D11, D12, D15, D25 |
| P2-I06 | Raw store and batch lifecycle | I05 | P2-D09, D14 |
| P2-I07 | Curated store | I06 | P2-D02, D03, D05, D09, D10, D20 |
| P2-I08 | Provider interface, file import and NSE decoder | I05 | P2-D11, D14, D23 |
| P2-I09 | Normalisation and blocking validation (V01–V05) | I04, I08 | P2-D16 |
| P2-I10 | Ingestion pipeline and revisions | I06, I07, I09 | P2-D05, D06 |
| P2-I11 | Corporate-action store and statistical rules (V06–V12) | I10 | P2-D04, D16 |
| P2-I12 | Point-in-time reader | I11 | P2-D04, D06, D12, D18, D19, D20 |
| P2-I13 | Price adjustment | I12 | P2-D17 |
| P2-I14 | Universes and completeness | I12 | P2-D18 |
| P2-I15 | FX fixings and rate series | I12 | P2-D21 |
| P2-I16 | Snapshots and reconstruction | I13, I14, I15 | P2-D10, D15 |
| P2-I17 | Network provider framework | I10 | P2-D22 |
| P2-I18 | First network adapter (**conditional**) | I17, owner decision | P2-D14, D15 |
| P2-I19 | Commands, integrity, restore drill, evidence and closeout | I16, I17 | P2-D24 |

```mermaid
flowchart LR
    I01 --> I03
    I02 --> I03
    I03 --> I04 --> I05
    I05 --> I06 --> I07
    I05 --> I08
    I04 --> I09
    I08 --> I09
    I06 --> I10
    I07 --> I10
    I09 --> I10
    I10 --> I11 --> I12
    I12 --> I13
    I12 --> I14
    I12 --> I15
    I13 --> I16
    I14 --> I16
    I15 --> I16
    I10 --> I17
    I17 -.owner decision.-> I18
    I16 --> I19
    I17 --> I19
```

---

## P2-I01 — PostgreSQL platform and migration harness

| Item | Content |
|---|---|
| Objective | The same PostgreSQL major version runs in CI on Windows and Linux and on the owner's machine, with a tested migration path |
| Scope | Dependencies SQLAlchemy, Alembic, psycopg; database settings; engine factory; first migration (schemas, extension `btree_gist`, roles, append-only trigger function); `integration` and `migrations` Nox sessions; CI steps |
| Dependencies | Planning review |
| Files | `pyproject.toml`, `uv.lock`, `noxfile.py`, `.github/workflows/ci.yml`, `migrations/`, `src/qeq/infra/db/engine.py`, `src/qeq/infra/config.py`, `deploy/compose/postgres.yml`, `tests/integration/`, `docs/onboarding/QUICKSTART.md` |
| Interfaces | `DatabaseConfig` (URL as `SecretStr`, pool, statement timeout); `create_engine_from(config)`; no connection at import time |
| Tests | Version guard; loopback and `_test` name guard; missing URL is an error; upgrade on an empty database; schema equals the migration result (no drift); the application role cannot update, delete or truncate a probe table; password never in logs or error text |
| Acceptance | Both CI platforms report PostgreSQL 17 and pass; all Phase 1 gates unchanged; new third-party import contracts fail on a planted violation |
| Evidence | Wheel and licence table for every added package; server versions from both CI logs; session durations |
| Risks and failure conditions | The Windows service does not start or is not version 17: stop and report, never skip. Exclusion constraints were not probed during planning and are proved here |
| Out of scope | Business tables; repositories |

## P2-I02 — The three times and corporate actions, version 2

| Item | Content |
|---|---|
| Objective | Every fact states separately when it happened or takes effect, when the public could know it, and when QEQ stored it |
| Scope | `FactTimes` metadata type; `CorporateAction` schema version 2 with `available_at` and class; ISO dates unchanged; rules for backfilled records (P2-D04); ADR-0005 and DATA §5.1 amendments; `DataError` family |
| Dependencies | Planning review |
| Files | `src/qeq/data/model/knowledge.py`, `src/qeq/data/model/corporate_actions.py`, `src/qeq/core/errors.py`, `src/qeq/schema_catalog.py`, `schemas/`, golden cases, `docs/DATA_ARCHITECTURE.md`, ADR-0005 |
| Interfaces | `FactTimes(event, available_at, availability_class, availability_rule, recorded_at)`, where `event` is a venue date or an instant and never converted silently; version 1 decodes to class `unknown` |
| Tests | Presence rules; the allowed order of the three times per kind of record; `recorded_at` comes only from the injected clock; an `OBSERVED` fact is never available later than it was recorded, while a modelled time may be later; version 1 golden bytes still decode; version 2 round-trip, golden hash and JSON Schema |
| Acceptance | No existing golden hash changes; the schema-drift gate shows only the added version |
| Evidence | Before-and-after hash report |
| Risks and failure conditions | Changing version 1 bytes is a failure |
| Out of scope | Comparing times (P2-I12); adjustment |

## P2-I03 — Reference data in PostgreSQL

| Item | Content |
|---|---|
| Objective | Instruments, listings, identifiers and contract specifications are stored durably under the Phase 1 contract |
| Scope | PostgreSQL `UnitOfWork`, `InstrumentRepository`, `ContractSpecRepository`; new `ListingRepository` and `ProviderSymbolRepository` ports with in-memory and PostgreSQL adapters; reference data for INR and USD, and for XNSE, XBOM, XNYS, XNAS, ARCX, XASE and BATS |
| Dependencies | P2-I01, P2-I02 |
| Files | `src/qeq/data/ports.py`, `src/qeq/infra/db/`, `src/qeq/infra/memory/`, `migrations/`, `tests/contracts/persistence/`, `configs/venues/` |
| Interfaces | `ListingRepository.resolve(mic, symbol, *, on)`; `ProviderSymbolRepository.resolve(provider, code, *, on)`; both raise `NotFoundError` and never guess. `ReferenceHistory.as_of(id, K)` returns the revision known at K. Importing a closed range creates one revision for its start and one for its end |
| Tests | The existing contract suite passes unchanged against PostgreSQL; ticker reuse and ISIN change; overlapping ranges refused by the adapter **and**, on the current-state tables, by the database; old revisions with overlapping ranges accepted; current state rebuilt from history is identical; start and end of a backfilled listing have separate `available_at`; concurrent commits conflict; stored bytes equal canonical bytes |
| Acceptance | `FACTORIES` contains the PostgreSQL adapters; no existing contract test is modified |
| Evidence | Contract-suite counts per adapter and platform |
| Risks and failure conditions | A contract test that fails on PostgreSQL shows a wrong contract or a wrong adapter; the test is not weakened |
| Out of scope | Automatic creation of instruments from provider files |

## P2-I04 — Calendars, session phases and closing-price rules

| Item | Content |
|---|---|
| Objective | QEQ knows, per venue, date and version, when sessions happened and how the official close was set, using the rules in force on that date |
| Scope | Session, phase, closing-rule and trading-group tables, each with an effective range, `available_at` and `recorded_at`; seed files with source references; `VersionedCalendar` implementing the `Calendar` port; cross-check tool; DATA §9 amendment |
| Dependencies | P2-I03 |
| Files | `src/qeq/data/calendars/`, `src/qeq/data/model/sessions.py`, `src/qeq/infra/db/`, `configs/venues/*.json`, `tools/check_calendars.py`, `tests/integration/` |
| Interfaces | `Calendar` (P1-D21) unchanged; `SessionSchedule.phases(day)`; `ClosingPriceRules.method(listing, day)` returning a method or `unspecified`, and raising when no rule covers the day; `calendar_as_of(calendar_id, K)` |
| Tests | Regular, half-day, special weekend and evening sessions; the sessions before, on and after both 2026 NSE closing changes; a new rule changes no earlier session; a day without a rule raises; old calendar versions stay readable; US daylight saving; the US overnight trade date; holiday announced late; library differences all explained |
| Acceptance | Seeds cover 2015 to 2027 for each venue, every session outside the regular pattern cites a document, and the cross-check has no unexplained difference |
| Evidence | Difference report against `exchange-calendars`; list of source documents |
| Risks and failure conditions | Old circulars may be hard to find. A year without sources is marked `unverified`, and the calendar says so |
| Out of scope | Portfolio valuation calendars (OD-007); 24-hour calendars |

## P2-I05 — Dataset declarations, availability rules and assessments

| Item | Content |
|---|---|
| Objective | A dataset cannot exist without stating what its fields mean, when they become known and whether the owner approved it |
| Scope | Dataset declaration, capability and assessment records; availability-rule engine; `catalog` tables; assessment template |
| Dependencies | P2-I04 |
| Files | `src/qeq/data/model/dataset.py`, `src/qeq/data/ingest/availability.py`, `src/qeq/infra/db/`, `migrations/`, `docs/phase2/assessments/` |
| Interfaces | `DatasetDeclaration` (frequency, asset classes, field declarations, scale, contemporaneity window, rejection threshold); `ProviderCapabilities` (venues, history depth, delisted coverage, corporate actions, licence notes, limits); `AvailabilityRule.available_at(session, calendar)`; `DatasetAssessment` |
| Tests | Refusal, field by field, of undeclared, unspecified, unsourced and adjusted entries; refusal of non-daily data; rules on half days and across time changes; no rule earlier than the documented correction window; approval requires a reference to the owner's decision; each material change of P2-D15 resets the status; approvals are versioned and append-only |
| Acceptance | DC-05 passes; no code path creates an approved assessment |
| Evidence | Draft assessments for the generic file dataset and NSE end-of-day files, status `proposed` |
| Risks and failure conditions | Provider documentation is silent. If it is silent about adjustment, the field is refused. If it is silent about something else, such as session scope, the gap goes into the assessment. Nothing is assumed. P2-D15 is approved as a rule, but no provider or dataset is approved: every assessment created here has status `proposed` |
| Out of scope | Approving any assessment |

## P2-I06 — Raw store and batch lifecycle

| Item | Content |
|---|---|
| Objective | Every byte received is kept unchanged and traceable |
| Scope | Content-checked landing under `QEQ_DATA_ROOT/raw`; metadata file; batch states as append-only events; quarantine |
| Dependencies | P2-I05 |
| Files | `src/qeq/data/ports.py`, `src/qeq/infra/store/raw.py`, `src/qeq/infra/db/`, `migrations/` |
| Interfaces | `RawStore.land(payload, meta) -> RawObjectRef`; `RawStore.open(ref)` verifies the checksum on read |
| Tests | Same bytes landed twice; changed file detected; path traversal and reserved Windows names refused; interrupted write; read-only and full disk errors; illegal state transitions refused |
| Acceptance | No code path rewrites or deletes a raw file; metadata contain no secret |
| Evidence | Fault-injection results on both platforms |
| Risks and failure conditions | Long Windows paths: a length limit is checked before writing |
| Out of scope | Parsing |

## P2-I07 — Curated store

| Item | Content |
|---|---|
| Objective | Exact, append-only bar storage that survives crashes and never shows partial data |
| Scope | PyArrow; bar schema version 1 with `decimal128(38, 9)`; staging, publishing and registration; logical hash; uniqueness lock; recovery; exact columnar float conversion; ADR amendments; extension of FLOAT-BOUNDARY |
| Dependencies | P2-I06 |
| Files | `src/qeq/infra/store/curated.py`, `src/qeq/data/model/bar_table.py`, `src/qeq/core/analytics.py`, `tools/check_static.py`, `migrations/`, `benchmarks/` |
| Interfaces | `CuratedStore.stage`, `publish`, `read`; `Catalog.register`; `decimal_column_to_float64(unscaled, scale, *, purpose)` |
| Tests | Exact round-trip property; excess digits refused; bit-exact float conversion; crash after each step; concurrent commits; duplicate row identity; reads ignore unregistered files; missing or altered registered file stops the read |
| Acceptance | DC-08 and DC-09 pass on both platforms; logical hashes equal across platforms |
| Merge gate | **NG-2** (`PHASE2_ACCEPTANCE_CRITERIA.md` §2.2): DC-08 and DC-09 pass against the real store on both platforms |
| Evidence | File size, write, hash and read timings; crash matrix |
| Risks and failure conditions | Row-wise hashing may be slow. The increment reports the rate and proposes a change if a 1.26-million-row file takes more than 60 s |
| Out of scope | Compaction; point-in-time selection |

## P2-I08 — Provider interface, file import and NSE decoder

| Item | Content |
|---|---|
| Objective | Provider-specific knowledge lives only in pure decoders behind one interface |
| Scope | `ProviderAdapter`; generic CSV and Parquet import with a declared mapping; decoder for NSE end-of-day equity files (current format and the format before July 2024); reusable provider contract suite |
| Dependencies | P2-I05 |
| Files | `src/qeq/data/providers/`, `src/qeq/data/ports.py`, `tests/contracts/providers/`, `tests/fixtures/market_data/` |
| Interfaces | See the plan, section 4.3; `Mapping` (source field, target field, unit factor, version) |
| Tests | Every field the NSE decoder reads has a declaration with an official source, for both formats, and an unsourced field is refused; numbers parsed from text to `Decimal`, never through float; encodings, line endings, quoting, blank and extra columns; zip limits; unknown column stops; property test that a decoder never loses a row silently (rows in = rows out + rows reported) |
| Acceptance | Both adapters pass the same suite; fixtures are synthetic, with invented symbols |
| Merge gate | **NG-1** (`PHASE2_ACCEPTANCE_CRITERIA.md` §2.2): the NSE fields are verified from official exchange documents, in both formats |
| Evidence | Mapping tables with the official format document cited |
| Risks and failure conditions | The NSE layout and the meaning of its fields were **not verified** in planning (NG-1); the official format catalogue and exchange circulars are the source. If the owner supplies a real file, only its structure is described in the repository, not its content |
| Out of scope | Downloading; network |

## P2-I09 — Normalisation and blocking validation (V01–V05)

| Item | Content |
|---|---|
| Objective | Provider rows become canonical bars or recorded rejections, with nothing in between |
| Scope | Identifier resolution as of the session; units, currency and session date; rule engine with scope and severity; V01 to V05; rejection threshold; DATA §7 amendment |
| Dependencies | P2-I04, P2-I08 |
| Files | `src/qeq/data/ingest/normalise.py`, `src/qeq/data/validate/`, `migrations/` |
| Interfaces | `Rule` (ID, version, scope, severity, `check`); `RuleSet` version; `ValidationReport`; `RowRejection` |
| Tests | A defect and a clean twin per rule; the same symbol for two companies at different dates; currency mismatch; prices in minor units; threshold at, below and above; many rejections on one date reported as a possible missing session |
| Acceptance | Accepted + rejected = input for every batch; DC-04 and DC-10 pass |
| Evidence | Rule matrix with counts |
| Risks and failure conditions | Any automatic change to a value is a failure |
| Out of scope | Statistical rules; storing bars |

## P2-I10 — Ingestion pipeline and revisions

| Item | Content |
|---|---|
| Objective | One command takes a file to registered bars, safely repeatable |
| Scope | `IngestBatch` use case; idempotency; comparison with stored bars; provider, mapping and manual corrections; withdrawals; retry of serialisation failures; DATA §5.3 amendment |
| Dependencies | P2-I06, P2-I07, P2-I09 |
| Files | `src/qeq/app/market_data/ingest.py`, `src/qeq/data/ingest/revisions.py`, `src/qeq/bootstrap.py`, `src/qeq/cli/` |
| Interfaces | `IngestBatch.run(request) -> IngestResult` (batch ID, counts, issues, whether it was already done); `qeq data ingest` |
| Tests | Same file twice; overlapping files; changed value; mapping repair after a provider correction; withdrawn and returning bar; mapping version change; crash at each state and re-run; two processes at once; batch order does not change logical content for non-conflicting data |
| Acceptance | DC-02, DC-03 and DC-07 pass; every stored row leads to a raw checksum |
| Merge gate | **NG-3** (`PHASE2_ACCEPTANCE_CRITERIA.md` §2.2): DC-07 and failure points 1 to 8 pass against the real store on both platforms |
| Evidence | Lineage example from bar to raw file; throughput |
| Risks and failure conditions | Absence is treated as withdrawal only when the provider's file is declared complete for that scope. A partial file must not withdraw bars |
| Out of scope | Network fetch; scheduling |

## P2-I11 — Corporate-action store and statistical rules (V06–V12)

| Item | Content |
|---|---|
| Objective | Corporate actions are stored with honest availability and checked against prices |
| Scope | `CorporateActionRepository`; file import of actions; modelled availability (announcement date, otherwise the session before the ex-date); V06 to V12; quality report |
| Dependencies | P2-I10 |
| Files | `src/qeq/data/ports.py`, `src/qeq/infra/db/`, `src/qeq/data/validate/`, `src/qeq/app/market_data/quality.py` |
| Interfaces | `CorporateActionRepository.put`, `get_revision`, `for_instrument(…, as_of)`; `QualityReport` |
| Tests | Split recorded but absent in prices, and the reverse; wrong ratio; revised dividend; cancelled action; stale series; outlier explained by an action; gap report against the calendar; cross-source tolerance |
| Acceptance | Each rule finds its seeded defect and stays silent on the clean twin |
| Evidence | Report on a synthetic dataset with a published list of planted defects |
| Risks and failure conditions | Thresholds are conventions, not truths. They are versioned and reported |
| Out of scope | Applying actions to prices or positions |

## P2-I12 — Point-in-time reader

| Item | Content |
|---|---|
| Objective | One guarded way to read data as known at K |
| Scope | `PitReader` decision view, selecting the latest vintage known at K (P2-D06); execution view with field-level availability (BT §4.1); masking of future facts; missing-data reasons; read accounting by availability class |
| Dependencies | P2-I11 |
| Files | `src/qeq/data/pit/`, `src/qeq/data/ports.py`, `benchmarks/` |
| Interfaces | See the plan, section 4.3; `BarPanel` (values, status, availability profile) |
| Tests | Properties: nothing with `available_at` > K is ever returned; adding later facts never changes an earlier read; changing `recorded_at` changes no read; an old vintage repaired later does not hide a newer one. Execution view refuses the close at the open. Reference-model comparison with a simple exhaustive implementation |
| Acceptance | DC-01, DC-06, DC-11 and DC-12 pass; 500 listings × 10 years within 2 s on the CI runner |
| Evidence | Property-test counts; benchmark |
| Risks and failure conditions | A second read path would defeat the guard: a contract rule keeps the curated store out of engine packages |
| Out of scope | Adjustment; snapshots; strategies |

## P2-I13 — Price adjustment

| Item | Content |
|---|---|
| Objective | Adjusted series that are exact, reproducible and free of look-ahead |
| Scope | Three named, versioned methods with exact factors; refusal conditions; separate adjusted type; DATA §8 amendment |
| Dependencies | P2-I12 |
| Files | `src/qeq/data/corporate_actions/`, `src/qeq/core/analytics.py`, `tests/golden/cases/adjustment/` |
| Interfaces | `AdjustmentMethod(name, version)`, required in every call; `factors(…, as_of) -> tuple[AdjustmentFactor, …]`; `AdjustedPanel` |
| Tests | Hand-worked goldens: 2:1 split, 1:10 reverse split, 1:1 bonus, dividend, special dividend, split and dividend in sequence and on one day; each refusal; K around each action; order independence; raw rows unchanged; the example of P2-D17 in which the adjusted return differs from the total return; no "total return" label |
| Acceptance | DC-13 passes; goldens have shown working and status `proposed` until independently verified |
| Evidence | Worked calculations |
| Risks and failure conditions | Conventions differ between vendors; cross-checks against provider-adjusted series are informative, never expected values |
| Out of scope | Rights, spin-offs, mergers; any total-return series (P3, P5) |

## P2-I14 — Universes and completeness

| Item | Content |
|---|---|
| Objective | Point-in-time membership that includes companies that later disappeared |
| Scope | Universe definitions; imported and rule-based membership; completeness per venue and year |
| Dependencies | P2-I12 |
| Files | `src/qeq/data/universe/`, `src/qeq/infra/db/`, `migrations/` |
| Interfaces | `UniverseRule` (traded on date; top N by trailing turnover); `UniverseRepository`; `Completeness` |
| Tests | Delisted members present before delisting; membership announced after K invisible; rule-based universe uses data up to K only; ties broken deterministically; `complete` refused without evidence |
| Acceptance | DC-14 passes; every universe read returns its completeness |
| Evidence | Survivor-only against full universe on the synthetic dataset |
| Risks and failure conditions | Trailing turnover is a data aggregate, not a metric; it stays in exact decimals and is not registered in `qeq.quant` |
| Out of scope | Index licensing; delisting returns |

## P2-I15 — FX fixings and rate series

| Item | Content |
|---|---|
| Objective | Dated, sourced conversion and risk-free inputs |
| Scope | Fixing and rate records in the Parquet store (P2-D02), file import, explicit conversion. Reads reuse the selection logic of P2-I12, so there is one definition of "known at K" |
| Dependencies | P2-I12 |
| Files | `src/qeq/data/fx/`, `src/qeq/data/model/rates.py`, `src/qeq/infra/` |
| Interfaces | `FxReader.fixing(pair, *, as_of, max_age)`; `convert(money, fixing, rounding)`; `RateSeriesReader` |
| Tests | Fixing published after K invisible; stale beyond `max_age` raises; inverse and cross rates marked derived; per cent and fraction never confused; negative rates allowed |
| Acceptance | No bar reader or adjustment converts currency (static test) |
| Evidence | Golden conversions |
| Risks and failure conditions | Quote-direction mistakes: pairs are explicit and tested with asymmetric values |
| Out of scope | Per-period risk-free returns (P3); FX as an instrument (P11) |

## P2-I16 — Snapshots and reconstruction

| Item | Content |
|---|---|
| Objective | A single ID pins every input of a later run and can be rebuilt |
| Scope | Manifest; partition hashes and snapshot ID; availability profile; separate statements for reproducible, complete, checked and approved; gate for authoritative use; rebuild from raw; new ADR; DATA §5.4 amendment |
| Dependencies | P2-I13, P2-I14, P2-I15 |
| Files | `src/qeq/data/pit/snapshot.py`, `src/qeq/app/market_data/snapshot.py`, `src/qeq/infra/db/`, `schemas/` |
| Interfaces | `CreateSnapshot.run(…) -> SnapshotId`; `PitReader` opened **from a snapshot**; `RebuildSnapshot.verify(id)`; `open_authoritative(id)`, which raises unless every dataset is approved |
| Tests | Golden manifest; rebuild gives the same ID; any row order, file split and batch split gives the same ID; the wrong-and-incomplete control keeps a stable ID and its warning labels; every single change gives another ID; ingesting later data leaves old snapshots unchanged; pending assessment and incomplete universe reach the label |
| Acceptance | Same ID on Windows and Linux; referenced files cannot be collected |
| Merge gate | **NG-4** (`PHASE2_ACCEPTANCE_CRITERIA.md` §2.2): AC-P2-18 passes against the real store on both platforms |
| Evidence | Rebuild transcript on both platforms |
| Risks and failure conditions | Anything that influences a read but is missing from the manifest is a defect; a test changes each input in turn |
| Out of scope | Run manifests (P5) |

## P2-I17 — Network provider framework

| Item | Content |
|---|---|
| Objective | Safe, resumable, polite fetching for any provider |
| Scope | httpx transport; error classes; retry, backoff and rate limits; pagination; cursors; secrets; overlap re-reads |
| Dependencies | P2-I10 |
| Files | `src/qeq/infra/http/`, `src/qeq/app/market_data/fetch.py`, `src/qeq/infra/config.py`, `tests/integration/fake_provider.py` |
| Interfaces | `Transport.get(step) -> RawPayload`; `RetryPolicy`; `RateLimiter`; `Cursor` |
| Tests | Every error class; `Retry-After`; daily quota; truncated body; redirect to another host; short page; interruption and resume; planted token never leaks; no real network in any test |
| Acceptance | Cursor moves only with committed data; waiting uses the injected clock, so tests do not sleep |
| Evidence | Error matrix |
| Risks and failure conditions | The socket guard of pytest does not cover the PostgreSQL driver; host checks are separate |
| Out of scope | A real provider |

## P2-I18 — First network adapter (conditional)

| Item | Content |
|---|---|
| Objective | One real provider behind the framework |
| Condition | The owner has chosen the provider, accepted its terms and holds the key. Otherwise the increment is not started, and the closeout says so. FR-DATA-001 is still met by the NSE decoder |
| Scope | Decoder, capabilities, declaration, draft assessment for the chosen provider (candidate: Tiingo US end-of-day) |
| Dependencies | P2-I17; section 5 of the decisions, question 2 |
| Files | `src/qeq/data/providers/<provider>.py`, `docs/phase2/assessments/`, tests |
| Interfaces | `ProviderAdapter` only |
| Tests | Provider contract suite on synthetic responses shaped after the documentation; provider-adjusted fields kept out of `bar_daily`; dividends turned into corporate actions with modelled availability; a `splitFactor` alone never becomes a split, because the provider also uses it for distributions |
| Acceptance | A live check run **by the owner** with their own key; CI never calls the provider |
| Evidence | The owner's run summary without provider data |
| Risks and failure conditions | Terms change; documentation and behaviour differ: `contract_drift` stops the fetch |
| Out of scope | A second provider; paid plans without the owner's explicit approval |

## P2-I19 — Commands, integrity, restore drill, evidence and closeout

| Item | Content |
|---|---|
| Objective | The phase can be operated, checked and judged |
| Scope | Complete `qeq data` commands; `verify`; recovery; backup and restore procedure with a drill; benchmark in the evidence pack; onboarding; traceability; closeout document |
| Dependencies | P2-I16, P2-I17 (P2-I18 if started) |
| Files | `src/qeq/cli/`, `src/qeq/app/market_data/verify.py`, `noxfile.py`, `docs/onboarding/`, `docs/phase2/PHASE2_CLOSEOUT.md` |
| Interfaces | `qeq data` with `register`, `ingest`, `fetch`, `report`, `snapshot`, `verify`, `recover` |
| Tests | One planted corruption per integrity check; restore into an empty environment reproduces the snapshot ID; the full path from file to adjusted series as one end-to-end test |
| Acceptance | Every criterion has linked evidence or is listed as open; nothing is marked accepted |
| Evidence | Evidence pack from both CI platforms; the owner's own pack when produced |
| Risks and failure conditions | Presenting synthetic results as real data is a failure |
| Out of scope | Declaring the phase accepted |

## Implementation notes

| Increment | What was fixed or differs from the plan |
|---|---|
| P2-I02 | `CorporateAction` version 2 also carries `cancelled` and `cash_basis`, which P2-I11 and P2-I13 need; adding them later would have meant a version 3. `FactTimes` and its checks are in `qeq.data.model.knowledge`. The static rule against comparing `available_at` in `qeq.data.model` got two named exceptions, which compare the times of one record with each other |
| P2-I03 | One generic store of append-only facts (`qeq.data.facts`) serves all reference records, with an in-memory and a PostgreSQL adapter; the Phase 1 in-memory repositories now use it. Contract specifications are stored with their listing in the new schema `qeq.data.listing_spec`. An identifier or a specification may be stored before the instrument or listing it names, because the Phase 1 contract suite does so; those two tables therefore have no foreign key to it, an exception to "foreign keys everywhere" (P2-D07). Currencies and venues are seeded by the migration, not from `configs/venues/`. Tests that need PostgreSQL carry the marker `database`, set automatically |
| P2-I04 | One record per weekday and special session, with its phases inside the record, so there is no table `session_phase`; the table for sessions is `session`. `session_close` is the end of the closing auction where there is one. Only four NSE years (2018, 2025, 2026, 2027) and three years of the NYSE venues (2025–2027) are `verified` against a document that was read. All other years, all of BSE, Nasdaq and Cboe, and the closing-price rules are `unverified`. The acceptance point "every session outside the regular pattern cites a document" is therefore **not met** yet; the unverified entries are listed in the evidence. A knowledge time that has no dated document is the start of the day concerned. New record types get their codec from their field annotations (`qeq.data.model._codec`) |
| P2-I05 | An assessment has no status field. The status is worked out from the assessment and the owner's decisions, which are separate append-only records. An approval holds for exactly one version of an assessment; any new version needs a new decision. A withdrawal gives `reassessment_required`. Decisions name a register entry `P2-A…`; none exists |
| P2-I06 | Raw files are named by their checksum instead of date, batch and original name (DATA §6.4 amended). A batch has a generation number, so that files can be processed again on purpose; without it, rows rejected for missing reference data could never enter. Its ID follows from its content. Quarantine is a state, not a folder. New error `StorageError`. Publishing uses a hard link on Linux and a rename on Windows; both fail if the name exists |
| P2-I07 | Bars also store `currency`, `cause` and `availability_rule`. Partitions start with the dataset (DATA §3 amended). The lock per dataset and partition is the row `ref.store_version`: two transactions that register files never both commit. `qeq data verify` exists already here, because canary DC-09 needs its exit status; P2-I19 extends it. PyArrow 27.0.0 was one day old when it was locked; the audit found no known problem |
| P2-I08 | **NG-1 is not met**, so the NSE decoder is not part of this increment; see `assessments/NSE-EOD.md`. It is a draft pull request outside the chain of branches. Mappings are stored in the catalog, written once. Parquet columns of type float are refused |
| P2-I09 | Two rules of normalisation got their own IDs: N01 (identity) and N02 (currency). A rejected row lists every rule it broke, not only the first. If one file has different values for one bar, all its rows are rejected, because nothing says which is right. Reports and rejections are kept for each run of a batch |
| P2-I10 | The use case is `Ingestion.run` in `qeq.app.market_data.ingest`; `IngestBatch` is the name of the record. What a batch did is one more record, `qeq.data.batch_commit`. A correction is `OBSERVED` only if QEQ had checked the value shortly before; otherwise it is `MODELLED` with rule `receipt/1`, because the change may be older than its receipt. A complete file with records that have no listing withdraws nothing. V04 also refuses a session that had not closed at receipt. DC-07 found a race in the first version (two processes setting the same file aside) before review; fixed, with its own test |
| P2-I11 | Actions are read from one layout of QEQ's own, `qeq-actions/1`; the same path will read universes, fixings and rates. A dataset's reference for an action is stored as `qeq.data.action_reference`. The record allows a bonus of ratio 1:1 since Phase 1; the import and the factor refuse it, because it would change nothing. Ratio convention written down in DATA §4.8. Observations are issues, not flags on bars: stored rows never change, so `quality_flags` stays 0. V10 has no stored source of price bands; the caller gives them. `qeq data ingest` takes actions too; a command for the quality report comes with P2-I19 |
| P2-I12 | The port is `PitReader`; `DatasetReader` implements it for one dataset. `REJECTED` counts from the time that the dataset's rule gives, like the bar that was refused. A session that was not known to exist at K is an error. The first form of the generated test worlds did not catch a reader that takes the highest revision; the worlds were made denser, and five wrong readers are now part of the tests. The read of AC-P2-20 is recorded in the evidence pack, not enforced, because a shared runner can be slow. New contract C12. The CI time limit went from 30 to 90 minutes in P2-I10, because the Windows job reached it |
| P2-I13 | DATA §8 let every action with an ex-date after day t count. Now only actions up to the **base day** count, the last day of the panel that was public at K. This follows the worked example of P2-D04 and makes DC-13 well defined; returns are the same. A dividend needs the close of the very session before the ex-date; an older close is not used in its place. Several dividends with one ex-date are added before the factor is formed. A return of capital is refused by the dividend method, because P2-D17 does not list it. Two methods refuse the same complex actions, also where only the split method runs |
| P2-I14 | Members are listings, not instruments as DATA §4.4 said, because prices and sessions belong to a venue. The three kinds are data in one definition record instead of a class `UniverseRule`. Traded value is close × volume, because the provider's turnover may be missing for some listings. Completeness is worked out on each read from the archive or from a record with evidence; only the evidence is stored. A universe has no command of its own yet; definitions are stored through the repository until P2-I19 |
| P2-I15 | Fixings and rates share one table layout and one file layout, `qeq-values/1`; what a number means is in the definition of its series. The interface is `fixing(base, quote, …)` instead of a pair object. The common code of bar files and value files moved to one base class; the logical hashes of bar files are unchanged. An inverse is never found by itself. No provider's publication time is assessed; a series without a stated time counts from the end of its day. Definitions are stored through the repository until P2-I19 |
| P2-I16 | Refused days are part of the ID, which P2-D10 does not list, because they decide whether an empty cell says `REJECTED`. For that, only the last run of a batch counts now; before, an earlier run that was repeated also counted. The hashes of the reference records are in the manifest, so there is no table `snapshot_reference`. Restated values of a high-risk dataset get the label `PIT_UNVERIFIED`, because waivers do not exist yet. A rebuild repeats the recorded history step by step; actions and memberships are copied as reference data and not read again from their files. Whether a rebuild was run is not stored. The reading benchmark missed its limit once on a Windows runner (P2-I14, 2.31 s), so the encoder and the filling of the panel were made faster. The CI time limit went from 90 to 120 minutes |

## Requirement coverage

| Requirement | Increments |
|---|---|
| FR-DATA-001 | P2-I06, I08, I10 (I18) |
| FR-DATA-002 | P2-I03, I04, I09 |
| FR-DATA-003 | P2-I09, I11 |
| FR-DATA-004 | P2-I07, I09, I10, I11, I12 |
| FR-DATA-005 | P2-I05, I07, I08, I11, I13 |
| FR-DATA-006 | P2-I02, I10, I12, I14, I15 |
| FR-DATA-007 | P2-I04 |
| FR-DATA-008 | P2-I12, I14 |
| FR-DATA-009 | P2-I15 |
| FR-DATA-013 | P2-I16 |
| FR-DATA-014 | P2-I02, I03, I04, I05, I10, I11, I12, I16 |
| NFR-002, NFR-003 | P2-I07, I13, I16 |
| NFR-004 | P2-I01, I03, I06, I07, I10, I17 |
| NFR-009 | P2-I01, I17 |
| NFR-010, NFR-011 | P2-I01 onwards |
| NFR-013 | P2-I19 |

## Change log

| Version | Change |
|---|---|
| 0.18.0 (2026-12-22) | Implementation notes of P2-I16 |
| 0.17.0 (2026-12-22) | Implementation notes of P2-I15 |
| 0.16.0 (2026-12-22) | Implementation notes of P2-I14 |
| 0.15.0 (2026-12-22) | Implementation notes of P2-I13 |
| 0.14.0 (2026-12-22) | Implementation notes of P2-I12 |
| 0.13.0 (2026-12-22) | Implementation notes of P2-I11 |
| 0.12.0 (2026-12-22) | Implementation notes of P2-I10 |
| 0.11.0 (2026-12-22) | Implementation notes of P2-I09 |
| 0.10.0 (2026-12-22) | Implementation notes of P2-I08; NG-1 not met |
| 0.9.0 (2026-12-22) | Implementation notes of P2-I07 |
| 0.8.0 (2026-12-22) | Implementation notes of P2-I06 |
| 0.7.0 (2026-12-22) | Implementation notes of P2-I05 |
| 0.6.0 (2026-12-22) | Implementation notes of P2-I04 |
| 0.5.0 (2026-12-22) | Implementation notes of P2-I03 |
| 0.4.0 (2026-12-22) | Status; section "Implementation notes" added |
| 0.3.1 (2026-12-22) | Status: P2-I01 in review. No other change |
| 0.3.0 (2026-12-22) | Merge-gate rows in P2-I07, I08, I10 and I16. P2-I05 follows P2-D15 as approved. Increments, order and dependencies unchanged |
| 0.2.0 (2026-12-22) | Owner's review conditions on PR #17: three separate times (I02, I03), effective-dated market rules (I04), per-field declarations (I05), vintage selection (I10, I12), named methods without a total-return label (I13), batch-independent snapshot IDs and the approval gate (I16). Requirement coverage aligned with the acceptance criteria. No increment added, removed or reordered; no dependency changed |
| 0.1.0 (2026-12-22) | Initial planning version |
