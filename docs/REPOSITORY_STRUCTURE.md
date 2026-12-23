# QEQ — Repository Structure

| Field | Value |
|---|---|
| Status | Accepted with Phase 0 (owner, 2026-12-19). P1-I02 created the top-level packages (empty) and enforces contracts C1–C5, C7 and C9 (§4); C6 is deferred to P10 |
| Version | 0.18.0 (2026-12-22) — §3: snapshot modules (P2-I16); 0.17.0 (2026-12-22) — `qeq.data.fx` (P2-I15); 0.16.0 (2026-12-22) — Universes (P2-I14); 0.15.0 (2026-12-22) — Price adjustment (P2-I13); 0.14.0 (2026-12-22) — Point-in-time reader; §4: contract C12 (P2-I12); 0.13.0 (2026-12-22) — Corporate-action repository, fact files, statistical rules, quality report (P2-I11); 0.12.0 (2026-12-22) — `app/market_data/ingest.py`, `data/ingest/revisions.py`, `data/lineage.py`, `tests/e2e/` (P2-I10); 0.11.0 (2026-12-22) — §3: modules of P2-I09; 0.10.0 (2026-12-22) — §3: modules of P2-I08; 0.9.0 (2026-12-22) — §3: modules of P2-I07; §4: contract `C11-arrow`; 0.8.0 (2026-12-22) — §3: modules of P2-I06; 0.7.0 (2026-12-22) — §3: modules of P2-I05; 0.6.0 (2026-12-22) — §3: modules of P2-I04; 0.5.0 (2026-12-22) — §3: modules of P2-I03; 0.4.0 (2026-12-22) — P2-I01: `infra/db/`, `migrations/`, `alembic.ini`, `deploy/compose/postgres.yml`, `tests/integration/`; contract C11; 0.3.15 (2026-12-21) — P1-I16: `docs/onboarding/`, `tools/hash_report.py`, `tests/golden/hash_report.json`, `evidence/` (ignored); 0.3.14 — P1-I15: `data/ports.py`, `infra/memory/store.py`, `tests/contracts/persistence/`; 0.3.13 — P1-I14: `schemas/`, `tools/export_schemas.py`, `qeq/schema_catalog.py`, golden `hashes`; 0.3.12 — P1-I13: §3 `core/codecs.py`, `core/enums.py`, `execution/orders.py`, `accounting/positions.py`; 0.3.11 — P1-I12: §3 `data/model/`; 0.3.10 — P1-I11: §3 `assets/equity.py`, `assets/etf.py`; 0.3.9 — P1-I10: §3 `core/enums.py`, `assets/base.py`, `assets/instrument.py`; §6 `tests/fixtures/specs/`, golden `assets` cases; 0.3.8 — P1-I09: §3 `core/quantity.py`, `core/analytics.py`; §6 FLOAT-BOUNDARY; 0.3.7 — P1-I08: §3 `core/money.py`; §6 `tests/property/`, golden `money` cases; 0.3.6 — P1-I07: §3 `core/ids.py`, `core/ports.py`, `tools/`; §6 `tests/typing/`; 0.3.5 — P1-I06: §3 `core/serialization.py` contents; §6 `tests/golden/` contents; 0.3.4 — P1-I05: §3 contents of `core/time.py`, `core/calendar.py`, `core/ports.py` and `tools/`; §6 `tests/static/` and `tests/tools/`; 0.3.3 — C10 also covers the root package (`C10-root`); 0.3.2 — composition root `qeq/bootstrap.py` and contract C10 (P1-D17); 0.3.1 — P1-D15 layout additions in §3; C6 enforcement deferred to P10; C7 layering made strict and C9 (full ARCH §5.2 graph) added (§4); 0.3.0 (2026-12-19) — owner decisions recorded (OD-018; see `PHASE0_OWNER_DECISIONS.md`) |
| Related | `SYSTEM_ARCHITECTURE.md` §5, `TECH_STACK.md`, ADR-0002 |

## 1. Principles

