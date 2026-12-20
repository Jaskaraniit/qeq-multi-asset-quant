# QEQ — Phase 1 Implementation Plan

| Field | Value |
|---|---|
| Status | **P1-I01 to P1-I05 merged; P1-I06 authorised** (owner, 2026-12-20). No later increment may start without its own authorisation (§9) |
| Version | 0.1.9 (2026-12-20) — P1-I06 authorisation recorded; 0.1.8 — §6 workflow names the implementer by role; 0.1.7 — P1-I05 authorisation recorded; 0.1.6 — P1-I04 authorisation recorded; 0.1.5 — P1-I03 authorisation recorded; 0.1.4 — P1-I02 authorisation recorded; 0.1.3 — P1-I01 authorisation recorded |
| Phase | P1 — Engineering foundation and asset-agnostic domain kernel |
| Inputs | Phase 0 documentation v0.3.5 (accepted 2026-12-19); the owner's Phase 1 brief (2026-12-19) |
| Companion documents | [Task breakdown](PHASE1_TASK_BREAKDOWN.md) · [Acceptance criteria](PHASE1_ACCEPTANCE_CRITERIA.md) · [Test strategy](PHASE1_TEST_STRATEGY.md) · [Architecture decisions](PHASE1_ARCHITECTURE_DECISIONS.md) |

## 1. Objective

Build the engineering foundation and the **asset-agnostic domain kernel** that every later phase depends on. At the end of Phase 1, QEQ has:
- a reproducible Python 3.13 project that builds and tests identically on Windows (PowerShell) and Linux;
- enforced module boundaries;
- typed, validated domain types with explicit invariants;
- canonical serialization;
- persistence *boundaries* (interfaces only);
- a test infrastructure that later phases extend rather than replace.

Phase 1 delivers **no** market-data ingestion, analytics engine, optimiser, backtester, risk engine or execution behaviour. Those belong to P2–P10 (§3.2).

## 2. Relationship to the accepted Phase 0 roadmap

`DEVELOPMENT_ROADMAP.md` §3 (P1) lists the repository, toolchain, CI, configuration, logging, `qeq.core`, the `qeq.assets` base protocol, equity/ETF modules, multi-asset readiness tests and the docs checker. The owner's Phase 1 brief **adds** value types for market-data observations, orders and executions, portfolios and positions, corporate actions, serialization/schema versioning and persistence boundaries.

These additions are planned here as **data types, invariants and interfaces only**. The behaviour that uses them stays in its original phase: ingestion (P2), ledger and simulation (P5), order state machine (P9). Amending ROADMAP P1 to match is decision **P1-D01** (`PHASE1_ARCHITECTURE_DECISIONS.md`).

## 3. Scope

### 3.1 In scope (mapped to the brief)

