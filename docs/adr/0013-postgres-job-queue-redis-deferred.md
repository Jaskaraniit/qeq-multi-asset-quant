# ADR-0013: PostgreSQL-backed job queue; Redis deferred

| Field | Value |
|---|---|
| Status | Proposed (pending owner decision) |
| Date | 2026-12-18 |
| Deciders | Owner (Jaskaran Singh) |
| Related | SYSTEM_ARCHITECTURE §7; TECH_STACK §3.6 |

## Context

Long-running work (ingestion, backtests, sweeps) needs durable background processing from P8. A broker such as Redis adds a stateful component to operate, back up and secure.

## Decision

Implement the job queue on PostgreSQL (`SELECT … FOR UPDATE SKIP LOCKED`, directly or via a maintained Postgres-backed library selected in P8), so jobs commit atomically with the records that create them. Use `LISTEN/NOTIFY` for lightweight notifications. Introduce Redis only if a trigger occurs: live market-data fan-out to multiple consumer processes beyond Postgres' capability, or sustained job throughput above roughly 100 per second.

## Alternatives considered

- Celery/Dramatiq with Redis from P8 — rejected for now: more moving parts without a measured need.
- Cron + scripts — rejected: no durability, retries or visibility.

## Consequences

+ One fewer service; transactional job creation; simple backups.
− Lower ceiling on throughput and pub/sub latency; acceptable at QEQ's scale, with defined triggers to revisit.
