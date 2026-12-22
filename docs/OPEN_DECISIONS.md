# QEQ — Open Decisions and Assumptions

| Field | Value |
|---|---|
| Status | Decision register. Section 2 records owner decisions; section 3 lists decisions that are still **open** |
| Version | 0.3.25 (2026-12-22) — P1-D20 clarified by the owner: `QEQ_TEST_DATABASE_URL`, test harness only; P1-D25: stored hashes need their schema version; 0.3.24 (2026-12-22) — **P2-D15 approved by the owner; OD-029 amended accordingly**; 0.3.23 (2026-12-22) — P2-D15 changed from decided to proposed; Phase 2 decisions revised after the owner's review conditions (§2.2); 0.3.22 (2026-12-22) — Phase 2 decisions recorded (§2.2); OD-003, OD-013 and OD-024 no longer block P2; OD-004 and OD-029 still need the owner; 0.3.21 (2026-12-21) — P1-D11, P1-D34 decided under delegation (§2.1); 0.3.20 — P1-D06, P1-D33 decided under delegation (§2.1); 0.3.19 — P1-D32 decided under delegation (§2.1); 0.3.18 — P1-D31 decided under delegation (§2.1); 0.3.17 — P1-D30 decided under delegation (§2.1); 0.3.16 — P1-D29 decided under delegation (§2.1); 0.3.15 — P1-D07, P1-D12, P1-D28 decided under delegation (§2.1); 0.3.14 — P1-D27 decided under delegation (§2.1); 0.3.13 — P1-D04 decided under delegation (§2.1, ADR-0020); 0.3.12 — P1-I06 to P1-I16 authorised; pending decisions delegated; P1-D03 and P1-D26 decided under delegation (§2.1); 0.3.11 — P1-I06 authorised; P1-D08, P1-D10 approved and P1-D24, P1-D25 recorded (§2.1); 0.3.10 — P1-I05 authorised; P1-D02, P1-D05, P1-D16 approved and P1-D21 to P1-D23 recorded (§2.1); 0.3.9 — P1-I04 authorised; P1-D17 to P1-D20 recorded (§2.1); 0.3.8 — P1-I03 authorised (§2.1); 0.3.7 — P1-D15 approved and P1-I02 authorised (§2.1); 0.3.6 — Phase 1 decisions P1-D01, P1-D09, P1-D13, P1-D14 recorded (§2.1); 0.3.5 (2026-12-19) — Phase 0 acceptance noted in §3; 0.3.1 — OD-031 added (final review finding 11); 0.3.0: owner decisions of 2026-12-19 recorded (OD-001, OD-018 in part, OD-019, OD-027–OD-030, PD-01–PD-05); see `PHASE0_OWNER_DECISIONS.md` |
| Decision-maker | Owner (Jaskaran Singh) |

## 1. How to use this document

Each open decision has a working assumption so that specifications can proceed. When the owner decides, the entry moves to section 2 with the decision, date, rationale and decision type, and — if the decision is architectural — an ADR is added or amended. "Blocks" names the earliest phase that cannot start until the decision is made.

Decision types:
- **Approved** — the owner's decision. It can change only through a new owner decision, recorded here (and in an ADR if architectural).
- **Approved — provisional** — an owner-approved value or classification that is expected to change after calibration or assessment. It is not a technical guarantee.
- **Deferred** — the owner decided not to act now; the item is reconsidered in the stated phase.

The rationale column summarises the reasoning presented to the owner in the review documents. The owner approved the decisions; the rationale text is the author's summary, not the owner's words.

## 2. Owner decisions recorded (2026-12-19)

