# QEQ — Security and Reliability Requirements

| Field | Value |
|---|---|
| Status | Accepted with Phase 0 (owner, 2026-12-19) — requirements only, nothing implemented |
| Version | 0.1.0 (2026-12-18) |
| Related | `EXECUTION_ENGINE_SPEC.md` §10–§13, `TESTING_STRATEGY.md` §10, ADR-0011, ADR-0013 |

## 1. Purpose

Specify how QEQ protects capital, credentials, data and the integrity of its records, and how it stays correct and recoverable when components fail. Requirements are phased: research-only phases need little; anything that touches a broker needs a lot.

## 2. Threat model

### 2.1 Assets

| Asset | Why it matters |
|---|---|
| Broker credentials and sessions | Direct access to capital |
| Capital in brokerage accounts | Financial loss |
| Order, ledger and audit records | Correctness, dispute resolution, compliance |
| Market data under licence | Licence breach if redistributed |
| Strategy code, research results | Intellectual property |
| Owner's personal data (account identifiers, tax data) | Privacy |

### 2.2 Threats (STRIDE-oriented)

| Threat | Example | Primary controls |
|---|---|---|
| Spoofing | Unauthenticated API call submits orders | Authentication on every endpoint (§3); loopback binding locally; order entry only via authenticated REST with idempotency keys |
| Tampering | Edited ledger or audit rows; modified config enabling live trading | Append-only audit with hash chain (§6); DB role permissions; two-source live gates (EXEC §10) |
| Repudiation | "I never armed live trading" | Audit entries with actor, step-up authentication for sensitive actions |
| Information disclosure | Broker API key committed to git or written to logs | Secret store (§4); secret scanning; log redaction |
| Denial of service | Broker rate-limit exhaustion; runaway job queue | Rate limiting in pre-trade checks; job concurrency limits |
| Elevation of privilege | Research role arms live trading | RBAC (§3.2); separate trading daemon with sole credential access |
| Supply chain | Malicious or compromised package | Lockfile with hashes; minimal dependencies; `pip-audit`; pinned container digests |
| Runaway algorithm | Bug sends repeated orders | Pre-trade checks (RISK §11), kill switch (EXEC §11), broker-side limits as a second line |
| Endpoint compromise | Malware on the Windows development machine | Disk encryption; credentials never on research machines for live accounts once P10 runs on a dedicated host; OS keyring |

## 3. Authentication and authorisation

### 3.1 Authentication

| Phase | Mechanism |
|---|---|
| P1–P7 | No network service; CLI/notebooks run as the OS user |
| P8–P10 (single user, local) | API binds to `127.0.0.1` by default; local user account with password hashed by Argon2id; short-lived session tokens (HTTP-only, SameSite=strict cookies for the UI); CSRF protection on state-changing requests |
| P13 (multi-user, hosted) | OpenID Connect with an external identity provider (OD-012); MFA mandatory for trader, risk-officer and administrator roles |
| All | **Step-up re-authentication** (re-enter credentials / MFA) for: creating a live authorisation, arming live trading, resetting the kill switch, changing hard limits, adding broker credentials |

### 3.2 Authorisation (role-based)

| Permission | Researcher | Portfolio manager | Trader | Risk officer | Admin |
|---|---|---|---|---|---|
| Read data, run research/backtests | ✓ | ✓ | ✓ | ✓ | — |
| Create/approve target portfolios | — | ✓ | — | — | — |
| Approve manual tickets / cancel orders | — | — | ✓ | — | — |
| Trigger kill switch | — | ✓ | ✓ | ✓ | — |
| Reset kill switch | — | — | — | ✓ | — |
| Manage risk limits | — | — | — | ✓ | — |
| Create live authorisation | — | — | — | ✓ | — |
| Arm / disarm a live session | — | — | ✓ | ✓ | — |
| Manage users, credentials, deployments | — | — | — | — | ✓ |

- In single-user mode, the owner holds all roles, but role checks still execute (so multi-user needs no redesign) and sensitive actions still require step-up confirmation.
- In multi-user mode, separation of duties is configurable: the person creating a live authorisation cannot be the only approver of their own limit increases.
- Administrators have no trading permissions by default.
- Every authorisation decision on sensitive endpoints is logged.

