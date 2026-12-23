# QEQ — Phase 1 Architecture Decisions Requiring Owner Approval

| Field | Value |
|---|---|
| Status | **P1-D01, P1-D02, P1-D05, P1-D08 to P1-D10, P1-D13 to P1-D16 and P1-D17 to P1-D25 approved by the owner (2026-12-20). P1-D03, P1-D04, P1-D06, P1-D07, P1-D11 and P1-D12 delegated by the owner to the implementer (2026-12-21); decided as each increment needs them: P1-D03 and P1-D26 (P1-I07), P1-D04 (P1-I08); P1-D27 (P1-I09 details); P1-D07, P1-D12 and P1-D28 (P1-I10); P1-D29 (P1-I11); P1-D30 (P1-I12); P1-D31 (P1-I13); P1-D32 (P1-I14); P1-D06 and P1-D33 (P1-I15); P1-D11 and P1-D34 (P1-I16).** No delegated decision remains open All other decisions remain proposed and need an explicit owner decision before the increment that depends on them |
| Version | 0.1.18 (2026-12-22) — owner clarification of P1-D20 (§3.17), owner requirement on stored configuration hashes (§3.19); 0.1.17 (2026-12-21) — P1-D11, P1-D34 decided under delegation (§3.29); 0.1.16 — P1-D06, P1-D33 decided under delegation (§3.28); 0.1.15 — P1-D32 recorded (§3.27); 0.1.14 — P1-D31 recorded (§3.26); 0.1.13 — P1-D30 recorded (§3.25); 0.1.12 — P1-D29 recorded (§3.24); 0.1.11 — P1-D07, P1-D12, P1-D28 decided under delegation (§3.23); 0.1.10 — P1-D27 recorded (§3.22); 0.1.9 — P1-D04 decided under delegation (§3.21, ADR-0020); 0.1.8 — P1-D03 decided under delegation; P1-D26 recorded (§3.20); 0.1.7 — P1-D08, P1-D10 approved; P1-D24, P1-D25 recorded (§3.19); 0.1.6 — P1-D02, P1-D05, P1-D16 approved; P1-D21 to P1-D23 recorded (§3.18); 0.1.5 — P1-D17 to P1-D20 recorded (§3.17); 0.1.4 — P1-D15 approval recorded; 0.1.3 — owner approval of four decisions recorded; 0.1.2: review corrections P1-01 to P1-05 |
| Related | [Implementation plan](PHASE1_IMPLEMENTATION_PLAN.md), `OPEN_DECISIONS.md`, `adr/` |

## 1. How to read this document

- Each decision states the question, the options, the author's recommendation with reasons, what it affects, and **when it is needed** (the first increment that depends on it).
- The recommendation is the author's proposal. It becomes binding only when the owner records the decision in `OPEN_DECISIONS.md` §2, or in an ADR where it is architectural.
- Nothing here changes an approved Phase 0 decision (OD-001, OD-018 visibility, OD-019, OD-027–OD-030, PD-01–PD-05). Where a proposal *refines* a Phase 0 specification, that is stated, and the refinement goes through the change process (`README.md` §5).

## 2. Decision status

| ID | Status |
|---|---|
| P1-D01 | **Approved** (2026-12-20) |
| P1-D09 | **Approved** (2026-12-20) — as worded in §3.9 and `OPEN_DECISIONS.md` §2.1 |
| P1-D13 | **Approved** (2026-12-20) |
| P1-D14 | **Approved — conditional** (2026-12-20) on verified Python 3.13 compatibility and wheel availability for all locked direct and transitive dependencies on Windows and Linux |
| P1-D15 | **Approved** (2026-12-20) — structure only (§3.15) |
| P1-D17 to P1-D20 | **Approved** (2026-12-20) — raised during P1-I04 (§3.17) |
| P1-D02, P1-D05, P1-D16 | **Approved** (2026-12-20) — as recommended in §3.2, §3.5 and §3.16; P1-D02 is recorded in ADR-0018 |
| P1-D21 to P1-D23 | **Approved** (2026-12-20) — raised during P1-I05 (§3.18) |
| P1-D08, P1-D10 | **Approved** (2026-12-20) — as recommended in §3.8 and §3.10, with the clarifications P1-D24 and P1-D25 (§3.19); P1-D08 is recorded in ADR-0019 |
| P1-D24, P1-D25 | **Approved** (2026-12-20) — raised during P1-I06 (§3.19) |
| P1-D03, P1-D26 | **Decided under delegated authority** (2026-12-21) by the implementer, for P1-I07 (§3.3, §3.20). Not an owner approval: the owner delegated the decision |
| P1-D04 | **Decided under delegated authority** (2026-12-21) by the implementer, for P1-I08 (§3.21), recorded in ADR-0020. Stricter than the §3.4 recommendation: every lossy signal is trapped. Not an owner approval |
| P1-D27 | **Decided under delegated authority** (2026-12-21) by the implementer: details P1-I09 needed (§3.22). Not an owner approval |
| P1-D07, P1-D12, P1-D28 | **Decided under delegated authority** (2026-12-21) by the implementer, for P1-I10 (§3.23). P1-D07 and P1-D12 as recommended in §3.7 and §3.12; P1-D12 recorded as an amendment to ADR-0017. Not owner approvals |
| P1-D29 | **Decided under delegated authority** (2026-12-21) by the implementer: equity and ETF module details for P1-I11 (§3.24). Not an owner approval |
| P1-D30 | **Decided under delegated authority** (2026-12-21) by the implementer: data-record details for P1-I12 (§3.25). Not an owner approval |
| P1-D31 | **Decided under delegated authority** (2026-12-21) by the implementer: order and position record details for P1-I13 (§3.26). Not an owner approval |
| P1-D32 | **Decided under delegated authority** (2026-12-21) by the implementer: schema-registry and drift-gate details for P1-I14 (§3.27). Not an owner approval |
| P1-D06, P1-D33 | **Decided under delegated authority** (2026-12-21) by the implementer, for P1-I15 (§3.28). P1-D06 as recommended in §3.6. Not owner approvals |
| P1-D11, P1-D34 | **Decided under delegated authority** (2026-12-21) by the implementer, for P1-I16 (§3.29). P1-D11 as option (b) of §3.11: no ADR is marked Accepted by the implementer. Not owner approvals |