| ID | Decision | Type | Rationale | Follow-up | Reflected in |
|---|---|---|---|---|---|
| OD-001 | Python **3.13** | Approved | Current, supported interpreter; one pinned version simplifies reproducibility | P1 verifies Windows + Linux wheels for every dependency; if one is missing, the owner re-decides | TECH §1–§2, ROADMAP P1 |
| OD-018 (visibility) | Repository **private initially** | Approved | Allows work to mature before publication | Licence choice remains open until the repository is made public (§3) | REPO §2, ROADMAP P1 |
| OD-019 | **No reuse** of earlier QEQ work or artefacts | Approved | Earlier implementations are untrusted; independent design is a project requirement | Any future reuse proposal needs a separate evaluation and a new owner decision | README §2, ROADMAP P1 |
| OD-027 | `alloc_hrp@1` (distance of distances, single linkage) is the **standard** HRP; `alloc_hrp_direct@1` is kept as a separate comparison variant; single linkage is the canonical default | Approved | Matches the published method as described in the secondary sources cited in the review response; keeping the variant prevents mislabelling results from libraries that cluster on $d$ | A primary-source check is recommended in the final independent review (the author has not read the primary paper) | PORT §4.7 |
| OD-028 | **Defer** autocorrelation-adjusted downside deviation, Sortino, tracking error and information ratio; preserve the existing versioned definitions | Deferred | Volatility and Sharpe variants cover the main risk; adding more IDs before P3 adds untested surface | Reconsider in P3 or P7 | QUANT §4.2.1 |
| OD-029 | Revision-risk categories in DATA §5.2.3 **provisionally accepted** | Approved — provisional | A conservative starting classification is needed to define authoritative eligibility | Every actual provider and dataset must be assessed individually, with the assessment recorded in dataset metadata and approved by the owner. **Timing amended by the owner on 2026-12-22 (P2-D15, §2.2):** required before *authoritative use* of the dataset, no longer before P2. Approvals are specific to dataset, coverage and methodology, versioned and auditable, and renewed after material changes. No provider or dataset has been approved | DATA §5.2.3, ROADMAP P2, ADR-0005, P2-D15 |
| OD-030 | Documented corrections to **draft** definitions under existing IDs are approved **before implementation**; every change stays traceable through version history and change logs | Approved | Nothing was implemented, so no result depends on the drafts; logging keeps every correction visible | From first implementation onwards, every definition change is a new version | QUANT §9, README §5, ADR-0007 |
| PD-01 | Transaction-cost mode: **budget** when a cost model is supplied, with an **explicit budget per strategy** (no platform default value) | Approved — provisional | Budget mode needs no risk/cost exchange rate and is easy to interpret | Budget values chosen per strategy; revisit after cost calibration (OD-010) | PORT §4.3–§4.4, ADR-0010 |
| PD-02 | Volatility-targeting rebalance band **10 %** | Approved — provisional | Limits turnover from small changes in the volatility estimate | Validate in P6/P7 robustness analysis | RISK §8.2 |
| PD-03 | Zero/invalid-volatility handling: **explicit policies only, no silent substitutions** | Approved | Any substituted scale must be a visible, configured choice | Enforced by configuration validation (VT-P8) | RISK §8.2, §8.4 |
| PD-04 | Opening participation **1 % of prior 20-session ADV** | Approved — provisional | Conservative stand-in for opening-auction capacity in daily data | Calibrate and validate under OD-010 (P5 defaults, P9 paper fills) | BT §6.4, ADR-0010 |
| PD-05 | Resting-limit participation **5 % of session volume** | Approved — provisional | Volume traded at or through a limit is unknown in daily data | Calibrate and validate under OD-010 | BT §6.4, ADR-0010 |

### 2.1 Phase 1 decisions recorded (2026-12-20)

The owner authorised Phase 1 to begin with increment P1-I01 **only**, and approved the four decisions that P1-I01 depends on. P1-I01 was merged into `main` on 2026-12-20. The same day the owner authorised P1-I02 and approved P1-D15, the decision P1-I02 depends on. P1-I02 was merged on 2026-12-20, and the owner authorised P1-I03, which depends on no pending decision. P1-I03 was merged the same day. The owner then authorised P1-I04 and decided P1-D17 to P1-D20 on points the P1-I04 specification left open. P1-I04 was merged the same day. The owner then authorised P1-I05, approved the three decisions it depends on (P1-D02, P1-D05, P1-D16), and decided P1-D21 to P1-D23 on points the P1-I05 specification left open. P1-I05 was merged the same day. The owner then authorised P1-I06, approved the two decisions it depends on (P1-D08, P1-D10), and decided P1-D24 and P1-D25 on points they left open. Their full rationale is in `phase1/PHASE1_ARCHITECTURE_DECISIONS.md`. On 2026-12-21 the owner authorised the implementer to complete P1-I06 to P1-I16. The owner delegated the remaining Phase 1 decisions (P1-D03, P1-D04, P1-D06, P1-D07, P1-D11, P1-D12) to the implementer and allowed GitHub Windows CI in place of the owner's local IG-3 run, recorded as an exception (`phase1/evidence/ACCEPTANCE_EXCEPTIONS.md`). A decision taken under this delegation is marked **Decided (delegated)**, never "approved by the owner".

