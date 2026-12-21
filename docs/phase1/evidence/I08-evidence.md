# P1-I08 — Acceptance evidence (author-produced)

| Field | Value |
|---|---|
| Produced | 2026-12-21, by the implementer (author role, PHASE1_ACCEPTANCE_CRITERIA §1), from a **local Linux x86-64 run** (CPython 3.13.18, `uv run --locked nox`) on a clean checkout of commit **`11f724074629c8b7b88937fb8641852a7395bae4`** (branch `phase-1/P1-I08`, stacked on the verified P1-I07 head `2328af4`; see ACCEPTANCE_EXCEPTIONS.md) |
| Commits | `0022289` is the implementation and `11f724074629c8b7b88937fb8641852a7395bae4` a test fix (§1.3); the run is on the latter. The next commit adds only this evidence file. Pull request #8 records that final head and its Windows and Linux CI runs |
| Status | **Self-reviewed; not independently reviewed. Not accepted by the owner.** Owner-local IG-3 not performed: owner-authorised exception, recorded in `ACCEPTANCE_EXCEPTIONS.md` |
| `uv.lock` | SHA-256 `2e868b7b00593fac694f82770edc4c87ad7a1c966e958495eb5dd228b1bd86a5`, unchanged from `main`. No dependency added or changed |

## 1. Test results

`1077` tests: **1077 passed, 0 failed, 0 skipped, 0 xfailed**.

| Test file | Tests |
|---|---|
| `tests/golden/test_loader.py` | 39 |
| `tests/property/core/test_money_props.py` | 12 |
| `tests/static/test_randomness_and_uuid.py` | 13 |
| `tests/static/test_wall_clock.py` | 23 |
| `tests/test_smoke.py` | 3 |
| `tests/tools/test_check_coverage.py` | 21 |
| `tests/tools/test_check_docs.py` | 62 |
| `tests/tools/test_check_negative_typing.py` | 8 |
| `tests/tools/test_check_static.py` | 38 |
| `tests/tools/test_import_contracts.py` | 47 |
| `tests/unit/cli/test_main.py` | 9 |
| `tests/unit/core/test_calendar.py` | 62 |
| `tests/unit/core/test_errors.py` | 98 |
| `tests/unit/core/test_ids.py` | 62 |
| `tests/unit/core/test_money.py` | 153 |
| `tests/unit/core/test_serialization.py` | 194 |
| `tests/unit/core/test_time.py` | 95 |
| `tests/unit/infra/test_config.py` | 61 |
| `tests/unit/infra/test_logging.py` | 66 |
| `tests/unit/test_bootstrap.py` | 11 |

### 1.1 What the tests cover (AC-P1-10)

| Requirement (task breakdown P1-I08) | Tests |
|---|---|
| Each invalid input is rejected | `test_rejected_amounts`: 30 cases covering floats, bools, NaN and sNaN, infinities, malformed text, non-ASCII digits, over 34 digits, out-of-range exponents and wrong types. `test_invalid_currency` (12 cases). `test_invalid_fx_rate` (16 cases) |
| Addition is associative and commutative within the context | `tests/property/core/test_money_props.py`: commutativity, associativity (value and exponent), and exactness against `fractions.Fraction` |
| `float(money)` raises `TypeError` | `test_float_int_round_and_bool_are_refused`; also rejected by mypy in `tests/typing/money_misuse.py` |
| Cross-currency operations raise | `test_cross_currency_arithmetic_raises` (`+`, `-`, `<`, `<=`, `>`, `>=`); `test_currencies_never_mix` (property). Equality across currencies is `False` (`test_equality_and_ordering`) |
| Conversion round trip with an explicit rounding mode | `test_conversion_round_trip_with_explicit_rounding`; `test_conversion_round_trip` (property) |
| Serialization round trip and golden encodings | `test_serialization_round_trip` (unit and property); golden cases M001–M008 (`tests/golden/cases/money`). Their expected bytes were written by hand; hashes come from coreutils `sha256sum`, products from GNU `bc` |
| Risks: `sum()` from 0, `Decimal * float` | `test_sum_from_zero_is_refused_and_total_is_explicit`, `test_multiplication_refuses_non_exact_factors`; static rejection in `tests/typing/money_misuse.py` (14 expected errors) |
| No silent rounding (P1-D04) | `test_inexact_results_raise_instead_of_rounding`; `test_multiplication_is_exact_or_raises` (property: raises exactly when the exact coefficient exceeds 34 digits); `test_decimal_context_is_exact_and_traps_every_lossy_signal`; `test_money_never_reads_or_changes_the_thread_context` |
| Explicit rounding, all eight modes | `test_quantize_each_mode_by_hand`: a 12-row table derived by hand. `test_quantize_matches_the_oracle` and `test_scaled_rounds_the_exact_product_once` (properties against an independent `Fraction` oracle). `test_quantize_bounds`, `test_quantize_is_idempotent` |

### 1.2 Decision taken under delegated authority

- **P1-D04 (Decimal policy).** Decided by the implementer under the owner's delegation of 2026-12-21. It is recorded in PHASE1_ARCHITECTURE_DECISIONS §3.21, OPEN_DECISIONS §2.1 and **ADR-0020** (status Proposed).
- **Stricter than the original recommendation (PHASE1_ARCHITECTURE_DECISIONS section 3.4).** Every lossy decimal signal is trapped, so money arithmetic is exact or raises. Rounding happens only in `quantize`, `scaled`, `convert` and `invert`, each with a required rounding mode and a single rounding.
- **Owner review.** This is not an owner approval; the owner should review it.

### 1.3 Other changes

- `tests/tools/test_check_negative_typing.py` pinned the repository's typing cases at one file and nine errors. Adding `money_misuse.py` broke it, so it now counts the files and markers itself (commit `11f7240`).

## Coverage (`nox -s coverage`)

`0 floor(s) missed in 36 file(s)`. No coverage exclusions were added.

| File | Statements | Missed | Branches | Missed branches | Line | Branch | Floor (line / branch) |
|---|---|---|---|---|---|---|---|
| `src/qeq/core/money.py` | 306 | 0 | 72 | 0 | **100.0 %** | **100.0 %** | `qeq.core.money`: 95 % / 90 % |
| `tools/check_negative_typing.py` | 74 | 2 | 30 | 2 | **97.3 %** | **93.3 %** | `tools/`: 85 % / 75 % |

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
- **Static:** `0 problem(s) in 32 file(s); rules: WALL-CLOCK, RANDOMNESS, UUID-GEN`.
- **Negative typing:** `0 problem(s); 2 file(s), 23 expected error(s) reported`.
- **Audit:** 71 packages audited on this platform, 0 vulnerable.
