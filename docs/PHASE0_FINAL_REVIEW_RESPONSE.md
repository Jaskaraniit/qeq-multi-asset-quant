# QEQ — Phase 0 Final Independent Review: Response to Finding 11

| Field | Value |
|---|---|
| Status | Historical record of final-review responses (findings 11–13). Phase 0 was accepted by the owner on 2026-12-19 (`PHASE0_CLOSEOUT_REPORT.md`); "not approved" statements below describe the state at the time they were written |
| Version | 1.4 (2026-12-19) — v0.3.5 closeout: historical wording in §6 marked superseded and aligned with the v0.3.4 event-ordering design; §7 added in v0.3.4 |
| Responds to | "QEQ Phase 0 — Final Independent Review Correction" (substantive review of v0.3.0) |
| Documentation version | v0.3.0 → v0.3.4 (§1–§4: v0.3.1; §5: v0.3.2; §6: v0.3.3; §7: v0.3.4; wording cleanup: v0.3.5) |

## 1. Finding 11 — Resting limit-order fills using daily OHLCV

### What was wrong or incomplete

`fill_limit_conservative@1` (BT §6.2) inferred a resting limit fill whenever the session range traded through the limit. It capped the quantity at 5 % of total session volume. The specification called the result `EX_POST_RANGE` but did not say plainly that total session volume establishes none of:
- the volume available at the limit price;
- queue priority;
- executable liquidity at the order's price.

Runs using these fills could be authoritative with no warning. The word "conservative" in the ID could be read as describing the quantity estimate, when it only describes the price rule (a trade-through of at least one tick).

### What changed

| Requirement | Change | Location |
|---|---|---|
| 1. Describe as an ex-post daily-range estimate | Fill-model table and a new paragraph state that the resting part is an ex-post daily-range estimate, not evidence of executable liquidity; the `EX_POST_RANGE` class definition says the same | BT §6.2, BT §4.1 |
| 2. Clarify the 5 % basis | The cap is stated as 5 % of **total session volume**, an assumption, not observed volume at the limit. PD-05's value is unchanged | BT §6.2, BT §6.4; `PHASE0_OWNER_DECISIONS.md` §6 |
| 3. Prominent warning | `LIMIT_FILL_ESTIMATED` in run manifest flags and at the top of the report, with the count and traded-value share of such fills | BT §6.2, BT §12 |
| 4. Non-authoritative by default | Runs with range-inferred resting fills are non-authoritative. Override: `allow_estimated_limit_fills = true` **and** owner approval recorded in the experiment plan before results are seen. Overridden runs carry `LIMIT_FILL_ESTIMATED_APPROVED`, and the warning is never removed. This follows the existing pattern for typical-price fills and restricted datasets. Fills at an open print that crosses the limit are `EXECUTABLE` and unaffected | BT §6.2, BT §11; RV §6 |
| 5. Intraday data requirement | Price-level modelling (volume at price, queue position, trade-through time) is stated to need intraday trade and quote data: quote-driven paper fills in P9, intraday fill models in P11 | BT §6.2; `PHASE0_FINAL_STATUS.md` §7 |
| 6. Review of "conservative" | The word is accurate only for the price rule. **The ID is not changed.** A rename to fill_limit_range_estimate (version 1) before P5 implementation is proposed as OD-031 for the owner to decide; BT §6.2 explains the current name meanwhile | OPEN_DECISIONS §3 (OD-031); ROADMAP P5 dependencies |
| 7. Tests, references, ADRs | Canary BC-21 added; the P5 canary list now includes BC-21; ADR-0015 amendment 1; owner-decision record addendum with guarantee G-13; checklist and final status updated | TESTING §6; ROADMAP P5; ADR-0015; `PHASE0_OWNER_DECISIONS.md` §6; PHASE0_REVIEW_CHECKLIST §13–§14 |

### Proposed test case (not executed)

**BC-21.** A strategy places limit orders whose fills occur only through the daily range (the open never crosses the limit):

| Configuration | Expected result |
|---|---|
| Default | Run carries `LIMIT_FILL_ESTIMATED`; non-authoritative |
| `allow_estimated_limit_fills = true`, no recorded owner approval | Still non-authoritative |
| Override and recorded approval | Eligible for authoritative status; flagged `LIMIT_FILL_ESTIMATED_APPROVED`; warning still shown |
| Only open-crossing limit fills | No warning |

