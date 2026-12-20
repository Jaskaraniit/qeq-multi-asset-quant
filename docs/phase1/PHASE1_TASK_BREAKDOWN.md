# QEQ — Phase 1 Task Breakdown

| Field | Value |
|---|---|
| Status | **Proposed — not authorised** |
| Version | 0.1.2 (2026-12-19) — review corrections P1-01 to P1-05 |
| Related | [Plan](PHASE1_IMPLEMENTATION_PLAN.md) · [Acceptance criteria](PHASE1_ACCEPTANCE_CRITERIA.md) · [Test strategy](PHASE1_TEST_STRATEGY.md) · [Decisions](PHASE1_ARCHITECTURE_DECISIONS.md) |

Every increment also has to pass the general increment gate IG-1 to IG-8 (`PHASE1_ACCEPTANCE_CRITERIA.md` §2). IG-2 covers every quality gate introduced up to and including that increment (`PHASE1_ACCEPTANCE_CRITERIA.md` §2.1): P1-I01 establishes the initial CI gates, P1-I02 adds import contracts and the documentation check, and each later increment keeps all earlier gates and adds its own. The "Acceptance evidence" rows below list only what each increment adds to that gate. "Decisions" names the decisions that must be approved before the increment starts.

## Overview

| ID | Increment | Depends on | Decisions |
|---|---|---|---|
| P1-I01 | Repository bootstrap, toolchain and CI skeleton | Authorisation | P1-D01, P1-D09, P1-D13, P1-D14 |
| P1-I02 | Package skeleton, import contracts and documentation checker | I01 | P1-D15 |
| P1-I03 | Errors, structured logging and correlation context | I02 | — |
| P1-I04 | Configuration and environment handling | I03 | — |
| P1-I05 | Time, clocks and calendar references | I02 | P1-D02, P1-D05, P1-D16 |
| P1-I06 | Canonical serialization core and golden-test conventions | I02 | P1-D08, P1-D10 |
| P1-I07 | Identifiers and content hashing | I05, I06 | P1-D03 |
| P1-I08 | Currency, Money and FX rate | I06 | P1-D04 |
| P1-I09 | Quantity, Price and the analytics float boundary | I08 | — |
| P1-I10 | Asset classes, contract specifications and instruments | I07, I09 | P1-D07, P1-D12 |
| P1-I11 | Equity and ETF asset-class modules (P1 subset) | I10 | P1-D12 |
| P1-I12 | Market-data observation and corporate-action value types | I10 | — |
| P1-I13 | Order, execution, position and portfolio value types | I10 | — |
| P1-I14 | Serialization completion and schema registry | I12, I13 | — |
| P1-I15 | Persistence boundaries and in-memory adapters | I14 | P1-D06 |
| P1-I16 | Reproducibility gates, evidence pack, onboarding and Phase 1 closeout | All | — |

```mermaid
flowchart LR
    I01 --> I02
    I02 --> I03 --> I04
    I02 --> I05
    I02 --> I06
    I05 --> I07
    I06 --> I07
    I06 --> I08 --> I09
    I07 --> I10
    I09 --> I10
    I10 --> I11
    I10 --> I12
    I10 --> I13
    I12 --> I14
    I13 --> I14
    I14 --> I15
    I04 --> I16
    I11 --> I16
    I15 --> I16
```

---

## P1-I01 — Repository bootstrap, toolchain and CI skeleton (first increment)