| # | Brief item | Planned content | Increment(s) |
|---|---|---|---|
| 1 | Repository and project structure | `src/` layout per REPO §2–§3; skeleton packages for every module; `.gitattributes`; pre-commit | P1-I01, P1-I02 |
| 2 | Python 3.13 and uv | `uv` project, committed lockfile, `requires-python = "==3.13.*"`, wheel-availability report for every dependency on Windows and Linux (OD-001 follow-up) | P1-I01 |
| 3 | Packaging, configuration, environment | `pyproject.toml` (Hatchling build backend, P1-D14); typed layered settings (defaults → file → environment, `QEQ_` prefix); resolved-configuration hash; secrets excluded from configuration | P1-I01, P1-I04 |
| 4 | Logging, structured errors, observability foundations | `QeqError` hierarchy with stable codes; structlog JSON logging; correlation IDs via context variables; redaction; no metrics backend yet | P1-I03 |
| 5 | Deterministic identifiers and time | Typed IDs; injected `IdGenerator` port (UUIDv7, P1-D03) with a deterministic test generator; content hashes; UTC-only instants; `SessionDate`; `Clock` port with fixed and system clocks | P1-I05, P1-I07 |
| 6 | Decimal monetary/accounting primitives | `Currency` (with precision), `Money`, `FxRate`; explicit decimal policy (P1-D04); no float input; no cross-currency arithmetic | P1-I08 |
| 7 | Float analytics primitives | Typed `float64` array aliases; finiteness validation; the **only** Decimal→float boundary (`to_analytics_float`), which is explicit and logged in debug mode | P1-I09 |
| 8 | Asset-agnostic domain types | Instrument, `AssetClass`, `Currency`, exchange/calendar references, market-data observation types, order/execution value types, portfolio/position value types, corporate-action records, `ContractSpec` (with a margin-model identifier field only), `SettlementSpec`, `ExposureBasis`, `Quantity`, `Price` | P1-I05, P1-I08 to P1-I13 |
| 9 | Validation and invariants | Construction-time validation; invariants documented per type and tested by property tests; typed `DomainValidationError` with field paths | All domain increments |
| 10 | Serialization and schema versioning | Canonical JSON encoding, versioned envelope, schema registry, JSON Schema export, hash-stability golden tests | P1-I06, P1-I14 |
| 11 | Database abstraction and persistence boundaries | Repository and unit-of-work protocols; in-memory adapters; a reusable adapter contract-test suite. **No** PostgreSQL schema, migrations or Parquet store (P2, P1-D06) | P1-I15 |
| 12 | Testing infrastructure | pytest, Hypothesis profiles, golden-case format, fixtures (fixed clock, deterministic IDs), no-network guard, coverage gates | P1-I01, P1-I06, all |
| 13 | CI quality gates and reproducibility | GitHub Actions Windows + Linux matrix; lint, type, contracts, docs check, tests, secret scan, dependency audit, lockfile check, cross-OS hash comparison; evidence-pack command | P1-I01, P1-I02, P1-I16 |
| 14 | Documentation and onboarding | `README`, contributor guide, PowerShell and bash quick-start, architecture map, how to add a domain type | P1-I16 (incrementally from P1-I01) |

### 3.2 Explicitly out of scope

- Market-data ingestion, provider adapters, validation rules V01–V12, the Parquet store, PostgreSQL schema and migrations, snapshots and the `PitReader` (P2).
- Point-in-time *logic*: types may carry `event_time`, `available_at` and `availability_class` as data, but nothing in the kernel filters or orders by knowledge time (P2).
- Metric registry and any financial metric (P3); estimators; optimisers (P4).
- Ledger postings, valuation, NAV, P&L, fill and cost models, the event loop (P5).
- Risk measures and limits (P6); research and validation (P7); API, jobs and UI (P8).
- The order state machine, execution journal, broker adapters, paper and live trading (P9–P10).
- Futures, FX, option and digital-asset **modules** (P11–P12). Only synthetic specifications are used, to test that the core types can represent them.
- The `MarginModel` port and any margin calculation (P5 for short and margin accounts, P11 for futures).
- Broker, market-data-provider and execution adapters of any kind. The only adapters in Phase 1 are the in-memory **persistence** adapters of P1-I15.

## 4. Engineering standards (binding for every increment)

| Standard | How it is enforced |
|---|---|
| Python 3.13 | `requires-python`; CI matrix; wheel report |
| Strong typing, explicit contracts | `mypy --strict` on the whole package (P1-D13); `Protocol` ports; `py.typed` |
| Domain/infrastructure separation | Import contracts C1–C7 (REPO §4), with C8 prepared; domain modules import no I/O libraries |
| No implicit currency or Money↔float conversion | `Money` rejects `float`; no `__float__`; cross-currency operations raise; the single explicit boundary function; property tests |
| No silent substitution of missing or invalid values | Required fields have no defaults; `None` only where a field is explicitly optional and documented; validation errors, never coercion; tests for each rejection |
| Determinism | Injected `Clock` and `IdGenerator`; no wall-clock or randomness in domain code; Hypothesis derandomised in CI; golden hashes |
| No embedded look-ahead/PIT assumptions | Observation types hold times as data only; a review checklist item for each data type |
| No asset-class assumptions in the kernel | Asset-specific values live in `ContractSpec` or in asset-class modules; readiness tests with synthetic future, FX, option and fractional digital-asset specs |
| No microservices | Single package; no network service in P1 |
| Independence | All code written fresh for QEQ; no code, files or artefacts copied from any other project (OD-019); dependency licences recorded |