### Why the new specification is correct

The specification no longer claims more than daily data can show. The fill is labelled an estimate, and its quantity basis is stated. Authoritative results cannot depend on such fills without a visible, pre-registered owner approval. The override does not hide the warning, so readers of any report can see the estimate was used. Price-level realism is assigned to the data that can actually support it (intraday trades and quotes).

### What remains unresolved

- OD-031: whether to rename the model ID before implementation.
- Calibration of the 5 % provisional value (OD-010).
- Price-level limit modelling waits for intraday data (P9/P11).

### Status

**Resolved. ID rename requires an owner decision (OD-031).**

## 2. Restrictions observed

- Documentation only; no production code.
- Approved owner decisions are unchanged (PD-05 keeps 5 %; only its basis is clarified).
- No metric formula or ID changed, and no fill-model ID changed.
- Recorded as finding 11 in PHASE0_REVIEW_CHECKLIST §13 and in `PHASE0_FINAL_STATUS.md`.
- Phase 0 is **not** marked approved.

## 3. Files changed in v0.3.1

**Modified (10):**
- `BACKTESTING_SPEC.md`
- `TESTING_STRATEGY.md`
- `RESEARCH_AND_VALIDATION_SPEC.md`
- `OPEN_DECISIONS.md`
- `DEVELOPMENT_ROADMAP.md`
- `README.md`
- `PHASE0_REVIEW_CHECKLIST.md`
- `PHASE0_OWNER_DECISIONS.md`
- `PHASE0_FINAL_STATUS.md`
- `adr/0015-field-level-execution-information-availability.md`

**Added (1):** `PHASE0_FINAL_REVIEW_RESPONSE.md`.

## 4. Checks

**Executed by the author with review scripts (not QEQ tests):**
- Cross-reference check: 0 problems.
- Mermaid parse: 19 diagrams, 0 failures.
- Text search of every use of the limit-fill model, `EX_POST_RANGE` and the 5 % rate.

**Not executed:** BC-21 and every other QEQ test. No QEQ code exists.

## 5. Clarification (v0.3.2): experiment provenance in the run manifest

*Superseded in part by §6:* the timestamp condition in the `verified_before_results` row below could not be satisfied and was replaced in v0.3.3. The other fields remain.

**Request.** The reviewer confirmed that finding 11 is resolved and asked that the run manifest identify the immutable experiment plan behind each run, so that an approved use of `allow_estimated_limit_fills` can be traced to the owner approval recorded before results were seen.

**Manifest fields added (BACKTESTING_SPEC §11):**

| Field | Content |
|---|---|
| `experiment.experiment_id` | The experiment the run belongs to |
| `experiment.trial_id` | The trial within the experiment |
| `experiment.fold_id` | The walk-forward fold (`null` only for ad-hoc runs, which are never authoritative) |
| `experiment.plan_version` | Version number of the plan snapshot in force |
| `experiment.plan_hash` | SHA-256 of the snapshot's canonical JSON, including its approval records |
| `experiment.plan_frozen_at` | Time the snapshot was frozen (first trial start) |
| `approvals[].approval_id` | Approval record identifier |
| `approvals[].type` | `estimated_limit_fills`, `restricted_data_waiver` or `typical_price_proxy` |
| `approvals[].plan_hash` | Hash of the snapshot containing the approval |
| `approvals[].approved_by`, `approvals[].recorded_at`, `approvals[].reason` | Who approved it, when, and why |
| `approvals[].verified_before_results` | True only if `recorded_at` ≤ `plan_frozen_at` < first trial start |

**Supporting rules:**
- RESEARCH_AND_VALIDATION_SPEC §6.1 defines plan snapshots. They are versioned, hashed and never edited. Approvals live inside snapshots, and a snapshot is frozen at the first trial.
- BACKTESTING_SPEC §11 now counts an estimated-limit-fill approval only if its `approvals[]` entry matches `experiment.plan_hash`, that hash matches the stored snapshot, and `verified_before_results` is true. Otherwise the run stays non-authoritative.