| Item | Content |
|---|---|
| Objective | A repository where `uv run nox` works on Windows and Linux with Python 3.13, and CI runs the same sessions; prove that every planned dependency installs on both platforms |
| Dependencies | Owner authorisation; P1-D01, P1-D09, P1-D13, P1-D14 |
| Files / modules | `pyproject.toml`, `uv.lock`, `noxfile.py`, `.gitattributes`, `.gitignore`, `.pre-commit-config.yaml`, `.github/workflows/ci.yml`, `src/qeq/__init__.py` (version only), `src/qeq/py.typed`, `tests/test_smoke.py`, `docs/phase1/evidence/I01-wheel-report.md`, `README.md` (quick start) |
| Implementation steps | 1. Create the `src/` layout and `pyproject.toml` with `requires-python = "==3.13.*"`, the build backend, ruff, mypy-strict and pytest configuration. 2. Add the P1-D14 dependencies; `uv lock`. 3. Produce the **wheel report**: for every locked package, whether a Windows x86-64 and a Linux x86-64 wheel exists for CPython 3.13 (or the package is pure Python). 4. `noxfile.py` sessions: `lint`, `format_check`, `types`, `tests`, `lock_check` (`uv lock --check`), `audit` (`pip-audit`), `evidence` (placeholder). 5. Pre-commit: ruff, end-of-file and whitespace fixers, notebook-output stripping, gitleaks. 6. CI workflow triggered on every pull request and every push to `main` (no Windows-only schedule; P1-D09): matrix `windows-latest` and `ubuntu-latest`, uv installed from its official action, Python 3.13, running the nox sessions; gitleaks job. 7. One smoke test that imports `qeq` and checks `qeq.__version__`. 8. Quick-start commands in PowerShell and bash |
| Tests required | Smoke test; CI green on both operating systems; `uv lock --check` passes; `pip-audit` reports no known vulnerabilities (or each finding is listed with a decision). **Gates established here and mandatory from now on:** lint and format check, `mypy --strict`, tests on the Windows and Linux matrix, lockfile check, dependency audit, secret scan |
| Acceptance evidence | Wheel report with no missing wheels, or a list of gaps put to the owner (OD-001 re-decision path); CI run links for both OSes; the owner's PowerShell transcript of `uv sync` and `uv run nox` on Windows; the locked dependency list with licences |
| Risks / failure conditions | A dependency lacks 3.13 wheels → stop and report (do not substitute silently); gitleaks or uv unavailable on the Windows runner → document the workaround; any CI step skipped or "allowed to fail" → increment not accepted |

## P1-I02 — Package skeleton, import contracts and documentation checker

| Item | Content |
|---|---|
| Objective | Create every module in REPO §3 as an empty package, enforce the dependency graph, and port the documentation consistency checks into the repository as tested tooling |
| Dependencies | I01; P1-D15 |
| Files / modules | `src/qeq/{core,assets,data,quant,portfolio,accounting,risk,execution,backtest,research,validation,app,api,cli,infra}/__init__.py`; `pyproject.toml` import-linter contracts C1–C7; `tools/check_docs.py`; `tests/tools/test_check_docs.py`; nox sessions `contracts`, `docs_check` |
| Implementation steps | 1. Create the package directories with docstrings that state each module's responsibility and phase. 2. Encode contracts C1–C7 (REPO §4) in import-linter configuration. 3. Write the docs checker **from scratch** as QEQ tooling, covering TESTING §9 items 1–3, 6–8 (links, defined IDs, metric IDs, section references, inventory counts). 4. Add both checks to nox and CI |
| Tests required | A test file that deliberately violates each contract, run only to prove the contract fails, then discarded (or kept as an import-linter fixture); unit tests for each checker rule with small Markdown fixtures, positive and negative |
| Acceptance evidence | CI output showing the contracts and docs check pass on the real tree; output showing a deliberate violation fails; the checker run on `docs/` with 0 problems. From this increment onward, import contracts and the documentation check are **mandatory CI gates** alongside all P1-I01 gates |
| Risks / failure conditions | Contracts too weak to catch real violations → covered by the negative tests; a checker false positive on valid docs → fix the checker, not the docs |

## P1-I03 — Errors, structured logging and correlation context

| Item | Content |
|---|---|
| Objective | One typed error hierarchy with stable codes; structured JSON logging with correlation IDs and secret redaction |
| Dependencies | I02 |
| Files / modules | `qeq/core/errors.py`, `qeq/infra/logging.py`, `tests/unit/core/test_errors.py`, `tests/unit/infra/test_logging.py` |
| Implementation steps | 1. `QeqError` base with `code` (stable string), message and structured `details`; subclasses `DomainValidationError` (with field path), `CurrencyMismatchError`, `ConfigurationError`, `LookAheadError` (defined for later phases), `NotSupportedError`. 2. structlog configuration producing JSON lines with UTC timestamp, level, logger, `correlation_id` from a context variable, and an event name. 3. A redaction processor for configured secret keys and patterns (account numbers kept to the last four characters). 4. A `correlation_scope()` context manager |
| Tests required | Error codes unique (test scans the hierarchy); `str()` and serialized forms stable; log output parses as JSON; correlation ID propagates within a scope and is absent outside it; redaction of secret-like keys and values (property test with generated keys and values) |
| Acceptance evidence | Test output; a sample log line in the evidence pack; error-code table in the onboarding doc |
| Risks / failure conditions | Logging configured at import time (side effect) → must be explicit `configure_logging()`; a secret reaching a log in any test → failure |

