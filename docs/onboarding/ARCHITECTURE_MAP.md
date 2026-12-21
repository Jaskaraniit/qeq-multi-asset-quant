# QEQ — Architecture map (end of Phase 1)

| Field | Value |
|---|---|
| Status | Onboarding document (P1-I16): where things are, and what may import what. The full design is in `docs/SYSTEM_ARCHITECTURE.md` |
| Version | 0.1.0 (2026-12-21) |

## 1. Packages present in Phase 1

| Package | Holds | May import (contracts C1, C9) |
|---|---|---|
| `qeq.core` | Errors, time and clocks, IDs, canonical serialization, money and FX, quantities and prices, the float boundary, enums, ports (`Clock`, `IdGenerator`, `RandomSource`, `UnitOfWork`) | nothing else in `qeq` |
| `qeq.assets` | `ContractSpec`, tick tables, settlement; the protocols `ExposureModel`, `ContractValidation` and `ShortSaleRule`; instruments; the equity and ETF modules | `core` |
| `qeq.data` | Market-data and corporate-action records (`data/model`); reference-data repository ports (`data/ports.py`) | `core`, `assets` |
| `qeq.execution` | Order intent, execution-report and fill records (no state machine) | `core`, `assets`, `accounting`, `risk` |
| `qeq.accounting` | Positions, cash balances, account and portfolio references (no ledger) | `core`, `assets` |
| `qeq.infra` | Configuration, logging, the in-memory persistence adapters | `core`, `data`, `execution`, `app` |
| `qeq.cli` | The `qeq` command | `app`, `core` |
| `qeq.bootstrap`, `qeq.schema_catalog` | The composition root; the registry of every persisted type | everything; nothing imports them |

The other packages (`quant`, `portfolio`, `risk`, `backtest`, `research`, `validation`, `app`, `api`) exist as empty skeletons for later phases.

## 2. Rules enforced in CI

| Rule | Enforced by |
|---|---|
| Import graph (24 contracts) | `nox -s contracts` (import-linter) |
| No wall clock, randomness or UUID generation outside their components; no float conversion outside `qeq.core.analytics` | `nox -s static` (`tools/check_static.py`) |
| Types that must not mix (IDs, money, prices and quantities) | `nox -s typing_negative` |
| Encoded forms do not drift | `nox -s schema_drift`, `nox -s repro` |
| No asset-class names in kernel logic; no point-in-time logic in data records; no state code in `qeq.execution` | `tests/static/` |

## 3. Where a value goes

1. A price, a quantity or money enters as `Decimal`. It stays exact through accounting, and becomes `float64` only through `to_analytics_float` and `to_analytics_array`.
2. A record is encoded to canonical JSON (ADR-0019), hashed, and stored by a repository behind a `UnitOfWork`. Phase 1 stores it in memory; Phase 2 adds PostgreSQL behind the same contract suite.

## Change log

| Version | Change |
|---|---|
| 0.1.0 (2026-12-21) | Created by P1-I16 |
