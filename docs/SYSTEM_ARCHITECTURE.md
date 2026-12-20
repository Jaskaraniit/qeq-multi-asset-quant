# QEQ — System Architecture

| Field | Value |
|---|---|
| Status | Accepted with Phase 0 (owner, 2026-12-19) — specification only, nothing implemented |
| Version | 0.2.0 (2026-12-19) — revised after independent review (finding 9; see `PHASE0_REVIEW_RESPONSE.md`) |
| Related | `TECH_STACK.md`, `REPOSITORY_STRUCTURE.md`, ADR-0002, ADR-0003, ADR-0013, ADR-0017 |

## 1. Purpose

This document defines QEQ's structural decomposition: layers, modules, their responsibilities and allowed dependencies, the asset-class extension mechanism, the main data flows, cross-cutting concerns and deployment views.

## 2. Architectural drivers

Ranked; when two drivers conflict, the higher one wins.

1. **Financial and mathematical correctness** — one definition per concept; explicit time semantics.
2. **Safety of real-money operations** — fail closed; no bypass of risk checks; auditable.
3. **Reproducibility** — immutable data snapshots, pinned code and configuration.
4. **Extensibility across asset classes and markets** — new asset classes and venues are additions, not rewrites.
5. **Operability by one person** — few moving parts; local-first; cheap to run.
6. **Performance** — adequate for daily-frequency research at the scale in `PRD.md` §9; optimised only where measured.

## 3. Architectural style

**Modular monolith with ports and adapters** (ADR-0002).

- One Python codebase and one deployable package (`qeq`), split into modules with enforced import contracts.
- Business logic (engines) depends on **ports** (Python `Protocol` interfaces) for anything external: data storage, brokers, data providers, clocks, job queues. **Adapters** implement the ports in `qeq.infra` or in provider-specific packages.
- The same code runs as different **processes** (CLI, API server, job worker, trading daemon), configured at start-up. Processes are a deployment choice, not a module boundary.
- Microservices are explicitly rejected for now: they add network failure modes, distributed transactions and deployment overhead with no benefit at QEQ's scale. The evolution path (§12) shows which boundaries could later become services if a measured need appears.

## 4. Layers

```mermaid
flowchart TB
    subgraph L1["1 · Presentation"]
        UI["Web UI (React + TypeScript) — P8"]
        CLI["CLI (Typer) — P1"]
        NB["Jupyter notebooks — P1"]
    end
    subgraph L2["2 · API"]
        API["qeq.api — REST + WebSocket (FastAPI) — P8"]
    end
    subgraph L3["3 · Application services"]
        APP["qeq.app — use cases, transactions, authorisation, job submission"]
    end
    subgraph L4["4–7 · Engines (pure domain logic)"]
        QUANT["4 · qeq.quant"]
        PORT["5 · qeq.portfolio"]
        BT["6 · qeq.backtest"]
        RISK["7 · qeq.risk"]
        RES["qeq.research"]
        VAL["qeq.validation"]
    end
    subgraph L5["8–9 · Infrastructure-facing modules"]
        DATA["8 · qeq.data"]
        EXEC["9 · qeq.execution"]
        ACCT["qeq.accounting"]
    end
    subgraph K["Kernel"]
        CORE["qeq.core"]
        ASSETS["qeq.assets"]
    end
    subgraph INF["Adapters"]
        INFRA["qeq.infra — Postgres, Parquet/DuckDB, job queue, secrets, logging"]
        PROV["provider / broker adapters"]
    end
    UI --> API
    CLI --> APP
    NB --> APP
    API --> APP
    APP --> QUANT & PORT & BT & RISK & RES & VAL & DATA & EXEC
    L4 --> K
    L5 --> K
    INFRA -. implements ports of .-> DATA & EXEC & APP
    PROV -. implements ports of .-> DATA & EXEC
```