## 4. Secrets and credential protection

| Requirement | Detail |
|---|---|
| Storage | Local: OS keyring (Windows Credential Manager / macOS Keychain / Secret Service) via `qeq.infra.secrets`; hosted: cloud secret manager (OD-012). Never in the repository, config files, environment files committed to git, logs, run manifests, notebooks or the database in plaintext |
| Scope | Broker keys **trade-only** (no withdrawals/transfers) where the broker supports scoping; IP allow-listing where supported; separate keys for paper/sandbox and live |
| Access | Only the trading daemon process can read trading credentials; API and workers cannot |
| Rotation | Every 90 days or per broker policy, and immediately on suspicion of compromise (runbook §14) |
| Detection | gitleaks in pre-commit and CI; log redaction filters for known secret patterns and account numbers (show last 4 characters only) |
| Data provider keys | Separate from broker keys; read-only scopes |

## 5. Encryption

- **In transit:** TLS 1.2+ for every non-loopback connection (API, database when remote, broker and data APIs). Loopback-only local API in P8–P10 may use plain HTTP.
- **At rest:** full-disk encryption required on any machine holding QEQ data or credentials (e.g. BitLocker on Windows); managed database and object storage encryption in hosted deployments; **backups encrypted** before leaving the host (§10).
- **Application-level:** broker account identifiers stored encrypted or masked; encryption keys held in the secret store, not the database.

## 6. Audit logging

- Table `audit_log` in PostgreSQL; the application's database role has `INSERT` and `SELECT` only on it (no `UPDATE`/`DELETE`); schema changes to it require the migration role.
- **Hash chain:** $h_n = \text{SHA-256}(h_{n-1} \,\|\, \text{canonical\_json}(\text{entry}_n))$; each entry stores $h_n$. A nightly job verifies the chain; the latest hash is anchored daily outside the database (e.g. written to the encrypted backup set and an append-only file on a separate disk).
- **Events audited:** order state transitions; risk decisions; limit changes; live authorisations; arming/disarming; kill-switch triggers and resets; reconciliation breaks and resolutions; manual ledger adjustments; configuration changes affecting execution or risk; user and role changes; credential additions/rotations (metadata only); data corrections applied manually.
- **Entry fields:** sequence number, timestamp (UTC), actor (user ID or process identity), action, target entity, correlation ID, payload (canonical JSON, redacted), previous hash, hash.
- **Retention:** indefinite by default for trading-related entries; the legally required minimum is part of OD-022.

## 7. Error handling

- Typed exception hierarchy (`QeqError` → `DataError`, `QuantError`, `AllocationError`, `RiskRejection`, `ExecutionError`, `LookAheadError`, `ConfigurationError`, …); no bare `except`; errors are never swallowed.
- Engines raise; application services translate to user-facing results; the API returns RFC 9457 problem details without stack traces; full details go to logs with the correlation ID.
- **Fail closed** in risk and execution paths (EXEC §2); **fail loud** in research paths (a metric that cannot be computed returns a status, a backtest that cannot proceed aborts with a clear reason).
- Retries only for operations declared idempotent, with exponential backoff and jitter and a bounded attempt count; adapters wrap remote calls in circuit breakers.

## 8. Observability

| Signal | Content | Phase |
|---|---|---|
| Logs | Structured JSON (structlog); fields: timestamp, level, module, correlation ID, run/job/order ID; no secrets | P1 |
| Metrics | Job durations and failures, queue depth, data freshness per dataset, ingestion issue counts, pre-trade latency and rejects by reason, order latencies, reconciliation breaks, open orders, armed state, limit utilisation | P8–P9 (Prometheus format) |
| Traces | Request → job → engine spans | P13 (OpenTelemetry) |
| Health | `/health/live`, `/health/ready` (DB, store, adapters, data freshness) | P8 |
| Alerts | Kill-switch trigger, hard limit breach, reconciliation break, adapter disconnect, data staleness, backup failure, audit-chain verification failure | P9 (in-app), external channels OD-020 |

## 9. Database migrations