## 2a. Summary

| ID | Decision | Recommendation | Needed before | Architectural (ADR)? |
|---|---|---|---|---|
| P1-D01 | Phase 1 scope | Adopt the owner's Phase 1 brief as P1 scope (value types and interfaces only for the added items) and amend ROADMAP P1 | **P1-I01** | No (roadmap change) |
| P1-D02 | Technique for domain types | Frozen, slotted dataclasses with explicit validation in the kernel; Pydantic only at boundaries | P1-I05 | Yes — new ADR |
| P1-D03 | UUIDv7 source | Small in-house RFC 9562 implementation behind the `IdGenerator` port | P1-I07 | No |
| P1-D04 | Decimal policy | Explicit local contexts (34 digits, traps on invalid operations), half-even internal rounding, quantization only with an explicit rounding mode | P1-I08 | Yes — amends ADR-0008 |
| P1-D05 | Time-zone database | Depend on the `tzdata` package (Windows has no IANA database) | P1-I05 | No |
| P1-D06 | Persistence in Phase 1 | Protocols plus in-memory adapters only; PostgreSQL, SQLAlchemy and Alembic start in P2 | P1-I15 | No (consistent with ADR-0004) |
| P1-D07 | `AssetClass` members | Six members (`equity`, `etf`, `future`, `option`, `fx`, `digital_asset`); bonds and commodities wait for OD-002 | P1-I10 | No |
| P1-D08 | Canonical JSON and hashing | Rules in §3.8; SHA-256 | P1-I06 | Yes — new ADR |
| P1-D09 | CI provider and Windows runs | GitHub Actions in the private repository; Windows and Linux on every pull request, both running all mandatory gates; no nightly fallback without a new owner decision | **P1-I01** | No |
| P1-D10 | Golden-case file format | JSON (standard library, exact strings for decimals) | P1-I06 | No |
| P1-D11 | Status of ADR-0001 to ADR-0017 | Mark Accepted as part of Phase 0 acceptance, or keep Proposed until each is implemented | Not blocking | Yes |
| P1-D12 | Shape of the asset-class module interface | Split into small protocols; P1 implements only the non-ledger subset | P1-I10 | Yes — amends ARCH §8 / ADR-0017 |
| P1-D13 | Type-checking strictness | `mypy --strict` for the whole package from day one | **P1-I01** | No |
| P1-D14 | Initial dependency set and build backend | Hatchling; dependency list in §3.14, subject to wheel verification | **P1-I01** | No |
| P1-D15 | Repository layout additions | Four new modules (§3.15) | P1-I02 | No (REPO amendment) |
| P1-D16 | Accepting time-zone-aware non-UTC datetimes | Accept any timezone-aware datetime and normalise to UTC (same instant); reject naive datetimes | P1-I05 | No |

Decisions needed **before P1-I01**: P1-D01, P1-D09, P1-D13, P1-D14.

## 3. Decisions in detail

### 3.1 P1-D01 — Phase 1 scope
- **Question.** The roadmap's P1 (ROADMAP §3) does not include orders, executions, portfolios, positions, market-data observations, corporate actions, serialization or persistence boundaries. The owner's Phase 1 brief does.
- **Options.**
  - (a) Adopt the brief's scope, limiting the added items to value types, invariants and interfaces.
  - (b) Keep the roadmap scope and move the additions to their behaviour phases.
- **Recommendation: (a).** Defining these types once, early, under the asset-agnostic rules prevents equity-shaped types from appearing later. Their behaviour stays in P2, P5 and P9.
- **Effect.** ROADMAP §3 P1 is amended. P2, P5 and P9 then build on these types rather than define them.

### 3.2 P1-D02 — Domain-type technique
- **Options.** (a) Standard-library frozen, slotted dataclasses with explicit validation in `__post_init__` and named constructors. (b) Pydantic models throughout. (c) attrs.
- **Recommendation: (a).** The kernel stays dependency-free (REPO §5) and its validation is explicit and readable. Pydantic's coercion features, such as turning `"1"` into `1`, conflict with the no-silent-substitution rule unless strict mode is configured everywhere. Pydantic remains in use for configuration (P1-I04) and, later, for API schemas (P8).
- **Validation style.** Constructors raise a typed `DomainValidationError` carrying a field path and a stable error code. There are no result types and no partial objects.

### 3.3 P1-D03 — UUIDv7 source
- **Context.** ADR-0014 and DATA §4.3 use UUIDv7. The `uuid.uuid7()` function arrives in the Python 3.14 standard library, not in 3.13.
- **Options.** (a) An in-house implementation of RFC 9562 section 5.7 (48-bit millisecond timestamp, version and variant bits, 74 random bits, with a monotonic counter option) behind the `IdGenerator` port. (b) A third-party package.
- **Recommendation: (a).** It is about 50 lines with full test coverage, needs no extra dependency, and is easy to replace by the standard-library function when QEQ moves to Python 3.14+.
- **Determinism.** Domain code never calls the generator directly; it receives an `IdGenerator`. Tests use a deterministic generator that yields a seeded, reproducible sequence of valid UUIDv7 values.

### 3.4 P1-D04 — Decimal policy (refines ADR-0008)
- **Recommendation.**
  - All QEQ `Decimal` arithmetic runs inside an explicit local context created by `qeq.core.money.decimal_context()`, never the global context:
    - precision 34 significant digits (the precision of IEEE 754 decimal128);
    - `InvalidOperation`, `DivisionByZero` and `Overflow` raise errors;
    - internal rounding is `ROUND_HALF_EVEN`.
  - Converting an amount to a currency's minor units (or an instrument's tick or lot) is always an explicit call, `quantize(quantum, rounding=...)`, with the rounding mode passed by the caller. There is no default rounding mode at that boundary, because brokers, exchanges and tax rules differ.
  - Construction rejects `float`, NaN, infinities and non-numeric strings. It accepts `int`, `Decimal` and decimal strings.
  - Signed zero is normalised to `0` on construction, so that hashes are stable.
