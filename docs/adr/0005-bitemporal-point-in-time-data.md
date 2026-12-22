# ADR-0005: Bitemporal, point-in-time data model

| Field | Value |
|---|---|
| Status | Proposed (pending owner decision) |
| Date | 2026-12-18 |
| Deciders | Owner (Jaskaran Singh) |
| Related | DATA_ARCHITECTURE §5; BACKTESTING_SPEC §4 |

## Context

Backtests are only as honest as the data they see. Providers correct data after the fact; corporate actions, index memberships and classifications are announced at specific times; historical files rarely carry publication times.

## Decision

Every stored fact carries valid/event time and knowledge time (`available_at` for market data, `recorded_at` for reference data). Corrections are new revisions, never overwrites. All engine data access goes through a `PitReader` that returns, for a knowledge time K, the latest revision known at K. For historical data without publication times, a documented modelled availability rule is applied and recorded in snapshot metadata.

## Alternatives considered

- Latest-only data with overwrite — rejected: makes look-ahead through corrections invisible and runs irreproducible.
- Unitemporal versioning (snapshots only) — rejected: cannot express that a correction arrived later than the original value within one snapshot.

## Consequences

+ Look-ahead via corrections, late corporate actions and late classifications is structurally prevented.
+ Any past knowledge state can be reconstructed.
− More complex queries and storage; every reader must go through the PIT layer.
− Modelled availability for backfilled history is an assumption, recorded explicitly.

## Amendment 1 (2026-12-19, proposed) — availability classes and revision basis

*Reason:* independent review finding 5. Modelled availability times for historical backfills were not distinguished from observed ones, so reports could overstate how point-in-time the data really is.

*Decision added:*
- Every record carries an `availability_class` (`OBSERVED`, `PROVIDER_REPORTED`, `MODELLED`, `UNKNOWN`).
- Every batch carries a `revision_basis` (`VINTAGED`, `FIRST_RELEASE`, `LATEST_ONLY`, `UNKNOWN`).
- Data read by decision views determines a run-level PIT confidence label. `UNKNOWN` availability makes a run non-authoritative. High-revision-risk `LATEST_ONLY` data requires a recorded owner waiver.
- Historical data downloaded later is never classed `OBSERVED`.
- Specification: DATA_ARCHITECTURE §5.2.

*Consequences:* reports state honestly when point-in-time behaviour is modelled or restated. A per-row class column and profile accounting in the `PitReader` add a small storage and compute cost. Most R1 runs on free data will be labelled `PIT_MODELLED` or `PIT_RESTATED`.

*Owner decision (2026-12-19):* the revision-risk categories used by amendment 1 were provisionally accepted (OD-029); each provider and dataset must be assessed individually before P2. The ADR remains **Proposed**.

*Owner decision (2026-12-22, P2-D15):* the assessment and the owner's approval are required before *authoritative use* of each dataset, no longer before P2. The ADR remains **Proposed**.