| # | Layer | Module(s) | Responsibility | Must not |
|---|---|---|---|---|
| 1 | Presentation | `frontend/`, `qeq.cli`, notebooks | Interaction, visualisation, input capture | Contain financial logic; compute metrics |
| 2 | API | `qeq.api` | HTTP/WebSocket transport, request validation, serialisation, authentication | Contain business rules; touch the database directly |
| 3 | Application services | `qeq.app` | Orchestrate use cases, define transaction boundaries, enforce authorisation, submit jobs, assemble run manifests | Implement formulas; know about HTTP |
| 4 | Quantitative calculation engine | `qeq.quant` | Metric registry, return construction, statistical primitives, covariance/correlation estimators | Perform I/O; depend on any other engine |
| 5 | Portfolio engine | `qeq.portfolio` | Allocation methods, constraints, optimisation, failure handling | Perform I/O; simulate trading |
| 6 | Backtesting engine | `qeq.backtest` | Event-driven simulation, timing, bias controls, run outputs | Re-implement metrics, accounting or fill models |
| 7 | Risk engine | `qeq.risk` | Risk measures, exposures, stress tests, limits, pre-trade checks | Send orders; re-implement metrics |
| 8 | Data infrastructure | `qeq.data` | Ingestion, normalisation, validation, PIT access, corporate actions, calendars | Contain strategy logic |
| 9 | Execution infrastructure | `qeq.execution` | OMS, EMS, broker adapters (via ports), fill/cost simulation, paper/live, reconciliation | Bypass pre-trade risk checks |

Supporting modules: `qeq.core` (domain kernel), `qeq.assets` (asset-class domain modules), `qeq.accounting` (ledger shared by backtest and trading), `qeq.research` (strategies, signals, experiments), `qeq.validation` (statistical validation), `qeq.infra` (adapters).

**Presentation strategy.** Research in R1 is done through the CLI and notebooks, which call `qeq.app` in-process; this gives full functionality before any web stack exists. The web UI (P8) is a client of the API only.

## 5. Modules and dependency rules

### 5.1 Module catalogue

| Module | Owns | Key concepts | Spec |
|---|---|---|---|
| `qeq.core` | Identifiers, enums, `Money`, `Currency`, time types, `Calendar` port, error hierarchy, `Clock` port | `InstrumentId`, `AssetClass`, `SessionDate`, `KnowledgeTime` | REPO §5 |
| `qeq.assets` | Per-asset-class behaviour behind one interface | `AssetClassModule`, contract specs, settlement, multipliers | §8 |
| `qeq.data` | Market/reference data lifecycle | `Dataset`, `Snapshot`, `PitReader`, `ProviderAdapter` port | DATA |
| `qeq.quant` | Every metric and estimator definition | `MetricRegistry`, `MetricResult`, `ReturnSeries` | QUANT |
| `qeq.portfolio` | Target-weight construction | `AllocationMethod`, `ConstraintSet`, `AllocationResult` | PORT |
| `qeq.accounting` | Positions, cash, ledger, NAV, P&L | `Ledger`, `LedgerEntry`, `PositionBook` | BT §8 |
| `qeq.risk` | Risk measurement and control | `RiskReport`, `Limit`, `Breach`, `PreTradeCheck` | RISK |
| `qeq.execution` | Orders and executions | `Order`, `OrderStateMachine`, `FillModel`, `CostModel`, `BrokerAdapter` port | EXEC |
| `qeq.backtest` | Historical simulation | `Simulation`, `EventQueue`, `RunManifest` | BT |
| `qeq.research` | Strategies and experiments | `Strategy`, `Signal`, `Experiment`, `Trial` | RV |
| `qeq.validation` | Statistical inference on results | `WalkForward`, `Bootstrap`, `DeflatedSharpe` | RV |
| `qeq.app` | Use cases | `RunBacktest`, `IngestBatch`, `SubmitOrder` | §3 |
| `qeq.api` | Transport | routers, schemas | §6 |
| `qeq.cli` | Command line | commands | §4 |
| `qeq.infra` | Adapters | repositories, Parquet store, job queue, secret store | TECH |

### 5.2 Allowed dependencies

An arrow means "may import". Anything not shown is forbidden and is checked in CI (`REPOSITORY_STRUCTURE.md` §4).

