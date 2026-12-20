# QEQ — Execution and Trading Infrastructure Specification

| Field | Value |
|---|---|
| Status | Accepted with Phase 0 (owner, 2026-12-19) — specification only. **No broker connection, no order (real or simulated) is created in Phase 0.** |
| Version | 0.2.0 (2026-12-19) — revised after independent review (findings 8, 9; see `PHASE0_REVIEW_RESPONSE.md`) |
| Owning module | `qeq.execution` |
| Related | `RISK_ENGINE_SPEC.md` §11, `SECURITY_AND_RELIABILITY.md`, ADR-0008, ADR-0010, ADR-0011 |

## 1. Purpose

Provide a provider-independent path from target portfolios to executed trades, with one order state machine, mandatory pre-trade risk checks, paper trading that shares the backtester's fill and cost models, reconciliation against the broker, a kill switch, and complete audit trails. **Live trading is disabled by default** and can be enabled only through every gate in §10.

## 2. Principles

| # | Principle |
|---|---|
| E1 | **Fail closed.** When in doubt (unknown state, stale data, failed check), do not send; cancel if needed. |
| E2 | **One path.** Paper and live differ only in the broker adapter; order generation, risk checks, OMS, ledger and reconciliation are identical. |
| E3 | **No bypass.** There is no API, CLI flag or configuration that submits an order without pre-trade checks. |
| E4 | **Idempotency.** Every order has a client order ID generated once; retries never create a second order. |
| E5 | **The broker is the source of truth for executions; QEQ is the source of truth for intent.** Differences are reconciliation breaks, not overwrites. |
| E6 | **Human authority over real money.** Live trading requires explicit, time-limited human authorisation. |

## 3. Architecture

```mermaid
flowchart TB
    subgraph DAEMON["Trading daemon process (separate from API)"]
        STRAT["Strategy runtime<br/>(same Strategy as backtest)"] --> TGT["Target portfolio"]
        TGT --> EMS["EMS: order generation & scheduling<br/>(qeq.execution.ems)"]
        MAN["Manual tickets (UI/CLI)"] --> EMS
        EMS --> OMS["OMS + order state machine<br/>(persisted)"]
        OMS --> PRE["Pre-trade risk<br/>(qeq.risk.pretrade)"]
        PRE --> OMS
        OMS --> ROUTER["Adapter router"]
        ROUTER --> PAPER["PaperBrokerAdapter<br/>(qeq.execution.paper)"]
        ROUTER -->|"only if all live gates pass"| LIVE["LiveBrokerAdapter<br/>(qeq.execution.live)"]
        PAPER & LIVE --> REP["Execution report handler"]
        REP --> OMS
        REP --> LEDGER["Ledger (qeq.accounting)"]
        RECON["Reconciler"] --> OMS
        KS["Kill switch"] --> OMS
    end
    MD["MarketDataAdapter"] --> STRAT & PRE & PAPER
    BROKER["Broker API"] <--> LIVE
    BROKER --> RECON
    OMS & PRE & KS & RECON --> AUDIT[("Audit log")]
```

The trading daemon is its own process (SYSTEM_ARCHITECTURE §11) and the only process that may hold broker trading credentials.

## 4. Adapters (ports)

### 4.1 `BrokerAdapter`

| Operation | Semantics |
|---|---|
| `capabilities()` | Asset classes, venues, order types, TIFs, product/position types (e.g. delivery vs. intraday products where the broker distinguishes them), fractional quantities, modify support, streaming execution reports, rate limits, sandbox availability |
| `connect()` / `disconnect()` / `health()` | Session lifecycle; health includes last heartbeat and latency |
| `submit(order) → SubmitAck` | Sends with client order ID; returns broker order ID or a timeout/unknown result — never raises "maybe sent" silently |
| `cancel(order_id)` | Request; cancellation is confirmed only by an execution report |
| `replace(order_id, changes)` | Only if supported; otherwise EMS uses cancel-then-new |
| `get_order(client_or_broker_id)` | Status query used to resolve `UNKNOWN` states |
| `open_orders()`, `positions()`, `balances()`, `executions(since)` | Snapshots for reconciliation |
| `stream_execution_reports(callback)` | New, ack, fill, partial fill, cancel ack/reject, reject, expire, trade bust — with broker execution IDs where the broker provides them (§5.2 covers brokers that do not) |

