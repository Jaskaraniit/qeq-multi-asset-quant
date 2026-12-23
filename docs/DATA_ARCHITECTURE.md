# QEQ — Data Architecture

| Field | Value |
|---|---|
| Status | Accepted with Phase 0 (owner, 2026-12-19) — specification only, nothing implemented |
| Version | 0.17.0 (2026-12-22) — §5.4: snapshots (P2-I16); 0.16.0 (2026-12-22) — §10: FX fixings and rate series as implemented (P2-I15); 0.15.0 (2026-12-22) — §4.4: kinds of universes, members as listings, completeness and where it comes from (P2-I14, P2-D18); 0.14.0 (2026-12-22) — §8: named methods with exact factors, base day, refusals (P2-I13, P2-D17); 0.13.0 (2026-12-22) — §5.1: decision view with its seven reasons, execution view (P2-I12, P2-D06, P2-D19); 0.12.0 (2026-12-22) — §4.8: ratio as shares after to before, file layout, when a corporate action became public; §7: rules V06 to V12 in detail (P2-I11, P2-D04, P2-D16); 0.11.0 (2026-12-22) — §5.1, §5.3: when each kind of correction counts, vintage order, withdrawals; §6.1: transactions of a run; §7: V04 refuses unfinished sessions (P2-I10, P2-D06); 0.10.0 (2026-12-22) — §7: rule scope, rejection threshold, rules N01 and N02, accounting (P2-I09, P2-D16); 0.9.0 (2026-12-22) — §6.2: adapters decode, transport is separate; exact numbers, declared columns (P2-I08, P2-D14, P2-D23); 0.8.0 (2026-12-22) — §3, §4.5: exact decimal columns, status, cause and recorded_at, logical hash, partition by dataset (P2-I07, P2-D03, P2-D05, P2-D09); 0.7.0 (2026-12-22) — §3, §6.1, §6.4: content-checked raw files, batch identity and states, quarantine as a state (P2-I06, P2-D09); 0.6.0 (2026-12-22) — §5.2.1: one availability rule per dataset (P2-I05, P2-D12); 0.5.0 (2026-12-22) — §4.2, §9: sessions with phases, trade date, effective-dated rules without fallback, closing-price rules, knowledge of calendars (P2-I04, P2-D13); 0.4.0 (2026-12-22) — §4.8, §5.1, §8: three separate times; visibility uses `available_at` for every kind of fact; corporate-action schema version 2 (P2-I02, P2-D04); 0.3.2 (2026-12-22) — §5.2.3 follows the owner's decision P2-D15; 0.3.1 (2026-12-22) — §8 wording corrected; 0.3.0 (2026-12-19) — owner decisions recorded (OD-029; see `PHASE0_OWNER_DECISIONS.md`) |
| Related | ADR-0004, ADR-0005, ADR-0009, ADR-0014, `TECH_STACK.md` §3.4 |

## 1. Scope

Covers market and reference data (module A), plus the persisted shape of portfolio, trading and research entities. Specifies storage tiers, the canonical model, point-in-time semantics, ingestion, validation, corporate actions, calendars, FX/rates, provenance and sizing.

## 2. Principles

| # | Principle | Consequence |
|---|---|---|
| D1 | **Never overwrite history.** | Corrections create new revisions; deletes are logical (`superseded_at`). |
| D2 | **Store raw, derive adjusted.** | Unadjusted prices and corporate actions are stored; adjusted series are computed on read, as-of a knowledge time (ADR-0009). |
| D3 | **Two clocks for every fact.** | Valid/event time and knowledge time are both recorded (ADR-0005). |
| D4 | **Internal identity, external identifiers.** | Instruments have stable internal IDs; tickers/ISINs/venue symbols are time-ranged attributes (ADR-0014). |
| D5 | **Validate, don't repair silently.** | Validation records issues; any repair is an explicit, logged transformation producing a new revision. |
| D6 | **Provenance is mandatory.** | Every record traces to a batch, provider and raw file checksum. |
| D7 | **Snapshots make runs reproducible.** | Runs reference immutable snapshot IDs, never "latest". |
| D8 | **Reference rules are data.** | Calendars, fees, tick/lot sizes, settlement cycles, price bands are versioned rows with effective dates. |

## 3. Storage architecture

```mermaid
flowchart TB
    subgraph FS["QEQ_DATA_ROOT (filesystem / object storage)"]
        RAW["raw/ — provider files exactly as received<br/>(immutable, SHA-256 checksummed)"]
        STG["staging/ — normalised, pre-validation (transient)"]
        CUR["curated/ — validated canonical Parquet<br/>(append-only revisions)"]
        DER["derived/ — adjusted series, continuous futures, features<br/>(reproducible from curated + code version)"]
        RUNS["runs/ — backtest/experiment outputs by run_id"]
        QUAR["quarantine/ — rejected batches"]
    end
    subgraph PG["PostgreSQL"]
        REF["Reference: instruments, listings, identifiers,<br/>calendars, corporate actions, fee schedules"]
        CAT["Catalog: providers, batches, files, snapshots, quality issues"]
        RES["Research: strategies, versions, experiments, runs"]
        TRD["Trading (P9+): accounts, orders, executions, ledger, audit"]
    end
    RAW --> STG --> CUR --> DER
    STG -.-> QUAR
    CAT --- RAW & CUR & DER & RUNS
```

| Tier | Mutability | Retention | Notes |
|---|---|---|---|
| raw | Immutable | Indefinite (subject to provider licence) | Allows full re-normalisation if code changes |
| staging | Transient | Deleted after batch commit | Never read by engines |
| curated | Append-only | Indefinite | Source for all PIT reads |
| derived | Rebuildable | Cache; may be deleted | Keyed by (inputs snapshot, code version, parameters) |
| runs | Immutable per run | Policy OD-016 | Referenced from `backtest_run` |
| quarantine | Batch state in the catalog (§6.1); the bytes stay in `raw/` | 1 year | For investigation |

