# ADR-0016: Execution-report journal with order status derived from it

| Field | Value |
|---|---|
| Status | Proposed (pending owner decision) |
| Date | 2026-12-19 |
| Deciders | Owner (Jaskaran Singh) |
| Related | EXECUTION_ENGINE_SPEC §5.2–§5.6, EXECUTION_ENGINE_SPEC §13–§14; ADR-0011 |

## Context

Broker execution reports are asynchronous. They can be duplicated, arrive out of order, report fills before acknowledgements, and race with cancels. The v0.1.0 state machine applied reports as transitions in arrival order. It had no path for a fill before an acknowledgement, and it re-opened cancelled orders on late fills (independent review finding 8). A transition-driven design can also lose executions when a report arrives in a state that does not expect it.

## Decision

- Every broker message is appended to an **execution-report journal** before any status processing. Duplicates are detected by execution ID (or a deterministic synthetic ID) and kept for audit with no effect. Orphan reports are kept and raise a reconciliation break.
- Every unique fill is booked to the ledger exactly once, whatever the order's status.
- The order's status is a **projection** derived by ordered precedence rules from the set of unique reports plus QEQ's own lifecycle events. It therefore does not depend on arrival order.
- Terminal statuses never revert to active ones. Late fills update quantities. Overfills and contradictions produce `Anomalous` and trigger the account kill switch.
- After a restart, statuses are rebuilt from the journal, following the recovery procedure in EXEC §5.6.

## Alternatives considered

- Transition-only state machine with ordering by broker sequence. Rejected: not every broker supplies sequence numbers, and unexpected reports would need ad-hoc handling.
- Full event sourcing of the entire trading domain. Not needed: journaling execution reports alone gives the required guarantees with less machinery.

## Consequences

+ No execution is lost. Outcomes are deterministic and testable (ES-01 to ES-13, plus permutation properties).
+ Crash recovery is simple: recompute from the journal.
− Status derivation logic must be specified and tested carefully.
− The journal grows indefinitely; retention follows the trading-record policy (OD-022).