Broker-specific concepts are mapped inside the adapter to QEQ's canonical enums; unmappable features are declared unsupported rather than approximated. Candidate brokers are an open decision (OD-011).

### 4.2 `MarketDataAdapter`
`subscribe(instruments, kinds)`, `snapshot(instruments)`, `health()`; delivers quotes/bars with exchange timestamps and receipt timestamps. Feeds the strategy runtime, pre-trade price checks and the paper broker, and is persisted for replay (DATA §6.5).

### 4.3 Adapter conformance
Every adapter must pass a shared conformance test suite (TESTING_STRATEGY §3) against a recorded or sandbox session before it is enabled; live adapters additionally require a sandbox (or minimum-size live) certification run (P10).

## 5. Order management and the order state machine

### 5.1 Order record
`order_id` (internal UUIDv7), `client_order_id` (idempotency, unique per account), `parent_order_id`, `account_id`, `portfolio_id`, `strategy_version_id` (nullable for manual), `instrument_id`, `side`, `quantity` (`Decimal` in the instrument's quantity unit from `ContractSpec`: shares, contracts, base-currency units or asset units, respecting its minimum increment), `order_type`, `limit_price` and `stop_price` (`Decimal` in the instrument's price quote convention and tick grid), `tif`, `product_type`, `decision_time`, `reference_price`, `mode` (`paper`/`live`), `origin` (`automated`/`manual`), `risk_decision_id`, timestamps for every state, `filled_quantity`, `average_fill_price`, `remaining_quantity` (the last three are projections of the journal, §5.3). Order notional, used by pre-trade checks, is computed by the asset-class module (notional for futures and FX, premium and delta-adjusted notional for options), never as quantity × price.

### 5.2 Execution-report journal: facts first

Broker messages arrive asynchronously, can be duplicated or arrive out of order, and can describe fills before the order is acknowledged. QEQ therefore separates **facts** from **status** (ADR-0016):

- Every message from a broker adapter is first appended to the **execution-report journal** (`execution_report`, append-only), in its own transaction, before any status processing. Fields: QEQ journal sequence, account, broker, `broker_order_id`, `client_order_id`, report type (`ack`, `fill`, `cancel_ack`, `cancel_reject`, `replace_ack`, `reject`, `expire`, `status`, `trade_bust`), `broker_exec_id` (fills), broker sequence number and broker timestamp where provided, receipt time, last quantity and price, cumulative and leaves quantity where provided, fees, and a hash of the raw payload.
- **Duplicates.** The deduplication key is `(broker, account, broker_exec_id)` for fills, and `(broker, account, broker_order_id, report type, broker sequence or timestamp, cumulative quantity)` for status reports. A duplicate is journaled with a `duplicate_of` link (kept for audit) and has no effect.
- **Brokers without execution IDs.** The adapter derives each fill from the increase in cumulative quantity and assigns the deterministic ID `hash(broker_order_id, cumulative quantity after the fill)`. Replays are therefore idempotent.
- **Orphans.** A report that matches no known order (for example an order placed outside QEQ) is journaled as an orphan and raises a reconciliation break. It is never dropped.
- **Ledger.** Each unique fill posts its ledger entries exactly once, keyed by execution ID, **whatever the order's status** at that moment.

### 5.3 Order status as a deterministic derivation

The order's status is a **projection** computed from three inputs: the order intent record, QEQ's own lifecycle events (approval, risk decision, send, cancel request, submit timeout), and the set of unique journal entries for the order. Let $F$ be the sum of unique fill quantities (net of `trade_bust` entries) and $Q$ the order quantity. Rules are applied in this precedence:

| # | Condition | Derived status |
|---|---|---|
| 1 | $F > Q$, or a `reject` together with $F > 0$, or a newer broker report with cumulative quantity below $F$ | `Anomalous`: kill switch for the account (§11), reconciliation required |
| 2 | $F = Q$ | `Filled` |
| 3 | A `cancel_ack` is present | `Cancelled` (with $F$ possibly > 0) |
| 4 | An `expire` is present | `Expired` (with $F$ possibly > 0) |
| 5 | A `reject` is present (and $F = 0$) | `BrokerRejected` |
| 6 | Any broker report is present, and a cancel request is outstanding (no `cancel_reject` answering it yet) | `CancelRequested` |
| 7 | Any broker report is present and $F > 0$ | `PartiallyFilled` |
| 8 | Any broker report is present | `Acknowledged` (a fill or status report implies acknowledgement) |
| 9 | No broker report | Local status: `Draft`, `PendingRisk`, `RiskRejected`, `Discarded`, `PendingSubmit`, `Submitted`, `Unknown`, or `Cancelled` with reason `not_sent` |

