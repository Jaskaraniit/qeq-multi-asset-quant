# P1-I09 — Acceptance evidence (author-produced)

| Field | Value |
|---|---|
| Produced | 2026-12-21, by the implementer (author role, PHASE1_ACCEPTANCE_CRITERIA §1), from a **local Linux x86-64 run** (CPython 3.13.18, `uv run --locked nox`) on a clean checkout of commit **`e848e202024569b3126d219277f214607ecd03f6`** (branch `phase-1/P1-I09`, stacked on the verified P1-I08 head `9602bbd`; see ACCEPTANCE_EXCEPTIONS.md) |
| Commits | `e848e202024569b3126d219277f214607ecd03f6` is the implementation. The next commit adds only this evidence file. Pull request #9 records that final head and its Windows and Linux CI runs |
| Status | **Self-reviewed; not independently reviewed. Not accepted by the owner.** Owner-local IG-3 not performed: owner-authorised exception, recorded in `ACCEPTANCE_EXCEPTIONS.md` |
| `uv.lock` | SHA-256 `2e868b7b00593fac694f82770edc4c87ad7a1c966e958495eb5dd228b1bd86a5`, unchanged from `main`. No dependency added or changed |

## 1. Test results

`1184` tests: **1184 passed, 0 failed, 0 skipped, 0 xfailed**.

| Test file | Tests |
|---|---|
| `tests/golden/test_loader.py` | 39 |
| `tests/property/core/test_money_props.py` | 12 |
| `tests/property/core/test_quantity_props.py` | 7 |
| `tests/static/test_float_boundary.py` | 18 |
| `tests/static/test_randomness_and_uuid.py` | 13 |
| `tests/static/test_wall_clock.py` | 23 |
| `tests/test_smoke.py` | 3 |
| `tests/tools/test_check_coverage.py` | 21 |
| `tests/tools/test_check_docs.py` | 62 |
| `tests/tools/test_check_negative_typing.py` | 8 |
| `tests/tools/test_check_static.py` | 38 |
| `tests/tools/test_import_contracts.py` | 47 |
| `tests/unit/cli/test_main.py` | 9 |
| `tests/unit/core/test_analytics.py` | 48 |
| `tests/unit/core/test_calendar.py` | 62 |
| `tests/unit/core/test_errors.py` | 98 |
| `tests/unit/core/test_ids.py` | 62 |
| `tests/unit/core/test_money.py` | 153 |
| `tests/unit/core/test_quantity.py` | 34 |
| `tests/unit/core/test_serialization.py` | 194 |
| `tests/unit/core/test_time.py` | 95 |
| `tests/unit/infra/test_config.py` | 61 |
| `tests/unit/infra/test_logging.py` | 66 |
| `tests/unit/test_bootstrap.py` | 11 |

### 1.1 What the tests cover (task breakdown P1-I09; AC-P1-11)

| Requirement | Tests |
|---|---|
| Unit mismatch raises | `test_quantity_units_never_mix` (`+`, `-` and the four orderings; details name both units); `test_units_never_mix` (property) |
| `Price * Quantity` raises `TypeError` | `test_price_times_quantity_is_refused`: 17 operations, including every product of price, quantity and money. Rejected statically in `tests/typing/quantity_misuse.py` (12 expected errors) |
| The boundary function is the only `float()` call site (static test) | Rule FLOAT-BOUNDARY: `tests/static/test_float_boundary.py` reports 11 injected conversions (`float(...)`, `map(float, ...)`, `numpy.float64`, an aliased `numpy.double`, float `dtype=` as text or as the builtin, `.astype` with a type or `'f8'`, `.__float__()`, another function in `analytics.py`, module level), checks that nested lambdas inside the boundary are not exempt, and that non-conversions pass. `test_the_real_tree_converts_to_float_only_at_the_boundary` walks the source with `ast`, independently of the checker, and finds exactly one `float(...)` call: in `to_analytics_float` |
| Finite-check failures | `test_invalid_values_raise` (NaN, sNaN, both infinities, overflow beyond the double range, underflow to zero, non-Decimal inputs); `test_require_finite_reports_non_finite_values` (count and first flat index); `test_require_finite_rejects_other_types` |
| Values beyond float range raise rather than becoming infinities (risk row) | `1.8E+308` and `-1E+400` raise `out_of_float_range`. `1.7976931348623157E+308` gives the largest finite double |
| Precision loss is documented (risk row) | `test_nearest_double`: 2^53+1 converts to 2^53 (ties to even). `test_conversion_is_the_nearest_double` (property): the result is within half an ulp of the exact value, and neither neighbour is closer. Checked with `fractions.Fraction` and `math.ulp`, independently of the conversion |

### 1.2 Decisions

- **P1-D27** (PHASE1_ARCHITECTURE_DECISIONS §3.22) records the details decided under the owner's delegation:
  - unit and convention mismatch errors;
  - signed quantities and negative prices;
  - overflow and underflow behaviour at the float boundary;
  - the syntactic scope of FLOAT-BOUNDARY.
- **Not an owner approval.**

### 1.3 Other changes

- `test_money_never_reads_or_changes_the_thread_context` (P1-I08) failed when the property tests ran before it. `localcontext()` copies the thread's flags, and earlier tests had set them. The test now clears the copied flags first. The code under test was not changed.
- ADR-0020's note on increment rounding now points to P1-I10.
- `qeq.core.analytics` has no row in the coverage-floor table (PHASE1_ACCEPTANCE_CRITERIA section 4); its measured coverage is shown below.

## Coverage (`nox -s coverage`)

`0 floor(s) missed in 37 file(s)`. No coverage exclusions were added.

| File | Statements | Missed | Branches | Missed branches | Line | Branch | Floor (line / branch) |
|---|---|---|---|---|---|---|---|
| `src/qeq/core/quantity.py` | 240 | 0 | 54 | 0 | **100.0 %** | **100.0 %** | `qeq.core.quantity`: 95 % / 90 % |
| `src/qeq/core/analytics.py` | 59 | 0 | 22 | 0 | **100.0 %** | **100.0 %** | no floor row (measured) |
| `src/qeq/core/money.py` | 306 | 0 | 72 | 0 | **100.0 %** | **100.0 %** | `qeq.core.money`: 95 % / 90 % |
| `tools/check_static.py` | 198 | 1 | 80 | 1 | **99.5 %** | **98.8 %** | `tools/`: 85 % / 75 % |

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
- **Static:** `0 problem(s) in 33 file(s); rules: WALL-CLOCK, RANDOMNESS, UUID-GEN, FLOAT-BOUNDARY`.
- **Negative typing:** `0 problem(s); 3 file(s), 35 expected error(s) reported`.
- **Audit:** 71 packages audited on this platform, 0 vulnerable.