## P1-I04 — Configuration and environment handling

| Item | Content |
|---|---|
| Objective | Typed, layered configuration (defaults → file → environment) with a resolved-configuration hash; secrets never part of configuration |
| Dependencies | I03 |
| Files / modules | `qeq/infra/config.py`, `configs/defaults/qeq.toml`, `qeq/cli/__init__.py` and `qeq/cli/main.py` (skeleton: `qeq --version`, `qeq config show`), `tests/unit/infra/test_config.py` |
| Implementation steps | 1. Pydantic-settings models in **strict** mode (no type coercion), `QEQ_` environment prefix, nested keys with `__`. 2. Load order: built-in defaults, an optional TOML file given by path or `QEQ_CONFIG_FILE`, then environment. Unknown keys are rejected. 3. `resolved_config()` returns the model and its canonical hash (using P1-I06 when available; before that, a placeholder test marked pending). 4. Fields typed as secrets cannot be loaded from a file (environment or secret store only) and are excluded from the hash and from `config show`. 5. `execution.live.enabled` defaults to `false` and is declared now, for continuity with EXEC §10 G1 |
| Tests required | Precedence order; unknown key rejected; wrong type rejected (no coercion); secret excluded from file loading, hash and output; hash stable across runs and platforms; `live.enabled` default false |
| Acceptance evidence | Test output; `qeq config show` run by the owner in PowerShell |
| Risks / failure conditions | Silent defaulting of a mistyped key → prevented by the unknown-key rejection; Windows path handling in file loading → tested on Windows CI |

## P1-I05 — Time, clocks and calendar references

| Item | Content |
|---|---|
| Objective | Unambiguous instants and dates; an injectable clock; references to exchanges and calendars without calendar data |
| Dependencies | I02; P1-D02, P1-D05, P1-D16 |
| Files / modules | `qeq/core/time.py`, `qeq/core/calendar.py`, `qeq/core/ports.py` (`Clock`), `tests/unit/core/test_time.py`, `tests/unit/core/test_calendar.py` |
| Implementation steps | 1. `utc_instant(dt)`: rejects naive datetimes; converts aware datetimes to UTC; microsecond precision (sub-microsecond input rejected, not rounded). 2. `SessionDate`: a typed date meaning an exchange-local trading date; never derived from a UTC date implicitly. 3. `Clock` protocol; `SystemClock` (the only wall-clock access in QEQ); `FixedClock` and `SteppingClock` for tests. 4. `ExchangeRef` (validated ISO 10383 MIC format, four uppercase alphanumerics) and `CalendarRef` (calendar ID plus version) value types; `Calendar` protocol (methods declared, no implementation; P2) |
| Tests required | Naive rejected; aware non-UTC converted with the instant preserved (property test across `zoneinfo` zones, including DST transitions); `SessionDate` not constructible from a `datetime`; a static test that `datetime.now`, `time.time` and `date.today` appear only in `SystemClock`; MIC validation |
| Acceptance evidence | Test output on Windows and Linux, including DST cases that need `tzdata` |
| Risks / failure conditions | Platform time-zone differences → pinned `tzdata`; accidental `datetime.now()` in domain code → the static test |

## P1-I06 — Canonical serialization core and golden-test conventions