- **Why owner approval.** It fixes the precision and rounding behaviour of every later accounting computation.

### 3.5 P1-D05 — Time-zone database
- Windows does not ship the IANA time-zone database that `zoneinfo` needs. **Recommendation:** add the `tzdata` package as a pinned runtime dependency on all platforms, so Windows and Linux use the same version. Its version is recorded in manifests from P5.

### 3.6 P1-D06 — Persistence in Phase 1
- **Recommendation.** Phase 1 delivers:
  - repository and unit-of-work **protocols**;
  - **in-memory** adapters;
  - a **contract-test suite** that every future adapter must pass.

  There is no database driver, ORM, schema, migration or Docker requirement. PostgreSQL (ADR-0004) is introduced in P2 together with its first tables. This keeps P1 runnable on a bare Windows machine.

### 3.7 P1-D07 — `AssetClass` members
- **Recommendation.** Exactly six members, with stable string values: `equity`, `etf`, `future`, `option`, `fx`, `digital_asset`. Adding `bond` or `commodity` waits for OD-002; adding a member later is a non-breaking change. Values are never renamed.

### 3.8 P1-D08 — Canonical JSON and content hashing
- **Recommended rules.**
  - UTF-8, keys sorted by Unicode code point, no insignificant whitespace.
  - `Decimal` values are written as JSON **strings** using `str(value)` without normalisation, so the exponent is preserved: `"1.10"` and `"1.1"` are different values and hash differently.
  - Integers are written as JSON integers.
  - Floats appear only in analytics payloads, written with Python's shortest round-trip representation. NaN and infinities are rejected.
  - Instants are written as `YYYY-MM-DDTHH:MM:SS.ffffffZ` (always UTC, always microseconds); dates as `YYYY-MM-DD`.
  - Enums are written as their string values.
  - Every persisted object is wrapped in an envelope `{"schema": "<qualified name>", "schema_version": <int>, "data": {...}}`.
- **Hash.** SHA-256 over the canonical bytes of the envelope.
- **Why architectural.** Snapshot IDs, plan hashes (RV §6.1), audit chains and manifests all depend on these bytes, so changing them later would change every hash.

### 3.9 P1-D09 — CI provider and Windows runs
- GitHub Actions in the owner's private repository (OD-018). Windows runners consume minutes faster than Linux runners.
- **Recommendation.**
  - Windows and Linux CI run on **every pull request** (and on every push to `main`). Both platforms run **all mandatory quality gates introduced so far** (`PHASE1_ACCEPTANCE_CRITERIA.md` §2.1).
  - NFR-010 requires Windows parity, so Windows is never optional.
  - CI budget constraints do **not** by themselves permit moving the Windows job to a nightly or reduced schedule. If minutes make this policy impractical, implementation work stops at that point, and a revised CI policy, with the cost evidence, is put to the owner. Nothing changes until the owner explicitly approves it.
  - Independently of CI, increment acceptance still requires the owner's own Windows (PowerShell) evidence run (IG-3).
  - Scheduled runs (the `nightly` Hypothesis profile, cross-OS hash comparison) are **additional** to the per-pull-request runs and never replace them.

### 3.10 P1-D10 — Golden-case file format
- **Recommendation.** JSON files under `tests/golden/cases/`. They are read by the standard library, decimals are kept as exact strings, and there is no extra dependency. Each case carries `provenance` and `status` fields (`proposed` or `verified`). TESTING §4.1 allows YAML or JSON; this chooses JSON.

### 3.11 P1-D11 — ADR statuses
- **Context.** All ADRs of Phase 0 and Phase 1 (ADR-0001 to ADR-0020) are **Proposed** (ADR-0018 and ADR-0019, added by P1-I05 and P1-I06, record the approved decisions P1-D02 and P1-D08; ADR-0020, added by P1-I08, records P1-D04, decided under delegation). The owner's acceptance of Phase 0 did not explicitly change their status (`PHASE0_OWNER_DECISIONS.md` §7).
- **Options.**
  - (a) Mark all ADRs Accepted now, as part of Phase 0.
  - (b) Accept each ADR when the phase that implements it is accepted.
  - (c) Accept now those that constrain P1 (ADR-0001, 0002, 0003, 0007, 0008, 0014, 0017) and keep the rest Proposed.
- **Recommendation: (c).** These ADRs shape the P1 code, so they should be settled before it is written.
- **Not blocking.** P1 follows the ADRs as written either way.

### 3.12 P1-D12 — Asset-class module interface (refines ARCH §8 / ADR-0017)
- **Context.** ARCH §8 and ARCH §8.1 describe one `AssetClassModule` interface that includes ledger postings, lifecycle events, margin and risk factors. Those depend on P5, P6, P9 and P11 types that do not exist yet.
- **Recommendation.** Split the interface into small protocols. P1 defines and implements only `ExposureModel` (exposure, quantity for exposure, order notional), `ContractValidation` (order and quantity checks against `ContractSpec`) and `ShortSaleRule`. `LedgerPosting`, `LifecycleEvents`, `MarginModel` and `RiskFactorModel` are defined in the phases that need them. In Phase 1, `ContractSpec` carries only a margin-model **identifier** as a reference field; no `MarginModel` interface or implementation is created.
- **Why owner approval.** It changes the shape of an interface specified in Phase 0. No method or capability is removed.

### 3.13 P1-D13 — Type-checking strictness
- TECH §2 proposed `mypy --strict` for engines. **Recommendation:** strict for the whole package from the first commit. It is cheapest to start strict, and the kernel is used everywhere.

### 3.14 P1-D14 — Initial dependency set and build backend
- **Build backend: Hatchling (recommended).** It is fixed for P1-I01. It is reconsidered only if P1-I01 demonstrates a concrete compatibility problem with Python 3.13 or uv; any proposed change is recorded with that evidence and goes to the owner for approval before it is made.
- **Runtime dependencies (P1 only):**
  - `numpy` (analytics arrays);
  - `structlog` (logging);
  - `pydantic` and `pydantic-settings` (configuration only);
  - `typer` (CLI skeleton);
  - `tzdata` (P1-D05).
