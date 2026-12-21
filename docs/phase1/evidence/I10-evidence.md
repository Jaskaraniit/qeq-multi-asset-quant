# P1-I10 — Acceptance evidence (author-produced)

| Field | Value |
|---|---|
| Produced | 2026-12-21, by the implementer (author role, PHASE1_ACCEPTANCE_CRITERIA §1), from a **local Linux x86-64 run** (CPython 3.13.18, `uv run --locked nox`) on a clean checkout of commit **`6a2ea5e0b869a35c7c42ba66e1b1e241065be0bf`** (branch `phase-1/P1-I10`, stacked on the verified P1-I09 head `3c4c2a3`; see ACCEPTANCE_EXCEPTIONS.md) |
| Commits | `6a2ea5e0b869a35c7c42ba66e1b1e241065be0bf` is the implementation. The next commit adds only this evidence file. Pull request #10 records that final head and its Windows and Linux CI runs |
| Status | **Self-reviewed; not independently reviewed. Not accepted by the owner.** Owner-local IG-3 not performed: owner-authorised exception, recorded in `ACCEPTANCE_EXCEPTIONS.md` |
| `uv.lock` | SHA-256 `2e868b7b00593fac694f82770edc4c87ad7a1c966e958495eb5dd228b1bd86a5`, unchanged from `main`. No dependency added or changed |

## 1. Test results

`1300` tests: **1300 passed, 0 failed, 0 skipped, 0 xfailed**.

| Test file | Tests |
|---|---|
| `tests/golden/test_loader.py` | 39 |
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

### 1.1 What the tests cover (task breakdown P1-I10; AC-P1-12, FR-PLAT-006)

| Requirement | Tests |
|---|---|
| Positive multiplier and increments | `test_invalid_contract_spec`: zero and negative multiplier, increment and lot size; a float multiplier; a fractional increment on a non-fractional contract; a lot that is not a multiple of the increment |
| Valid validity ranges | `effective_to` equal to or before `effective_from` raises. The same holds for `Listing` and `InstrumentIdentifier` (`test_invalid_listing`, `test_invalid_identifier`). `test_validity_ranges` checks inclusive starts and exclusive ends |
| Settlement currency present | `test_settlement_needs_type_cycle_and_currency` (missing or non-`Currency` currency, bad type, cycle out of 0–30, `bool` cycle) |
| Ordered tick table | `test_tick_table_must_be_ordered`: empty, not a tuple, bounded first band, unbounded later band, equal or decreasing bounds, non-band entries. `test_tick_lookup` covers band edges and negative prices |
| Readiness: each synthetic spec constructs, serializes, round-trips and yields typed `Quantity` and `Price` | `tests/unit/assets/test_multi_asset_readiness.py`. Each of the 5 specs equals its golden case A001–A005 byte for byte, decodes to an equal spec, and re-encodes identically. `spec.quantity`, `spec.price` and `spec.tick_for` give the expected unit, currency, convention and tick, and `price * quantity` still raises `TypeError` |
| No asset-class names in kernel logic (static check) | `tests/static/test_no_asset_class_names.py`: an `ast` scan of `qeq.core` (except `enums.py`), `qeq.assets.base` and `qeq.assets.instrument` for `AssetClass.<MEMBER>` and for literals equal to an asset-class value, with docstrings excluded. Its own cases show that it reports what it should and ignores what it should |
| No default units (risk row) | `ContractSpec` has no default for unit, convention, currencies, settlement or exposure basis. Only the optional fields default to `None` (PHASE1_ARCHITECTURE_DECISIONS section 3.23) |

### 1.2 Decisions

- **P1-D07:** six asset classes, as recommended.
- **P1-D12:** the protocol split, as recommended; recorded as an amendment to ADR-0017.
- **P1-D28:** contract-spec details.

All three were decided under the owner's delegation (PHASE1_ARCHITECTURE_DECISIONS §3.23) and are not owner approvals.

### 1.3 Golden provenance

The field values of A001–A005 were typed in by hand. The bytes were produced from them by Python's standard `json` module, an encoder independent of QEQ, and the hashes by `hashlib`. All five cases have status `proposed`.

## Coverage (`nox -s coverage`)

`0 floor(s) missed in 39 file(s)`. No coverage exclusions were added.

| File | Statements | Missed | Branches | Missed branches | Line | Branch | Floor (line / branch) |
|---|---|---|---|---|---|---|---|
| `src/qeq/assets/base.py` | 212 | 0 | 70 | 0 | **100.0 %** | **100.0 %** | `qeq.assets.*`: 90 % / 80 % |
| `src/qeq/assets/instrument.py` | 112 | 0 | 32 | 0 | **100.0 %** | **100.0 %** | `qeq.assets.*`: 90 % / 80 % |
| `src/qeq/core/enums.py` | 10 | 0 | 0 | 0 | **100.0 %** | **100.0 %** | no floor row (measured) |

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
- **Static:** `0 problem(s) in 35 file(s); rules: WALL-CLOCK, RANDOMNESS, UUID-GEN, FLOAT-BOUNDARY`.
- **Negative typing:** `0 problem(s); 3 file(s), 35 expected error(s) reported`.
- **Audit:** 71 packages audited on this platform, 0 vulnerable.