**Parquet partitioning (curated bars):** `curated/bar_daily/<dataset_id>/venue=<mic>/year=<yyyy>/part-<batch_id>-<n>.parquet`. The dataset comes first because a row's identity belongs to a dataset (P2-D05); `<n>` makes a name that was never used before. Files are written once; new revisions are new files in the same partition. Partition-level manifests list the files belonging to each snapshot.

**Write ordering (consistency between files and catalog):** (1) write the Parquet file to `staging/`, flush it and read it back; (2) rename it into place under a new name; (3) register the file and its checksum in the catalog inside a transaction. A file not registered in the catalog is invisible to readers. A command can remove it after 24 h; nothing is removed by itself (P2-D09).

## 4. Canonical data model

### 4.1 Entity overview

```mermaid
erDiagram
    CURRENCY ||--o{ INSTRUMENT : "denominates"
    EXCHANGE ||--o{ LISTING : "hosts"
    EXCHANGE ||--o{ SESSION_SCHEDULE : "defines"
    TRADING_CALENDAR ||--o{ SESSION_SCHEDULE : "contains"
    INSTRUMENT ||--o{ LISTING : "listed as"
    INSTRUMENT ||--o{ INSTRUMENT_IDENTIFIER : "known by"
    INSTRUMENT ||--o{ CORPORATE_ACTION : "subject to"
    INSTRUMENT ||--o| EQUITY_DETAIL : "extends"
    INSTRUMENT ||--o| FUTURE_CONTRACT : "extends"
    INSTRUMENT ||--o| OPTION_CONTRACT : "extends"
    FUTURE_SERIES ||--o{ FUTURE_CONTRACT : "groups"
    INSTRUMENT ||--o{ OPTION_CONTRACT : "underlies"
    LISTING ||--o{ BAR_DAILY : "priced by"
    UNIVERSE ||--o{ UNIVERSE_MEMBERSHIP : "has"
    INSTRUMENT ||--o{ UNIVERSE_MEMBERSHIP : "member of"
    INGEST_BATCH ||--o{ BAR_DAILY : "produced"
    INGEST_BATCH ||--o{ DATA_QUALITY_ISSUE : "raised"
    DATASET_SNAPSHOT ||--o{ SNAPSHOT_FILE : "pins"
    STRATEGY ||--o{ STRATEGY_VERSION : "versions"
    STRATEGY_VERSION ||--o{ BACKTEST_RUN : "evaluated by"
    EXPERIMENT ||--o{ BACKTEST_RUN : "contains"
    DATASET_SNAPSHOT ||--o{ BACKTEST_RUN : "inputs"
    ACCOUNT ||--o{ PORTFOLIO : "holds"
    PORTFOLIO ||--o{ ORDER : "generates"
    ORDER ||--o{ ORDER_EVENT : "transitions"
    ORDER ||--o{ EXECUTION : "filled by"
    EXECUTION ||--o{ LEDGER_ENTRY : "posts"
    ACCOUNT ||--o{ LEDGER_ENTRY : "records"
```

Full column definitions are produced as Alembic migrations in the phase that introduces each table; the attributes below are the binding minimum.

### 4.2 Reference data