**Unchanged:**
- The two-part approval rule (configuration flag **and** a recorded owner approval).
- The `LIMIT_FILL_ESTIMATED` warning, which stays visible on approved runs alongside `LIMIT_FILL_ESTIMATED_APPROVED`.
- PD-05, metric definitions, fill-model behaviour and all other owner decisions.

**Documents changed:**
- `BACKTESTING_SPEC.md` (BT §6.2 reference to the trace; BT §11 fields and authoritative-run rule)
- `RESEARCH_AND_VALIDATION_SPEC.md` (RV §6 table; new RV §6.1)
- `TESTING_STRATEGY.md` (BC-21 expectations)
- `adr/0015-…` (clarification note)
- `README.md`, `PHASE0_REVIEW_CHECKLIST.md`, `PHASE0_FINAL_STATUS.md`, and this file

**Checks.** The cross-reference check and Mermaid parse were re-run by the author. No code or tests were written or executed.

**Status.** Resolved, pending reviewer confirmation of v0.3.2. Phase 0 is **not** approved.

## 6. Finding 12 (v0.3.3): plan freeze and first-trial ordering

**What was wrong.** v0.3.2 contained a contradiction:
- RV §6.1 froze a plan *when the first trial started*.
- BT §11 required `recorded_at ≤ plan_frozen_at < first_trial_start`.

Both timestamps described the same event, so the strict inequality could never hold. The ordering also relied on timestamp comparison alone.

**Lifecycle now specified (RV §6.1).** All steps are events in the append-only, hash-chained `experiment_event` log. ~~Each has an `event_seq` from one strictly increasing database sequence, assigned when the event is committed.~~ *Superseded in v0.3.4 (§7): this wording was inaccurate, because a database sequence does not hand out numbers in commit order. Current design: every append for an experiment first acquires that experiment's row lock, then draws its `event_seq`, and commits the event and its hash-chain update while still holding the lock. The per-experiment lock — not the sequence — establishes append order, so within an experiment, sequence order equals commit order equals chain order.*
1. `PLAN_SNAPSHOT_CREATED`: immutable, hashed snapshot. Approvals are introduced in a snapshot and take that event's sequence number as `recorded_seq`.
2. `PLAN_FROZEN`: a **distinct, separately committed event**, at most once per experiment, allowed only for the experiment's latest snapshot. `plan_frozen_seq` is its sequence number; `plan_frozen_at` is its UTC commit time (microseconds), kept for audit only.
3. `TRIAL_STARTED`: rejected by the database unless a committed freeze exists with the same `plan_hash`. The trial-start transaction locks the experiment row. *(v0.3.4: the same lock is now mandatory for every event type, not only `TRIAL_STARTED`; see §7.)*
4. `RESULT_RECORDED`: allowed only for a started trial.

After the freeze, no new snapshot is accepted. Approvals therefore always precede the freeze, and the freeze always precedes every trial and every result.

**Verification rule.** `verified_before_results` is true if and only if all of these hold:
- the approval is in the snapshot cited by `experiment.plan_hash`;
- that hash equals the recomputed hash of the stored snapshot;
- that snapshot is the frozen one;
- $\texttt{recorded\_seq} < \texttt{plan\_frozen\_seq} < \texttt{first\_trial\_start\_seq}$;
- the event hash chain verifies.

The three sequence numbers belong to three different events forced into this order, so a correct history always satisfies the inequality, and equal values cannot occur. *(v0.3.4 clarification: the order is forced by the per-experiment append lock — lock, then allocate, then commit while holding the lock — together with the database checks in RV §6.1, not by the sequence alone.)*

**Timestamps.** They are evidence, not ordering. Equal timestamps at any precision are fine. Timestamps that run backwards against sequence order raise `EVENT_CLOCK_ANOMALY`, and the run is non-authoritative until a review is recorded.

**Manifest fields added or changed (BT §11):**
- `experiment.plan_frozen_seq` (new);
- `experiment.plan_frozen_at`, now defined as the freeze event's commit time (audit only);
- `experiment.first_trial_start_seq` (new);
- `experiment.first_trial_started_at` (new);
- `experiment.event_chain_hash` (new);
- `approvals[].recorded_seq` (new);
- `approvals[].recorded_at`, now defined as the commit time of the snapshot event;
- `approvals[].verified_before_results`, now defined by the rule above.