## 5. Module map for Phase 1

Paths follow `REPOSITORY_STRUCTURE.md` §3. Additions to that layout are marked **(new)** and are covered by P1-D15.

| Module | Phase 1 content |
|---|---|
| `qeq.core.errors` | `QeqError` hierarchy, error codes |
| `qeq.core.time` | UTC instant validation, `SessionDate`, `Clock`, `FixedClock`, `SystemClock` |
| `qeq.core.calendar` | `ExchangeRef` (MIC), `CalendarRef`, `Calendar` port (no implementation) |
| `qeq.core.ids` | Typed IDs, `IdGenerator` port, UUIDv7 generator, deterministic generator |
| `qeq.core.money` | `Currency`, `Money`, `FxRate`, decimal policy |
| `qeq.core.quantity` | `Quantity`, `QuantityUnit`, `Price`, `PriceConvention` |
| `qeq.core.analytics` **(new)** | `Float64Array` aliases, finiteness checks, `to_analytics_float` |
| `qeq.core.serialization` **(new)** | Canonical JSON, envelope, schema registry, content hashing |
| `qeq.core.ports` | `Clock`, `IdGenerator`, `UnitOfWork` protocols |
| `qeq.core.enums` | `AssetClass`, `Side`, `OrderType`, `TimeInForce`, `AvailabilityClass`, `RevisionBasis` |
| `qeq.assets.base` | P1-D12 protocols (`ExposureModel`, `ContractValidation`, `ShortSaleRule`), `ContractSpec` (margin-model identifier as a reference field only), `SettlementSpec`, `ExposureBasis` |
| `qeq.assets.instrument` **(new)** | `Instrument`, `Listing`, `InstrumentIdentifier` value types |
| `qeq.assets.equity`, `qeq.assets.etf` | P1-subset modules |
| `qeq.data.model` | `BarObservation`, `QuoteObservation`, `FieldAvailability`, `CorporateAction` value types |
| `qeq.data.ports` | `InstrumentRepository` and other repository protocols |
| `qeq.execution.orders` | `OrderIntent`, `ExecutionReportRecord`, `Fill` value types (no state machine) |
| `qeq.accounting.positions` | `Position`, `CashBalance`, `PortfolioRef` value types (no valuation or ledger) |
| `qeq.infra.config`, `qeq.infra.logging` | Settings loader, logging setup |
| `qeq.infra.memory` **(new)** | In-memory repository and unit-of-work adapters |
| `qeq.cli` | Skeleton (`qeq --version`, `qeq config show` with secrets redacted) |
| `tools/` | Documentation consistency checker |

## 6. Delivery approach

- **Increments.** Sixteen small increments (`PHASE1_TASK_BREAKDOWN.md`). Each is one pull request (or a short series), independently reviewable, with its own evidence.
- **CI platforms.** Windows and Linux CI run on **every pull request**, each executing all mandatory quality gates introduced so far. CI budget constraints do **not** permit moving Windows to nightly runs. If the budget makes this impractical, work stops and a revised policy goes to the owner for explicit approval before any CI change (P1-D09).
- **Quality gates.** P1-I01 establishes the initial CI gates, P1-I02 adds import contracts and the documentation check, and every later increment keeps all gates introduced before it (`PHASE1_ACCEPTANCE_CRITERIA.md` §2.1).
- **Order.** Foundations first (I01–I04), then kernel primitives (I05–I09), then domain types (I10–I13), then serialization completion, persistence boundaries and closeout (I14–I16).
- **Per-increment workflow:**
  1. The owner authorises the increment.
  2. The implementer implements it on a branch `phase-1/<increment>`.
  3. The implementer runs the checks in its own environment and reports exactly what ran.
  4. The owner runs the evidence command in PowerShell on Windows and keeps the output.
  5. The independent reviewer reviews the change and the evidence.
  6. The owner accepts it, or requests changes.
