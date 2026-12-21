# P1-I11 — Acceptance evidence (author-produced)

| Field | Value |
|---|---|
| Produced | 2026-12-21, by the implementer (author role, PHASE1_ACCEPTANCE_CRITERIA §1), from a **local Linux x86-64 run** (CPython 3.13.18, `uv run --locked nox`) on a clean checkout of commit **`6dcc18c6d49dd5fa53963ff44efe83e955d783bc`** (branch `phase-1/P1-I11`, stacked on the verified P1-I10 head `cc3aee0`; see ACCEPTANCE_EXCEPTIONS.md) |
| Commits | `6dcc18c6d49dd5fa53963ff44efe83e955d783bc` is the implementation. The next commit adds only this evidence file. Pull request #11 records that final head and its Windows and Linux CI runs |
| Status | **Self-reviewed; not independently reviewed. Not accepted by the owner.** Owner-local IG-3 not performed: owner-authorised exception, recorded in `ACCEPTANCE_EXCEPTIONS.md` |
| `uv.lock` | SHA-256 `2e868b7b00593fac694f82770edc4c87ad7a1c966e958495eb5dd228b1bd86a5`, unchanged from `main`. No dependency added or changed |

## 1. Test results

`1333` tests: **1333 passed, 0 failed, 0 skipped, 0 xfailed**.

| Test file | Tests |
|---|---|
| `tests/golden/test_loader.py` | 39 |
| `tests/property/assets/test_sizing_props.py` | 3 |
| `tests/property/core/test_money_props.py` | 12 |
| `tests/property/core/test_quantity_props.py` | 7 |
| `tests/static/test_float_boundary.py` | 18 |
| `tests/static/test_no_asset_class_names.py` | 19 |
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
| `tests/unit/infra/test_config.py` | 61 |
| `tests/unit/infra/test_logging.py` | 66 |
| `tests/unit/test_bootstrap.py` | 11 |

### 1.1 What the tests cover (task breakdown P1-I11)

| Requirement | Tests |
|---|---|
| Exposure is market value in the base currency, through `FxRate` only | `test_exposure_without_conversion_is_exact`; golden A011 (converted, hand-computed); `test_foreign_currency_needs_the_right_fx_rate` (missing rate, wrong direction, a rate where none is needed, a non-`FxRate`) |
| `quantity_for_exposure` rounds toward zero to the lot and increment; the mode is a parameter with a documented default and is recorded on the result | Goldens A006–A010; `test_sizing_defaults_to_toward_zero_and_records_the_mode`. `tests/property/assets/test_sizing_props.py`: toward zero never overshoots, one more lot would, the result is in whole lots, and the same holds with FX |
| Hand-computed golden: 1,000,000 INR at 2,345.65 INR with lot 1 gives 426 shares | A006 (also A007 short, A008 `ROUND_UP`, A009 lots of 5, A010 USD with FX) |
| Missing FX rate for a foreign-currency instrument raises | `missing_fx` in exposure and sizing |
| `order_notional` | `test_exposure_without_conversion_is_exact` |
| `ContractValidation` (lot, tick, positive quantity) | `test_check_quantity`, `test_check_price_uses_the_tick_table` (both bands of the tick table) |
| `ShortSaleRule` (unknown availability is not shortable) | `test_short_sales_need_known_borrow` |
| ETF module | `tests/unit/assets/test_etf.py` |
| Integer rounding of exact rationals | `test_round_fraction_by_hand` (an 8 × 8 table derived by hand); a property against an independent `math.floor`/`math.ceil` formulation |

### 1.2 Decisions

- **P1-D29** (PHASE1_ARCHITECTURE_DECISIONS section 3.24) was decided under the owner's delegation and is not an owner approval. It covers:
  - the `Sizing` result;
  - the explicit rounding for FX conversion;
  - the FX direction rule;
  - the validation rules.
- **Protocol refinement.** It refines the P1-I10 protocol signatures, which are unmerged and in the same stack.

### 1.3 Worked examples

- **Where.** The hand-computed examples are in CONTRIBUTOR_GUIDE section 11.5, marked "hand-computed". The onboarding document itself is P1-I16.

## Coverage (`nox -s coverage`)

`0 floor(s) missed in 41 file(s)`. No coverage exclusions were added.

| File | Statements | Missed | Branches | Missed branches | Line | Branch | Floor (line / branch) |
|---|---|---|---|---|---|---|---|
| `src/qeq/assets/equity.py` | 113 | 0 | 66 | 0 | **100.0 %** | **100.0 %** | `qeq.assets.*`: 90 % / 80 % |
| `src/qeq/assets/etf.py` | 4 | 0 | 0 | 0 | **100.0 %** | **100.0 %** | `qeq.assets.*`: 90 % / 80 % |
| `src/qeq/assets/base.py` | 217 | 0 | 70 | 0 | **100.0 %** | **100.0 %** | `qeq.assets.*`: 90 % / 80 % |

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
- **Static:** `0 problem(s) in 37 file(s); rules: WALL-CLOCK, RANDOMNESS, UUID-GEN, FLOAT-BOUNDARY`.
- **Negative typing:** `0 problem(s); 3 file(s), 35 expected error(s) reported`.
- **Audit:** 71 packages audited on this platform, 0 vulnerable.
