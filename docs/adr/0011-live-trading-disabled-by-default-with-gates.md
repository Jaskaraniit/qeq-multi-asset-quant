# ADR-0011: Live trading disabled by default, enabled only through multiple independent gates

| Field | Value |
|---|---|
| Status | Proposed (pending owner decision) |
| Date | 2026-12-18 |
| Deciders | Owner (Jaskaran Singh) |
| Related | EXECUTION_ENGINE_SPEC §5, §10, §11; RISK_ENGINE_SPEC §11 |

## Context

Software defects, configuration mistakes or compromised credentials can cause rapid financial loss. The brief requires live trading to be disabled by default and to need explicit configuration and risk authorisation.

## Decision

Live orders can reach a broker only if all of six gates hold (EXECUTION_ENGINE_SPEC §10): configuration flag, independent host environment flag, certified adapter with trade-only credentials, valid time-limited account authorisation by the risk-officer role, clean pre-flight checks (including a paper-trading track record for automated strategies), and a human-armed session with the kill switch inactive. The router re-verifies key gates on every order. One order state machine and mandatory pre-trade checks apply to paper and live alike.

## Alternatives considered

- A single "live mode" flag — rejected: one mistake enables real trading.
- Manual-only live trading forever — not required; automated mode is allowed per strategy version once its track record and authorisation exist.

## Consequences

+ Multiple independent failures are needed before an unintended live order is possible.
+ Every enablement is attributable and time-limited.
− Operational friction (arming per session); intentional.