| Entity | Key attributes | Temporal handling |
|---|---|---|
| `currency` | ISO 4217 code (or digital-asset code with `is_digital`), minor units, display precision | Static; additions only |
| `exchange` | MIC (ISO 10383), name, country, timezone (IANA), `calendar_id` | `valid_from/valid_to` |
| `trading_calendar` | calendar_id, version, venue, covered days, time zone database, documentation status of each year, cited documents, hash of the seed file | Written once per version (§9) |
| `session` | calendar_id, session_date (the venue's trade date), calendar version, kind (closed, regular, half-day, special), named phases with UTC instants, source, status | Three times (§5.1); a version stores only the days it changes |
| `closing_price_rule` | venue, scope (all, members or non-members of a trading group), method, source | Effective range + three times |
| `trading_group_member` | listing, trading group, member or not | Effective range + three times |
| `fee_schedule` | venue/broker, asset class, fee components (rate, basis, min/max, applies-to side), tax components | `effective_from/effective_to` + `recorded_at` |
| `trading_rule` | venue, asset class/instrument, tick-size table, lot size, price-band/circuit rules, short-sale rules, settlement cycle | `effective_from/effective_to` + `recorded_at` |

India-specific example: equity transaction costs comprise brokerage plus statutory/levy components (e.g. securities transaction tax, exchange transaction charges, regulator fees, stamp duty, GST on charges). QEQ stores each as a separate fee component with its own basis and effective dates rather than a single blended rate, because components change independently and apply to different sides.

### 4.3 Instruments and identifiers (ADR-0014)

| Entity | Key attributes |
|---|---|
| `instrument` | `instrument_id` (UUIDv7, internal, never reused), `asset_class`, `quote_currency`, `issuer_id` (nullable), `name`, `status` (active/delisted/expired/matured), `first_seen`, `last_seen` |
| `listing` | `listing_id`, `instrument_id`, `exchange_mic`, `venue_symbol`, `trading_currency`, `is_primary`, `valid_from/valid_to` |
| `instrument_identifier` | `instrument_id`, `scheme` (ISIN, FIGI, CUSIP, ticker@MIC, provider-specific), `value`, `valid_from/valid_to`, `source_batch_id` |
| `contract_spec` | Asset-agnostic contract specification, versioned with `effective_from/effective_to` + `recorded_at` (SYSTEM_ARCHITECTURE §8.1): quantity unit and minimum increment, lot size, fractional flag, multiplier, price quote convention, tick-size table, quote currency, settlement currency, settlement type and cycle, exposure basis, margin model ID, expiry/exercise attributes where applicable |
| `equity_detail` | share class, sector/industry classification (scheme + code, time-ranged), shares outstanding, float shares (time series, PIT) |
| `etf_detail` | underlying index, expense ratio (time-ranged), replication method |

Symbol resolution is always **as-of a date**: `resolve(scheme, value, as_of)` → `instrument_id`. Ticker reuse (a delisted company's ticker later assigned to another company) is handled because identifiers are time-ranged.

### 4.4 Universes

A `universe` is defined in versions (P2-I14, P2-D18). There are three kinds:

| Kind | Members on a day |
|---|---|
| `imported` | A list with dates, `universe_member(universe_id, listing_id, valid_from, valid_to)`, from a file in the layout `qeq-members/1`. Start and end each have their own time of public knowledge |
| `traded` | Every listing with volume in that session. Before the values of the session are public the question is an error, not an empty list |
| `top_turnover` | The $n$ listings with the largest sum of close × volume over the last $m$ sessions whose values were public at $K$. Exact decimals; equal values are ordered by listing ID; one currency only |

Members are listings, because prices belong to a venue. Backtests select them as of each decision time, including listings that disappear later (BT §5).

Every read returns the **completeness** of the list for each venue and year, `complete`, `unknown` or `incomplete`, with the reason. The worst value counts. It is never assumed:

- **Rules over bars:** `complete` if the archive holds a file that is declared complete for every session of the year, and every record of these files has a listing. A missing file, a record without a listing, or a provider that leaves out delisted companies gives `incomplete`. No declared file at all gives `unknown`.
- **Imported lists:** `complete` only with a record that names its evidence. A list that claims the whole market is `incomplete` if a stored listing that lived in that year is no member, whatever was recorded.

### 4.5 Market data

`bar_daily` (Parquet, curated):

| Column | Type | Meaning |
|---|---|---|
| `listing_id` | string | Venue-specific listing |
| `session_date` | date | Exchange-local trading date |
| `currency` | string | Trading currency of the prices |
| `open, high, low, close` | decimal128(38, 9) | **Unadjusted** prices in trading currency. Null only in a withdrawn row |
| `volume` | decimal128(38, 9) | Units traded (shares) |
| `turnover` | decimal128(38, 9) nullable | Traded value in trading currency |
| `vwap` | decimal128(38, 9) nullable | If provided |
| `event_time` | timestamp UTC | Bar end (session close) |
| `available_at` | timestamp UTC | Knowledge time (§5.2) |
| `availability_class` | int8 | 0 O, 1 P, 2 M, 3 U (§5.2.1) |
| `availability_rule` | string nullable | Name and version of the rule, for class M |
| `recorded_at` | timestamp UTC | When QEQ stored the row. Audit only |
| `revision` | int32 | 0 for first version, increments on correction |
| `status` | int8 | 0 active, 1 withdrawn |
| `cause` | int8 | Why the revision exists: 0 first, 1 provider correction, 2 mapping correction, 3 manual correction, 4 withdrawal |
| `batch_id` | string | Provenance |
| `quality_flags` | int32 bitmask | Validation flags (§7) |

This is schema version 1 of `bar_daily` (P2-I07, P2-D03). A value with more than nine decimals is refused, never rounded. The **logical hash** of rows is SHA-256 over their canonical JSON (ADR-0019) in key order, each followed by a newline, without `batch_id` and `recorded_at`. It is the same on every platform and for every split into files. `open_interest` comes with futures (P11).

**Field-level availability.** `available_at` is the time the *whole record* becomes visible to decision views. Execution models use **per-field** availability (e.g. the open is executable at the open, the high, low, volume and VWAP only at the close). These rules are declared per dataset in its metadata and specified in BT §4.1. They are dataset metadata, not per-row columns, except for `OBSERVED` live data, where QEQ stores receipt times per field.

Intraday bars (`bar_intraday`, P11) add `bar_start`, `bar_end`, `interval`. Quotes and trades (`quote_tick`, `trade_tick`) are introduced only when a strategy or execution model needs them (OD-005).

### 4.6 Futures (P11)

- `future_series`: root symbol, venue, underlying (instrument or index), multiplier, tick size/value, settlement type (cash/physical), listing cycle, last-trade-date rule, first-notice-date rule.
- `future_contract`: `instrument_id`, `series_id`, `contract_month`, `last_trade_date`, `first_notice_date`, `final_settlement_date`.
- **Continuous series are derived datasets** (`derived/continuous/…`) defined by `(series, roll_rule, adjustment_method)`:
  - Roll rules: fixed calendar offset before last trade date / first notice; volume crossover; open-interest crossover (each evaluated with PIT data only).
  - Adjustment: none (raw stitched), difference (back-adjust by price gaps), ratio (back-adjust by price ratios).
  - Continuous series are for **signals and research only**. P&L is always computed on actual held contracts, with rolls simulated as trades (BT §9).

### 4.7 Options (P12)

`option_contract`: `instrument_id`, `underlying_instrument_id`, `expiry` (date + time + timezone), `strike`, `right` (call/put), `exercise_style` (European/American), `settlement` (cash/physical), `multiplier`, `adjustment_history` (strike/multiplier changes from underlying corporate actions, time-ranged). Option prices/quotes are stored like bars or quotes keyed by option `listing_id`; implied volatility and Greeks are **derived** (computed in `qeq.quant`), never ingested as authoritative unless tagged as provider-calculated.

### 4.8 Corporate actions

`corporate_action`: `ca_id`, `instrument_id`, `type` (cash_dividend, stock_dividend, split, reverse_split, bonus, rights, spin_off, merger_cash, merger_stock, symbol_change, delisting, special_dividend, return_of_capital), `announcement_date`, `ex_date`, `record_date`, `pay_date`, `ratio_numerator/denominator`, `cash_amount`, `cash_currency`, `new_instrument_id` (spin-offs/mergers), `withholding_tax_rate` (nullable), `recorded_at`, `batch_id`, `revision`. Schema version 2 (P2-I02) adds `available_at`, `availability_class`, `availability_rule`, `cancelled` and `cash_basis` (whether a cash amount refers to shares before or after a split with the same ex-date). Version 1 records decode with availability `UNKNOWN`. Processing is specified in §8.

A ratio says how many shares there are **after** the action for how many **before** it. A split of one share into two is 2:1, and so is a bonus of one new share for each share held, although exchanges announce that bonus as 1:1. A split, bonus or stock dividend that adds no shares is refused.

Actions come from files in the layout `qeq-actions/1` (P2-I11). The file's own `reference` identifies the action, so a later file can change or cancel it. When a revision became public: the end of its announcement day; without one, the close of the session before the ex-date; for a change, the end of the day in `changed_on`, or without it the receipt. If QEQ received the file earlier than that, the receipt counts, class `OBSERVED`. The same action from two datasets is refused, because it would be applied twice.

### 4.9 Portfolio and trading entities (P5 for simulated, P9 for real)

| Entity | Notes |
|---|---|
| `account` | Broker or simulated account; base currency; mode (`backtest`, `paper`, `live`); live flag defaults to false |
| `portfolio` | Logical book within an account; strategy linkage |
| `target_portfolio` | Versioned target weights/quantities with `AllocationResult` diagnostics |
| `order` | See EXEC §5; client order ID (idempotency), parent order ID |
| `order_event` | Every state transition with timestamps and reason |
| `execution` | Fill: qty, price, venue, fees breakdown, broker execution ID |
| `ledger_entry` | Double-entry postings (BT §8); `Decimal` amounts |
| `position_snapshot` | End-of-session positions for reconciliation and reporting |
| `cash_balance` | Per currency, per account, derived from ledger; snapshot for reconciliation |

### 4.10 Research entities

`strategy`, `strategy_version` (immutable code reference + parameter schema), `experiment`, `trial`, `backtest_run` (with `run_manifest` JSON), `performance_record` (metric results keyed by run, metric ID@version, window), `signal_snapshot` (Parquet, per run or per research dataset). Specified in RV §6 and BT §11.

## 5. Point-in-time semantics and versioning (ADR-0005)

### 5.1 Bitemporal model

Every fact carries:

- **Valid / event time** — when the fact is true in the world (`session_date`/`event_time`, `valid_from/valid_to`, `ex_date`).
- **Public knowledge** — when anyone could first have known it: `available_at`, with its class and, when modelled, the rule that set it. This applies to market data, reference data, corporate actions and corrections alike (P2-D04).
- **QEQ's record** — when QEQ stored it: `recorded_at`, set only by QEQ's clock. It is for audit and **never** decides what a decision may see: a split of 2015 that is loaded in 2026 was public in 2015.

The start and the end of a validity range become known at different times, so each is its own revision with its own `available_at`.

A **PIT read** at knowledge time $K$ returns, for each key, the row with the highest `available_at` $\le K$; among equal times the highest `revision` (§5.3).

```sql
-- illustrative (DuckDB over curated Parquet)
SELECT * EXCLUDE (rn) FROM (
  SELECT *, row_number() OVER (PARTITION BY listing_id, session_date
                               ORDER BY available_at DESC, revision DESC) AS rn
  FROM bars_daily
  WHERE available_at <= :K AND session_date BETWEEN :start AND :end
) WHERE rn = 1;
```

#### 5.1.1 Decision view

`PitReader` (P2-I12) is the only way from stored bars to research code. Every question names its `as_of`; there is no default and no "latest". It answers with a panel of listings and days. The days are those on which a venue of the listings had a session, as far as was known at $K$. Every cell holds a bar or exactly one reason (P2-D19):

| Reason | Meaning |
|---|---|
| `NOT_A_SESSION` | The venue had no session, as known at $K$ |
| `NOT_LISTED` | The listing did not exist on that day, as known at $K$. An end that is announced later is not visible |
| `NOT_YET_AVAILABLE` | The dataset's rule puts the values of that session after $K$ |
| `NO_OBSERVATION` | They should have been public by $K$, and there are none |
| `REJECTED` | As before, and a file had a row that was refused |
| `WITHDRAWN` | The provider stopped serving the bar |
| `UNKNOWN_AVAILABILITY` | The rule gives no time for that session |

Only the calendar, the dataset's rule and facts visible at $K$ decide a reason, so it never tells whether a value exists that is not public yet. Values and reasons are given out together. A weekday whose status was not public at $K$ is an error, not a holiday; a decision asks for days up to $K$.

#### 5.1.2 Execution view

Fill models read single fields through a separate view (BT §4.1): the open from the open of the session, every other field from its close. An earlier read raises `LookAheadError`. The view uses the newest vintage, because a trade took place at the price that was right, not at the one first reported.

### 5.2 Availability time and its basis

Every market-data record carries `available_at` **and** an `availability_class` saying how that time was established. Every batch also carries a `revision_basis` saying whether later corrections can be told apart from original values. QEQ never presents a modelled time as an observed one.

#### 5.2.1 Availability classes

| Class (code) | Meaning | How `available_at` is set | Typical source |
|---|---|---|---|
| `OBSERVED` (O) | QEQ itself recorded the arrival of the record, **contemporaneously** with its event: receipt within the dataset's contemporaneity window after `event_time`, default one session for daily data | QEQ receipt timestamp (clock-synchronised host). This is an upper bound on true availability, so it is conservative | Live and daily capture from P9 onwards; scheduled end-of-day downloads that run each day |
| `PROVIDER_REPORTED` (P) | The provider supplies a per-record publication or first-availability timestamp, or vintages, with documented methodology | Provider timestamp plus configured transmission latency | Vintage / "as first reported" datasets |
| `MODELLED` (M) | No record-level evidence; time assigned by a documented rule from the event time | Rule, e.g. $\text{session close (UTC)} + \Delta_{\text{venue,dataset}}$ (default $\Delta$ = 30 min for daily bars); corporate actions: `announcement_date` end of day, or `ex_date − 1 session` if the announcement date is unknown | Historical backfills |
| `UNKNOWN` (U) | No defensible basis: ambiguous event-time semantics (unknown time zone or bar labelling), or no rule the owner accepts (e.g. fundamentals without filing dates) | `NULL` | Undocumented provider files |

**Rule per dataset (P2-D12).** Every dataset names its own versioned availability rule, whose terms have effective ranges. A session's values count as available at the latest of: 30 minutes after the close; the provider's documented publication time; the end of its documented same-day correction window. Without a documented time it is the open of the next session. The 30 minutes above are only a lower bound.

Rules:
- Historical data downloaded today is **never** `OBSERVED`: today's receipt time says nothing about past availability. Such data is `MODELLED`, `PROVIDER_REPORTED` or `UNKNOWN`, and its receipt time is kept only in `ingested_at`.
- Provider timestamps without documented methodology are downgraded to `MODELLED` (the rule is then "provider timestamp as given"), with warning `PROVIDER_TIME_UNDOCUMENTED`.
- A provider correction ingested contemporaneously is `OBSERVED` for that revision, even if the original revision was `MODELLED`.

#### 5.2.2 Revision basis

| Basis | Meaning |
|---|---|
| `VINTAGED` | All revisions are available with their own availability times |
| `FIRST_RELEASE` | Values are as originally published; later corrections are absent or arrive later as separate revisions |
| `LATEST_ONLY` | Only current values are available; history silently reflects later corrections (restated history) |
| `UNKNOWN` | Treated as `LATEST_ONLY` |

#### 5.2.3 Eligibility for authoritative historical results

This applies to data read through **decision views** (what strategies and allocation see). Each dataset declares a **revision-risk category** in its metadata. Low risk: exchange daily OHLCV, exchange calendars, official FX fixings, risk-free rate series. High risk: fundamentals, index constituents, sector classifications, shares outstanding and free float, corporate-action announcement dates. The categorisation was **provisionally accepted** by the owner (OD-029, 2026-12-19). It is a starting classification, not a guarantee about any source. Before **authoritative use** (owner decision P2-D15, 2026-12-22; originally "before P2"), every actual provider and dataset must be assessed individually (availability class, revision basis, revision-risk category), with the assessment and its evidence recorded in the dataset's metadata and approved by the owner.

| Availability class | Revision basis | Eligible for authoritative runs? | Required warning / label |
|---|---|---|---|
| O or P | `VINTAGED` / `FIRST_RELEASE` | Yes | — |
| M | `VINTAGED` / `FIRST_RELEASE` | Yes | `MODELLED_AVAILABILITY` |
| O, P or M | `LATEST_ONLY`, low-risk dataset | Yes | `RESTATED_HISTORY` |
| O, P or M | `LATEST_ONLY`, high-risk dataset | **Restricted**: only with an owner-approved waiver recorded in the experiment plan (RV §6) before results are seen | `RESTATED_HISTORY_WAIVED` |
| U | any | **No**: exploratory runs only, where U rows get a conservative fallback time (next session close + $\Delta$) | `UNKNOWN_AVAILABILITY` |

Execution views (fill prices, BT §4.1) are timed by field-level rules, not by `available_at`. However, `LATEST_ONLY` data used for fills also adds `RESTATED_HISTORY`.

#### 5.2.4 Where the classification appears

| Location | Content |
|---|---|
| Curated Parquet rows | `availability_class` (int8 code) next to `available_at` |
| `ingest_batch` | Availability rule ID and parameters, contemporaneity window, `revision_basis`, provider methodology reference |
| `snapshot` | **Availability profile**: number of values by dataset × year × availability class; for each dataset its revision basis, revision-risk category and availability rule |
| Run manifest (BT §11) | `data.availability_profile` (rows actually read through decision views, counted by the `PitReader`), `data.pit_confidence` (below), waivers |
| Backtest and research reports | A **"Point-in-time confidence"** section with the label, the profile table, and the standard wording below |

**Run-level PIT confidence label** (the worst case among decision-view reads):

| Label | Condition | Standard report wording |
|---|---|---|
| `PIT_OBSERVED` | Only O/P data with `VINTAGED`/`FIRST_RELEASE` | "Inputs are point-in-time as observed or as reported by the provider." |
| `PIT_MODELLED` | Some M; nothing restricted or unknown | "Data availability times are modelled by documented rules, not observed. Results assume the data was available at those times." |
| `PIT_RESTATED` | Some low-risk `LATEST_ONLY` | As above, plus: "Historical values may include corrections published after the simulated decision dates." |
| `PIT_WAIVED` | High-risk `LATEST_ONLY` under a waiver | As above, plus the waiver text |
| `PIT_UNVERIFIED` | Any U | "Not authoritative: availability of some inputs is unknown." |

Reports and the UI may use the phrase "point-in-time" without qualification only for `PIT_OBSERVED` runs. For R1, most free historical sources will give `PIT_MODELLED` or `PIT_RESTATED`; that is expected and must be stated, not hidden.

### 5.3 Corrections

A stored row never changes. A difference becomes the next `revision` of the bar, and its cause decides from when it counts (P2-D06):

| Cause | `available_at` of the new revision | Class |
|---|---|---|
| Provider correction | Receipt of the changed value | `OBSERVED` if QEQ had checked the value within the contemporaneity window before, otherwise `MODELLED` with rule `receipt/1`: the receipt is then only the latest moment at which the change can have become public |
| Mapping correction | That of the vintage it repairs. The provider's file was right and QEQ read it wrongly | That of the vintage |
| Manual correction | End of the publication day of the cited document | `MODELLED`, rule `document-day-end/1` |
| Withdrawal | Receipt of the complete file that no longer has the bar | As for a provider correction |

A bar is withdrawn only if the file is declared complete for its venue and date range. A partial file never withdraws anything, and neither does a file with records that no listing could be found for. A withdrawn bar can come back as a further revision.

A read as of $K$ takes the latest *vintage*: the highest `available_at` $\le K$, then the highest `revision`. A mapping repair of an old file therefore never hides a newer value of the provider.

An older file that is processed again does not replace what a newer file said. If the provider still serves the old value after a manual correction, that is not a new correction.

Corrections can only be recognised for `VINTAGED` and `FIRST_RELEASE` sources; for `LATEST_ONLY` sources the original values are unknowable, which is why §5.2.3 labels such data. Backtests as-of earlier knowledge times continue to see the original values. A *restatement mode* (explicit opt-in, flagged in the manifest) lets research use the latest revisions for all history, for sensitivity analysis only.

### 5.4 Snapshots

A snapshot pins every input of a later run (ADR-0021, `catalog.snapshot`). It covers named datasets and universes and is written once.

**Identity.** `snapshot_id` is the content hash of a manifest. The manifest holds what influences a read: a hash of the canonical rows for each dataset, venue and year; a hash of the usable reference records of each kind; versions and hashes of declarations, rules and mappings; raw-file checksums; refused days; assessment and approval; completeness for each venue and year; the availability profile (§5.2.4); and the latest knowledge time that may be asked about. File names, batch IDs, `recorded_at` and library versions are stored beside it. So the same data give the same ID after another batch split, a library upgrade or a rebuild.

**Two limits.** $R$, the time at which the snapshot was made: facts that QEQ recorded later do not exist for its readers. $K_{max} \le R$: a question about a later knowledge time is an error.

**What is refused.** Making a snapshot stops if a read would need a dataset that was not named, for example the source of a corporate action of one of its listings. Nothing is added silently.

**Four statements**, always reported separately and never derived from one another:

| Statement | Source |
|---|---|
| Reproducible | A rebuild was run and gave the same ID; without a rebuild the answer is "not tested" |
| Complete | The worst value over all venues and years. A year without any bar inside the range is `incomplete` |
| Checked | Rule sets, refused rows and open issues. Passing means that no known defect was found |
| Approved | Every reason against authoritative use, or none (P2-D15) |

**Authoritative use** is a separate way to open a snapshot. It raises an error unless every dataset was approved when the snapshot was made, the approval still stands, and it covers the snapshot's declaration, mapping, availability rule, venues, asset classes and days. It also refuses values without a public time, corporate actions that belong to no dataset, and restated values of a high-risk dataset, because no waiver exists yet. The reference records themselves (instruments, listings, calendars) are not datasets, so no approval covers them.

**Rebuild.** An empty store receives every reference fact and every committed batch again, in the order and at the times at which QEQ recorded them. Bars and values come from the raw files; reference records, including corporate actions and memberships, are copied, because their internal IDs were given once. The rebuilt ID is then compared, and a difference names the entries of the manifest that differ.

## 6. Ingestion

### 6.1 Batch lifecycle

```mermaid
stateDiagram-v2
    [*] --> landed : raw files stored + checksums
    landed --> normalised : mapped to canonical schema
    normalised --> validated : rules executed
    validated --> committed : no blocking issues
    landed --> quarantined : file cannot be read
    normalised --> quarantined : blocking issues
    validated --> quarantined : blocking issues
    normalised --> normalised : interrupted run starts again
    validated --> normalised : interrupted run starts again
    quarantined --> normalised : re-run
    quarantined --> abandoned
    committed --> [*]
    abandoned --> [*]
```

The state of a batch is the last of its events (`batch_event`), and events are only added. A batch ID follows from the dataset, the checksums of its raw files, the mapping version and a generation number. The same files with the same mapping are therefore the same batch, and running it twice changes nothing. Files are processed again only on purpose, as the next generation, for example after missing reference data were added.

Quarantine is a state, not a folder: the bytes are already in the raw store, which never changes.

A run uses three transactions (P2-I10): the files have landed; the run has started; everything it decided is stored. The last one stores the report, the rejected rows, the new bars' files and the `batch_commit` together, so bars become visible all at once or not at all. If another process commits first, the last step is repeated on the new state, at most three times.

### 6.2 Provider adapters

`ProviderAdapter` port (in `qeq.data.ports`):

- `capabilities()` → datasets, asset classes, venues, frequencies, history depth, whether delisted instruments are included, licence notes.
- `plan(request)` → the requests that a transport would make. An adapter makes none itself (P2-D23).
- `decode(content) -> DecodedBatch` → every record of a file, as a row or as a reported problem. Pure: bytes in, rows out.
- `mapping_id` → name and version of the field mapping. A mapping is stored once and never changed.

A column that the mapping neither reads nor names as ignored stops the import. Numbers are read as exact decimals; a file whose numbers are binary floats is refused.

First adapter (P2): **local file import** (CSV/Parquet with a declared mapping). Network providers are added per OD-004; no paid provider is integrated before the owner decides.

### 6.3 Normalisation

- Identifier resolution as-of the bar date; unresolved identifiers create `data_quality_issue` (blocking for that row).
- Units: prices in trading currency major units; volumes in instrument units; provider scaling (e.g. prices in paise/cents, volumes in lots) undone explicitly via mapping.
- Timestamps converted to UTC; `session_date` derived from the venue calendar, not from the UTC date.
- Provider-adjusted prices are **not** accepted into `bar_daily`; if a provider supplies only adjusted data, it is stored in a separate dataset flagged `adjusted_by_provider` and is not usable for authoritative backtests (OD-004 notes the implication).

### 6.4 Raw landing

`raw/<provider>/<dataset>/<first two digits>/<sha256>.bin` holds the bytes, and `<sha256>.json` beside it the size, the original file name, the origin and the time of receipt. The name is the checksum, so a dataset keeps the same bytes once, and every read checks them. The original file name and other text of a provider are never part of a path. An origin with a query, fragment or credentials is refused, so the metadata cannot hold a token.

A file is written under a temporary name, flushed, read back and then given its final name in a step that fails if the name exists. Nothing in QEQ replaces or deletes a final file.

### 6.5 Real-time data (P9)

`MarketDataAdapter` (EXEC §4) streams quotes/bars into an in-memory bus for the trading daemon. Live bars are persisted in micro-batches to the curated store with `available_at` = receipt time, enabling later replay of exactly what the live system saw.

## 7. Validation and data quality

Each rule has an ID, a version, a severity (`blocking` / `warning` / `info`) and a **scope** (P2-D16). A rule set names a fixed list of rule versions. Rules report; none fills, clips, swaps or drops a value.

- **File scope.** A failure sets the whole batch aside (state `quarantined`): the file cannot be read, has undeclared columns, holds another session than expected, or names a venue that the dataset does not declare.
- **Row scope.** A blocking failure rejects the row. It is stored in `row_rejection` with its text and every rule it broke. If more than the dataset's threshold of the rows is rejected (default 1 %), the batch is set aside.
- **Accounting.** Accepted plus rejected rows equal the records of the file, for every run of every batch (`batch_report`).

| Rule | Check | Default severity |
|---|---|---|
| N01 identity | The provider's code belongs to one listing of that venue on the session date; a given ISIN does not contradict it | blocking, row |
| N02 currency | The file's currency is the listing's; nothing is converted | blocking, row |
| V01 schema | Types, required columns, no unknown columns; required values present; at most nine decimals | blocking, file or row |
| V02 OHLC consistency | `low ≤ min(open, close)`, `high ≥ max(open, close)`, `low ≤ high` | blocking, row |
| V03 positivity | Prices > 0 (except instruments flagged as allowing ≤ 0, e.g. some spreads); volume and turnover ≥ 0 | blocking, row |
| V04 calendar alignment | Bar dates are trading sessions of the venue calendar, and the session had closed when the file was received. If several listings share a day without a session, one issue *possible missing session* is raised for the day | blocking, row |
| V05 duplicates | No two rows with same (`listing_id`, `session_date`, `revision`) within or across batches. In one file, equal rows: the first counts and the others are rejected; different values for one bar: all are rejected. The same values in a later batch change nothing | blocking, row |
| V06 missing sessions | Expected sessions between listing start/end without bars | warning (gap report) |
| V07 stale prices | Unchanged close for ≥ N sessions with zero volume (N configurable, default 5) | warning |
| V08 return outliers | $\lvert r_t\rvert$ exceeds a robust threshold (e.g. 10 × rolling MAD) and no corporate action explains it | warning |
| V09 unexplained gap | Price jump consistent with a split/bonus ratio but no corporate action recorded | warning (likely missing CA) |
| V10 price-band breach | Price outside venue price-band rules where those rules are known | warning |
| V11 volume anomaly | Volume > 50 × rolling median | info |
| V12 cross-source | Differences vs. a second source beyond tolerance (when available) | warning |

V06 to V12 look at stored bars and only report: issues are stored, the bars stay as they are. Their thresholds are conventions. They have a name (`statistics/1`) and appear in every report. A rule that could not run is named with the reason. Details:

- V06 raises one issue for each gap, at its first session.
- V08 removes the effect of recorded actions first. The move must be larger than 5 % and than 10 times the median absolute deviation of the last 60 returns, of which at least 20 must exist.
- V09 works in both directions: a jump like a common ratio without a recorded action, and a recorded split that the price does not show.
- V10 runs only for listings whose band is given with its source.

Missing data is **never** forward-filled in curated storage. Engines receive explicit missing markers and apply the policy in QUANT §4.6 or BT §6.6.

## 8. Corporate-action processing (ADR-0009)

Raw prices and `corporate_action` rows are stored. An adjusted price is never stored: it is calculated on each read by a **named, versioned method** (P2-I13, P2-D17). The caller must name the method. A changed formula is a new version.

| Method | Actions applied | Price factor before the ex-date $e$ | Volume factor |
|---|---|---|---|
| `adj_none/1` | None | 1 | 1 |
| `adj_split/1` | Split, reverse split, bonus, stock dividend; $n$ shares after for $d$ before (§4.8) | $d/n$ | $n/d$ |
| `adj_split_dividend/1` | As above, plus cash and special dividends | also $(P_{e-1} - D)/P_{e-1}$ | $n/d$ |

- **Exactness.** Factors are exact fractions. A price is rounded once, when it becomes a `float64`. The order of the actions makes no difference.
- **Base day.** Prices are stated in the shares of the last day of the panel whose values were public at $K$. An action counts if its ex-date lies after the first day of the panel and not after the base day. A split that is announced but not yet effective changes nothing. Levels of two panels with different base days can differ by a constant factor; returns do not.
- **Knowledge.** Only actions with `available_at` ≤ the panel's own $K$ count (P2-D04).
- **Dividends.** $D$ is the sum of all gross cash with that ex-date. $P_{e-1}$ is the raw close of the last session before it. If a split has the same ex-date, `cash_basis` says whether $D$ is stated per share before or after it.
- **Refusals.** The calculation stops with an error, and returns no series, if in the range: a rights issue, spin-off or merger lies (for `adj_split_dividend/1` also a return of capital); the dividend is in another currency than the prices; the close of the session before the ex-date is missing; the dividend is not smaller than that close; a split and a dividend share an ex-date without `cash_basis`; or a split ratio adds no shares.
- **Type.** An adjusted panel is another type than a raw one and is refused wherever raw prices are expected.
- **Not a total return.** The dividend adjustment equals one special policy, reinvesting the gross dividend at the price $P_{e-1} - D$, at which nobody can trade. See `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` §3.17.
- **Simulation does not use adjusted prices** for fills or valuation: positions change on ex-date (shares multiplied by $n/d$; dividends credited on pay date with receivable from ex-date; withholding applied per configuration). Adjusted series are used for signals.
- Complex actions (spin-offs, mergers, rights) are processed by explicit handlers that emit position and cash events; unsupported types raise a blocking issue rather than being approximated.

## 9. Calendars and sessions

- A calendar has one record for every weekday and every special session: closed, regular, half-day or special. An open day has named phases (such as pre-open, continuous, closing auction). `session_open` is the start of continuous trading. `session_close` is the latest moment at which the official closing price is fixed: the end of continuous trading or of the closing auction.
- `session_date` is the venue's **trade date**, never a date computed from a timestamp. A US session can begin on the evening before.
- Source of truth: QEQ's own tables, seeded from `configs/venues/`, where each entry cites a document or is marked `unverified` (P2-D13, OD-013). `tools/check_calendars.py` compares them with `exchange-calendars`, and every difference needs an explanation. The library is never a source.
- **Effective dates.** Hours and closing-price rules apply from their first day to the day before their end. There is no "current rule". A day without a rule raises an error, and so does a day outside the calendar.
- **Versions.** `CalendarRef` pins a version. A new version stores the days that it changes; old versions stay readable. Opening and closing instants are computed once, with a named time zone database.
- **Knowledge.** A state of a day is known when the day on which its document was published has ended at the venue (rule `document-day-end`). Without a dated document it is known when the day it concerns begins (`day-start`), which is late rather than early. `calendar_as_of(calendar_id, K)` raises for a weekday whose state was not public at K. It does not treat that day as a holiday.
- **Closing price.** `ClosingPriceRules.method(listing, day)` answers `unspecified` when the method depends on a trading group and the listing's membership is unknown.
- 24×7 (digital assets) and 24×5 (FX) calendars define a **conventional daily cut** (e.g. 00:00 UTC for digital assets; 17:00 America/New_York for FX) used for daily bars and valuation, recorded per dataset.
- Multi-venue portfolios use a **portfolio valuation calendar** (OD-007) with explicit rules for markets closed on a valuation date (carry last valid price, flagged).

## 10. FX and interest rates

- **Definition** (`catalog.series`, `qeq.data.series`): what a series of numbers is. A fixing has a base and a quote currency; an interest rate has a currency, a unit (per cent or fraction), a day count, whether it is compounded, and a tenor. Both have a source, a time zone, the time of the fixing and, if a document states it, the time of publication. The meaning of a series cannot change under its name; a new version may only correct times and source.
- **Values** (Parquet, `curated/observation/…`): series, day, value with twelve decimals, revision, status, `event_time`, `available_at` with its class and rule, `recorded_at`. The value is stored as published; a negative rate is allowed, an exchange rate of zero or less is refused.
- **Public time.** The stated time of publication if the series has one; otherwise the end of that day in the zone of the series. A correction counts from its receipt.
- **Reading.** A read returns the newest day whose value was public at the knowledge time, by the same selection rule as bars, and needs an explicit `max_age`. An older value is an error, so a gap is never bridged silently.
- **Conversion** is one explicit call that names the fixing and returns it with the result. No bar reader and no adjustment converts (P2-D21). A pair that is published only the other way round is not found; the caller inverts it, or crosses two fixings, and the result is marked derived and holds its inputs. A cross rate is as old as its older part and known when its later part was.
- Conversion of a published rate to per-period risk-free returns is specified in QUANT §4.4.
- Portfolio NAV is computed in base currency; P&L is decomposed into local-price P&L and FX P&L (BT §8.4).

## 11. Provenance and lineage

Every curated and derived record can be traced: `record → batch_id → raw file checksum → provider + adapter version → ingest job`, together with its availability class, the availability rule and parameters that produced `available_at`, and the batch's revision basis (§5.2). Derived records inherit the **worst** availability class and revision basis of their inputs. Derived datasets record `(input snapshot IDs, code version, parameters)`. Run manifests record snapshot IDs (BT §11). Lineage queries are supported by the catalog tables.

## 12. Sizing and scaling

| Dataset | Rough size | Store |
|---|---|---|
| Daily bars, 10k listings × 25 years | ≈ 6×10⁷ rows ≈ 2–4 GB Parquet | Parquet + DuckDB: comfortable |
| 1-minute bars, 500 listings × 5 years | ≈ 2×10⁸ rows ≈ 8–15 GB | Parquet with finer partitioning: feasible; reassess query latency (P11) |
| Ticks/quotes | 10⁹+ rows | Out of scope until needed; triggers TSDB evaluation (TECH §5) |

## 13. Data licensing

Provider terms may restrict storage, redistribution and display. Each provider entry records licence constraints; the UI in multi-user mode (P13) must respect redistribution limits. Licence review is part of OD-004.

## 14. Change log

| Version | Change |
|---|---|
| 0.17.0 (2026-12-22) | §5.4: snapshots as implemented, with identity from logical content (P2-I16, P2-D10, ADR-0021). Amendment under delegation, not owner-approved |
| 0.16.0 (2026-12-22) | §10: FX fixings and rate series as implemented (P2-I15) |
| 0.15.0 (2026-12-22) | §4.4: kinds of universes, members as listings, completeness and where it comes from (P2-I14, P2-D18) |
| 0.14.0 (2026-12-22) | §8: named methods with exact factors, base day, refusals (P2-I13, P2-D17) |
| 0.13.0 (2026-12-22) | §5.1: decision view with its seven reasons, execution view (P2-I12, P2-D06, P2-D19) |
| 0.12.0 (2026-12-22) | §4.8: ratio as shares after to before, file layout, when a corporate action became public; §7: rules V06 to V12 in detail (P2-I11, P2-D04, P2-D16) |
| 0.11.0 (2026-12-22) | §5.1, §5.3: when each kind of correction counts, vintage order, withdrawals; §6.1: transactions of a run; §7: V04 refuses unfinished sessions (P2-I10, P2-D06) |
| 0.10.0 (2026-12-22) | §7: rule scope, rejection threshold, rules N01 and N02, accounting (P2-I09, P2-D16) |
| 0.9.0 (2026-12-22) | §6.2: adapters decode, transport is separate; exact numbers, declared columns (P2-I08, P2-D14, P2-D23) |
| 0.8.0 (2026-12-22) | §3, §4.5: exact decimal columns, status, cause and recorded_at, logical hash, partition by dataset (P2-I07, P2-D03, P2-D05, P2-D09) |
| 0.7.0 (2026-12-22) | §3, §6.1, §6.4: content-checked raw files, batch identity and states, quarantine as a state (P2-I06, P2-D09) |
| 0.6.0 (2026-12-22) | §5.2.1: one availability rule per dataset (P2-I05, P2-D12) |
| 0.5.0 (2026-12-22) | §4.2, §9: sessions with phases, trade date, effective-dated rules without fallback, closing-price rules, knowledge of calendars (P2-I04, P2-D13) |
| 0.4.0 (2026-12-22) | §4.8, §5.1, §8: three separate times; visibility uses `available_at` for every kind of fact; corporate-action schema version 2 (P2-I02, P2-D04) |
| 0.3.2 (2026-12-22) | §5.2.3: assessment and owner approval are required before authoritative use of each dataset instead of before P2 (owner decision P2-D15, amending OD-029) |
| 0.3.1 (2026-12-22) | §8: the dividend factor was called a "total-return" adjustment, which it is not. Wording only; the formula is unchanged. Requested by the owner in the review of PR #17 |
| 0.3.0 (2026-12-19) | §5.2.3: OD-029 recorded as provisional acceptance, with mandatory per-provider and per-dataset assessment before P2 |
| 0.2.0 (2026-12-19) | §5.2 rewritten with availability classes (O/P/M/U), revision basis, eligibility for authoritative results, PIT confidence labels and their placement in metadata, manifests and reports. Field-level availability note in §4.5. `contract_spec` entity added (§4.3). §5.3 and §11 extended |
| 0.1.0 (2026-12-18) | Initial draft |