| ID | Decision | Type | Conditions | Reflected in |
|---|---|---|---|---|
| P1-D01 | Adopt the proposed Phase 1 scope (the owner's Phase 1 brief; added items limited to value types, invariants and interfaces) and amend the roadmap | Approved | Behaviour stays in its original phases (P2, P5, P9) | ROADMAP §3 P1; `phase1/PHASE1_IMPLEMENTATION_PLAN.md` §2 |
| P1-D09 | GitHub Actions. Windows **and** Linux run every mandatory quality gate introduced so far on every pull request and every push to `main`. Scheduled runs are additional and never replace these runs. CI budget constraints do not permit a downgrade | Approved | If the policy becomes impractical: stop, present cost evidence and a revised policy to the owner; no change without explicit owner approval | `phase1/PHASE1_ARCHITECTURE_DECISIONS.md` §3.9; `.github/workflows/ci.yml` |
| P1-D13 | `mypy --strict` for the entire package from day one | Approved | — | `pyproject.toml` (`[tool.mypy]`) |
| P1-D17 | Composition root: `qeq/bootstrap.py` is the process entry point (console script `qeq`). It wires `qeq.infra` into `qeq.cli`; no `qeq` package may import it (contract C10) | Approved | Resolves the conflict between `qeq config show` in `qeq.cli` and contracts C4/C9 (cli and app may not import infra) | REPO §3, §4; `src/qeq/bootstrap.py` |
| P1-D18 | `execution.live.enabled` can be set only in a configuration file, never from the environment | Approved | Keeps EXEC §10 gates G1 (committed config) and G2 (`QEQ_LIVE_TRADING`) two independent sources | `qeq/infra/config.py` (`FILE_ONLY`) |
| P1-D19 | Interim configuration hash until P1-I06: SHA-256 of sorted, compact, ASCII JSON of the non-secret values, scheme `qeq-config-json-v0`; a strict-xfail test requires the canonical P1-I06 hash. **Transition completed by P1-I06 (P1-D25)** | Approved | P1-I06 replaces the scheme; the pending test fails once canonical encoding exists, until the hash is switched | `qeq/infra/config.py`; `tests/unit/infra/test_config.py` |
| P1-D20 | Unknown `QEQ_*` environment variables are rejected, except `QEQ_CONFIG_FILE`, `QEQ_LIVE_TRADING` (EXEC §10 G2) and `QEQ_DATA_ROOT` (REPO §2). **Owner clarification (2026-12-22):** the single variable `QEQ_TEST_DATABASE_URL` is also permitted, for the test harness only and under the restrictions in `phase1/PHASE1_ARCHITECTURE_DECISIONS.md` §3.17. Every other unknown `QEQ_*` variable is still rejected | Approved; clarified by the owner (2026-12-22) | Catches mistyped keys in the environment, as unknown-key rejection does in files | `qeq/infra/config.py` (`NON_CONFIG_ENV_VARS`, `TEST_HARNESS_ENV_VAR`) |
| P1-D02 | Kernel domain types are frozen, slotted standard-library dataclasses with explicit validation that raises `DomainValidationError`; Pydantic only at boundaries (configuration, later API schemas) | Approved | Architectural: recorded in ADR-0018 | ADR-0018; `qeq/core/time.py`, `qeq/core/calendar.py` |
| P1-D05 | The `tzdata` package is a pinned runtime dependency on all platforms, so Windows and Linux use the same IANA time-zone database | Approved | Already in the P1-D14 dependency set (locked since P1-I01). Its version is recorded in the evidence summary | `pyproject.toml`; `uv.lock`; `tests/unit/core/test_time.py` |
| P1-D16 | Any timezone-aware `datetime` is accepted and normalised to UTC (same instant); naive datetimes are always rejected | Approved | — | `qeq/core/time.py` (`utc_instant`) |
| P1-D21 | `Calendar` port methods: `ref`, `is_session(day)`, `sessions(start, end)` (inclusive, ascending), `session_open(day)` and `session_close(day)` (UTC instants). The version in `ref` pins the content; no "as known at" argument | Approved | Declared only; implemented in P2 with the calendar data | `qeq/core/calendar.py` |
| P1-D22 | `CalendarRef`: `calendar_id` is a lowercase ASCII slug of 1–64 characters (`[a-z0-9][a-z0-9_-]*`); `version` is an integer of at least 1 (`bool` rejected) | Approved | — | `qeq/core/calendar.py` |
| P1-D23 | Wall times in a DST gap or overlap: P1-D16 applies as written, so they are accepted and their instant follows PEP 495 (`fold` selects the occurrence) | Approved | Clarifies P1-D16; does not change it | `qeq/core/time.py`; DST tests in `tests/unit/core/test_time.py` |
| P1-D08 | Canonical JSON (UTF-8, sorted keys, no whitespace, `Decimal` as exact strings, UTC instants with microseconds, enums as string values, envelope `{"schema", "schema_version", "data"}`) and SHA-256 content hashing | Approved | Architectural: recorded in ADR-0019; clarified by P1-D24 | ADR-0019; `qeq/core/serialization.py` |
| P1-D10 | Golden cases are JSON files under `tests/golden/cases/`, each with `provenance` and `status` | Approved | Field rules in P1-D24 | `tests/golden/`; `tests/golden/README.md` |
| P1-D24 | Canonical-encoding clarifications: RFC 8785 string escapes and no Unicode normalisation; ASCII-identifier keys; `bool` never an integer; `Decimal` keeps exponent and sign of zero; floats only on a never-hashed analytics path; instants via `utc_instant`; `str` enums only; lists, tuples and mappings only; canonical-only decoding with typed accessors; explicit `SchemaRegistry`; golden format with `verified_by`/`verified_on` | Approved | Full list in `phase1/PHASE1_ARCHITECTURE_DECISIONS.md` §3.19 | `qeq/core/serialization.py`; `tests/golden/loader.py` |
| P1-D25 | The configuration hash is `content_hash` of the envelope `qeq.infra.config.QeqSettings` version 1 over the non-secret values; scheme `qeq-canonical-json-v1`. **Owner requirement (2026-12-22):** a stored configuration hash must be stored with its configuration schema version. *P2-I01 changes the version to 2; not yet approved (pull request #18)* | Approved (version 1) | Completes the P1-D19 transition; the P1-I04 transition test imports `content_hash` and its xfail is removed | `qeq/infra/config.py`; `tests/unit/infra/test_config.py` |
| P1-D03 | UUIDv7 from an in-house RFC 9562 section 5.7 generator behind `IdGenerator`: RFC 9562 section 6.2 Method 1 counter, the last timestamp kept when the clock goes backwards (warning logged), a lock for concurrency | Decided (delegated, 2026-12-21) | The owner delegated it; the implementer decided it | `qeq/core/ids.py`; `phase1/PHASE1_ARCHITECTURE_DECISIONS.md` §3.20 |
| P1-D04 | Decimal policy: explicit 34-digit contexts that trap every lossy signal (money arithmetic is exact or raises); rounding only in `quantize`, `scaled`, `convert` and `invert`, each with a required rounding mode and a single rounding; signed zero normalised | Decided (delegated, 2026-12-21) | The owner delegated it; the implementer decided it | ADR-0020; `qeq/core/money.py`; `phase1/PHASE1_ARCHITECTURE_DECISIONS.md` §3.21 |
| P1-D11 | ADR statuses: an ADR becomes Accepted when the owner accepts the phase that implements it; all 20 ADRs stay Proposed; the implementer never marks one Accepted | Decided (delegated, 2026-12-21) | Option (b) | `adr/README.md`; `phase1/PHASE1_ARCHITECTURE_DECISIONS.md` §3.29 |
| P1-D34 | Reproducibility and evidence: one committed hash baseline compared on each OS; `repro` and `evidence` sessions; onboarding documents | Decided (delegated, 2026-12-21) | Details P1-I16 needed | `tools/hash_report.py`; `noxfile.py`; `phase1/PHASE1_ARCHITECTURE_DECISIONS.md` §3.29 |
| P1-D06 | Persistence in Phase 1: protocols, in-memory adapters and a contract suite; no database until P2 | Decided (delegated, 2026-12-21) | As recommended | `qeq/data/ports.py`; `qeq/infra/memory/`; `phase1/PHASE1_ARCHITECTURE_DECISIONS.md` §3.28 |
| P1-D33 | Persistence details: append-only revisions, overlap conflicts, optimistic commit, canonical-byte storage, `NOT_FOUND` and `CONFLICT` codes | Decided (delegated, 2026-12-21) | Details P1-I15 needed | `phase1/PERSISTENCE_CONTRACT.md`; `phase1/PHASE1_ARCHITECTURE_DECISIONS.md` §3.28 |
| P1-D32 | Schema registry in `qeq.schema_catalog`; golden hashes from hand-typed values; JSON Schemas inferred from canonical and rich instances, committed, checked by `schema_drift`; version bump on any encoded-form change | Decided (delegated, 2026-12-21) | Details P1-I14 needed | `qeq/schema_catalog.py`; `tools/export_schemas.py`; `phase1/PHASE1_ARCHITECTURE_DECISIONS.md` §3.27 |
| P1-D31 | Order and position records: enums; `OrderIntent` embeds its `ContractSpec`; no default order or account mode; fills and busts alone carry last quantity and price; no status or state code in `qeq.execution` | Decided (delegated, 2026-12-21) | Details P1-I13 needed | `qeq/execution/orders.py`; `qeq/accounting/positions.py`; `phase1/PHASE1_ARCHITECTURE_DECISIONS.md` §3.26 |
| P1-D30 | Data records: V02/V03 as construction invariants with an explicit non-positive-price flag; `available_at` checked for presence only; corporate actions validated by type (ratio, cash, new instrument, withholding) | Decided (delegated, 2026-12-21) | Details P1-I12 needed | `qeq/data/model/`; `phase1/PHASE1_ARCHITECTURE_DECISIONS.md` §3.25 |
| P1-D29 | Equity and ETF modules: sizing returns quantity, mode (default toward zero) and exact exposure; FX quote→base required when currencies differ; validation of whole lots and tick grid; borrow must be known for a short | Decided (delegated, 2026-12-21) | Details P1-I11 needed | `qeq/assets/equity.py`; `phase1/PHASE1_ARCHITECTURE_DECISIONS.md` §3.24 |
| P1-D07 | `AssetClass`: six members `equity`, `etf`, `future`, `option`, `fx`, `digital_asset` | Decided (delegated, 2026-12-21) | As recommended | `qeq/core/enums.py`; `phase1/PHASE1_ARCHITECTURE_DECISIONS.md` §3.23 |
| P1-D12 | Asset-class interface split: P1 defines `ExposureModel`, `ContractValidation`, `ShortSaleRule` only; `ContractSpec` keeps a margin-model ID | Decided (delegated, 2026-12-21) | As recommended; amends ADR-0017 | `qeq/assets/base.py`; ADR-0017 |
| P1-D28 | Contract-spec details: no defaults for units and conventions; tick table of ordered bands; settlement cycle 0-30 days; validity `[from, to)`; option attributes together | Decided (delegated, 2026-12-21) | Details P1-I10 needed | `qeq/assets/base.py`; `qeq/assets/instrument.py` |
| P1-D27 | Quantity and price details: unit and convention mismatches raise; signed quantities, negative prices allowed; `Price * Quantity` refused; float boundary raises on non-finite, overflow and underflow; static rule FLOAT-BOUNDARY | Decided (delegated, 2026-12-21) | Details P1-I09 needed | `qeq/core/quantity.py`; `qeq/core/analytics.py`; `phase1/PHASE1_ARCHITECTURE_DECISIONS.md` §3.22 |
| P1-D26 | IDs wrap only UUIDv7; `RandomSource` port; `SeededRandomSource` (SHA-256 counter mode) for the deterministic generator; static rules RANDOMNESS and UUID-GEN; negative typing gate `tests/typing/` | Decided (delegated, 2026-12-21) | Detail of P1-D03 for P1-I07 | `qeq/core/ids.py`; `tools/check_static.py`; `tools/check_negative_typing.py` |
| P1-D15 | Repository layout additions: `qeq/core/analytics.py`, `qeq/core/serialization.py`, `qeq/assets/instrument.py`, `qeq/infra/memory/` | Approved | Structure only; no functionality before the increments that own these modules (P1-I06, P1-I09, P1-I10, P1-I14, P1-I15) | REPO §3; `src/qeq/` |
| P1-D14 | Hatchling build backend and the proposed dependency set | Approved — conditional | Conditional on verified Python 3.13 compatibility and wheel availability for **all** locked direct and transitive dependencies on Windows and Linux. No silent substitution of a dependency or of the build backend | `pyproject.toml`; `docs/phase1/evidence/I01-wheel-report.md` |

### 2.2 Phase 2 planning decisions (2026-12-22)

On 2026-12-22 the owner authorised Phase 2 to begin with planning, and delegated routine architecture and implementation decisions. The implementer decided the following under that delegation, **except P2-D15, which the owner approved**. The owner set review conditions on PR #17, the decisions were revised, and on 2026-12-22 the owner approved the revised package *in principle*. That does not turn the 24 delegated decisions into individual owner approvals. Production code starts only after the planning review. Phase 1 has not been accepted; the owner's brief does not mention it, so its open items stay open (P2-D01).

| ID | Decision | Type | Reflected in |
|---|---|---|---|
| P2-D01 | Entering Phase 2 while Phase 1 is not accepted: Proceed on the owner's authorisation; record the open items | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.1 |
| P2-D02 | Storage model: PostgreSQL for reference data and catalog, Parquet for bulk series (ADR-0004 kept) | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.2 |
| P2-D03 | Numeric type of stored prices: Exact `decimal128`, not `float64` | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.3 |
| P2-D04 | Times of a fact: Three, modelled separately: when it happened or takes effect, when it became publicly knowable, when QEQ recorded it | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.4 |
| P2-D05 | Keys, revisions and withdrawals: Append-only revisions; a withdrawn bar is a revision, not a deletion | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.5 |
| P2-D06 | What a correction means: Three causes with different availability rules; the latest knowable vintage wins, not the highest revision number | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.6 |
| P2-D07 | Database stack: PostgreSQL 17, SQLAlchemy Core, Alembic, psycopg 3 | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.7 |
| P2-D08 | PostgreSQL in CI: Same major version on Windows and Linux from official sources, on every pull request | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.8 |
| P2-D09 | Atomicity across files and database: Write, fsync, rename, then register in one transaction | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.9 |
| P2-D10 | Snapshot identity: Hash of logical content per partition, independent of files and batches; no claim about completeness or accuracy | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.10 |
| P2-D11 | Meaning of provider fields: Adjustment declared for each field on its own; undeclared means rejected | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.11 |
| P2-D12 | Modelled availability: One rule per dataset, never earlier than the provider's correction window | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.12 |
| P2-D13 | Calendars (OD-013): Own versioned tables; every market rule has an effective date and is never applied outside it | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.13 |
| P2-D14 | Data sources (OD-004): File import first; one network adapter only after the owner accepts its terms | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.14 |
| P2-D15 | Dataset assessments (OD-029): a completed revision-risk assessment and the owner's approval are mandatory before authoritative research, analytics or backtesting with a dataset; infrastructure and non-authoritative testing may proceed without. **Owner's clarifications:** (1) approval is specific to an identifiable provider and dataset, coverage and methodology; (2) material changes trigger reassessment and renewed owner approval; (3) approval is versioned and auditable; (4) this decision approves no particular provider or dataset | **Approved** (owner, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.15; OD-029 |
| P2-D16 | Validation outcome: Detect, record, reject or flag; never repair | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.16 |
| P2-D17 | Price adjustment: Derived on read by a named, versioned method; raw observations never change; no total-return label | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.17 |
| P2-D18 | Survivorship and hidden future facts: Whole-market files preferred; readers mask facts not yet known | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.18 |
| P2-D19 | Missing data: The reader returns a reason, never a filled value | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.19 |
| P2-D20 | Dataframe and query engine (OD-003): PyArrow and NumPy only; pandas and DuckDB deferred | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.20 |
| P2-D21 | Currency and FX (OD-024): Data stay in trading currency; conversion only by explicit fixing | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.21 |
| P2-D22 | Network access: httpx, in-house retry and rate-limit policy, secrets from the environment | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.22 |
| P2-D23 | Module placement: Decoding is pure (`qeq.data`); all I/O is in `qeq.infra` | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.23 |
| P2-D24 | Retention, backup and integrity: Raw and curated data kept indefinitely; integrity command and restore drill | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.24 |
| P2-D25 | Frequencies, trades and quotes: Daily bars only in Phase 2 | Decided (delegated, 2026-12-22) | `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.25 |

## 3. Open decisions

| ID | Decision needed | Options | Working assumption / recommendation | Blocks |
|---|---|---|---|---|
| OD-002 | Bonds and spot commodities | (a) out of scope until after P12; (b) add as asset modules in P11; (c) commodities via futures only | The project charter lists bonds and commodities as asset groups while the Phase 0 brief lists six classes. Recommendation: (c) for commodities, (a) for bonds; the `AssetClassModule` extension point keeps both possible | P11 |
| OD-003 | Dataframe library | pandas; Polars; both (by module) | pandas at edges, NumPy in kernels (ADR-0003); revisit Polars for ingestion if profiling justifies. **Phase 2 (delegated, P2-D20):** PyArrow and NumPy only, no dataframe library at run time. Open for research use | P3 (research use) |
| OD-004 | Market data sources (historical daily India + US; later real-time) | Owner-supplied files; free/public sources; paid vendors | Start with file import; evaluate sources on: delisted coverage, corporate actions, adjustment transparency, availability class and revision basis (DATA §5.2), licence terms, cost. No paid integration without explicit approval. **Phase 2 (delegated, P2-D14):** file import and an NSE end-of-day decoder first. Still the owner's: which real data to use, provider terms, accounts and any payment | P2-I18; P2 acceptance |
| OD-005 | Intraday and tick data | None until needed; 1-minute bars in P11; ticks only for specific strategies | 1-minute bars in P11; ticks deferred | P11 |
| OD-006 | Annualisation defaults | Uniform 252 for exchange-traded daily data; venue-specific session counts | Uniform defaults (QUANT §4.2) for comparability, venue-specific values as opt-in | **P3** |
| OD-007 | Valuation calendar for multi-venue portfolios | Union of venue sessions; base-market calendar; every calendar day | Union of sessions of held venues, last-valid-price carry with staleness flags | P5 |
| OD-008 | Mixed-integer constraints (cardinality, minimum holding, round lots in optimiser) | Exclude; open-source MIP solver; commercial solver | Exclude from optimiser; handle by pre-selection and rounding (PORT §5.6) | P4 (scope) |
| OD-009 | Point-in-time fundamentals | Not used; vendor PIT dataset; self-built from filings with availability dates | Not used in R1; price-based factors only | P7 (scope) |
| OD-010 | Transaction-cost calibration, including participation caps | Literature defaults; calibration from own paper/live fills; vendor estimates | Provisional values approved for $\pi_{open}$ (1 %, PD-04) and $\pi_{limit}$ (5 %, PD-05). Still proposed, not owner-reviewed: impact coefficient 1.0, spread by liquidity bucket, close/whole-session participation $\pi$ = 10 %. Calibrate all from paper fills in P9 | P5 (defaults) |
| OD-011 | Broker(s) and real-time data APIs for paper/live (India, US) | Multi-market broker; India-specific broker; separate brokers per market | Evaluate on API quality, sandbox availability, order types, credential scoping, rate limits, cost and terms; one broker for the P10 pilot | P9 (data API), P10 |
| OD-012 | Hosting | Personal machine; always-on home server; cloud VM/provider; managed services | Local through P9; dedicated always-on host for P10; provider chosen before P13 | P10, P13 |
| OD-013 | Trading-calendar data source | Exchange publications entered as data; open-source calendar libraries; vendor | QEQ's own versioned tables seeded from exchange publications, cross-checked with an open-source library where coverage exists. **Decided (delegated, 2026-12-22, P2-D13)** as recommended | — |
| OD-014 | Frontend charting and data-grid libraries | Several mature options | Choose in P8 on licence, performance with large series, accessibility | P8 |
| OD-015 | Option dividend treatment and American option pricing | Continuous yield; discrete dividends; lattice vs. approximations | Discrete dividends for single stocks, continuous yield for indices; CRR lattice for American | P12 |
| OD-016 | Retention policy for run outputs | Keep all; keep authoritative only; time-based | Keep authoritative runs indefinitely; exploratory runs 90 days unless pinned | P5 |
| OD-017 | Stress scenario library, especially India-specific episodes | Owner-selected list | Global set in RISK §6.1 plus owner-chosen Indian market episodes, dates verified against data | P6 |
| OD-018 (licence) | Licence for the repository | Permissive open-source; source-available; none while private | Decide before the repository is made public (visibility decided in §2) | Before publication |
| OD-020 | External alert channels | Email; messaging app; push notifications | In-app only until P10; one external channel for the live pilot | P10 |
| OD-021 | Bayesian optimisation for parameter search | Not used; a maintained library | Grid/random only in P7; revisit if search spaces grow | P7 (scope) |
| OD-022 | Regulatory and legal obligations | — | Must be researched for personal algorithmic/API trading in India and the US, record-keeping/retention, tax reporting, and (P13) data protection — before P10 | P10 |
| OD-023 | Tax-lot method and tax reporting | FIFO; specific identification; per-jurisdiction rules | FIFO for performance accounting; tax reporting out of scope until decided | P9 (scope) |
| OD-024 | Owner's base currency and reporting currency | INR; USD; per-portfolio | Per-portfolio base currency; owner's default to be stated (likely INR). **Phase 2 (delegated, P2-D21):** base currency per portfolio, and Phase 2 depends on no default. The owner's default is still open | P5 |
| OD-025 | Market-data storage for live replay | Persist all received data; persist bars only | Persist bars and the quotes used for decisions/fills | P9 |
| OD-026 | Multi-user scope | Number of users, roles, whether users trade their own accounts | Small trusted group; each user's accounts isolated | P13 |
| OD-031 | Rename `fill_limit_conservative@1`, whose word "conservative" describes only its trade-through price rule and not its quantity estimate | Keep the ID; rename before first implementation under OD-030 (proposed name: fill_limit_range_estimate, version 1); rename later as a new ID | Rename before P5 implementation, logged under OD-030. Until decided, the ID is unchanged and BT §6.2 explains its meaning (final review finding 11) | P5 |

No open decision blocks the first Phase 2 increments. Authoritative use of a real dataset needs the owner's approval under P2-D15, and real datasets need the owner's other answers in §5. No open decision blocks Phase 1. Phase 0 was accepted by the owner on 2026-12-19. On 2026-12-20 the owner authorised Phase 1 increment P1-I01 only (§2.1); every later increment needs its own authorisation and any pending decisions it depends on.

## 4. Assumptions in force

| ID | Assumption | If wrong |
|---|---|---|
| A-01 | Daily frequency is sufficient for R1 research | Intraday data work moves earlier (OD-005) |
| A-02 | Data volumes for R1 fit on a local disk (≤ tens of GB) | Revisit storage (TECH §5 triggers) |
| A-03 | The owner develops on Windows with PowerShell; deployment targets are Linux containers | Adjust tooling; CI matrix already covers both |
| A-04 | Settlement cycles, fees, tick/lot sizes and price bands change over time and are kept as dated reference data | None — this is a design choice that tolerates change |
| A-05 | No investment advice or third-party money management is involved | Regulatory scope changes substantially (OD-022) |
| A-06 | Brokers expose APIs sufficient for order status queries, execution reports and position snapshots | Reconciliation and recovery designs need adaptation for that broker |
| A-07 | Open-source solvers are accurate enough for problem sizes ≤ a few thousand assets | Commercial solver evaluation (TECH §5) |
| A-08 | Research uses CLI/notebooks until P8 | UI work moves earlier, at the cost of R1 timing |
| A-09 | Python 3.13 wheels exist on Windows and Linux for every planned dependency | Owner re-decides OD-001 or a dependency substitute in P1 |

## 5. Questions for the owner about Phase 2

Updated on 2026-12-22. None blocks the first increments. The approval rule behind question 4 is decided (P2-D15); `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §5 says when each answer is needed.

1. Which historical data can you obtain for India and US equities/ETFs, and does it include delisted securities and corporate actions (OD-004)? This decides how much survivorship control P2 can deliver.
2. Your default base currency (OD-024). Not needed before P5.
3. The calendar data source (OD-013): decided under delegation (P2-D13); say so if you disagree.
4. The per-provider and per-dataset assessments required by OD-029, each before authoritative use of the dataset (P2-D15). None has been approved.
5. Whether bonds and spot commodities should stay in the long-term scope (OD-002; needed by P11).

## 6. Change log

| Version | Change |
|---|---|
| 0.3.25 (2026-12-22) | **Owner clarification of P1-D20:** `QEQ_TEST_DATABASE_URL` is permitted for the test harness only. **Owner requirement added to P1-D25:** store the schema version with a configuration hash. Nothing else changed |
| 0.3.24 (2026-12-22) | **Owner decision:** P2-D15 approved with four clarifications (§2.2). OD-029: timing amended accordingly; its provisional acceptance of the risk categories is unchanged. No provider or dataset approved |
| 0.3.23 (2026-12-22) | §2.2: P2-D15 is now *proposed, awaiting owner approval*, not decided. P2-D04, P2-D06, P2-D10, P2-D11, P2-D13 and P2-D17 reworded after the owner's review conditions on PR #17. No owner decision changed |
| 0.3.22 (2026-12-22) | §2.2 added: P2-D01 to P2-D25, decided under delegation during Phase 2 planning. §3: OD-003, OD-004, OD-013 and OD-024 annotated. §5 updated. No owner decision is edited. P2-D15 proposes to apply OD-029 before authoritative use of a dataset instead of before P2, which the owner is asked to confirm |
| 0.3.21 (2026-12-21) | §2.1: P1-D11 and P1-D34 decided under delegation for P1-I16. No earlier decision changed |
| 0.3.20 (2026-12-21) | §2.1: P1-D06 and P1-D33 decided under delegation for P1-I15. No earlier decision changed |
| 0.3.19 (2026-12-21) | §2.1: P1-D32 decided under delegation for P1-I14. No earlier decision changed |
| 0.3.18 (2026-12-21) | §2.1: P1-D31 decided under delegation for P1-I13. No earlier decision changed |
| 0.3.17 (2026-12-21) | §2.1: P1-D30 decided under delegation for P1-I12. No earlier decision changed |
| 0.3.16 (2026-12-21) | §2.1: P1-D29 decided under delegation for P1-I11. No earlier decision changed |
| 0.3.15 (2026-12-21) | §2.1: P1-D07, P1-D12 and P1-D28 decided under delegation for P1-I10. No earlier decision changed |
| 0.3.14 (2026-12-21) | §2.1: P1-D27 decided under delegation for P1-I09. No earlier decision changed |
| 0.3.13 (2026-12-21) | §2.1: P1-D04 decided under delegation for P1-I08 (ADR-0020). No earlier decision changed |
| 0.3.12 (2026-12-21) | §2.1: P1-I06 to P1-I16 authorised; the remaining decisions delegated; P1-D03 and P1-D26 decided under delegation; IG-3 exception recorded. No earlier decision changed |
| 0.3.11 (2026-12-20) | §2.1: P1-I05 merged; P1-I06 authorised; owner decisions P1-D08, P1-D10, P1-D24 and P1-D25 recorded; P1-D19 marked as transitioned. No earlier decision changed |
| 0.3.10 (2026-12-20) | §2.1: P1-I04 merged; P1-I05 authorised; owner decisions P1-D02, P1-D05, P1-D16 and P1-D21 to P1-D23 recorded. No earlier decision changed |
| 0.3.9 (2026-12-20) | §2.1: P1-I03 merged; P1-I04 authorised; owner decisions P1-D17 to P1-D20 recorded. No earlier decision changed |
| 0.3.8 (2026-12-20) | §2.1: P1-I02 merged; P1-I03 authorised. No decision changed |
| 0.3.7 (2026-12-20) | §2.1: P1-D15 approved; P1-I02 authorised; P1-I01 merged. No Phase 0 decision changed |
| 0.3.6 (2026-12-20) | §2.1 added: owner approval of P1-D01, P1-D09, P1-D13 and P1-D14 and authorisation of P1-I01 only. No Phase 0 decision changed |
| 0.3.5 (2026-12-19) | §3 note updated for Phase 0 acceptance; no decision changed; OD-031 remains open |
| 0.3.1 (2026-12-19) | OD-031 (proposed rename of `fill_limit_conservative@1`) added. No recorded decision changed |
| 0.3.0 (2026-12-19) | Owner decisions recorded in a new §2 (OD-001, OD-018 visibility, OD-019, OD-027–OD-030, PD-01–PD-05). OD-018 split; licence remains open. OD-010 and OD-004 updated. Open list moved to §3; questions now target Phase 2. A-09 added |
| 0.2.0 (2026-12-19) | OD-027 to OD-030 added; OD-010 extended |
| 0.1.0 (2026-12-18) | Initial register |