Properties:
- **Order independence.** Rules 1–8 depend only on the *set* of unique reports and on sums. The derived status and $F$ are therefore identical for every arrival order of the same reports. The only sequence-dependent input is the pairing of QEQ's own cancel requests with `cancel_reject` replies, which carry the request ID.
- **No lost executions.** Fills are recorded in the journal and ledger regardless of status. A fill arriving after `Cancelled` or `Expired` (a late fill) increases $F$. The status becomes `Filled` if $F$ reaches $Q$; otherwise it stays terminal with the larger $F$. Warning `LATE_FILL` is audited.
- **Terminal statuses never revert to an active status.** This corrects v0.1.0, which re-opened a cancelled order to `PartiallyFilled`.
- **$F$ only decreases through an explicit `trade_bust` report.** That posts reversing ledger entries, is audited, and halts automated trading for the account until a human reviews it.
- **Cumulative-quantity cross-check.** If a broker status report shows a cumulative quantity above $F$, warning `MISSING_FILL_SUSPECTED` is raised. Missing executions are then fetched (`executions(since)`), and new orders in that instrument are blocked until they are found or reconciliation resolves the gap.
- Each status change is written with an `order_event` row and an audit entry in the same transaction as the journal entries that caused it. If the process stops between the two, the status is recomputed from the journal on restart (§5.6).

```mermaid
stateDiagram-v2
    [*] --> Draft : manual ticket
    [*] --> PendingRisk : automated order
    Draft --> PendingRisk : human approves
    Draft --> Discarded : human discards
    PendingRisk --> RiskRejected : any hard check fails
    PendingRisk --> PendingSubmit : all checks pass
    PendingSubmit --> Submitted : sent to adapter
    PendingSubmit --> Cancelled : cancelled before send (not_sent)
    PendingSubmit --> Unknown : restart with send in doubt
    Submitted --> Acknowledged : ack
    Submitted --> PartiallyFilled : partial fill before ack
    Submitted --> Filled : full fill before ack
    Submitted --> BrokerRejected : reject
    Submitted --> Unknown : no ack within timeout
    Unknown --> Acknowledged : status query or report
    Unknown --> PartiallyFilled : fill report
    Unknown --> Filled : fill report
    Unknown --> BrokerRejected : status query resolves
    Unknown --> Cancelled : broker confirms order absent after grace window (not_sent)
    Acknowledged --> PartiallyFilled : partial fill
    Acknowledged --> Filled : full fill
    PartiallyFilled --> PartiallyFilled : further partial fill
    PartiallyFilled --> Filled : remaining filled
    Acknowledged --> CancelRequested : cancel sent
    PartiallyFilled --> CancelRequested : cancel sent
    CancelRequested --> Acknowledged : cancel_reject, no fills
    CancelRequested --> PartiallyFilled : cancel_reject or fill, F < Q
    CancelRequested --> Filled : fill raced cancel
    CancelRequested --> Cancelled : cancel_ack
    Acknowledged --> Expired : TIF ended
    PartiallyFilled --> Expired : TIF ended
    Cancelled --> Filled : late fill completes order
    Expired --> Filled : late fill completes order
    Acknowledged --> Anomalous : rule 1
    PartiallyFilled --> Anomalous : rule 1
    Filled --> Anomalous : overfill or contradicting report
    Cancelled --> Anomalous : rule 1
    RiskRejected --> [*]
    BrokerRejected --> [*]
    Filled --> [*]
    Cancelled --> [*]
    Expired --> [*]
    Discarded --> [*]
    Anomalous --> [*] : resolved by reconciliation
```

The diagram shows the possible changes of the derived status. The rules table above is the definition; the diagram is a picture of it.

### 5.4 Deterministic outcomes for asynchronous broker behaviour

Each row is a required test scenario (EXEC §14). $Q = 100$ unless stated.