- **Development dependencies:** `pytest`, `pytest-cov`, `hypothesis`, `mypy`, `ruff`, `import-linter`, `nox`, `pre-commit`, `pip-audit`, `pytest-socket` (no-network guard).
- **Secret scanning:** gitleaks as a pinned binary in CI and pre-commit.
- **Pinning:** all exact versions are pinned by `uv.lock`. The runtime and development lists above remain **subject to the P1-I01 wheel report**: a package without Windows and Linux wheels for Python 3.13 (and not pure Python) is reported to the owner, not substituted silently. pandas, SciPy, CVXPY, SQLAlchemy and FastAPI are **not** added in P1.

### 3.15 P1-D15 — Repository layout additions
- REPO §3 gains:
  - `qeq/core/analytics.py` (float boundary);
  - `qeq/core/serialization.py` (canonical encoding, schema registry, hashing);
  - `qeq/assets/instrument.py` (instrument value types);
  - `qeq/infra/memory/` (in-memory adapters).
- Each fits the existing dependency rules; no import contract changes.

### 3.16 P1-D16 — Instants
- **Options.** (a) Accept any timezone-aware `datetime` and convert it to UTC; the instant is unchanged, only its representation. (b) Accept only datetimes already in UTC.
- **Recommendation: (a), and always reject naive datetimes.** Converting an aware value is not a silent substitution, because the instant is identical. Venue-local times are needed for session logic later.

### 3.17 P1-D17 to P1-D20 — Decisions raised during P1-I04 (approved 2026-12-20)

The P1-I04 specification left four points open. The author raised them before implementation, and the owner chose the recommended option in each case:

- **P1-D17 Composition root.** `qeq config show` belongs to `qeq.cli`, and the loader to `qeq.infra`, but contracts C4 and C9 forbid cli → infra and app → infra. `qeq/bootstrap.py` is the process entry point: it wires `qeq.infra` into `qeq.cli`, and no package may import it (contract C10).
- **P1-D18 Live flag is file-only.** `execution.live.enabled` cannot be set from the environment, so that EXEC §10 G1 (committed configuration) and G2 (`QEQ_LIVE_TRADING`) remain independent.
- **P1-D19 Interim configuration hash.** Until P1-I06 provides canonical encoding, the hash is SHA-256 of sorted, compact, ASCII JSON of the non-secret values (`qeq-config-json-v0`). A strict-xfail test requires the canonical hash, so it fails once P1-I06 lands until the hash is switched.
- **P1-D20 Unknown environment variables.** Unknown `QEQ_*` variables are rejected, except `QEQ_CONFIG_FILE`, `QEQ_LIVE_TRADING` and `QEQ_DATA_ROOT`.
  - **Owner clarification (2026-12-22, raised by P2-I01).** `QEQ_TEST_DATABASE_URL` is also permitted, with these restrictions:
    1. It is for the test harness only.
    2. It must not override application or production database configuration.
    3. It must not enter `QeqSettings`, configuration hashes, canonical serialization or ordinary application logs.
    4. Its value is a secret and is redacted from diagnostics.
    5. Only this exact variable is permitted. Other unknown `QEQ_*` variables are still rejected.
  - *Implementer's note:* Windows ignores case in variable names, so every spelling is this one variable there. On Linux another spelling is another variable, and is rejected.

### 3.18 P1-D21 to P1-D23 — Decisions raised during P1-I05 (approved 2026-12-20)

The P1-I05 specification left three points open. The author raised them before implementation, and the owner chose the recommended option in each case:

- **P1-D21 `Calendar` port methods.** No specification listed them. The port declares `ref` (the `CalendarRef`), `is_session(day)`, `sessions(start, end)` (both ends included, ascending), and `session_open(day)` and `session_close(day)`, which return UTC instants. The version in `ref` pins the calendar's content, so no method takes an "as known at" argument. Behaviour for non-session days and for empty or reversed ranges is specified with the P2 implementation.
- **P1-D22 `CalendarRef` format.** `calendar_id` is 1–64 lowercase ASCII letters, digits, `_` or `-`, starting with a letter or digit. `version` is an integer of at least 1; `bool` and other types are rejected. References with different versions are different.
- **P1-D23 Wall times in a DST gap or overlap.** P1-D16 applies as written: `utc_instant` accepts them, and the instant is the one the value's `utcoffset()` defines under PEP 495, with `fold` choosing the occurrence. Tests pin the results for New York, London and Sydney on Windows and Linux, using the pinned `tzdata` package.

### 3.19 P1-D24 and P1-D25 — Decisions raised during P1-I06 (approved 2026-12-20)

P1-D08 and P1-D10 left behaviour undefined that P1-I06 must fix. The accepted P1-I04 transition test also assumed a function name and hash input that differ from the task breakdown and P1-D08. The author raised both before implementation, and the owner approved P1-D08 and P1-D10 together with the recommended clarifications:

- **P1-D24 Canonical encoding clarifications.**
  - **Strings:** RFC 8785 escapes, raw UTF-8 otherwise, no Unicode normalisation, lone surrogates rejected.
  - **Keys:** ASCII identifiers only, sorted by code point.
  - **Integers:** any `int`, never `bool`.
  - **Decimals:** `str(value)`, keeping the exponent and the sign of zero; NaN and infinities rejected.
  - **Floats:** rejected except on an explicit analytics path, which is never hashed.
  - **Instants and dates:** instants normalised with `utc_instant` and written with four-digit years and six-digit microseconds, without `strftime`; plain dates only.
  - **Enums:** `str`-valued only.
  - **Containers:** lists and tuples as arrays, mappings as objects, everything else rejected.
  - **Decoding:** canonical bytes only, read through typed accessors.
  - **Envelopes and registry:** dotted qualified schema names; versions ≥ 1; an explicit `SchemaRegistry` with no global state.
  - **Hash:** lowercase hex SHA-256.
  - **Golden cases:** exactly the seven P1-D10 fields, plus `verified_by` and `verified_on` for verified cases; `tolerance_tier` `exact`. Expected values are written by hand and cross-checked with coreutils `sha256sum`.
  - **ADR-0019** records P1-D08.