```mermaid
flowchart LR
    core["core"]
    assets["assets"] --> core
    quant["quant"] --> core
    accounting["accounting"] --> core & assets
    data["data"] --> core & assets
    portfolio["portfolio"] --> core & quant
    risk["risk"] --> core & assets & quant & accounting
    execution["execution"] --> core & assets & accounting & risk
    backtest["backtest"] --> core & assets & data & quant & portfolio & risk & accounting & execution
    research["research"] --> core & data & quant & portfolio & backtest
    validation["validation"] --> core & quant & backtest
    app["app"] --> core & assets & data & quant & portfolio & risk & accounting & execution & backtest & research & validation
    api["api"] --> app & core
    cli["cli"] --> app & core
    infra["infra"] --> core & data & execution & app
```

Rules that matter most:

- `qeq.quant` depends only on `qeq.core` and numerical libraries. It is the **only** place metrics and estimators are defined (ADR-0007).
- `qeq.backtest` imports `qeq.execution.simulation` (fill/cost models) and `qeq.accounting` rather than having its own; paper trading uses the same ones (ADR-0010).
- `qeq.backtest` reads data only through the `PitReader` port, which enforces knowledge-time cut-offs (ADR-0005).
- Engines never import `qeq.infra`. `qeq.app` (or the process entry point) wires adapters into ports.
- `qeq.execution` imports `qeq.risk` so that pre-trade checks are structurally on the order path.

### 5.3 Engine purity

Engines (`quant`, `portfolio`, `risk`, `backtest`, `validation`, and the computation parts of `research`) are deterministic functions of their inputs, configuration and an explicit random seed. They do not read the wall clock (a `Clock` port is injected), environment variables or files.

## 6. API layer (P8)

- **Style:** resource-oriented REST under `/api/v1`, JSON bodies validated by Pydantic models; long-running operations return `202 Accepted` with a job resource (`/api/v1/jobs/{id}`).
- **WebSocket:** `/api/v1/stream` with topic subscriptions (`jobs.<id>`, `orders`, `positions`, `risk.breaches`, `marketdata.<instrument>`); server → client only in P8, with client → server commands limited to subscribe/unsubscribe. Order entry is never accepted over WebSocket; it uses authenticated REST with idempotency keys.
- **Versioning:** breaking changes create `/api/v2`; the OpenAPI schema is generated and committed, and the frontend's TypeScript client is generated from it.
- **Errors:** RFC 9457 problem-details JSON with a stable `type` URI per error class and a correlation ID.
- **Idempotency:** every mutating endpoint accepts an `Idempotency-Key` header; order submission requires it.

## 7. Background processing (P8)

- Long-running work (ingestion batches, backtests, experiment sweeps, report generation) runs in **worker processes** fed by a **PostgreSQL-backed job queue** (ADR-0013).
- Job states: `queued → running → succeeded | failed | cancelled`; retries with exponential back-off only for jobs declared idempotent; each job has a timeout and heartbeat.
- Experiment sweeps fan out into child jobs; parallelism inside one backtest is not used (determinism first), parallelism across backtests is.
- Before P8, the CLI runs the same job functions synchronously in-process; the job layer adds scheduling, not new logic.
- Redis is not used until a measured requirement exists (ADR-0013 lists triggers).

## 8. Asset-class architecture

Asset classes differ in identity, pricing, settlement, accounting, margin and risk. QEQ handles this with **one generic pipeline and one asset-class module per class** behind a common interface, so engines never branch on asset class with ad-hoc `if` statements.

```mermaid
classDiagram
    class AssetClassModule {
        <<interface>>
        +asset_class: AssetClass
        +contract_spec(instrument) ContractSpec
        +notional(position, price, fx) Money
        +market_value(position, price, fx) Money
        +cash_settlement(fill) list~LedgerEntry~
        +lifecycle_events(instrument, date) list~Event~
        +margin_model() MarginModel
        +risk_factors(instrument) list~RiskFactor~
        +validate_order(order, spec) list~Violation~
    }
    AssetClassModule <|.. EquityModule
    AssetClassModule <|.. EtfModule
    AssetClassModule <|.. FutureModule
    AssetClassModule <|.. OptionModule
    AssetClassModule <|.. FxModule
    AssetClassModule <|.. DigitalAssetModule
```