**Preserved:**
- Pre-registration: no approval can be added after the freeze, and no result can exist before the freeze.
- Immutable, hashed snapshots that include their approvals.
- Manifest-to-plan hash verification and approval traceability.
- The two-part approval rule.
- The always-visible `LIMIT_FILL_ESTIMATED` warning.
- PD-05, metric definitions, fill models and owner decisions.

**Examples and tests.**
- RV §6.1 gives a worked lifecycle (sequence numbers 101–105, including identical timestamps on the freeze and the first trial start). It is a proposed fixture and was not executed.
- BC-21 now lists lifecycle cases (a)–(f). They were not executed.

**Documents changed:**
- `RESEARCH_AND_VALIDATION_SPEC.md` (RV §6.1)
- `BACKTESTING_SPEC.md` (BT §11)
- `TESTING_STRATEGY.md` (BC-21)
- `adr/0015-…` (note)
- `README.md`, `PHASE0_REVIEW_CHECKLIST.md`, `PHASE0_FINAL_STATUS.md`, and this file

**Status.** Resolved, pending reviewer confirmation of v0.3.3. Phase 0 is **not** approved.

## 7. Finding 13 (v0.3.4): sequence allocation versus commit order

**What was wrong.** v0.3.3 took `event_seq` from a global database sequence and stated that the sequence was "assigned inside the transaction that commits the event". Sequence values are handed out when requested, not when transactions commit, so a transaction holding a lower number can commit after one holding a higher number. Only `TRIAL_STARTED` was explicitly serialised by the experiment-row lock.

**Locking and allocation guarantees now specified (RV §6.1, append protocol).** Every append of `PLAN_SNAPSHOT_CREATED`, `PLAN_FROZEN`, `TRIAL_STARTED` and `RESULT_RECORDED` runs in its own short transaction:
1. **Lock first:** `SELECT … FOR UPDATE` on the experiment row is the first statement on experiment data. Under PostgreSQL `READ COMMITTED`, a waiter re-reads the latest committed row once it obtains the lock.
2. Read `last_event_seq` and `last_event_hash` from the locked row.
3. Check the lifecycle preconditions.
4. **Allocate after locking:** draw `event_seq` from the sequence only now.
5. Insert the event with `prev_hash = last_event_hash` and the new `event_hash`, and update the row's head fields.
6. **Commit while holding the lock:** the lock is released only at commit, so the event and its chain update become visible together.

**Database checks in the same transaction.** The insert is rejected unless `event_seq > last_event_seq` and `prev_hash` matches. A non-conforming writer therefore cannot commit out of order.

**Commit-order guarantee.**
- Within one experiment, `event_seq` order = commit order = hash-chain order.
- The guarantee comes from the per-experiment lock and the checks, **not** from the sequence alone.
- Different experiments use different locks and proceed concurrently; their numbers interleave, and nothing depends on cross-experiment order.
- Gaps (rollbacks, caching, other experiments) are permitted; numbering need not be consecutive.

**Operational rules.**
- Append transactions contain only the write, never long work such as a backtest.
- Multi-experiment transactions lock in ascending `experiment_id` order.
- A lock timeout aborts the append and the caller retries.

**Verification.** The rule is unchanged except for one addition to rule 5: `event_seq` must strictly increase along the chain's `prev_hash` links. Pre-registration (approval < freeze < first trial, no new plan version after the freeze), plan hashing and manifest traceability are unchanged.

**BC-21.** New cases (g)–(j):
- (g) two concurrent appends to one experiment are serialised;
- (h) a rollback leaves an accepted gap;
- (i) a writer that drew its number before locking is rejected;
- (j) different experiments proceed concurrently.

These are proposed test cases and were not executed.

**Documents changed:**
- `RESEARCH_AND_VALIDATION_SPEC.md` (RV §6.1)
- `TESTING_STRATEGY.md` (BC-21)
- `adr/0015-…` (note)
- `README.md`, `PHASE0_REVIEW_CHECKLIST.md`, `PHASE0_FINAL_STATUS.md`, and this file

`BACKTESTING_SPEC.md` is unchanged: its manifest fields and its reference to RV §6.1 still apply.

**Status.** Resolved, pending reviewer confirmation of v0.3.4. Phase 0 is **not** approved.