- **P1-D25 Configuration hash.**
  - The configuration hash is the canonical content hash of the envelope `{"schema": "qeq.infra.config.QeqSettings", "schema_version": 1, "data": <non-secret values>}`.
  - The function is `content_hash`, as the task breakdown names it; the P1-I04 transition test is updated to import it.
  - The scheme identifier is `qeq-canonical-json-v1`.
  - Together these complete the transition P1-D19 required.
  - **Owner requirement (2026-12-22).** Anything that stores a configuration hash must also store the configuration schema version (`CONFIG_SCHEMA_VERSION`) next to it. The current hash contract does not change because of this.
  - *Note on version 2:* the owner approved this decision for version 1. P2-I01 changes the version to 2, because the new `database` section changes the encoded form (P1-D32). That change is part of pull request #18 and is not yet approved. The scheme and the function stay the same.


### 3.20 P1-D03 and P1-D26 — Identifiers (decided under delegated authority, 2026-12-21)

The owner delegated P1-D03 on 2026-12-21. The implementer decided it, and the details P1-I07 needed (P1-D26), as follows. The record says "decided under delegation", not "owner-approved".

- **P1-D03 UUIDv7 source: option (a), as recommended in §3.3.** An in-house RFC 9562 section 5.7 generator behind the `IdGenerator` port, with no new dependency.
  - **Monotonicity:** RFC 9562 section 6.2 "Method 1". The 12-bit `rand_a` field is a counter, started at a random value below 2^11 for each new millisecond and incremented within a millisecond. On rollover past 4095, the timestamp moves one millisecond ahead of the clock.
  - **Clock going backwards:** the last timestamp is kept (the counter keeps increasing), a WARNING is logged, and `clock_regressions` is incremented. This is the P1-I07 risk row.
  - **Concurrency:** a lock serialises generation within a process, so values are unique and strictly increasing.
  - **Uniqueness:** 62 fresh random bits per value, from the injected `RandomSource`. In production that is the operating system's CSPRNG (`secrets`).
  - **Failure handling:** an instant before 1970, or a random source returning a value outside its range, raises `DomainValidationError`. The 48-bit timestamp lasts until the year 10889, beyond the last `datetime`.