| Concern | Equities / ETFs | Futures | Options | FX | Digital assets |
|---|---|---|---|---|---|
| Identity | Share class, ISIN, listing | Root + expiry month | Underlying + expiry + strike + right + style | Currency pair | Asset + venue (venue-specific assets) |
| Calendar | Exchange sessions | Exchange sessions, often extended hours | Exchange sessions | 24×5, roll at 17:00 New York | 24×7 |
| Price → value | qty × price | qty × price × multiplier (variation margin daily) | qty × premium × multiplier | notional in base/quote | qty × price (fractional quantities) |
| Cash flows | Dividends; settlement T+1 (both India and US at time of writing — stored as data, not code) | Daily variation margin; final settlement | Premium; exercise/assignment | Swap points / rollover | Funding (perpetuals), fees in asset |
| Corporate actions / lifecycle | Splits, bonuses, dividends, rights, mergers, delisting | Expiry, roll | Expiry, exercise, underlying corporate-action adjustments | Value-date roll | Forks, airdrops, redenominations (manual) |
| Short selling | Borrow availability and fee; venue restrictions | Symmetric | Writing requires margin | Symmetric | Venue-dependent |
| Margin | Reg-T style / broker-specific | Exchange margin (e.g. SPAN-type) + broker add-ons | Premium + risk-based margin for writers | Leverage limits | Venue margin rules |
| Risk factors | Price, FX | Price, basis, roll | Underlying, implied vol, rates, time | FX rate | Price, venue risk |
| Accounting | Position at average/lot cost | Position + realised daily variation | Premium paid/received, expiry outcome | Two-currency balances | Units may be fractional to 10⁻⁸ or finer |

Settlement cycles, tick sizes, lot sizes, fee schedules, price bands and short-sale rules are **versioned reference data with effective dates** (DATA §4.2), never constants in code.

### 8.1 Asset-agnostic core financial types

Core types are defined once in `qeq.core` and `qeq.assets.base`. None assumes shares, a price × quantity valuation, a single currency, or immediate settlement. Equity behaviour is one implementation of these interfaces, not the template for them.

| Type | Definition | Why it is not equity-specific |
|---|---|---|
| `Currency` | ISO 4217 code or digital-asset code, with its own decimal precision (e.g. 2 for INR/USD, 8 or 18 for digital assets) | Digital assets and fee-in-asset cases need more than 2 decimals |
| `Money` | `Decimal` amount + `Currency`; arithmetic only within one currency; conversion only through an explicit `FxRate` with source and time | Multi-currency portfolios; settlement currency may differ from quote currency |
| `FxRate` | Base/quote pair, rate, fixing source and time | FX instruments and conversions share one type |
| `Quantity` | `Decimal` + `QuantityUnit` (`shares`, `units`, `contracts`, `base_currency`, `face_amount`, `asset_units`) + minimum increment from `ContractSpec` | Contracts, FX notional, bond face and fractional coins are all quantities |
| `Price` | `Decimal` + quote currency + `PriceConvention` (`per_unit`, `index_points`, `percent_of_par`, `quote_per_base`, `premium_per_underlying_unit`) | Valuation needs the convention, not only the number |
| `ContractSpec` | Quantity unit and increment, lot size, fractional flag, multiplier, price convention, tick table, quote currency, settlement currency, `SettlementSpec`, `ExposureBasis`, margin model ID, expiry/exercise attributes; versioned with effective dates (DATA §4.3) | Carries every class-specific parameter as data |
| `SettlementSpec` | Type (`cash`, `physical`, `daily_variation_margin`), cycle (T+n, from dated reference data), settlement currency | Equities settle on a trade-date cycle, futures settle daily, options at expiry or exercise, spot FX on a value date |
| `ExposureBasis` | `market_value`, `notional`, `delta_adjusted_notional`, `base_notional`, `market_value_with_accrued` | Weights, limits and risk use the module's exposure, not quantity × price |
| `MarginModel` (port) | `initial(positions, market) -> Money`, `maintenance(...) -> Money`, with a source flag (`model` or `broker`) | Futures, short equity, written options and leveraged digital assets all need margin |

