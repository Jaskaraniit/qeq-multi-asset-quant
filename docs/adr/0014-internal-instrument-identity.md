# ADR-0014: Internal instrument identity with time-ranged external identifiers

| Field | Value |
|---|---|
| Status | Proposed (pending owner decision) |
| Date | 2026-12-18 |
| Deciders | Owner (Jaskaran Singh) |
| Related | DATA_ARCHITECTURE §4.3 |

## Context

Tickers are reused, renamed and differ across venues and providers; ISINs change with some corporate actions; the same economic instrument can list on several venues. Joining on tickers silently mixes different companies over time.

## Decision

Every instrument has an internal, never-reused `instrument_id`. Listings (venue + symbol) and external identifiers (ISIN, FIGI, ticker@MIC, provider IDs) are stored with validity ranges, and symbol resolution is always performed as-of a date. Market data is keyed by `listing_id`; positions and analytics by `instrument_id`.

## Alternatives considered

- Ticker as primary key — rejected: ticker reuse and changes corrupt history.
- A single external identifier (e.g. ISIN) as primary key — rejected: not available for all asset classes (FX, many digital assets, some derivatives) and not stable across all corporate actions.

## Consequences

+ Survives ticker changes, reuse and multi-venue listings; supports PIT universes.
− Identifier mapping becomes a first-class ingestion task with its own quality checks.