| Item | Content |
|---|---|
| Objective | Byte-exact canonical encoding for primitive values, a versioned envelope, SHA-256 content hashing, and the golden-case format |
| Dependencies | I02; P1-D08, P1-D10 |
| Files / modules | `qeq/core/serialization.py`, `tests/unit/core/test_serialization.py`, `tests/golden/README.md`, `tests/golden/cases/serialization/*.json`, `tests/golden/loader.py` |
| Implementation steps | 1. Encoder for `str`, `int`, `bool`, `None`, `Decimal`, UTC instants, dates, enums, mappings and sequences per P1-D08; floats only through an explicit analytics path; NaN and infinities rejected. 2. Decoder with strict type expectations supplied by the caller (no type guessing). 3. Envelope `{"schema", "schema_version", "data"}` and a registry mapping `(schema, version)` to an encoder and decoder. 4. `content_hash(obj) -> str` (hex SHA-256 of the canonical bytes). 5. Golden-case loader and format: `id`, `description`, `inputs`, `expected`, `tolerance_tier`, `provenance`, `status` (`proposed` or `verified`) |
| Tests required | Encoding examples written by hand and checked byte for byte; key ordering; `Decimal("1.10")` ≠ `Decimal("1.1")`; signed zero; round-trip property tests; hash of a fixed envelope equal on Windows and Linux (golden); loader rejects cases missing provenance |
| Acceptance evidence | Golden hash file and identical CI results on both OSes; the golden README |
| Risks / failure conditions | Platform-dependent float formatting → floats excluded from hashed domain payloads; Unicode normalisation issues → keys restricted to ASCII identifiers |

## P1-I07 — Identifiers and content hashing

| Item | Content |
|---|---|
| Objective | Typed identifiers that cannot be mixed up, with deterministic generation in tests |
| Dependencies | I05, I06; P1-D03 |
| Files / modules | `qeq/core/ids.py`, `qeq/core/ports.py` (`IdGenerator`), `tests/unit/core/test_ids.py` |
| Implementation steps | 1. Distinct ID types (`InstrumentId`, `ListingId`, `AccountId`, `PortfolioId`, `OrderId`, `ClientOrderId`, `ExecutionId`, `CorporateActionId`, `RunId`, `ExperimentId`), each wrapping a `UUID` and refusing other ID types. 2. RFC 9562 UUIDv7 generator using an injected `Clock` and random source. 3. `DeterministicIdGenerator(seed)` producing valid UUIDv7 values in a reproducible sequence. 4. `ContentId` for content-addressed objects (SHA-256 hex from P1-I06) |
| Tests required | Version and variant bits; timestamp field equals the clock's milliseconds; monotonic within a millisecond (counter); the deterministic generator reproducible across runs and OSes; type confusion rejected by mypy (a typing test file checked by mypy in CI) and at run time |
| Acceptance evidence | Test output; the mypy negative-typing check output |
| Risks / failure conditions | Clock going backwards → generator keeps monotonicity using the last timestamp and records a warning; a static check finds any direct `uuid4` or `uuid7` use outside the generator |

## P1-I08 — Currency, Money and FX rate

| Item | Content |
|---|---|
| Objective | Exact, single-currency monetary values with explicit conversion |
| Dependencies | I06; P1-D04 |
| Files / modules | `qeq/core/money.py`, `tests/unit/core/test_money.py`, `tests/property/core/test_money_props.py`, `tests/golden/cases/money/*.json` |
| Implementation steps | 1. `Currency` (code, kind `iso4217` or `digital`, precision) with a small built-in set (INR, USD and a synthetic digital asset for tests); the set is extendable as reference data later (P2). 2. `decimal_context()` per P1-D04. 3. `Money(amount, currency)`: accepts `int`, `Decimal` or decimal strings; rejects `float`, NaN, infinities, `bool`; supports `+`, `-`, negation, multiplication by a dimensionless `Decimal` or `int`, comparison within one currency; cross-currency operations raise `CurrencyMismatchError`; no `__float__`; `quantize(rounding=...)` requires a rounding mode. 4. `FxRate(base, quote, rate, source, as_of)`; `FxRate.convert(money)` is the only conversion path (base → quote, and the inverse only through an explicit `invert()`). 5. Serialization registration |
| Tests required | Rejection of each invalid input; associativity and commutativity of addition within the decimal context (property tests); `float(money)` raises `TypeError`; cross-currency raises; conversion round-trip with an explicit rounding mode; serialization round-trip and golden encodings |
| Acceptance evidence | Test and coverage output (≥ 95 % line, ≥ 90 % branch for `qeq.core.money`) |
| Risks / failure conditions | Python operators that coerce silently (`sum()` starting at `0`, `Decimal * float`) → explicit `__radd__` rules and tests; equality across currencies returns False rather than raising (documented and tested) |