1. **One repository** (monorepo) containing the Python package, frontend, documentation, infrastructure definitions and tests.
2. **`src/` layout** so tests always run against the installed package, never against accidental local imports.
3. **Directory = module boundary.** Each top-level package under `src/qeq/` corresponds to one module in `SYSTEM_ARCHITECTURE.md` §5; import rules are machine-checked (§4).
4. **Tests mirror source** for unit tests; cross-module tests live in dedicated folders.
5. **No generated or bulky artefacts in git** (data, run outputs, notebooks' outputs). Notebooks are committed with outputs stripped.
6. Names are lowercase, descriptive, singular for packages (`qeq.portfolio`, not `portfolios`).

## 2. Top-level layout

```text
qeq/
├── README.md
├── LICENSE                      # OD-018: repository private initially; licence chosen before it is made public
├── pyproject.toml               # package metadata, tool configuration
├── uv.lock                      # pinned dependency lock (committed)
├── alembic.ini                  # Alembic configuration, without a database URL (P2-I01)
├── noxfile.py                   # cross-platform task runner (lint, type, test, docs-check, bench)
├── .gitattributes               # line-ending normalisation
├── .gitignore
├── .pre-commit-config.yaml      # ruff, secret scan, notebook output stripping
├── .github/
│   └── workflows/               # CI: Windows + Linux matrix (TESTING_STRATEGY §11)
├── docs/                        # this documentation set
│   ├── adr/
│   ├── onboarding/              # QUICKSTART, CONTRIBUTING (incl. how to add a domain type), ARCHITECTURE_MAP (P1-I16), DATABASE (P2-I01)
│   └── ...
├── evidence/                    # evidence packs written by nox -s evidence; git-ignored, attached to PRs (P1-I16)
├── src/
│   └── qeq/                     # the Python package (§3)
├── tests/                       # (§6)
├── benchmarks/                  # pytest-benchmark suites (NFR-005, NFR-006)
├── notebooks/                   # research notebooks (outputs stripped)
│   ├── examples/
│   └── research/
├── configs/                     # versioned, non-secret configuration
│   ├── defaults/                # platform defaults (`qeq.toml`, mirrors QeqSettings defaults; P1-I04)
│   ├── venues/                  # calendar seed files with their sources (P2-I04), library_differences.json, fee schedules, lot/tick rules (reference data seeds)
│   ├── strategies/              # strategy configs referenced by experiments
│   └── risk/                    # risk-limit definitions
├── migrations/                  # Alembic migrations for PostgreSQL 17: env.py, template, versions/, checksums.json (P2-I01)
├── deploy/
│   ├── docker/                  # Dockerfiles
│   ├── compose/                 # docker-compose files (`postgres.yml` since P2-I01; full stack later)
│   └── scripts/                 # ops scripts, each in .ps1 and .sh variants
├── frontend/                    # React + TypeScript app (created in P8)
├── schemas/                     # generated JSON Schemas of every P1 persisted type, committed; checked by nox -s schema_drift (P1-I14)
└── tools/                       # dev utilities: docs consistency checker, coverage floors, static checks (check_static.py), negative typing, JSON Schema export (export_schemas.py, P1-I14), hash report (hash_report.py, P1-I16), database check (check_database.py, P2-I01) (check_negative_typing.py), schema exporters
```

Runtime data lives **outside** the repository at a configured `QEQ_DATA_ROOT` (DATA §3).

## 3. Python package layout

```text
src/qeq/
├── __init__.py
├── bootstrap.py                 # composition root and `qeq` console-script entry point (P1-D17, contract C10)
├── schema_catalog.py            # P1_SCHEMAS, build_schema_registry(), canonical and rich instances of every persisted type (P1-I14)
├── py.typed
├── core/                        # domain kernel — depends on nothing in qeq
│   ├── ids.py                   # ten typed UUIDv7 IDs, Uuid7Generator, DeterministicIdGenerator, ContentId (P1-I07)
│   ├── enums.py                 # AssetClass (P1-D07; P1-I10); AvailabilityClass, RevisionBasis, CorporateActionType (P1-I12); Side, OrderType, TimeInForce, OrderMode, OrderOrigin, AccountMode, ReportType (P1-I13)
│   ├── codecs.py                # shared envelope field layouts for Price, Quantity, Money, Currency (P1-I13)
│   ├── money.py                 # Currency (with precision), Money (exact Decimal), FxRate, Rounding, decimal_context (P1-I08; P1-D04, ADR-0020)
│   ├── quantity.py              # Quantity, QuantityUnit, Price, PriceConvention (SYSTEM_ARCHITECTURE §8.1; P1-I09)
│   ├── time.py                  # utc_instant, SessionDate, SystemClock/FixedClock/SteppingClock (P1-I05); KnowledgeTime later
│   ├── calendar.py              # ExchangeRef (MIC), CalendarRef, Calendar port (P1-I05; implementation in data, P2)
│   ├── errors.py                # QeqError hierarchy
│   ├── analytics.py             # the one Decimal→float64 boundary: to_analytics_float/_array, decimal_column_to_float64 (P2-I07), require_finite (P1-D15; P1-I09)
│   ├── serialization.py         # canonical encoding, envelope, schema registry, content hashing (P1-D15; P1-I06, ADR-0019)
│   └── ports.py                 # shared Protocols (Clock since P1-I05; RandomSource, IdGenerator since P1-I07)
├── assets/                      # asset-class domain modules (SYSTEM_ARCHITECTURE §8)
│   ├── instrument.py            # Instrument, Listing, InstrumentIdentifier with validity ranges (P1-D15; P1-I10)
│   ├── base.py                  # ContractSpec, TickTable, SettlementSpec, ExposureBasis; ExposureModel, ContractValidation, ShortSaleRule protocols (P1-D12; P1-I10). MarginModel and the other protocols arrive with their phases
│   ├── equity.py                # EquityModule: exposure, sizing (toward zero), validation, short-sale rule (P1-I11)
│   ├── etf.py                   # EtfModule: as cash equities in P1; distributions in P5 (P1-I11)
│   ├── future.py                # P11
│   ├── option.py                # P12
│   ├── fx.py                    # P11
│   └── digital.py               # P11
├── data/
│   ├── model/                   # canonical record types: market.py (BarObservation, QuoteObservation, FieldAvailability), corporate_actions.py (CorporateAction), _common.py (P1-I12; no PIT logic)
│   ├── ports.py                 # InstrumentRepository, ContractSpecRepository (P1-I15; get raises, find returns None, append-only); ListingRepository, ProviderSymbolRepository (P2-I03)
│   ├── repositories.py          # all repositories over one fact store (P2-I12)
│   ├── snapshots.py             # stored snapshots and the files in use (P2-I16)
│   ├── curated.py               # the register of curated files; verify_files (P2-I07)
│   ├── quality.py               # stored reports, rejected rows, issues (P2-I09)
│   ├── batches.py               # catalog of raw objects, batches and their events (P2-I06)
│   ├── lineage.py               # from a stored row to its raw files, mapping and rules (P2-I10)
│   ├── datasets.py              # catalog of providers, declarations, availability rules, assessments, owner decisions (P2-I05)
│   ├── facts.py                 # FactKind and FactStore: append-only facts with three times, and their rules (P2-I03)
│   ├── reference.py             # repositories of reference data over any FactStore (P2-I03)
│   ├── ports.py                 # ProviderAdapter, CuratedStore, Catalog, PitReader
│   ├── ingest/                  # availability.py: when a session's values were public (P2-I05); normalise.py: codes to listings as of the session; examine.py: a verdict on every record (P2-I09); revisions.py: what a file changes in the stored bars (P2-I10); records.py, actions.py, members.py, values.py: small files of facts in QEQ's own layouts (P2-I11, P2-I14, P2-I15)
│   ├── validate/                # rules.py: V01-V05 and rule sets; run.py: findings, threshold, report (P2-I09); statistics.py: V06-V12 (P2-I11)
│   ├── corporate_actions/       # repository.py: stored actions with history; factors.py: exact factor of one action (P2-I11); adjust.py: the three adjustment methods (P2-I13)
│   ├── calendars/               # calendar.py: VersionedCalendar, ClosingPriceRules; seeds.py: seed files and their compilation; repository.py: stored versions (P2-I04)
│   ├── pit/                     # selection.py: the one definition of "known at K" (P2-I03); bars.py: the same on whole tables (P2-I11); panel.py, reader.py: decision and execution view; view.py: facts recorded up to a moment (P2-I12); snapshot.py: the manifest of a snapshot, and readers through one (P2-I16)
│   ├── fx/                      # series.py: definitions; reader.py: fixing and rate at K, conversion, inverse and cross rates (P2-I15)
│   ├── universe/                # repository.py: definitions and members; reader.py: members at K; completeness.py: how complete a list is (P2-I14)
│   └── providers/               # base.py: ProviderAdapter; tables.py: CSV, Parquet and zip as exact text; file_bars.py: import with a declared mapping (P2-I08)
├── quant/
│   ├── registry.py              # MetricRegistry, MetricSpec
│   ├── result.py                # MetricResult, MetricStatus
│   ├── returns.py               # return construction (QUANT §5)
│   ├── conventions.py           # annualisation, rf conversion
│   ├── metrics/                 # one file per metric family
│   │   ├── returns_metrics.py
│   │   ├── risk_metrics.py
│   │   ├── drawdown.py
│   │   ├── tail.py              # VaR / CVaR
│   │   ├── relative.py          # alpha, beta, IR, TE
│   │   └── moments.py
│   └── estimators/              # covariance, correlation, shrinkage, EWMA
├── portfolio/
│   ├── methods/                 # one module per allocation method
│   ├── constraints.py
│   ├── costs.py                 # cost terms for optimisation (cost parameters passed in as data; no import of qeq.execution)
│   ├── conditioning.py          # covariance diagnostics and repair
│   ├── solver.py                # CVXPY wrapper, status mapping
│   └── result.py                # AllocationResult
├── accounting/
│   ├── ledger.py
│   ├── positions.py             # Position, CashBalance, AccountRef, PortfolioRef: records only (P1-I13); cost basis and valuation in P5
│   ├── valuation.py             # NAV
│   └── pnl.py
├── risk/
│   ├── measures.py
│   ├── exposure.py
│   ├── stress/
│   ├── limits.py
│   ├── overlays.py              # volatility targeting
│   └── pretrade.py
├── execution/
│   ├── orders.py                # OrderIntent, ExecutionReportRecord, Fill: records only (P1-I13); the status projection is P9 (EXEC §5.3)
│   ├── oms.py
│   ├── ems.py
│   ├── ports.py                 # BrokerAdapter, MarketDataAdapter
│   ├── simulation/              # fill models, cost models — shared by backtest and paper (ADR-0010)
│   ├── paper/
│   ├── live/                    # P10; disabled by default (ADR-0011)
│   ├── reconciliation.py
│   └── killswitch.py
├── backtest/
│   ├── events.py
│   ├── clock.py
│   ├── engine.py
│   ├── manifest.py
│   ├── attribution.py
│   └── vectorised/              # research fast path (BT §13) — never authoritative
├── research/
│   ├── strategy.py              # Strategy protocol
│   ├── signals/
│   ├── strategies/              # reference strategy implementations
│   ├── evaluation.py            # IC, decay, quantile analysis
│   ├── optimisation.py          # parameter search with trial logging
│   └── experiments.py
├── validation/
│   ├── regression.py
│   ├── hypothesis.py
│   ├── walkforward.py
│   ├── bootstrap.py
│   ├── montecarlo.py
│   ├── multiple_testing.py
│   └── robustness.py
├── app/                         # application services (use cases): `market_data/ingest.py`: from files to registered bars (P2-I10); `facts.py`: files of facts, `quality.py`: quality report (P2-I11); `snapshot.py`: make, open, judge and rebuild snapshots (P2-I16)
├── api/                         # FastAPI routers and schemas (P8)
├── cli/                         # Typer commands (`main.py`: `qeq --version`, `qeq config show`)
└── infra/
    ├── store/                   # `files.py`: new files that are complete or absent; `raw.py`: raw store (P2-I06); `curated.py`: Parquet files of daily bars (P2-I07)
    ├── db/                      # `engine.py`: engines and server check; `schema.py`: declared metadata, roles, schemas (P2-I01); `facts.py`: PostgreSQL store of reference facts (P2-I03)
    ├── jobs/                    # Postgres-backed job queue (P8)
    ├── secrets/                 # keyring / secret-manager adapters
    ├── memory/                  # in-memory adapters for persistence ports (P1-D15)
    ├── logging.py
    └── config.py
```

## 4. Import contracts (enforced)

The package dependency graph in `SYSTEM_ARCHITECTURE.md` §5.2 is encoded as `import-linter` contracts in `pyproject.toml` and checked in CI on Windows and Linux by the `contracts` nox session (NFR-011). Since P1-I02, every edge of that graph is enforced at top-level package level by C9 (direct imports) and by the layering in C7. The documentation checker (`tools/check_docs.py`) fails if the C7 and C9 contracts drift from the graph. The restrictions that are **not** enforced yet are listed after the table. The contracts are:

| # | Contract type | Rule |
|---|---|---|
| C1 | Independence | `qeq.core` imports no other `qeq` package |
| C2 | Forbidden | `qeq.quant` may import only `qeq.core` |
| C3 | Forbidden | No engine (`quant`, `portfolio`, `risk`, `backtest`, `research`, `validation`, `accounting`, `assets`) imports `qeq.infra`, `qeq.app`, `qeq.api` or `qeq.cli` |
| C4 | Forbidden | `qeq.api` and `qeq.cli` import only `qeq.app` and `qeq.core` (plus their own schemas) |
| C5 | Forbidden | `qeq.backtest` does not import `qeq.execution.live` or `qeq.execution.paper` |
| C6 | Forbidden (deferred to P10) | Only `qeq.execution.live` may import live broker adapter packages. Enforcement is deferred by owner decision (2026-12-20) until OD-011 names the broker SDK package(s); the import-linter contract is added with the live adapter package in P10 |
| C7 | Layers | `api/cli` → `app` → engines → `assets/accounting` → `core`. Encoded with siblings that may not import each other. Inside the engine band, the order follows SYSTEM_ARCHITECTURE §5.2 (`research`, `validation` → `backtest` → `execution`, `portfolio`, `data` → `risk` → `quant`, `accounting`), and `accounting` sits above `assets` because `accounting` → `assets` is one-way. `infra` sits beside `api` and `cli`. Layers forbid only upward imports, so a downward import that the graph does not allow (e.g. `portfolio` → `risk`) is caught by C9 |
| C9 | Forbidden (one contract per package) | Each `qeq` package directly imports only the packages that SYSTEM_ARCHITECTURE §5.2 allows it (contract ids `C9-<package>`). Indirect reach through an allowed package is permitted, as the graph lists direct dependencies |
| C10 | Forbidden | Neither the root package `qeq` (`src/qeq/__init__.py`) nor any of the 15 packages imports `qeq.bootstrap`. It is the composition root, the "process entry point" of SYSTEM_ARCHITECTURE §5.2 that wires adapters (`qeq.infra`) into the interfaces (`qeq.cli`, later `qeq.api` and the daemon). It may import any package (owner decision P1-D17). Encoded as two contracts: `C10` (the 15 packages and all their modules) and `C10-root` (the root module only, `as_packages = false`, so the contract does not also cover `qeq.bootstrap` itself) |
| C11 | Forbidden | Third-party packages stay inside the adapter that owns them (P2-D23). `C11-db`: only `qeq.infra.db` imports `sqlalchemy`, `alembic` or `psycopg`. `C11-arrow`: only `qeq.data` and `qeq.infra.store` import `pyarrow` (P2-I07). `C11-later`: nothing imports `httpx`, `requests` or `pandas` yet; an increment that adds one of them names the allowed package here. The source is all of `qeq`, so a new module is covered automatically |
| C12 | Forbidden | Engines (`quant`, `portfolio`, `accounting`, `risk`, `execution`, `backtest`, `research`, `validation`) read stored bars only through the `PitReader` port (P2-I12, ADR-0005). None imports `qeq.data.curated`, `qeq.data.repositories`, `qeq.data.model.bar_table`, `qeq.data.pit.bars`, `qeq.data.pit.reader` or `qeq.data.pit.view`. Direct imports only: the port's implementation reads the store |
| C8 | Forbidden (by convention + test) | No module outside `qeq.quant` defines a function whose name matches a registered metric ID (checked by a custom test, TESTING_STRATEGY §9) |

Third-party restrictions: `qeq.quant` may not import pandas (keeps kernels dataframe-agnostic, ADR-0003); engines may not import `requests`, `httpx`, `sqlalchemy` or broker SDKs.

**Not yet enforced mechanically (the rules stand; only their checking is pending):**

| Restriction | Status |
|---|---|
| C6 (live broker SDKs only in `qeq.execution.live`) | Deferred to P10 by owner decision, until OD-011 names the SDK package(s) |
| C8 (metric-named functions only in `qeq.quant`) | Custom test from P3 (TESTING_STRATEGY §9 item 5) |
| Broker SDKs in engines (third-party restrictions above) | With C6. The other named packages are enforced by C11 since P2-I01 |
| Sub-package rules in SYSTEM_ARCHITECTURE §5.2: `qeq.backtest` uses `qeq.execution.simulation` (not other execution sub-packages) and reads data only through the `PitReader` port | Only the package-level edge (`backtest` → `execution`, `backtest` → `data`) and C5 are enforced. The finer rules are reviewed in code review until those sub-packages exist (P2, P5) |

## 5. `qeq.core` contents rule

`qeq.core` contains only types and protocols that at least two other modules need and that have no dependencies beyond the standard library and NumPy typing. Anything else belongs to a specific module. This prevents `core` from becoming a dumping ground.

## 6. Tests layout

```text
tests/
├── unit/                        # mirrors src/qeq/<module>/ (incl. core multi-asset readiness tests with synthetic specs, P1)
├── golden/                      # hand-verified cases (QUANT §8); README.md and loader.py (P1-I06)
│   └── cases/                   # JSON case files with provenance and status (P1-D10): serialization/ (P1-I06), money/ (P1-I08)
├── property/                    # Hypothesis-based tests, mirroring src/qeq/ (core/test_money_props.py since P1-I08)
├── integration/                 # Postgres, Parquet store, provider adapters (file-based)
├── backtest_invariants/         # bias canaries, accounting identities (TESTING_STRATEGY §6)
├── regression/                  # stored baseline outputs with hashes
├── api/                         # P8
├── e2e/                         # full flows: lineage (P2-I10); ingest → backtest → report; paper trading (P9)
├── security/                    # authz matrix tests, secret-leak tests
├── static/                      # static architecture checks and their negative tests (WALL-CLOCK since P1-I05; RANDOMNESS, UUID-GEN since P1-I07; FLOAT-BOUNDARY since P1-I09)
├── typing/                      # negative typing tests: code that must fail mypy (P1-I07)
├── tools/                       # tests of tools/ (docs checker, coverage floors, static checks)
└── fixtures/                    # small synthetic datasets (generated, deterministic); specs/synthetic_specs.py: five synthetic contract specs (P1-I10)
```

## 7. Naming conventions

| Item | Convention | Example |
|---|---|---|
| Packages/modules | `snake_case`, singular | `qeq.portfolio.methods.risk_parity` |
| Classes | `PascalCase` nouns | `MetricResult`, `OrderStateMachine` |
| Functions | `snake_case` verbs | `compute_drawdowns`, `resolve_snapshot` |
| Metric IDs | `snake_case` with version | `sharpe_ratio@1` |
| Database tables | `snake_case`, singular | `instrument`, `ledger_entry` |
| Config keys | `snake_case`, dotted paths | `execution.live.enabled` |
| Environment variables | `QEQ_` prefix, upper case | `QEQ_DATA_ROOT` |
| Branches | `phase-<n>/<topic>` | `phase-2/calendar-store` |
| ADR files | `NNNN-kebab-title.md` | `0005-bitemporal-point-in-time-data.md` |

## 8. Branching and versioning

- Trunk-based: `main` is always releasable; short-lived feature branches; squash merges with conventional-commit messages.
- Semantic versioning of the `qeq` package from P1 (`0.y.z` until R1 is accepted).
- Each phase completion is tagged (`phase-2-complete`) after owner sign-off.
- Metric definitions are versioned independently of the package (QUANT §9).

## 9. Change log

| Version | Change |
|---|---|
| 0.18.0 (2026-12-22) | §3: snapshot modules (P2-I16) |
| 0.17.0 (2026-12-22) | `qeq.data.fx` (P2-I15) |
| 0.16.0 (2026-12-22) | Universes (P2-I14) |
| 0.15.0 (2026-12-22) | Price adjustment (P2-I13) |
| 0.14.0 (2026-12-22) | Point-in-time reader; §4: contract C12 (P2-I12) |
| 0.13.0 (2026-12-22) | Corporate-action repository, fact files, statistical rules, quality report (P2-I11) |
| 0.12.0 (2026-12-22) | `app/market_data/ingest.py`, `data/ingest/revisions.py`, `data/lineage.py`, `tests/e2e/` (P2-I10) |
| 0.11.0 (2026-12-22) | §3: modules of P2-I09 |
| 0.10.0 (2026-12-22) | §3: modules of P2-I08 |
| 0.9.0 (2026-12-22) | §3: modules of P2-I07; §4: contract `C11-arrow` |
| 0.8.0 (2026-12-22) | §3: modules of P2-I06 |
| 0.7.0 (2026-12-22) | §3: modules of P2-I05 |
| 0.6.0 (2026-12-22) | §3: modules of P2-I04 |
| 0.5.0 (2026-12-22) | §3: modules of P2-I03 |
| 0.4.0 (2026-12-22) | P2-I01: §2 and §3 as listed above; §4: new contract C11 (`C11-db`, `C11-later`). No existing contract changed |
| 0.3.15 (2026-12-21) | P1-I16: adds `docs/onboarding/`, `tools/hash_report.py` with its committed baseline `tests/golden/hash_report.json`, and the ignored `evidence/` output folder. No contract changed |
| 0.3.14 (2026-12-21) | P1-I15: adds `data/ports.py`, `infra/memory/store.py` and the reusable persistence contract suite `tests/contracts/persistence/`. No contract changed |
| 0.3.13 (2026-12-21) | P1-I14: adds `schemas/`, `tools/export_schemas.py` and `qeq/schema_catalog.py` (a top-level module that imports the registering packages; no package imports it); golden `hashes` area. No contract changed |
| 0.3.12 (2026-12-21) | P1-I13: §3 describes `core/codecs.py`, the new enums, `execution/orders.py` (records only; the planned state machine is P9) and `accounting/positions.py`. No contract changed |
| 0.3.11 (2026-12-21) | P1-I12: §3 describes `data/model/`. No contract changed |
| 0.3.10 (2026-12-21) | P1-I11: §3 describes `assets/equity.py` and `assets/etf.py`. No contract changed |
| 0.3.9 (2026-12-21) | P1-I10: §3 describes `core/enums.py` and the two `assets` modules (the protocol split of P1-D12); §6 adds `tests/fixtures/specs/` and the golden `assets` area. No contract changed |
| 0.3.8 (2026-12-21) | P1-I09: §3 describes `core/quantity.py` and `core/analytics.py`; §6 notes rule FLOAT-BOUNDARY. No contract changed |
| 0.3.7 (2026-12-21) | P1-I08: §3 describes `core/money.py`; §6 adds `tests/property/core/` and the golden `money` area. No contract changed |
| 0.3.6 (2026-12-21) | P1-I07: §3 describes `core/ids.py`, the new ports and `tools/check_negative_typing.py`; §6 adds `tests/typing/`. No contract changed |
| 0.3.5 (2026-12-20) | P1-I06: §3 describes `core/serialization.py`; §6 describes `tests/golden/` (README, loader, JSON cases, P1-D10). No contract changed |
| 0.3.4 (2026-12-20) | P1-I05: §3 lists the contents of `core/time.py`, `core/calendar.py` and `core/ports.py`, and `tools/check_static.py`; §6 adds `tests/static/` and `tests/tools/` (PHASE1_TEST_STRATEGY §2). No contract changed |
| 0.3.3 (2026-12-20) | §4: C10 extended to the root package `qeq` (contract `C10-root`), after independent review of P1-I04. The meaning of C1–C9 is unchanged |
| 0.3.2 (2026-12-20) | §3: `bootstrap.py` (composition root), `cli/main.py`; `configs/defaults/qeq.toml` noted; §4: contract C10 (owner decision P1-D17). No existing contract changed |
| 0.3.1 (2026-12-20) | §3: P1-D15 additions (`core/analytics.py`, `core/serialization.py`, `assets/instrument.py`, `infra/memory/`), approved by the owner. §4: by owner decision, C6 enforcement is deferred to P10 because OD-011 has not named the broker SDK package(s); the rule itself is unchanged. After independent review of P1-I02: C7 is encoded with no sibling imports, following the ARCH §5.2 order; C9 enforces every edge of SYSTEM_ARCHITECTURE §5.2 per package; and the rules not yet enforced are listed explicitly |
| 0.3.0 (2026-12-19) | LICENSE note reflects OD-018 (private initially) |
| 0.2.0 (2026-12-19) | `qeq.core.quantity` added; `qeq.core.money` and `qeq.assets.base` contents extended for asset-agnostic types; readiness tests noted |
| 0.1.0 (2026-12-18) | Initial draft |
