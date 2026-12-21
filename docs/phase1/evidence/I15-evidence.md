# P1-I15 — Acceptance evidence (author-produced)

| Field | Value |
|---|---|
| Produced | 2026-12-21, by the implementer (author role, PHASE1_ACCEPTANCE_CRITERIA §1), from a **local Linux x86-64 run** (CPython 3.13.18, `uv run --locked nox`) on a clean checkout of commit **`02ee142454c0d3d10e3a9ae4fbd3fefcdfb75be4`** (branch `phase-1/P1-I15`, stacked on the verified P1-I14 head `52c4b06`; see ACCEPTANCE_EXCEPTIONS.md) |
| Commits | `02ee142454c0d3d10e3a9ae4fbd3fefcdfb75be4` is the implementation. The next commit adds only this evidence file. Pull request #15 records that final head and its Windows and Linux CI runs |
| Status | **Self-reviewed; not independently reviewed. Not accepted by the owner.** Owner-local IG-3 not performed: owner-authorised exception, recorded in `ACCEPTANCE_EXCEPTIONS.md` |
| `uv.lock` | SHA-256 `2e868b7b00593fac694f82770edc4c87ad7a1c966e958495eb5dd228b1bd86a5`, unchanged from `main`. No dependency added or changed |

## 1. Test results

`1555` tests: **1555 passed, 0 failed, 0 skipped, 0 xfailed**.

| Test file | Tests |
|---|---|
| `tests/contracts/persistence/test_persistence_contract.py` | 12 |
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

### 1.1 What the tests cover (task breakdown P1-I15)

| Requirement | Tests (`tests/contracts/persistence/test_persistence_contract.py`, parameterised by adapter factory) |
|---|---|
| No overwrite of an existing revision | `test_writes_append_revisions_and_never_overwrite` (revisions 1 and 2 both readable; out-of-range revisions raise `NotFoundError`); overlapping contract-spec versions and identifiers raise `ConflictError` |
| Rollback discards | `test_rollback_discards` (an explicit rollback, and an exception inside the context manager); `test_writes_are_invisible_until_commit` |
| Time-ranged identifier lookup | `test_time_ranged_identifier_lookup` (a ticker moving between instruments at a boundary date; before, at and after the change; a wrong scheme; an identical re-add is a no-op) |
| Serialization of stored records | `test_stored_records_are_serialized` (the record read back is equal to the original but is a different object, decoded from canonical bytes) |
| `get` raises, `find` returns `None`; explicit dates | `test_get_raises_and_find_returns_none`; `test_contract_spec_versions` |
| Unit-of-work protocol | `test_units_satisfy_the_ports`, `test_a_closed_unit_cannot_be_used`, `test_concurrent_commits_conflict` |

**Design note:** `docs/phase1/PERSISTENCE_CONTRACT.md` lists the P2 adapters that must pass the suite.

### 1.2 Decisions

- **P1-D06** (as recommended) and **P1-D33** (PHASE1_ARCHITECTURE_DECISIONS section 3.28): decided under the owner's delegation; not owner approvals.
- **New error codes:** `NOT_FOUND` and `CONFLICT`. The error-code table test is updated to match.

**CI of the previous increment:** PR #14 CI run 50901762560 succeeded on Windows and Linux, and the 20 golden hashes are identical on both platforms.

## Coverage (`nox -s coverage`)

`0 floor(s) missed in 52 file(s)`. No coverage exclusions were added.

| File | Statements | Missed | Branches | Missed branches | Line | Branch | Floor (line / branch) |
|---|---|---|---|---|---|---|---|
| `src/qeq/infra/memory/store.py` | 145 | 0 | 42 | 0 | **100.0 %** | **100.0 %** | `qeq.infra.*`: 85 % / 75 % |
| `src/qeq/data/ports.py` | 22 | 0 | 0 | 0 | **100.0 %** | **100.0 %** | no floor row (measured) |
| `src/qeq/core/errors.py` | 167 | 0 | 52 | 0 | **100.0 %** | **100.0 %** | no floor row (measured) |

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
- **Static:** `0 problem(s) in 47 file(s); rules: WALL-CLOCK, RANDOMNESS, UUID-GEN, FLOAT-BOUNDARY`.
- **Negative typing:** `0 problem(s); 3 file(s), 35 expected error(s) reported`.
- **Audit:** 71 packages audited on this platform, 0 vulnerable.