## P1-I09 — Quantity, Price and the analytics float boundary

| Item | Content |
|---|---|
| Objective | Quantities and prices that carry their units and conventions; the single explicit path from Decimal to `float64` |
| Dependencies | I08 |
| Files / modules | `qeq/core/quantity.py`, `qeq/core/analytics.py`, tests under `tests/unit/core/` and `tests/property/core/` |
| Implementation steps | 1. `QuantityUnit` and `Quantity(value: Decimal, unit)`; arithmetic only within one unit. 2. `PriceConvention` and `Price(value: Decimal, currency, convention)`; no implicit multiplication of `Price` by `Quantity` into `Money` (valuation needs a contract specification; P1-I11). 3. `to_analytics_float(value: Decimal, *, purpose: str) -> float`, which raises if the value is not finite; arrays via `to_analytics_array`. 4. `Float64Array` type alias; `require_finite(array, name)` validation |
| Tests required | Unit mismatch raises; `Price * Quantity` raises `TypeError`; the boundary function is the only call site of `float()` on Decimals (static test); finite-check failures |
| Acceptance evidence | Test output; the static-check output |
| Risks / failure conditions | Precision loss for very large Decimals → documented; values beyond float range raise rather than becoming infinities |

## P1-I10 — Asset classes, contract specifications and instruments

| Item | Content |
|---|---|
| Objective | The asset-agnostic types of ARCH §8.1 needed in Phase 1 (excluding the `MarginModel` port) and the instrument value types, proven able to represent futures, FX, options and fractional digital assets |
| Dependencies | I07, I09; P1-D07, P1-D12 |
| Files / modules | `qeq/core/enums.py` (`AssetClass` and others), `qeq/assets/base.py`, `qeq/assets/instrument.py`, `tests/unit/assets/`, `tests/fixtures/specs/` (synthetic specs), `tests/unit/assets/test_multi_asset_readiness.py` |
| Implementation steps | 1. `AssetClass` with six members. 2. `ContractSpec`: quantity unit and increment, lot size, fractional flag, multiplier, price convention, tick-size rule (single tick or table), quote and settlement currency, `SettlementSpec`, `ExposureBasis`, margin-model ID, optional expiry/exercise attributes, `effective_from`/`effective_to`. 3. `SettlementSpec` and `ExposureBasis` per ARCH §8.1. 4. The three P1-D12 protocols only: `ExposureModel`, `ContractValidation`, `ShortSaleRule`. `ContractSpec` keeps a margin-model **identifier** as a reference field; the `MarginModel` interface and any implementation belong to the phase that needs margin (P5 for short and margin accounts, P11 for futures). 5. `Instrument`, `Listing`, `InstrumentIdentifier` with time-ranged validity (no resolution logic). 6. Synthetic specifications for an equity, a future, an FX pair, a European option and a fractional digital asset, used only as test fixtures |
| Tests required | Invariants: positive multiplier; positive increments; valid validity ranges; settlement currency present; a tick table that is ordered. Readiness tests: each synthetic spec constructs, serializes, round-trips and yields correctly typed `Quantity` and `Price` objects. A test that no kernel module mentions an asset-class name in its logic (static check excluding enums and module registries) |
| Acceptance evidence | Readiness test output (FR-PLAT-006); serialization goldens for each synthetic spec |
| Risks / failure conditions | Equity assumptions slipping into `ContractSpec` (e.g. "shares" as a default unit) → no defaults for units; the readiness suite fails if any synthetic class cannot be represented |

## P1-I11 — Equity and ETF asset-class modules (P1 subset)