Asset-class module interface used by engines (extends the diagram above):

| Method | Used by |
|---|---|
| `exposure(position, market) -> Money` | Portfolio weights, risk exposures, limits |
| `quantity_for_exposure(exposure, market, spec) -> Quantity` | Order generation (PORT §8) |
| `order_notional(order, market) -> Money` | Pre-trade checks (RISK §11) |
| `carrying_basis()` and `settlement_entries(fill) -> list[LedgerEntry]` | Ledger (BT §8.1) |
| `valuation_entries(position, market) -> list[LedgerEntry]` | Variation margin, accrued interest, funding |
| `lifecycle_events(instrument, date)` | Corporate actions, expiries, rolls, exercise |
| `short_sale_rule(instrument, date)` | Borrow requirement (equities, ETFs) or symmetric (futures, FX) |
| `margin_model()`, `risk_factors(instrument)` | Margin monitoring, stress tests |

**Review of existing specifications for equity-specific assumptions (2026-12-19).**
- *Fixed:* PORT §8 sizing used $q = wN/(P m X)$ for every class; it now delegates to `quantity_for_exposure`.
- *Fixed:* BT §8.1 booked every position "at cost"; carrying basis now comes from the module.
- *Fixed:* EXEC §5.1 left quantity and price units unspecified, and order notional implicit; both are now defined.
- *Fixed:* RISK §11 and PORT §5.2 treated short selling as borrow-based for all classes; both now use `short_sale_rule`.
- *Already generic:* return construction from NAV (QUANT §5), exposure definitions (RISK §3–§4), fee schedules and trading rules as dated data (DATA §4.2), and currency precision (DATA §4.2).

**Staging is unchanged.** P1 implements only the core types and the equity/ETF modules. To prove the types are not equity-specific, P1 adds *multi-asset readiness tests*. These use synthetic `ContractSpec` fixtures for a future, an FX pair, an option and a fractional digital asset to check that `Money`, `Quantity`, `Price`, `ExposureBasis` and the ledger posting interfaces can represent them. The futures, FX, digital-asset and options modules themselves remain in P11 and P12.


## 9. Key data flows

### 9.1 Ingestion

```mermaid
flowchart LR
    SRC["Provider / file"] -->|ProviderAdapter| RAW["Raw landing zone<br/>(immutable, checksummed)"]
    RAW --> NORM["Normalise to canonical schema"]
    NORM --> VALID["Validate & record issues"]
    VALID -->|pass / pass-with-warnings| CUR["Curated store<br/>(bitemporal, append-only)"]
    VALID -->|reject| QUAR["Quarantine + issue report"]
    CUR --> SNAP["Snapshot manifest"]
    VALID --> CAT[("Catalog: batches, issues, lineage")]
```

### 9.2 Research and backtest

```mermaid
sequenceDiagram
    participant U as Researcher (CLI/notebook)
    participant A as qeq.app
    participant D as qeq.data (PitReader)
    participant B as qeq.backtest
    participant S as Strategy (qeq.research)
    participant P as qeq.portfolio
    participant R as qeq.risk
    participant X as qeq.execution.simulation
    participant L as qeq.accounting
    participant Q as qeq.quant
    U->>A: run_backtest(strategy_version, config, snapshot_id)
    A->>A: build RunManifest (code SHA, lock hash, snapshot, config hash, seed)
    A->>B: simulate(manifest)
    loop each decision time t
        B->>D: read(as_of = t)
        B->>S: on_decision(view_as_of_t)
        S->>P: target weights
        P-->>S: AllocationResult
        S-->>B: target portfolio
        B->>R: check(target, limits)
        B->>X: orders → fills at t' > t
        X-->>L: fills, costs
    end
    B->>Q: compute metrics(NAV series, benchmark)
    B-->>A: RunResult
    A-->>U: results + manifest id
```

