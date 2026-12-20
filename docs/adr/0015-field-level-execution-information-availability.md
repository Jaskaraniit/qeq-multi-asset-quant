# ADR-0015: Field-level information availability for execution models

| Field | Value |
|---|---|
| Status | Proposed (pending owner decision) |
| Date | 2026-12-19 |
| Deciders | Owner (Jaskaran Singh) |
| Related | BACKTESTING_SPEC §4.1, §6; DATA_ARCHITECTURE §4.5; ADR-0005, ADR-0006, ADR-0010 |

## Context

A daily bar is not one fact available at one time. Its open is observable at the open, while its high, low, volume and VWAP are known only after the close. The v0.1.0 draft treated the execution session's bar as one unit. As a result, a next-open fill could be capped by that session's full volume, and blocked by a close-based price-band check: information that did not exist at the open (independent review finding 6).

## Decision

- Market data has two read paths. The **decision view** works at record level, using `available_at`. The **execution view** works at **field level**, using declared per-field availability per dataset.
- Each fill model declares its execution instant or window, the fields it reads, and the class of price it produces (`EXECUTABLE`, `EX_POST_ESTIMATE`, `EX_POST_RANGE`, `UNREALISTIC`). A declaration that reads a field not yet available at that instant is rejected, and run-time reads are checked again.
- Ex-post fields can be used only by models whose window ends at the close; such fills are booked at the close.
- Only two listed *implied facts* (IF-1, IF-2) may carry later information to an earlier instant. Each is exactly true at that instant.

## Alternatives considered

- Keep bar-level availability and document the approximation. Rejected: the leakage is silent and can be favourable to the strategy.
- Forbid ex-post fields entirely. Rejected: VWAP-style and resting-limit orders are common, and with honest labelling ex-post estimates are a reasonable model for them.

## Consequences

+ Open fills cannot depend on anything that happened after the open. This is enforced by construction and by canaries BC-13 to BC-17.
+ Reports show how much traded value used executable versus estimated prices.
− Fill models are more complex, and per-dataset field metadata must be maintained.
− Opening-auction capacity is unknown in daily data. A conservative prior-ADV cap is used, with calibration under OD-010.

## Amendment 1 (2026-12-19, proposed) — resting limit fills

*Reason:* final independent review finding 11. A fill inferred from the daily range is an `EX_POST_RANGE` *estimate*: total session volume does not establish volume at the limit, queue priority or executable liquidity.

*Decision added:* runs containing such fills carry `LIMIT_FILL_ESTIMATED` and are non-authoritative by default. An owner-approved override (`allow_estimated_limit_fills`, recorded in the experiment plan before results) makes them eligible, flagged `LIMIT_FILL_ESTIMATED_APPROVED`, and the warning stays. Price-level realism requires intraday trade and quote data (P9/P11). Specification: BACKTESTING_SPEC §6.2. The ADR remains **Proposed**.

*Clarification (2026-12-19):* the approval is traceable from each run manifest through `experiment.plan_hash` and `approvals[]` (BACKTESTING_SPEC §11; RESEARCH_AND_VALIDATION_SPEC §6.1). The two-part rule is unchanged.

*Clarification (2026-12-19, v0.3.3):* approval verification uses the experiment event sequence (`recorded_seq < plan_frozen_seq < first_trial_start_seq`) with hash checks, not timestamps; the freeze is a distinct event that precedes any trial start (RESEARCH_AND_VALIDATION_SPEC §6.1).

*Clarification (2026-12-19, v0.3.4):* experiment event appends are serialised per experiment (lock the experiment row, then allocate the sequence number, then commit the event and chain update while holding the lock), so sequence order equals commit order within an experiment (RESEARCH_AND_VALIDATION_SPEC §6.1).