| ID | Report sequence received | Final status, $F$ | Notes |
|---|---|---|---|
| ES-01 | fill 100 (no ack yet) | `Filled`, 100 | Fill before acknowledgement |
| ES-02 | fill 40, then ack | `PartiallyFilled`, 40 | Partial fill before ack; the late ack only records the broker order ID |
| ES-03 | ack, fill 40, fill 40 (same exec ID) | `PartiallyFilled`, 40 | Duplicate ignored, kept in journal |
| ES-04 | ack, status(cum 60), fill 40 | `PartiallyFilled`, 40 + `MISSING_FILL_SUSPECTED` → executions query backfills fill 20 → 60 | Stale or missing fill detected through cumulative quantity |
| ES-05 | ack, fill 60 (seq 3), fill 40 (seq 2) | `Filled`, 100 | Out of order; set-based result |
| ES-06 | ack, cancel request, fill 100, cancel_ack | `Filled`, 100 | Cancel/fill race: rule 2 overrides rule 3 |
| ES-07 | ack, fill 30, cancel request, cancel_ack, fill 20 | `Cancelled`, 50 + `LATE_FILL` | Late fill recorded, status stays terminal |
| ES-08 | ack, fill 30, cancel request, cancel_ack, fill 70 | `Filled`, 100 + `LATE_FILL` | Late fill completes the order |
| ES-09 | ack, cancel request, cancel_reject ("too late"), fill 100 | `Filled`, 100 | Rejected cancel returns to the active path |
| ES-10 | ack, fill 60, fill 60 (different exec IDs) | `Anomalous`, 120 | Overfill → account kill switch |
| ES-11 | fill 50 for an unknown client order ID | Orphan in journal; reconciliation break | Never dropped |
| ES-12 | ack, fill 50, trade_bust 50 | `Acknowledged`, 0, automation halted | Bust reversal posted to the ledger |
| ES-13 | Every permutation of the reports in ES-01 to ES-10 | Same final status and $F$ as listed | Order-independence property |

### 5.5 Unknown orders

`Unknown` orders are never resubmitted. They block new orders in the same instrument until a status query, an execution report or reconciliation resolves them.

### 5.6 Recovery after a daemon restart

1. Start **disarmed** (live); order submission is blocked.
2. Load every non-terminal order, plus terminal orders updated within the late-fill window (default: the current and previous session).
3. Move every `PendingSubmit` order to `Unknown`: the send may or may not have happened.
4. For each `Unknown` or active order, query the broker by `client_order_id` (and `broker_order_id` if known); journal each answer as a `status` report.
5. Fetch the account's executions since the last journal checkpoint minus an overlap (default 10 minutes, at least back to the session start) and journal them. Deduplication discards those already known.
6. Recompute derived statuses (§5.3) for all loaded orders from the journal. The order table is a projection and is rebuilt, not trusted.
7. If the broker positively confirms that an `Unknown` order does not exist and the submission grace window has passed, mark it `Cancelled` (`not_sent`). If the broker cannot answer, the order stays `Unknown` and its instrument stays blocked.
8. Reconcile positions, cash and open orders (§9).
9. Only then may a human re-arm (§10, G6).

Because statuses are recomputable from the journal, a crash at any point between journaling and status update loses no execution and leaves no inconsistent state after step 6.

## 6. Pre-trade risk checks

Defined in RISK §11 (single definition). The OMS calls `qeq.risk.pretrade` for every order in `PendingRisk`, persists the full decision (inputs, rule versions, result) as a `risk_decision`, and links it to the order. Manual orders are previewed against the checks at ticket creation and re-checked at approval time (state may have changed).

## 7. Execution modes and execution management

### 7.1 Modes

| Mode | Flow | Use |
|---|---|---|
| **Manual** | Strategy or user creates `Draft` tickets; a human reviews quantity, price, check preview and cost estimate, then approves each ticket (or a reviewed batch) | Default for the first live trading; discretionary trades |
| **Automated** | Strategy-generated orders go directly to `PendingRisk` | Paper by default; live only if the account authorisation (§10) explicitly enables automated mode for that strategy version |

### 7.2 Order generation (`qeq.execution.ems`)
Target weights → target quantities → orders exactly as in PORT §8 (lot rounding toward zero, minimum notional, no-trade band), using the reference price at decision time. The same code is used by the backtester.

