# ADR-0001: Record architecture decisions

| Field | Value |
|---|---|
| Status | Proposed (pending owner decision) |
| Date | 2026-12-18 |
| Deciders | Owner (Jaskaran Singh) |
| Related | — |

## Context

QEQ is built by one developer over many phases with independent review. Decisions made early (storage, timing semantics, accounting precision) are expensive to reverse, and the reasoning behind them is easily forgotten.

## Decision

Record every architecturally significant decision as an ADR in `docs/adr/`, numbered sequentially, using this format (context, decision, alternatives, consequences). ADRs are immutable once accepted; a change of mind is a new ADR that supersedes the old one, and the old one's status is updated to "Superseded by ADR-NNNN". All ADRs in this set start as *Proposed* and become *Accepted* only by owner decision.

## Alternatives considered

- No formal records (decisions live in code and chat history) — rejected: reasoning is lost and reviewers cannot check consistency.
- A single design document that is edited in place — rejected: loses the history of why things changed.

## Consequences

+ Reviewers and future contributors can see why the system looks the way it does.
+ Supersession makes reversals explicit.
− Small writing overhead per decision.