| Item | Content |
|---|---|
| Objective | Working implementations of the P1 protocols for cash equities and ETFs |
| Dependencies | I10; P1-D12 |
| Files / modules | `qeq/assets/equity.py`, `qeq/assets/etf.py`, `tests/unit/assets/test_equity.py`, `tests/unit/assets/test_etf.py`, `tests/golden/cases/assets/*.json` |
| Implementation steps | 1. `exposure(quantity, price, fx)` = market value in base currency, via `FxRate` only. 2. `quantity_for_exposure` rounding **toward zero** to the lot and increment (PORT §8); the rounding mode is a parameter with a documented default and is recorded on the result. 3. `order_notional`. 4. `ContractValidation` (lot, tick, positive quantity). 5. `ShortSaleRule`, which reads an explicit borrow-availability input; unknown availability means not shortable (BT §6.5) |
| Tests required | Hand-computed goldens (e.g. a 1,000,000 INR exposure at price 2,345.65 INR with lot 1 gives 426 shares); a rounding-toward-zero property (resulting exposure ≤ target in absolute value); missing FX rate for a foreign-currency instrument raises |
| Acceptance evidence | Golden and property output; worked examples in the onboarding doc marked "hand-computed" |
| Risks / failure conditions | Implicit same-currency assumption → FX always required when currencies differ; ETF distributions (P5) not touched |

## P1-I12 — Market-data observation and corporate-action value types

| Item | Content |
|---|---|
| Objective | Typed records for bars, quotes and corporate actions, carrying availability metadata as data only, with no PIT logic |
| Dependencies | I10 |
| Files / modules | `qeq/data/model/market.py`, `qeq/data/model/corporate_actions.py`, `qeq/core/enums.py` (`AvailabilityClass`, `RevisionBasis`, corporate-action types), tests under `tests/unit/data/` |
| Implementation steps | 1. `BarObservation` (DATA §4.5 fields: listing ID, session date, OHLC as `Price`, volume as `Quantity`, optional turnover/VWAP/open interest, `event_time`, `available_at` (optional only when the class is `UNKNOWN`), `availability_class`, `revision`, `batch_id`). 2. `QuoteObservation`. 3. `FieldAvailability` metadata type for BT §4.1 rules (field name, kind, availability reference) — declarative only. 4. `CorporateAction` per DATA §4.8 with ratio and cash validation; no adjustment or processing |
| Tests required | OHLC consistency (V02) and positivity (V03) as **construction invariants**, with an explicit flag for instruments allowed non-positive prices; `available_at` present unless `UNKNOWN`, absent only for `UNKNOWN`; ratio validity; serialization round-trips; a static test that no method on these types compares `available_at` with anything |
| Acceptance evidence | Test output; reviewer checklist entry "no PIT logic in generic types" ticked with the static test output |
| Risks / failure conditions | Duplicating P2 validation rules here → only per-record invariants; cross-record checks (duplicates, gaps) stay in P2 |

## P1-I13 — Order, execution, position and portfolio value types