### 7.3 Execution scheduling
- P9: `immediate` (single child order) and `twap` (child orders evenly over a window, each child a separate order through the full pipeline).
- Later (P10+): participation-of-volume scheduling. Every child order passes pre-trade checks individually; the parent tracks aggregate progress.

## 8. Paper trading (P9; ADR-0010)

- `PaperBrokerAdapter` implements `BrokerAdapter` with **fill and cost models from `qeq.execution.simulation`** — the same module the backtester uses. Quote-driven variants (marketable orders fill at the current ask/bid adjusted by the same impact model; limit orders fill when the market trades through the limit) are added to that module and are also usable by intraday backtests (P11).
- Paper accounts have their own ledger, cash, settlement rules and fee schedules, identical in structure to live accounts.
- Paper fills are timestamped with real market-data time; restarting the daemon does not create or lose fills (paper broker state is persisted).
- **Paper/backtest consistency check:** for each paper-trading day, re-run the backtester over that day with the recorded market data; differences in fills beyond tolerance are reported (they indicate model or data divergence).

## 9. Reconciliation

| When | What is compared | Tolerance |
|---|---|---|
| Daemon start-up (before any order) | Positions, cash per currency, open orders, today's executions | Exact for quantities; cash within the currency's minor unit × configurable factor |
| Every 5 minutes during sessions (configurable) | Open orders and executions since last check | Exact |
| End of day | Positions, cash, executions, fees; broker statements when available | As above; fee differences reported per component |

Break handling:
- **Position or order break** (unexplained) → automated trading halted for the account; manual mode restricted to risk-reducing orders; alert raised.
- Resolution options, each audited with a reason: import a missing broker execution into the ledger (source `broker_reconciliation`); correct an order status from broker truth; post a manual adjustment entry (risk officer role).
- Paper accounts reconcile against the paper broker's persisted state using the same code, so the reconciliation logic is exercised for months before live.

## 10. Live trading gates (ADR-0011)

Live orders can reach a live broker only if **all** gates hold at the moment of submission; the adapter router re-verifies gates G1, G2, G4 and G6 on every order.

```mermaid
flowchart TD
    A["Order in PendingSubmit, mode = live"] --> G1{"G1 config:<br/>execution.live.enabled = true?"}
    G1 -- no --> X["Refuse + audit + alert"]
    G1 -- yes --> G2{"G2 environment:<br/>QEQ_LIVE_TRADING = enabled<br/>on daemon host?"}
    G2 -- no --> X
    G2 -- yes --> G3{"G3 adapter & credentials:<br/>live adapter certified,<br/>trade-only credentials present?"}
    G3 -- no --> X
    G3 -- yes --> G4{"G4 account authorisation:<br/>valid, unexpired, covers instrument,<br/>size & mode?"}
    G4 -- no --> X
    G4 -- yes --> G5{"G5 pre-flight (at arming):<br/>reconciliation clean, limits loaded,<br/>data fresh, clock in sync,<br/>paper track record met?"}
    G5 -- no --> X
    G5 -- yes --> G6{"G6 session armed by a human<br/>and kill switch inactive?"}
    G6 -- no --> X
    G6 -- yes --> S["Submit to live broker"]
```

| Gate | Specification |
|---|---|
| G1 | `execution.live.enabled` defaults to `false` in `configs/defaults`; changing it requires a config change committed to the deployment, not a runtime toggle |
| G2 | An environment variable on the daemon host, independent of the config file; G1 and G2 must both be set (two independent sources) |
| G3 | Live adapter has passed conformance and certification; credentials come from the secret store (SEC §4) and must be **trade-only** (no withdrawal/transfer permissions) where the broker supports scoping |
| G4 | `live_authorisation` record created by the risk-officer role: account, broker, allowed markets/asset classes/instruments, strategy versions allowed in automated mode, max order notional, max gross exposure, max daily loss, `valid_from`/`valid_to` (≤ 90 days); creation requires typing a confirmation phrase containing the account identifier; the record is hashed into the audit log |
| G5 | Checked at arming: clean reconciliation; active limit set matches the authorisation; market data fresh; host clock within 1 s of reference time; for automated mode, the strategy version has ≥ 60 sessions of paper trading without unexplained breaks (P10 entry criterion) |
| G6 | A human arms the account for the current session (arming expires at session end or after a configured maximum); kill switch must be inactive |

Disarming is always immediate and needs no confirmation. Any gate change is audited.