- Alembic migrations in `migrations/`, reviewed like code; every migration has an automated test (upgrade on an empty DB and on a DB seeded with fixtures).
- Production policy: forward-only; destructive changes use expand → migrate → contract across releases; a verified backup precedes every migration.
- Migrations that touch trading tables require the trading daemon to be stopped (paper) or **disarmed and flat or reconciled** (live).
- Parquet datasets are never migrated in place: a schema change produces a new dataset version with a documented transformation from the old one.

## 10. Backup and recovery

| Data | Method | RPO | RTO |
|---|---|---|---|
| PostgreSQL (P2–P9) | Nightly `pg_dump`, encrypted, copied off-host; 30 daily + 12 monthly retained | 24 h | 1 day |
| PostgreSQL (P10+ live) | Continuous WAL archiving / point-in-time recovery (or managed equivalent) + nightly dumps | ≤ 5 min | ≤ 30 min (broker remains the source of truth for executions; reconciliation after restore) |
| Raw and curated Parquet | Immutable files → incremental, checksum-verified copy to a second location (3-2-1 rule) | 24 h | 1 day |
| Run outputs | Same as curated; may be regenerated from manifests if lost | 7 days | Best effort |
| Configuration | In git | — | — |
| Secrets | Documented re-provisioning procedure (keys can be re-issued by brokers/providers) | — | 1 day |

**Restore drills** at least once per release (NFR-013): restore DB and data store to a clean machine, verify audit hash chain, re-run a reference backtest from its manifest and compare hashes.

## 11. Fault tolerance

- **Idempotency** for job handlers and order submission (client order IDs).
- **Write-ahead intent:** state is persisted before any external side effect (EXEC §13).
- **Safe states:** on any unexpected condition the trading daemon cancels open orders where possible and disarms; research processes abort cleanly.
- **Isolation:** the trading daemon is independent of API and workers; a UI or worker crash cannot affect order handling.
- **Graceful degradation:** if workers are down, the UI remains read-only; if market data is stale, trading halts but monitoring continues.
- **Defence in depth:** broker-side risk settings (where available) configured at or below QEQ limits as a second line.
- **Live host resilience (P10):** dedicated always-on host, UPS or cloud instance, network monitoring, NTP synchronisation (OD-012).

## 12. Reproducible deployments

- Python dependencies locked with hashes (`uv.lock`); frontend dependencies locked (`package-lock.json`).
- Container images built from the lockfiles with pinned base-image digests, tagged with the git SHA; images are immutable artefacts promoted across environments.
- SBOM generated for each release image (P13).
- Configuration as code (`configs/`), environment-specific values injected at deploy time; secrets only from the secret store.
- Infrastructure as code for hosted environments (P13, tooling under OD-012).
- A release is a tagged commit + image digests + migration version + configuration hash, recorded in a release log.

## 13. Security testing

| Test | Frequency |
|---|---|
| Static analysis (Bandit, Ruff security rules) | Every push |
| Dependency audit (`pip-audit`, `npm audit`) | Every push + nightly |
| Secret scanning (gitleaks) | Pre-commit + every push |
| Authorisation matrix tests (every endpoint × role) | Every push (P8+) |
| No-secrets-in-logs/manifests tests | Every push |
| Live-gate tests (EXEC §14) | Every push (P9+) |
| Container image scan | Each image build (P13) |
| Audit-chain tamper test (modify a row → verification fails) | Every push (P9+) |
| External review / penetration test of hosted deployment | Before P13 go-live |

## 14. Incident response

| Severity | Examples | Immediate actions |
|---|---|---|
| SEV-1 | Suspected credential compromise; runaway orders; unexplained position at broker | Kill switch (global); revoke/rotate keys at the broker; contact broker if needed; preserve logs and audit; postmortem |
| SEV-2 | Reconciliation break; data corruption detected; audit-chain verification failure | Halt automated trading for affected accounts; investigate from audit and raw data; restore from backup if needed |
| SEV-3 | Job failures; data provider outage | Retry/queue; notify; document |

Runbooks for each SEV-1/SEV-2 scenario are written in P9 and rehearsed before P10. Postmortems are blameless and produce tracked actions.

## 15. Privacy

Personal data is limited to the owner's identity, broker account metadata and tax-relevant records. In multi-user mode (P13), applicable data-protection law (e.g. India's Digital Personal Data Protection Act, 2023, and others depending on users' locations) must be assessed (part of OD-022); data minimisation and per-user data separation apply.