### 9.3 Paper / live trading (P9–P10)

```mermaid
flowchart LR
    MD["Market data adapter"] --> STRAT["Strategy runtime"]
    STRAT --> TGT["Target portfolio"] --> GEN["Order generation"]
    GEN --> PRE["Pre-trade risk checks"]
    PRE -->|reject| AUD[("Audit log")]
    PRE -->|approve| OMS["OMS state machine"]
    OMS -->|manual mode| TICKET["Human approval"] --> OMS
    OMS --> ADP{"Broker adapter"}
    ADP -->|paper| PAPER["Paper broker<br/>(shared fill models)"]
    ADP -->|live, gated| LIVE["Live broker API"]
    PAPER & LIVE --> RPT["Execution reports"] --> OMS
    OMS --> LEDGER["Ledger"]
    LEDGER --> RECON["Reconciliation"]
    ADP --> RECON
    OMS --> AUD
```

## 10. Cross-cutting concerns

| Concern | Decision |
|---|---|
| Time | All persisted timestamps UTC (`timestamptz`); venue-local time only for session logic; every market-data fact carries `event_time` and `available_at` (DATA §5) |
| Money and quantities | `Money(amount: Decimal, currency)`, `Quantity`, `Price` and `ContractSpec` as in §8.1; no arithmetic across currencies without an explicit FX conversion at a stated rate and time (ADR-0008, ADR-0017) |
| Numeric types | Ledger and orders: `Decimal`; analytics: `float64` (ADR-0008) |
| Configuration | Typed configuration objects (Pydantic settings), layered: defaults → file → environment; every run stores its fully resolved configuration and its hash |
| Errors | Typed exception hierarchy rooted at `QeqError`; engines raise, application services translate; no bare `except` |
| Logging | Structured JSON logs; correlation IDs per job, run and order; no secrets or full account numbers |
| Randomness | Every stochastic routine takes an explicit `numpy.random.Generator`; seeds recorded in manifests |
| Determinism | Stable sorting; ordered dictionaries; no reliance on hash-set iteration order; explicit event-ordering rules (BT §3.3) |
| Units | Quantities carry the instrument's unit convention (shares, contracts, coins, currency units, face amount) via `ContractSpec` (§8.1) |

## 11. Deployment views

| View | Phase | Processes | Infrastructure |
|---|---|---|---|
| Local research | P1–P7 | CLI / notebook (in-process) | Python env (uv), PostgreSQL (native install or one Docker container), local Parquet store |
| Local platform | P8–P9 | API server, 1–N workers, trading daemon (paper) | + Docker Compose for Postgres; frontend dev server or static build served by API |
| Live pilot | P10 | as above, trading daemon in live mode on a dedicated always-on host | Host choice OD-012; UPS/network resilience considered |
| Hosted | P13 | Containers for API, workers, trading daemon | Cloud provider OD-012; managed Postgres; object storage for Parquet |

The trading daemon is a separate process from the API so that a UI or API crash cannot interrupt order lifecycle handling, and so that it can run on a host with stricter controls.

## 12. Evolution path

Boundaries are drawn so these extractions are possible later **only if measured need appears**:

1. **Workers → horizontally scaled worker pool** (already process-separated).
2. **Trading daemon → isolated service** with its own database role and network policy (likely in P13).
3. **Market-data fan-out → dedicated service** with a message broker (Redis Streams or similar) if live subscriptions exceed what Postgres `LISTEN/NOTIFY` handles.
4. **Time-series store → dedicated TSDB** (e.g. TimescaleDB extension or ClickHouse) if intraday/tick volumes outgrow Parquet + DuckDB (DATA §12).

## 13. Change log

| Version | Change |
|---|---|
| 0.2.0 (2026-12-19) | §8.1 added: asset-agnostic core financial types, extended asset-class module interface, review of equity-specific assumptions, and multi-asset readiness tests in P1 without moving asset-class phases. §10 updated |
| 0.1.0 (2026-12-18) | Initial draft |