## 11. Kill switch

| Aspect | Specification |
|---|---|
| Scopes | Global, account, strategy |
| Manual triggers | UI button, CLI command, API endpoint (authenticated; available to trader and risk roles) |
| Automatic triggers | Hard limit with action `kill_switch`; unexplained reconciliation break; broker disconnect > 30 s with open orders; market data stale > 60 s for instruments with open orders; > N broker rejects in M minutes (default 5 in 10); invalid state transition; clock drift > 2 s |
| Effect | Block all new orders in scope (including risk-reducing — reductions require reset or an explicit manual override order with confirmation); cancel all open orders in scope; mark the account disarmed |
| Flatten | Never automatic. A separate, explicit "flatten" command generates closing orders as manual tickets requiring confirmation |
| Reset | Human action with a reason, permitted only after the trigger condition has cleared; audited |

## 12. Execution reports and audit

- **Execution reports** (per order and daily): fills, average price vs. reference price (implementation shortfall decomposed into delay, spread, impact, fees as in BT §6.3), fees by component, rejects with reasons, latency (decision → submit → ack → fill).
- **Audit log** (SEC §6): append-only, hash-chained entries for every order state transition, risk decision, limit or authorisation change, arming/disarming, kill-switch event, reconciliation break and resolution, and configuration change. Entries contain actor (user or process), timestamp, correlation ID and a canonical JSON payload with secrets and full account numbers redacted.

## 13. Failure modes and recovery

| Failure | Behaviour |
|---|---|
| Daemon crash or host restart | Recovery procedure §5.6: start disarmed, resolve in-doubt orders, backfill executions, rebuild statuses from the journal, reconcile, then allow re-arming |
| Submit timeout | Order → `Unknown`; status query with backoff; never resubmit; block new orders in the instrument until resolved |
| Broker disconnect | Stop submitting; after 30 s with open orders, kill switch (account scope); reconnect with backoff; reconcile before resuming |
| Duplicate / out-of-order reports | Journal deduplication and set-based status derivation (§5.2–§5.3); outcomes in §5.4 |
| Cancel/fill race | Precedence rules (§5.3); ES-06 to ES-09 |
| Fill before acknowledgement | Fill implies acknowledgement (§5.3 rule 8); ES-01, ES-02 |
| Market data outage | Pre-trade price checks fail closed; kill switch per §11 |
| Database unavailable | No order may be submitted without its state being persisted first (write-ahead: `PendingSubmit` committed before sending); daemon halts submission |
| Partial system clock failure | Clock drift check; kill switch above threshold |

## 14. Testing requirements

- State machine:
  - Scenarios ES-01 to ES-13 (§5.4).
  - Property tests over random multisets of reports. Every permutation gives the same derived status and $F$ (excluding the cancel-request pairing rule). Injecting duplicates changes nothing. Every unique fill appears exactly once in the journal and once in the ledger, whatever the status at arrival. Terminal statuses never revert to active ones. $F$ never decreases except through `trade_bust`.
  - The derived status never violates the precedence table.
- Pre-trade: see RISK §13; integration test that no code path reaches an adapter's `submit` without a persisted approved `risk_decision`.
- Live gates: one test per gate showing refusal; static test that `qeq.execution.live` is importable only by the adapter router (import contract C6); test that default configuration yields live disabled.
- Paper broker: fills match backtest fills on recorded data (§8 consistency check).
- Reconciliation: synthetic breaks of each type are detected and halt automation.
- Recovery: crash-injection tests at each step of the submit path; restart produces no duplicate orders.
- Adapter conformance suite against recorded sessions; sandbox certification before live enablement (P10).

## 15. Change log

| Version | Change |
|---|---|
| 0.2.0 (2026-12-19) | §5 restructured. New execution-report journal (§5.2) with deduplication, synthetic execution IDs and orphan handling. Order status defined as a deterministic, order-independent projection (§5.3). The state diagram adds fill-before-ack, partial-fill-before-ack, restart-in-doubt, cancel-reject, late-fill and `Anomalous` transitions. The v0.1.0 rule that re-opened cancelled orders on late fills is replaced. Scenario table ES-01 to ES-13 (§5.4). Recovery procedure (§5.6). §5.1 quantity and price units and module-computed notional. §13 and §14 updated |
| 0.1.0 (2026-12-18) | Initial draft |
