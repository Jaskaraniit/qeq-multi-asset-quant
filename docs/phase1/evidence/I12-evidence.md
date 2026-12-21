# P1-I12 — Acceptance evidence (author-produced)

| Field | Value |
|---|---|
| Produced | 2026-12-21, by the implementer (author role, PHASE1_ACCEPTANCE_CRITERIA §1), from a **local Linux x86-64 run** (CPython 3.13.18, `uv run --locked nox`) on a clean checkout of commit **`44711df8311e0f8b95cc78278458f20adffb1ff0`** (branch `phase-1/P1-I12`, stacked on the verified P1-I11 head `bb3471c`; see ACCEPTANCE_EXCEPTIONS.md) |
| Commits | `44711df8311e0f8b95cc78278458f20adffb1ff0` is the implementation. The next commit adds only this evidence file. Pull request #12 records that final head and its Windows and Linux CI runs |
| Status | **Self-reviewed; not independently reviewed. Not accepted by the owner.** Owner-local IG-3 not performed: owner-authorised exception, recorded in `ACCEPTANCE_EXCEPTIONS.md` |
| `uv.lock` | SHA-256 `2e868b7b00593fac694f82770edc4c87ad7a1c966e958495eb5dd228b1bd86a5`, unchanged from `main`. No dependency added or changed |

## 1. Test results

`1424` tests: **1424 passed, 0 failed, 0 skipped, 0 xfailed**.

| Test file | Tests |
|---|---|
| `tests/golden/test_loader.py` | 39 |
| `tests/property/assets/test_sizing_props.py` | 3 |
| `tests/property/core/test_money_props.py` | 12 |
| `tests/property/core/test_quantity_props.py` | 7 |
| `tests/static/test_float_boundary.py` | 18 |
| `tests/static/test_no_asset_class_names.py` | 19 |
| `tests/static/test_no_pit_logic.py` | 11 |
| `tests/static/test_randomness_and_uuid.py` | 13 |
| `tests/static/test_wall_clock.py` | 23 |
| `tests/test_smoke.py` | 3 |
| `tests/tools/test_check_coverage.py` | 21 |
| `tests/tools/test_check_docs.py` | 62 |
| `tests/tools/test_check_negative_typing.py` | 8 |
| `tests/tools/test_check_static.py` | 38 |
| `tests/tools/test_import_contracts.py` | 47 |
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
| `tests/unit/infra/test_config.py` | 61 |
| `tests/unit/infra/test_logging.py` | 66 |
| `tests/unit/test_bootstrap.py` | 11 |

### 1.1 What the tests cover (task breakdown P1-I12)

| Requirement | Tests |
|---|---|
| OHLC consistency (V02) and positivity (V03) as construction invariants, with an explicit flag for instruments allowed non-positive prices | `test_bar_invariants` (25 cases); `test_non_positive_prices_need_the_explicit_flag` (V02 still applies with the flag) |
| `available_at` present unless `UNKNOWN`, absent only for `UNKNOWN` | `test_available_at_is_present_unless_unknown` (each of the four classes, both directions); quote cases |
| Ratio validity | `test_invalid_actions`: missing ratio; a split that does not increase the share count; a reverse split that does not decrease it; zero, negative, `Decimal` or `bool` ratios. `test_valid_actions_round_trip` covers all 13 types |
| Serialization round-trips | `test_round_trips` (bars with and without optional fields, an `UNKNOWN` bar, quotes, field availability), corporate actions of every type, and decoding of malformed data |
| No method compares `available_at` with anything (static test) | `tests/static/test_no_pit_logic.py`: an `ast` scan of `qeq/data/model/*.py` for `<`, `<=`, `>`, `>=`, `==`, `!=`, `in`, and `min`/`max`/`sorted` over `available_at`. Its own cases show it reports comparisons and allows `is None`. `test_available_at_is_data_not_logic` shows that an `available_at` before the event time is accepted, because visibility is decided by the views |

**Reviewer checklist entry "no PIT logic in generic types":** the static test above passes on Linux here and on both CI platforms. That is the output the checklist asks for.

### 1.2 Decision

- **P1-D30** (PHASE1_ARCHITECTURE_DECISIONS section 3.25) was decided under the owner's delegation and is not an owner approval.

## Coverage (`nox -s coverage`)

`0 floor(s) missed in 45 file(s)`. No coverage exclusions were added.

| File | Statements | Missed | Branches | Missed branches | Line | Branch | Floor (line / branch) |
|---|---|---|---|---|---|---|---|
| `src/qeq/data/model/market.py` | 171 | 0 | 64 | 0 | **100.0 %** | **100.0 %** | no floor row (measured) |
| `src/qeq/data/model/corporate_actions.py` | 109 | 0 | 48 | 0 | **100.0 %** | **100.0 %** | no floor row (measured) |
| `src/qeq/data/model/_common.py` | 67 | 0 | 24 | 0 | **100.0 %** | **100.0 %** | no floor row (measured) |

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
- **Static:** `0 problem(s) in 41 file(s); rules: WALL-CLOCK, RANDOMNESS, UUID-GEN, FLOAT-BOUNDARY`.
- **Negative typing:** `0 problem(s); 3 file(s), 35 expected error(s) reported`.
- **Audit:** 71 packages audited on this platform, 0 vulnerable.