| Item | Content |
|---|---|
| Objective | Immutable records for order intent, execution reports and fills, positions, cash balances and portfolio references. No state machine, ledger or valuation |
| Dependencies | I10 |
| Files / modules | `qeq/execution/orders.py`, `qeq/accounting/positions.py`, tests under `tests/unit/execution/` and `tests/unit/accounting/` |
| Implementation steps | 1. `Side`, `OrderType`, `TimeInForce` enums. 2. `OrderIntent` (EXEC §5.1 fields relevant to intent: IDs, instrument, side, `Quantity`, type, limit/stop `Price`, TIF, decision time, reference price, mode, origin) with invariants (a limit order has a limit price; quantity > 0 and on the contract's increment). 3. `ExecutionReportRecord` and `Fill` matching the journal fields of EXEC §5.2, as data only. 4. `Position(instrument_id, quantity)` and `CashBalance(Money)` — no cost basis, valuation or P&L (P5). 5. `PortfolioRef` and `AccountRef` (account mode defaults to nothing: it must be given explicitly) |
| Tests required | Invariants per type; mode `live` cannot be constructed without an explicit argument (no default); serialization round-trips; a static test that `qeq.execution` in P1 contains no state-transition code |
| Acceptance evidence | Test output |
| Risks / failure conditions | Drifting into the OMS (P9) → limited to records; any status-transition function is out of scope |

## P1-I14 — Serialization completion and schema registry

| Item | Content |
|---|---|
| Objective | Every persisted domain type registered with a schema version, round-trip tested, exportable as JSON Schema, and hash-stable |
| Dependencies | I12, I13 |
| Files / modules | `qeq/core/serialization.py` (registry completion), `tools/export_schemas.py`, `schemas/` (generated, committed), `tests/property/test_roundtrip_all.py`, `tests/golden/cases/hashes/*.json` |
| Implementation steps | 1. Register all P1 types. 2. A generic property test: for each registered type, generated valid instances round-trip exactly. 3. JSON Schema export, committed; CI fails if the exported schemas differ from the committed ones (forcing an explicit schema-version decision). 4. Golden hashes for one canonical instance of each type. 5. Document the schema-version bump rule: any change to the encoded form bumps the version, and decoders for old versions stay |
| Tests required | As in the steps; a missing registration fails a completeness test |
| Acceptance evidence | Round-trip and golden output on both OSes; committed schemas |
| Risks / failure conditions | Hypothesis strategies generating invalid objects → strategies built from constructors only |

## P1-I15 — Persistence boundaries and in-memory adapters

| Item | Content |
|---|---|
| Objective | Stable interfaces for storing and retrieving P1 domain records, so that P2's PostgreSQL adapters plug in without engine changes |
| Dependencies | I14; P1-D06 |
| Files / modules | `qeq/core/ports.py` (`UnitOfWork`), `qeq/data/ports.py` (`InstrumentRepository`, `ContractSpecRepository`), `qeq/infra/memory/` (in-memory implementations), `tests/contracts/persistence/` (reusable suite) |
| Implementation steps | 1. Protocols with explicit semantics: `get` raises a not-found error (it never returns `None` for a required lookup), `find` returns an optional value, writes are append-or-new-revision (no overwrite, DATA D1), validity-range queries take an explicit date. 2. Unit-of-work protocol with commit and rollback. 3. In-memory adapters. 4. A contract-test suite parameterised by adapter factory, so that P2 runs the same tests against PostgreSQL |
| Tests required | The contract suite against the in-memory adapters: no overwrite of an existing revision; rollback discards; time-ranged identifier lookup; serialization of stored records |
| Acceptance evidence | Contract-suite output; a short design note listing which P2 adapters must pass the suite |
| Risks / failure conditions | Premature database design → no SQL in P1; protocols too specific to memory → reviewed against DATA §4 and ADR-0004 |

## P1-I16 — Reproducibility gates, evidence pack, onboarding and Phase 1 closeout

| Item | Content |
|---|---|
| Objective | Make Phase 1's evidence reproducible by the owner, and document how to work on QEQ |
| Dependencies | All earlier increments |
| Files / modules | `noxfile.py` (`evidence`, `repro`), `docs/onboarding/CONTRIBUTING.md`, `docs/onboarding/QUICKSTART.md` (PowerShell and bash), `docs/onboarding/ARCHITECTURE_MAP.md`, `docs/phase1/PHASE1_CLOSEOUT.md` |
| Implementation steps | 1. `evidence` session: clean-tree check; environment report (OS, Python, uv, lock hash, git commit); JUnit XML for all suites; coverage; contracts; docs check; audit; secret scan; output in `evidence/<date>-<commit>/` with a summary. 2. `repro` session: runs the golden and hash tests twice in separate processes and compares the outputs; CI compares the Windows and Linux hash files. 3. Onboarding documents, including "how to add a domain type" (validation, serialization registration, goldens, readiness check). 4. Phase 1 closeout: traceability of acceptance criteria to evidence, known limitations, and items handed to P2 |
| Tests required | The evidence session itself exercised in CI; the repro comparison |
| Acceptance evidence | An evidence pack produced by the owner on Windows; the matching CI evidence on Linux; the closeout document |
| Risks / failure conditions | Evidence that only passes in CI → the owner's local run is required for acceptance |

## Change log

| Version | Change |
|---|---|
| 0.1.2 (2026-12-19) | P1-I01 CI step states the per-pull-request trigger on both platforms (P1-05). Sequence unchanged |
| 0.1.1 (2026-12-19) | Gate timing made explicit (P1-01): P1-I01 establishes the initial CI gates, P1-I02 adds import contracts and the documentation check as mandatory gates, and later increments keep all earlier gates. `MarginModel` port removed from P1-I10; only the margin-model identifier remains in `ContractSpec` (P1-02). The increment sequence is unchanged |
| 0.1.0 (2026-12-19) | Initial proposal |