- **P1-D26 Identifier details.**
  - **Typed IDs:** the ten ID types wrap only RFC 9562 UUIDv7 values. Another UUID version, a string, an `int` or another ID type is rejected at run time; mypy rejects mixing them statically. Text form: lowercase, hyphenated.
  - **Randomness port:** `RandomSource.getrandbits(k)` is the randomness port.
  - **Deterministic test generator:** `DeterministicIdGenerator(seed)` combines a `SteppingClock` with `SeededRandomSource`, which is SHA-256 in counter mode over `"qeq-seeded-random-v1:<seed>:<block>"`. It does not use `random.Random`, because the `random` module is forbidden in `src/` (PHASE1_TEST_STRATEGY §3). Its output is identical on every platform and checkable with `sha256sum`.
  - **Static rules:** `RANDOMNESS` allows `random`, `numpy.random`, `secrets` and `os.urandom` only in `SystemRandomSource`. `UUID-GEN` forbids the `uuid` generator functions everywhere.
  - **Negative typing gate:** `tests/typing/`, checked by `tools/check_negative_typing.py` (nox session `typing_negative`), as PHASE1_ACCEPTANCE_CRITERIA §2.1 schedules for P1-I07.
  - **Alternatives considered:**
    - a third-party UUIDv7 package (rejected: a dependency for about 60 lines);
    - "Method 3" (a monotonic random increment; rejected: harder to verify by hand);
    - `random.Random(seed)` for the test generator (rejected by the strategy's ban on the `random` module).
### 3.21 P1-D04 — Decimal policy (decided under delegated authority, 2026-12-21)

The owner delegated P1-D04 on 2026-12-21 and asked for "a conservative, explicit and mathematically defensible policy" with no silent rounding. The implementer decided it for P1-I08 and recorded it in ADR-0020, which refines ADR-0008. The record says "decided under delegation", not "owner-approved".

- **Changed from the §3.4 recommendation.** §3.4 proposed trapping only invalid operations, with half-even internal rounding. Under that rule, adding amounts of very different magnitude, or multiplying by a long factor, would round silently to 34 digits. The decision instead **traps every lossy signal** (`Inexact`, `Rounded`, `InvalidOperation`, `DivisionByZero`, `Overflow`, `Underflow`, `Subnormal`, `Clamped`, `FloatOperation`). Money arithmetic is therefore exact or raises. Half-even remains the declared mode of the context, but it is never applied silently.
- **Contexts.**
  - `decimal_context()` returns a new context each call: 34 digits, exponents ±999999.
  - Operations pass contexts as arguments; the thread-local context is never used.
- **Rounding.**
  - Only `Money.quantize`, `Money.scaled`, `FxRate.convert` and `FxRate.invert` round. Each needs a `Rounding` member, with no default, and rounds the exact intermediate once.
  - A rounded result longer than 34 digits raises `too_many_digits`.
  - Quantization defaults to the currency's minor unit (decimal places 0 to 18).
- **Input.** `int`, `Decimal` and ASCII decimal text are accepted. `float`, `bool`, NaN, infinities, other text, more than 34 significant digits and out-of-range exponents are rejected. Signed zero is normalised to positive zero, keeping the exponent.
- **Currency details, for P1-I08.**
  - `Currency(code, kind, precision)`: `kind` is `iso4217` (three letters) or `digital` (2–10 characters A–Z or 0–9, starting with a letter).
  - Two currencies are the same only if code, kind and precision all match.
  - The built-in set is `INR`, `USD` and the synthetic digital asset `QEQT` (8 places), as the task breakdown asks.
- **Coercion.**
  - Arithmetic and ordering across currencies raise `CurrencyMismatchError`; `==` across currencies is `False`.
  - `Money` has no `__radd__`, so `sum()` raises (and mypy rejects it); `Money.total` is the explicit form. `float()`, `int()`, `round()`, division and `bool()` raise.
- **Schemas.** `register_money_types(registry)` registers version 1 of three schemas, each with a fixed field set:
  - `qeq.core.currency`: `code`, `kind`, `precision`;
  - `qeq.core.money`: `amount`, `currency`;
  - `qeq.core.fx_rate`: `as_of`, `base`, `quote`, `rate`, `source`.
- **Alternatives considered.** The original §3.4 wording, the default or thread-local context, integer minor units, unlimited precision, and a default rounding mode; see ADR-0020.

### 3.22 P1-D27 — Quantity, price and float-boundary details (decided under delegated authority, 2026-12-21)

The P1-I09 task left these details open. The implementer decided them under the owner's delegation of 2026-12-21; they are not owner-approved.

- **Mismatches.**
  - Quantities of different units raise `DomainValidationError` with reason `unit_mismatch`. The error hierarchy has no unit error, and none was added.
  - Prices of different currencies raise `CurrencyMismatchError`. Prices of different conventions raise `DomainValidationError` with reason `convention_mismatch`.
  - `==` never raises.
- **Signs.** Quantities are signed (short positions). Prices may be negative, because spreads and some futures have traded below zero.
- **Valuation.** `Price * Quantity`, and every product of a price, a quantity or money with another of them, raises `TypeError` and is rejected by mypy. Valuation is P1-I11's job.
- **Rounding.** Quantities and prices round to decimal places only, with both `places` and `rounding` required. Tick and lot increments belong to P1-I10.
- **Float boundary.**
  - `to_analytics_float` returns the nearest double (ties to even).
  - It raises for non-finite values, for values beyond the double range, and for non-zero values that would round to `0.0`. Zero converts to `+0.0`.
  - `purpose` is required: 1–64 characters, starting with a lowercase letter.
  - `to_analytics_array` gives a new 1-D `float64` array. `require_finite` accepts only `float64` ndarrays.
- **Static rule FLOAT-BOUNDARY (AC-P1-11).** The rule is syntactic and stricter than the criterion. It rejects every float conversion in `src/qeq` outside the two boundary functions, because it cannot know argument types.
- **Implementation.** `qeq.core.quantity` reuses the P1-D04 helpers of `qeq.core.money`, so the policy is implemented once.

### 3.23 P1-D07, P1-D12 and P1-D28 — Asset classes, the module interface and contract-spec details (decided under delegated authority, 2026-12-21)

The owner delegated P1-D07 and P1-D12 on 2026-12-21. The implementer decided them for P1-I10, together with the details P1-I10 needed (P1-D28). None of these is owner-approved.

- **P1-D07: as recommended in §3.7.** `AssetClass` has six members with stable values: `equity`, `etf`, `future`, `option`, `fx`, `digital_asset` (`qeq/core/enums.py`). There was no concrete problem with the recommendation. Bonds and commodities wait for OD-002.
- **P1-D12: as recommended in §3.12, recorded in ADR-0017.** Phase 1 defines only three protocols:
  - `ExposureModel`: `exposure`, `quantity_for_exposure`, `order_notional`;
  - `ContractValidation`: `check_quantity`, `check_price`;
  - `ShortSaleRule`: `may_short`, where `borrow_available=None` means "no".

  `ContractSpec` keeps a `margin_model_id` only. The other protocols are defined by the phases that need them.
- **P1-D28: contract-spec details.**
  - **No defaults.** Every unit, convention, currency, settlement and exposure basis is stated. Only the optional fields default to `None`: validity end, margin-model ID, expiry and option attributes.
  - **Quantities.** Increment, lot size and multiplier are positive `Decimal`s. A non-fractional contract has a whole-number increment, and the lot size is an exact multiple of the increment, checked by integer arithmetic.
  - **Tick rule.** A `TickTable` of `TickBand(lower, tick)`. The first band has `lower=None` and covers all lower prices; later lower bounds increase strictly, so every price, including a negative one, has exactly one tick. A single tick is a one-band table.
  - **Settlement.** `SettlementSpec(type, cycle_days, currency)`, with `cycle_days` an integer from 0 to 30 and the settlement currency required.
  - **Validity.** `effective_from` (inclusive) to `effective_to` (exclusive, or `None`). The same convention applies to `Listing` and `InstrumentIdentifier` validity.
  - **Options.** `exercise_style` (European or American), `option_right` (call or put) and `strike` (a `Price`) come together, and an option needs an `expiry`. A future may have an `expiry` alone.
  - **Identifiers.** `IdentifierScheme` is `isin`, `figi`, `ticker` or `provider`. Names, symbols and identifier values are 1–128 printable ASCII characters.
  - **Schemas.** Four schemas, each at v1 with a fixed field set: `qeq.assets.contract_spec`, `qeq.assets.instrument`, `qeq.assets.listing` and `qeq.assets.instrument_identifier`.
  - **Kernel check.** The "no asset-class names in kernel logic" check is a test, `tests/static/test_no_asset_class_names.py`, over `qeq.core` (except `enums.py`) and the two asset-agnostic `qeq.assets` modules.

### 3.24 P1-D29 — Equity and ETF module details (decided under delegated authority, 2026-12-21)

The P1-I11 task left these details open. The implementer decided them under the owner's delegation; they are not owner-approved.

- **Protocol refinement.** The P1-I10 protocol is refined, still within P1-D12:
  - `ExposureModel.exposure` and `order_notional` take a required `rounding`, used only for an FX conversion, so that no conversion rounds silently (ADR-0020).
  - `quantity_for_exposure` returns a `Sizing` with the quantity, the rounding mode used (default `Rounding.DOWN`, as the task requires) and the exact exposure in the quote currency.
- **FX.** The `FxRate` must convert the quote currency into the base currency. It is required when they differ and refused when they are equal.
- **Sizing arithmetic.** Sizing uses exact rational arithmetic (`fractions.Fraction`) and rounds once to whole lots. It needs a positive price; a negative target gives a short (negative) quantity.
- **Validation.**
  - Quantities: positive, whole lots, in the contract's unit.
  - Prices: positive, in the contract's currency and convention, and a multiple of the tick for that price.
- **Short sales.** Allowed only when borrow availability is explicitly `True`.
- **ETF.** `EtfModule` is `EquityModule` in Phase 1; distributions are P5.

### 3.25 P1-D30 — Market-data and corporate-action record details (decided under delegated authority, 2026-12-21)

The P1-I12 task left these details open. The implementer decided them under the owner's delegation; they are not owner-approved.

- **Bar prices.** Bar prices are `Price` values; volume and open interest are `Quantity`; turnover is `Money` in the price currency. A bar's prices (and VWAP) share one currency and convention.
- **Non-positive prices.** `allows_non_positive_prices` defaults to `False`; any instrument that needs non-positive prices must set it. V02 still applies to such bars.
- **Availability.**
  - `available_at` is checked for presence only (`is None`). No ordering or equality comparison is made, not even against `event_time`; the static test forbids it.
  - Instants are normalised to UTC.
- **Quotes.** A quote has at least one side, and a size needs its side's price. Crossed or locked quotes are not rejected here; that is a P2 check.
- **Field availability.**
  - `FieldAvailability` uses `FieldKind` (the six kinds of BT §4.1) and `AvailabilityReference` (session open or close), plus a non-negative offset.
  - The offset is serialised as whole microseconds.
- **Corporate actions.**
  - **Ratio types:** stock dividend, split, reverse split, bonus, rights, spin-off and stock merger.
  - **Cash:** required for cash and special dividends, return of capital and cash mergers; optional for rights and stock mergers; forbidden otherwise.
  - **New instrument:** spin-offs and stock mergers name one, and it differs from the old instrument.
  - **Withholding:** needs cash and lies in [0, 1].
  - **Dates:** the only date check is that the announcement is not after the ex-date.
- **Schemas.** `qeq.data.bar_observation`, `qeq.data.quote_observation`, `qeq.data.field_availability` and `qeq.data.corporate_action` (all v1).

### 3.26 P1-D31 — Order, execution and position record details (decided under delegated authority, 2026-12-21)

The P1-I13 task left these details open. The implementer decided them under the owner's delegation; they are not owner-approved.

- **Enums** (`qeq.core.enums`):
  - `Side`: buy, sell;
  - `OrderType`: market, limit, stop, stop_limit;
  - `TimeInForce`: day, gtc, ioc, fok, at_open, at_close;
  - `OrderMode`: paper, live;
  - `OrderOrigin`: automated, manual;
  - `AccountMode`: backtest, paper, live;
  - `ReportType`: the nine EXEC §5.2 types.
- **Orders.** `OrderIntent` embeds the `ContractSpec` it was validated against, so its increment, unit, currency and convention checks are self-contained. It has no `product_type` and no risk-decision ID; those arrive with P9 and P10.
- **Journal records.**
  - `ExecutionReportRecord` follows the EXEC §5.2 journal fields. Only fills and trade busts carry last quantity and price.
  - The deduplication key and orphan handling are not built (P9).
- **Fills.** `Fill` has a positive quantity and a price; the side gives the direction.
- **Accounting records.**
  - `Position` is portfolio, instrument and signed quantity. `CashBalance` is account and signed `Money`.
  - `AccountRef` (base currency, mode) and `PortfolioRef` are references only.
- **No-state-logic check.** The check on `qeq.execution` is a test, `tests/static/test_execution_has_no_state_logic.py`.
- **Codecs.** `qeq.core.codecs` holds the shared field layouts; `qeq.data.model` re-exports them.
- **Schemas.** All at v1, each with a fixed field set:
  - `qeq.execution.order_intent`, `.execution_report` and `.fill`;
  - `qeq.accounting.position`, `.cash_balance`, `.account_ref` and `.portfolio_ref`.

### 3.27 P1-D32 — Schema registry, golden hashes and JSON Schema drift (decided under delegated authority, 2026-12-21)

The P1-I14 task left these details open. The implementer decided them under the owner's delegation; they are not owner-approved.

- **Where the full registry lives.** The registry of all P1 types is built in a new top-level module, `qeq.schema_catalog`. `qeq.core` cannot import the other packages (contract C1), and no package imports the catalogue.
  - `SchemaRegistry.registered()` lists the registered schemas.
  - The resolved-configuration envelope (`qeq.infra.config.QeqSettings`) is hashed but never stored or decoded, so it is not registered.
- **Golden hashes.** There is one golden hash per schema (H001–H020), for the canonical instance. The expected bytes come from hand-typed field values encoded by Python's standard `json` module, which is independent of QEQ, and are checked against ADR-0019.
- **JSON Schemas.**
  - **How they are built:** inferred from the canonical and rich instances (draft 2020-12). Every property is required, extras are rejected, and each value's types are those seen across the instances. Decimals, instants and IDs are strings.
  - **Committed:** under `schemas/`.
  - **Gate:** the new nox session `schema_drift`, a CI step, fails on a missing, extra or different file.
  - **What they are for:** they describe the encoded form for drift detection; they are not validators of value ranges.
- **Schema-version rule.** Any change to an encoded form bumps the version, and earlier decoders stay registered (CONTRIBUTOR_GUIDE section 14).

### 3.28 P1-D06 and P1-D33 — Persistence in Phase 1 (decided under delegated authority, 2026-12-21)

The owner delegated P1-D06 on 2026-12-21. The implementer decided it for P1-I15, together with the details P1-I15 needed (P1-D33). Neither is owner-approved.

- **P1-D06: as recommended in §3.6.**
  - Phase 1 has protocols, in-memory adapters and a contract suite.
  - There is no database driver, ORM, SQL, migration or Docker requirement; PostgreSQL starts in P2 (ADR-0004).
- **P1-D33: persistence details.**
  - **Ports.** `UnitOfWork` is in `qeq.core.ports`; `InstrumentRepository` and `ContractSpecRepository` are in `qeq.data.ports`.
  - **Writes.** An instrument write appends a numbered revision. Identifiers are append-only; an identical one is a no-op, and an overlap with another instrument is a conflict. Contract-spec versions of a listing must not overlap.
  - **Concurrency.** A unit of work sees a snapshot. Its commit fails with `ConflictError` if another unit committed after the snapshot was taken (optimistic concurrency).
  - **Storage.** Records are stored as canonical envelope bytes.
  - **New error codes.** `NOT_FOUND` (`NotFoundError`) and `CONFLICT` (`ConflictError`).
  - **Contract note.** The list of P2 adapters that must pass the suite is in `docs/phase1/PERSISTENCE_CONTRACT.md`.
  - **Port location.** Only the reference-data ports the task names are defined. Ports for market data and corporate actions are P2.

### 3.29 P1-D11 and P1-D34 — ADR statuses, reproducibility and the evidence pack (decided under delegated authority, 2026-12-21)

The owner delegated P1-D11 and wrote: "Do not mark an ADR accepted merely because its implementation was attempted". The implementer decided it, and the details P1-I16 needed (P1-D34), as follows. Neither is owner-approved.

- **P1-D11: option (b) of §3.11.**
  - An ADR becomes Accepted when the owner accepts the phase that implements it.
  - Phase 1 has not been accepted by the owner, so all ADRs remain **Proposed**. That includes ADR-0018 to ADR-0020 and the ADR-0017 amendment.
  - The implementer never changes an ADR's status to Accepted.
- **P1-D34: reproducibility and evidence details.**
  - **Cross-OS comparison.** Each platform compares its hash report with one committed baseline (`tests/golden/hash_report.json`), rather than with the other platform's artifact in a second CI job. Two platforms equal to the same bytes are equal to each other, and this needs no further pinned third-party action.
  - **Baseline content.** The 20 schema hashes (also H001–H020), the default configuration hash (also S009), the seed-42 UUIDs (hand-derived in P1-I07) and six float64 conversions (IEEE 754 values). Each entry is already backed by an independent golden or a hand derivation.
  - **Evidence pack.** It runs in CI after the secret scan. `evidence/` is git-ignored and uploaded as an artifact. A missing tool makes the pack incomplete and fails the session.
  - **Onboarding.** `docs/onboarding/QUICKSTART.md`, `CONTRIBUTING.md` (with "how to add a domain type") and `ARCHITECTURE_MAP.md`.

## 4. Existing open decisions and Phase 1

| ID | Relevance to Phase 1 |
|---|---|
| OD-018 (licence) | Not needed while the repository is private; `LICENSE` is omitted, or states "All rights reserved", until decided |
| OD-003 (dataframes) | Not needed: Phase 1 adds no pandas or Polars dependency |
| OD-002 (bonds, commodities) | Affects only P1-D07; the enum can be extended later |
| OD-031 (limit-fill rename) | Not relevant to Phase 1; remains open until before P5 |
| OD-004, OD-013, OD-024, OD-029 assessment | Needed before P2, not P1 |

## Change log

| Version | Change |
|---|---|
| 0.1.18 (2026-12-22) | §3.17: owner clarification of P1-D20 for `QEQ_TEST_DATABASE_URL`. §3.19: owner requirement to store the schema version with a configuration hash, and a note on version 2. No other decision changed |
| 0.1.17 (2026-12-21) | §2 and §3.29: P1-D11 (option b) and P1-D34 decided under delegation for P1-I16; no delegated decision remains open. No earlier decision changed |
| 0.1.16 (2026-12-21) | §2 and §3.28: P1-D06 (as recommended) and P1-D33 decided under delegation for P1-I15. No earlier decision changed |
| 0.1.15 (2026-12-21) | §2 and §3.27: P1-D32 (P1-I14 details) decided under delegation. No earlier decision changed |
| 0.1.14 (2026-12-21) | §2 and §3.26: P1-D31 (P1-I13 details) decided under delegation. No earlier decision changed |
| 0.1.13 (2026-12-21) | §2 and §3.25: P1-D30 (P1-I12 details) decided under delegation. No earlier decision changed |
| 0.1.12 (2026-12-21) | §2 and §3.24: P1-D29 (P1-I11 details) decided under delegation. No earlier decision changed |
| 0.1.11 (2026-12-21) | §2 and §3.23: P1-D07, P1-D12 and P1-D28 decided under delegation for P1-I10; ADR-0017 amended. No earlier decision changed |
| 0.1.10 (2026-12-21) | §2 and §3.22: P1-D27 (P1-I09 details) decided under delegation. No earlier decision changed |
| 0.1.9 (2026-12-21) | §2 and §3.21: P1-D04 decided under delegation for P1-I08, stricter than the §3.4 recommendation (every lossy signal trapped); ADR-0020 added. No earlier decision changed |
| 0.1.8 (2026-12-21) | §2: the owner delegated P1-D03, P1-D04, P1-D06, P1-D07, P1-D11 and P1-D12 to the implementer. §3.20 added: P1-D03 and P1-D26 decided under that delegation for P1-I07. No earlier decision changed |
| 0.1.7 (2026-12-20) | §2: P1-D08 and P1-D10 approved by the owner for P1-I06 (P1-D08 recorded in ADR-0019). §3.19 added: P1-D24 and P1-D25, raised during P1-I06 and approved. No earlier decision changed |
| 0.1.6 (2026-12-20) | §2: P1-D02, P1-D05 and P1-D16 approved by the owner for P1-I05 (P1-D02 recorded in ADR-0018). §3.18 added: P1-D21 to P1-D23, raised during P1-I05 and approved. §3.11 context: ADR count updated to 18. No earlier decision changed |
| 0.1.5 (2026-12-20) | §3.17 added: decisions P1-D17 to P1-D20, raised during P1-I04 and approved by the owner. No earlier decision changed |
| 0.1.4 (2026-12-20) | P1-D15 marked approved in the status table (§2). No decision text changed |
| 0.1.3 (2026-12-20) | Decision-status table added (§2): P1-D01, P1-D09, P1-D13 approved; P1-D14 approved conditionally; all others pending. No decision text changed |
| 0.1.2 (2026-12-19) | P1-D09: the nightly-Windows fallback is removed. Windows and Linux run every mandatory gate on every pull request; budget problems stop work and go to the owner; owner-side Windows evidence is still required (P1-05) |
| 0.1.1 (2026-12-19) | P1-D12 states that Phase 1 has no `MarginModel` port, only a margin-model identifier (P1-02). P1-D14 recommends Hatchling, fixed for P1-I01 unless a demonstrated Python 3.13 or uv issue arises, with any change going to the owner; the dependency list stays subject to wheel verification (P1-04). No decision is marked approved |
| 0.1.0 (2026-12-19) | Initial proposal |
