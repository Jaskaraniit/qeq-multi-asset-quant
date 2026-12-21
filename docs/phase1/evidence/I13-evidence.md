# P1-I13 — Acceptance evidence (author-produced)

| Field | Value |
|---|---|
| Produced | 2026-12-21, by the implementer (author role, PHASE1_ACCEPTANCE_CRITERIA §1), from a **local Linux x86-64 run** (CPython 3.13.18, `uv run --locked nox`) on a clean checkout of commit **`9ea259a2858020ea6233dfeef12c480b662eaab2`** (branch `phase-1/P1-I13`, stacked on the verified P1-I12 head `17ab9d6`; see ACCEPTANCE_EXCEPTIONS.md) |
| Commits | `9ea259a2858020ea6233dfeef12c480b662eaab2` is the implementation. The next commit adds only this evidence file. Pull request #13 records that final head and its Windows and Linux CI runs |
| Status | **Self-reviewed; not independently reviewed. Not accepted by the owner.** Owner-local IG-3 not performed: owner-authorised exception, recorded in `ACCEPTANCE_EXCEPTIONS.md` |
| `uv.lock` | SHA-256 `2e868b7b00593fac694f82770edc4c87ad7a1c966e958495eb5dd228b1bd86a5`, unchanged from `main`. No dependency added or changed |

## 1. Test results

`1510` tests: **1510 passed, 0 failed, 0 skipped, 0 xfailed**.

| Test file | Tests |
|---|---|
| `tests/golden/test_loader.py` | 39 |
| `tests/property/assets/test_sizing_props.py` | 3 |
| `tests/property/core/test_money_props.py` | 12 |
| `tests/property/core/test_quantity_props.py` | 7 |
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

### 1.1 What the tests cover (task breakdown P1-I13)

| Requirement | Tests |
|---|---|
| Invariants per type | `test_order_invariants` (27 cases: a limit order needs a limit price, stop types need a stop price, a positive quantity on the contract increment and in its unit, price terms, IDs, enums, parent not self). `test_report_invariants` (20 cases). `test_fill_invariants` (8). `test_invariants` for positions, cash balances, accounts and portfolios (13) |
| Mode `live` cannot be constructed without an explicit argument | `test_mode_has_no_default` (`OrderIntent`) and `test_account_mode_must_be_given` (`AccountRef`): leaving out `mode` raises `TypeError`; a string `"live"` raises `invalid_mode` |
| Serialization round-trips | `test_round_trips` (orders with and without optional fields, fill and reject reports, fills); `test_signed_values_and_round_trips` (a short position, an overdraft, accounts, portfolios) |
| `qeq.execution` contains no state-transition code (static test) | `tests/static/test_execution_has_no_state_logic.py`: an `ast` scan of every module under `src/qeq/execution` for names with status, state, transition or lifecycle, and for `dataclasses.replace` or `object.__setattr__` outside `__post_init__`. Its own cases show what it reports |

### 1.2 Decision and other changes

- **P1-D31** (PHASE1_ARCHITECTURE_DECISIONS section 3.26): decided under the owner's delegation; not an owner approval.
- **Codec helpers:** moved from `qeq.data.model._common` to `qeq.core.codecs` and re-exported there. The P1-I12 tests are unchanged and pass.
- **Implementation commits:** `1977c45`, and `9ea259a`, which fixes a section reference in the decision register that failed the docs check.
- **Local run:** taken on `9ea259a`.

## Coverage (`nox -s coverage`)

`0 floor(s) missed in 48 file(s)`. No coverage exclusions were added.

| File | Statements | Missed | Branches | Missed branches | Line | Branch | Floor (line / branch) |
|---|---|---|---|---|---|---|---|
| `src/qeq/execution/orders.py` | 225 | 0 | 68 | 0 | **100.0 %** | **100.0 %** | `qeq.execution.orders`: 90 % / 80 % |
| `src/qeq/accounting/positions.py` | 101 | 0 | 24 | 0 | **100.0 %** | **100.0 %** | `qeq.accounting.positions`: 90 % / 80 % |
| `src/qeq/core/codecs.py` | 40 | 0 | 10 | 0 | **100.0 %** | **100.0 %** | no floor row (measured) |

## Nox sessions

| Session | Result |
|---|---|
| `lint` | success |
| `format_check` | success |
| `types` | success |
| `contracts` | success |
| `static` | success |
| `typing_negative` | success |
| `docs_check` | success |
| `tests` | success |
| `coverage` | success |
| `lock_check` | success |
| `audit` | success |
| `build` | success |
| `evidence` | success |

- **Contracts:** `Contracts: 24 kept, 0 broken.`.
- **Static:** `0 problem(s) in 44 file(s); rules: WALL-CLOCK, RANDOMNESS, UUID-GEN, FLOAT-BOUNDARY`.
- **Negative typing:** `0 problem(s); 3 file(s), 35 expected error(s) reported`.
- **Audit:** 71 packages audited on this platform, 0 vulnerable.
