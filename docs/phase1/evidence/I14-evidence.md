# P1-I14 — Acceptance evidence (author-produced)

| Field | Value |
|---|---|
| Produced | 2026-12-21, by the implementer (author role, PHASE1_ACCEPTANCE_CRITERIA §1), from a **local Linux x86-64 run** (CPython 3.13.18, `uv run --locked nox`) on a clean checkout of commit **`d2d302b7c9de72f777f497b230a131d95862ffba`** (branch `phase-1/P1-I14`, stacked on the verified P1-I13 head `5b51751`; see ACCEPTANCE_EXCEPTIONS.md) |
| Commits | `d2d302b7c9de72f777f497b230a131d95862ffba` is the implementation. The next commit adds only this evidence file. Pull request #14 records that final head and its Windows and Linux CI runs |
| Status | **Self-reviewed; not independently reviewed. Not accepted by the owner.** Owner-local IG-3 not performed: owner-authorised exception, recorded in `ACCEPTANCE_EXCEPTIONS.md` |
| `uv.lock` | SHA-256 `2e868b7b00593fac694f82770edc4c87ad7a1c966e958495eb5dd228b1bd86a5`, unchanged from `main`. No dependency added or changed |

## 1. Test results

`1543` tests: **1543 passed, 0 failed, 0 skipped, 0 xfailed**.

| Test file | Tests |
|---|---|
| `tests/golden/test_loader.py` | 39 |
| `tests/property/assets/test_sizing_props.py` | 3 |
| `tests/property/core/test_money_props.py` | 12 |
| `tests/property/core/test_quantity_props.py` | 7 |
| `tests/property/test_roundtrip_all.py` | 3 |
| `tests/static/test_execution_has_no_state_logic.py` | 11 |
| `tests/static/test_float_boundary.py` | 18 |
| `tests/static/test_no_asset_class_names.py` | 20 |
| `tests/static/test_no_pit_logic.py` | 11 |
| `tests/static/test_randomness_and_uuid.py` | 13 |
| `tests/static/test_wall_clock.py` | 23 |
| `tests/test_smoke.py` | 3 |
| `tests/tools/test_check_coverage.py` | 21 |
| `tests/tools/test_check_docs.py` | 62 |
| `tests/tools/test_check_negative_typing.py` | 8 |
| `tests/tools/test_check_static.py` | 38 |
| `tests/tools/test_export_schemas.py` | 5 |
| `tests/tools/test_import_contracts.py` | 47 |
| `tests/unit/accounting/test_positions.py` | 15 |
| `tests/unit/assets/test_base.py` | 56 |
| `tests/unit/assets/test_equity.py` | 29 |
| `tests/unit/assets/test_etf.py` | 1 |
| `tests/unit/assets/test_instrument.py` | 24 |
| `tests/unit/assets/test_multi_asset_readiness.py` | 17 |
| `tests/unit/cli/test_main.py` | 9 |
| `tests/unit/core/test_analytics.py` | 48 |
| `tests/unit/core/test_calendar.py` | 62 |
| `tests/unit/core/test_errors.py` | 98 |
| `tests/unit/core/test_ids.py` | 62 |
| `tests/unit/core/test_money.py` | 153 |
| `tests/unit/core/test_quantity.py` | 34 |
| `tests/unit/core/test_serialization.py` | 194 |
| `tests/unit/core/test_time.py` | 95 |
| `tests/unit/data/test_corporate_actions.py` | 45 |
| `tests/unit/data/test_market.py` | 35 |
| `tests/unit/execution/test_orders.py` | 59 |
| `tests/unit/infra/test_config.py` | 61 |
| `tests/unit/infra/test_logging.py` | 66 |
| `tests/unit/test_bootstrap.py` | 11 |
| `tests/unit/test_schema_catalog.py` | 25 |

### 1.1 What the tests cover (task breakdown P1-I14)

| Requirement | Tests |
|---|---|
| Register all P1 types | `qeq.schema_catalog.build_schema_registry()` registers 20 schemas, all at v1. `test_every_schema_constant_is_registered` compares the registry with every `*_SCHEMA` constant read from the source. The hash-only configuration envelope is excluded by name |
| A missing registration fails a completeness test | `test_every_schema_constant_is_registered`; `test_a_missing_registration_is_detected`; `test_every_schema_has_instances_and_a_golden_hash`; `test_every_schema_has_a_strategy` |
| Generated valid instances round-trip exactly | `tests/property/test_roundtrip_all.py`: strategies built from the constructors (the risk row) for all 20 schemas, plus exponent preservation for money. `test_instances_round_trip` (canonical and rich instances) |
| JSON Schema export, committed; CI fails on drift | `schemas/*.v1.json` (20 files); new nox session `schema_drift` (the 14th) and CI step. `tests/tools/test_export_schemas.py`: the committed files are in step, and a changed, missing or extra file is reported |
| Golden hashes for one canonical instance of each type | `tests/golden/cases/hashes/H001`–`H020`, checked by `test_golden_hash`. The values were typed in by hand and encoded with the standard `json` module, independently of QEQ |
| The schema-version bump rule is documented | CONTRIBUTOR_GUIDE section 14; PHASE1_ARCHITECTURE_DECISIONS section 3.27 |

### 1.2 Decision

- **P1-D32** (PHASE1_ARCHITECTURE_DECISIONS section 3.27): decided under the owner's delegation; not an owner approval.
- **Gate count:** the nox suite now has 14 sessions.

## Coverage (`nox -s coverage`)

`0 floor(s) missed in 50 file(s)`. No coverage exclusions were added.

| File | Statements | Missed | Branches | Missed branches | Line | Branch | Floor (line / branch) |
|---|---|---|---|---|---|---|---|
| `src/qeq/schema_catalog.py` | 56 | 0 | 0 | 0 | **100.0 %** | **100.0 %** | no floor row (measured) |
| `src/qeq/core/serialization.py` | 279 | 0 | 102 | 0 | **100.0 %** | **100.0 %** | `qeq.core.serialization`: 95 % / 90 % |
| `tools/export_schemas.py` | 72 | 1 | 22 | 2 | **98.6 %** | **90.9 %** | `tools/`: 85 % / 75 % |

## Nox sessions

| Session | Result |
|---|---|
| `lint` | success |
| `format_check` | success |
| `types` | success |
| `contracts` | success |
| `static` | success |
| `typing_negative` | success |
| `schema_drift` | success |
| `docs_check` | success |
| `tests` | success |
| `coverage` | success |
| `lock_check` | success |
| `audit` | success |
| `build` | success |
| `evidence` | success |

- **Contracts:** `Contracts: 24 kept, 0 broken.`.
- **Static:** `0 problem(s) in 45 file(s); rules: WALL-CLOCK, RANDOMNESS, UUID-GEN, FLOAT-BOUNDARY`.
- **Negative typing:** `0 problem(s); 3 file(s), 35 expected error(s) reported`.
- **Audit:** 71 packages audited on this platform, 0 vulnerable.