- No increment is reported as passing on the basis of tests that were not run, and the implementer never accepts its own increment.
- **Specification changes.** If an increment exposes a defect in a Phase 0 specification, work stops on that point and a change is proposed through the change process (`README.md` §5). Specifications are not edited silently.

## 7. Schedule (indicative)

Phase 1 is sized M in the roadmap. With 16 increments of roughly 1–3 days of part-time work each, an indicative duration is 4–7 weeks. Owner review turnaround dominates the elapsed time.

## 8. Principal risks

| Risk | Effect | Mitigation |
|---|---|---|
| A dependency lacks Python 3.13 wheels on Windows | Blocks the toolchain | Wheel report in P1-I01, before any other work; OD-001 re-decision path |
| Windows tooling friction (paths, line endings, secret-scanner binary, time-zone data) | CI or local failures | Windows CI from P1-I01; `tzdata` dependency (P1-D05); `.gitattributes`; documented PowerShell commands |
| Over-abstraction of the kernel | Slower later phases | Types limited to those named in the brief; REPO §5 rule; reviewer checklist |
| Scope creep into P2/P5/P9 behaviour | Phase never closes; untested behaviour | §3.2 out-of-scope list; acceptance criterion AC-P1-14 |
| Decimal and serialization edge cases (exponents, signed zero, very large values) | Hash instability, reconciliation errors later | Explicit decimal policy (P1-D04); property and golden tests |
| CI cost on a private repository (Windows minutes) | Budget pressure | P1-D09: Windows and Linux run every mandatory gate on every pull request; budget pressure does not permit a nightly-only Windows job. If the policy becomes impractical, stop and ask the owner to approve a revised policy before changing CI. The owner's Windows evidence run stays required for every increment acceptance |

## 9. Authorisation required before implementation

Implementation may begin only after the owner explicitly:
1. **authorises Phase 1** (or at least increment P1-I01);
2. **approves the decisions marked "required before P1-I01"** in `PHASE1_ARCHITECTURE_DECISIONS.md` (P1-D01, P1-D09, P1-D13, P1-D14);
3. confirms the **repository** to use (the owner's private repository, OD-018) and how changes are delivered (pull requests, or patches the owner applies).

Decisions needed for later increments can be approved before those increments start.

**First increment after authorisation: P1-I01 — Repository bootstrap, toolchain and CI skeleton.**

## Change log

| Version | Change |
|---|---|
| 0.1.9 (2026-12-20) | Status: P1-I05 merged, P1-I06 authorised. Plan content unchanged |
| 0.1.8 (2026-12-20) | Per-increment workflow: the implementer is named by role instead of by tool name, at the owner's request. No step changed |
| 0.1.7 (2026-12-20) | Status: P1-I04 merged, P1-I05 authorised. Plan content unchanged |
| 0.1.6 (2026-12-20) | Status: P1-I03 merged, P1-I04 authorised. Plan content unchanged |
| 0.1.5 (2026-12-20) | Status: P1-I02 merged, P1-I03 authorised. Plan content unchanged |
| 0.1.4 (2026-12-20) | Status: P1-I01 merged, P1-I02 authorised, P1-D15 approved. Plan content unchanged |
| 0.1.3 (2026-12-20) | Status: authorised for P1-I01 only; decisions P1-D01, P1-D09, P1-D13, P1-D14 approved (P1-D14 conditional). Plan content unchanged |
| 0.1.2 (2026-12-19) | §6 and §8 aligned with P1-D09: Windows and Linux CI on every pull request; no budget-driven nightly fallback without owner approval (P1-05) |
| 0.1.1 (2026-12-19) | Gate timing added to §6 (P1-01); `MarginModel` port removed from scope and module map, margin-model identifier kept (P1-02); adapters other than in-memory persistence adapters listed as out of scope (P1-03); Hatchling named as build backend (P1-04) |
| 0.1.0 (2026-12-19) | Initial proposal |
