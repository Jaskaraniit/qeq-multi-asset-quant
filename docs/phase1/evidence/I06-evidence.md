# P1-I06 — Acceptance evidence (author-produced)

| Field | Value |
|---|---|
| Increment | P1-I06: canonical serialization core and golden-test conventions |
| Produced | 2026-12-20, by the implementer (author role, PHASE1_ACCEPTANCE_CRITERIA §1), from a **local Linux x86-64 run** (CPython 3.13.18, `uv run --locked nox`) on a clean checkout of commit **`ba0d2c6e279bb21fab9b25d532d8749251378c2c`** (branch `phase-1/P1-I06`, based on `main` at `f3cefb3`, P1-I05 merged) |
| Commits | `8bf97cd` implementation; `340121c` first evidence; `ba0d2c6e279bb21fab9b25d532d8749251378c2c` corrections for the four review findings (§1.2). The next commit adds only this evidence file. Pull request #6 records that final head and its Windows and Linux CI runs |
| Status | **Corrected after review (four findings, §1.2). Prepared for re-review. Not accepted.** Owner-side Windows evidence (IG-3) is pending for the final head. Earlier IG-3 runs, if any, do not cover this correction |
| `uv.lock` | SHA-256 `2e868b7b00593fac694f82770edc4c87ad7a1c966e958495eb5dd228b1bd86a5`, unchanged from `main`. No dependency added or changed |
| `pyproject.toml` | Test paths only: `tests/golden` added to pytest `pythonpath` and mypy `mypy_path`, so the tests can import `loader.py` |
| Owner decisions applied | P1-D08 (canonical JSON, SHA-256; ADR-0019), P1-D10 (JSON golden cases), P1-D24 (clarifications 1–14), P1-D25 (configuration hash over an envelope, `content_hash`, scheme `qeq-canonical-json-v1`), P1-D19 (transition completed), P1-D02, P1-D16 |

## 1. Test results

`829` tests: **829 passed, 0 failed, 0 skipped, 0 xfailed**. The P1-D19 strict xfail from P1-I04 is removed: `test_config_hash_uses_the_p1_i06_canonical_encoding` now passes normally. No xfail remains in the suite.

| Test file | Tests |
|---|---|
| `tests/golden/test_loader.py` | 39 |
| `tests/static/test_wall_clock.py` | 23 |
| `tests/test_smoke.py` | 3 |
| `tests/tools/test_check_coverage.py` | 21 |
| `tests/tools/test_check_docs.py` | 62 |
| `tests/tools/test_check_static.py` | 38 |
| `tests/tools/test_import_contracts.py` | 47 |
| `tests/unit/cli/test_main.py` | 9 |
| `tests/unit/core/test_calendar.py` | 62 |
| `tests/unit/core/test_errors.py` | 98 |
| `tests/unit/core/test_serialization.py` | 194 |
| `tests/unit/core/test_time.py` | 95 |
| `tests/unit/infra/test_config.py` | 61 |
| `tests/unit/infra/test_logging.py` | 66 |
| `tests/unit/test_bootstrap.py` | 11 |

New in P1-I06: `tests/unit/core/test_serialization.py`, `tests/golden/test_loader.py`. Changed: `tests/unit/infra/test_config.py`, `tests/unit/test_bootstrap.py` and `tests/unit/cli/test_main.py`, for the new hash and scheme (§3).

### 1.1 What the tests cover

| Requirement | Tests |
|---|---|
| Hand-written byte examples | `test_canonical_bytes_written_by_hand`: 32 values covering every type, including DEL, U+2028, NFC and NFD forms, `Decimal` exponents, instants at year 1, non-UTC offsets, tuples, `MappingProxyType` and `OrderedDict` |
| Key ordering | `test_key_order_is_by_code_point_not_insertion`; golden S004; property `test_property_insertion_order_never_matters` |
| `Decimal("1.10")` ≠ `Decimal("1.1")` | golden S002 and S003, which have different hashes; `test_decimal_exponent_and_sign_of_zero_change_the_hash` |
| Signed zero | golden S006 (`"0"`, `"-0"`, `"-0.00"`, `"0E+2"`); `-0.0` on the analytics path (golden S010) |
| Unsupported and ambiguous values rejected | 28 cases in `test_unsupported_and_ambiguous_values_are_rejected`. Each asserts the field path and the reason: floats, NaN and infinite decimals, naive and invalid-offset datetimes, lone surrogates, int-valued enums, `set`, `bytes`, `str` and `int` subclasses, and invalid keys. Also: integers beyond the 4300-digit limit; nesting too deep |
| Non-canonical input rejected | 24 cases in `test_non_canonical_input_is_rejected`: whitespace, key order, escaped non-ASCII, `\/`, uppercase hex escapes, floats, exponents, NaN, `-0`, duplicate keys, invalid UTF-8, too deep |
| Typed decoding (no guessing) | `test_typed_accessors_read_back_each_type`; 20 cases in `test_accessors_reject_other_types` (a `bool` is not an int, non-canonical decimal text, instants without microseconds) |
| Envelope and registry | Validation (9 cases), round trip, duplicate and unknown schemas, independent registries, 7 malformed envelopes |
| Round trips (property) | Every canonical value parses back with a stable hash; `Decimal` keeps its exact text; instants, dates, text and integers round-trip; analytics floats round-trip through `repr` |
| Deterministic output | `test_output_is_deterministic_across_repeated_runs`, the property tests, and the golden cases on two operating systems |
| Golden loader | 39 tests: missing provenance and every other field rule, duplicate keys, invalid UTF-8, verified-case fields, an empty area |
| Altered expectations fail | `test_altered_expected_bytes_fail` (all 10 cases) and `test_altered_expected_hash_fails` (all 9 hashed cases): changing one character of an expected value makes the comparison raise `AssertionError` |
| Configuration hash migration | §3 |
| Registry lookup validation | `test_registry_lookups_validate_schema_and_version` (6 cases: `True`, `False`, `"1"`, `0`, `"Trade"`, `7`); the encoder must not run |

### 1.2 Corrections after review (`ba0d2c6e279bb21fab9b25d532d8749251378c2c`)

| # | Finding | Fix | Regression tests |
|---|---|---|---|
| 1 | The golden loader tested `tolerance_tier` and `status` for set membership before checking their type, so an array or object raised a raw `TypeError` (unhashable) | The type is checked first; anything that is not one of the allowed strings raises `GoldenCaseError` | `test_non_string_tier_or_status_is_a_golden_case_error`: 10 cases (array, object, number, null, bool for each field). The array and object cases fail on `340121c` |
| 2 | `SchemaRegistry.is_registered` and the lookup used by `encode` did not validate their arguments: `is_registered(schema, True)` returned `True` because `True == 1`, and `encode` reached the codec before the envelope rejected the version | `is_registered` and every lookup call `_check_schema` first; an invalid schema or version raises `DomainValidationError` before any encoder runs | `test_registry_lookups_validate_schema_and_version`: 6 cases; all fail on `340121c` |
| 3 | The S010 provenance described Python's float exponent range loosely | Reworded: exponent notation when the decimal exponent is below −4 or at least 16. **Expected bytes unchanged** | Golden S010 still passes with the same bytes |
| 4 | `src/qeq/infra/config.py` still had a comment describing the interim hash | Comment removed | — |

## 2. Golden cases (`tests/golden/cases/serialization`)

Every expected text was **written by hand** from the rules (ADR-0019). Each hash was computed from those hand-written bytes with **GNU coreutils `sha256sum` 9.4**, outside QEQ. The script that placed them in the case files only copies text and imports no QEQ code. All cases are `proposed`. They become `verified` once a reviewer or an independent method confirms them (PHASE1_TEST_STRATEGY §5), which P1-I16 requires.

| Case | Function | Bytes | SHA-256 | Status |
|---|---|---|---|---|
| `S001-envelope-mixed` | envelope | 273 | `8a6df51b07112fd8445a9fd86805a0ca4f5c1c457efad769b92d74f1a5af8638` | proposed |
| `S002-decimal-1-10` | canonical_bytes | 6 | `2bba8bd227c5f31309369957d115a72950933ae5bc468ba714b2d807fcfd26fc` | proposed |
| `S003-decimal-1-1` | canonical_bytes | 5 | `e7a84a5fb23ab1062a8cecdcb5091f936a77b9150f09c60b96f026349c09c9a6` | proposed |
| `S004-key-order` | canonical_bytes | 40 | `356fb15e01e1f77222fd6b311d97724c3779b0e71e045114ad341d1fee015dfc` | proposed |
| `S005-string-escapes` | canonical_bytes | 66 | `6176435a61c3dab71c33558a7a94d50868b4d9edc353eefcdbb1d3b154abccf1` | proposed |
| `S006-decimal-signed-zero` | canonical_bytes | 25 | `7af44e1c4e209b9b4581a2ced0ee23d527b081f689476822d5b8673be7fa08a9` | proposed |
| `S007-instants-and-dates` | canonical_bytes | 104 | `7bdf910eb7ac5cbc5e466b157029f2caca331ee9842204274949da3744b3b995` | proposed |
| `S008-integers-and-literals` | canonical_bytes | 70 | `d64a08d3bff6b516f10e838c3fe3e65c9098804c99123360c1ee9b77631d59f2` | proposed |
| `S009-config-defaults` | envelope | 108 | `a71206a3df7bcc557fe4116f0364383ca0767d1d8e2cdafdebd6b8a909358f96` | proposed |
| `S010-analytics-floats` | analytics_bytes | 35 | not hashed (analytics) | proposed |

S001 (an envelope with every type) and S009 (the configuration defaults) are the cross-platform hash proofs: the same tests run on Windows and Linux CI.

## 3. P1-D19 transition: configuration hash

| | P1-I04 (interim) | P1-I06 (canonical) |
|---|---|---|
| Scheme | `qeq-config-json-v0` | `qeq-canonical-json-v1` |
| Input | sorted compact ASCII JSON of the non-secret values | canonical bytes of the envelope `{"data": <non-secret values>, "schema": "qeq.infra.config.QeqSettings", "schema_version": 1}` |
| Hash of the defaults | `944b9a89491bc53f28ed599adbd6cbc7f2163f34fbc89c1cd90e3da4bde2274a` | `a71206a3df7bcc557fe4116f0364383ca0767d1d8e2cdafdebd6b8a909358f96` (golden S009) |

- **Marker removed.** The strict-xfail marker and its two marker-only tests are removed. `test_config_hash_uses_the_p1_i06_canonical_encoding` passes without a marker.
- **Function.** The transition check imports `content_hash`, the breakdown's name (P1-D25), and hashes the envelope.
- **Failures are real.** A wrong hash (`test_transition_a_hash_mismatch_is_a_real_failure`) or the old scheme name (`test_transition_the_old_scheme_name_is_a_real_failure`) raises an ordinary `AssertionError`.
- **Golden link.** `test_config_hash_equals_the_golden_case` ties the configuration hash to golden S009.
- **Unchanged.** The P1-I04 behaviour that must stay the same is still tested and passes: secrets excluded from the hash, the same hash from file and defaults, insensitivity to environment noise, and the subprocess hash.

## 4. Coverage (`nox -s coverage`)

`0 floor(s) missed in 33 file(s)`. No coverage exclusions were added.

| File | Statements | Missed | Branches | Missed branches | Line | Branch | Floor (line / branch) |
|---|---|---|---|---|---|---|---|
| `src/qeq/core/serialization.py` | 277 | 0 | 102 | 0 | **100.0 %** | **100.0 %** | `qeq.core.serialization`: 95 % / 90 % |
| `src/qeq/infra/config.py` | 179 | 2 | 48 | 0 | **98.9 %** | **100.0 %** | `qeq.infra.*`: 85 % / 75 % |

## 5. Nox sessions

| Session | Result |
|---|---|
| `lint` | success |
| `format_check` | success |
| `types` | success |
| `contracts` | success |
| `static` | success |
| `docs_check` | success |
| `tests` | success |
| `coverage` | success |
| `lock_check` | success |
| `audit` | success |
| `build` | success |
| `evidence` | success |

- **Contracts:** `Contracts: 24 kept, 0 broken.`.
- **Static:** `0 problem(s) in 30 file(s); rules: WALL-CLOCK`.
- **Audit:** 71 packages audited on this platform, 0 vulnerable.

## 6. Limitations

- **Golden status.** All ten golden cases are `proposed`. Marking them `verified` needs a reviewer or an independent confirmation, recorded with `verified_by` and `verified_on`.
- **Integer size.** Integers longer than Python's integer-to-text limit (4300 digits) are rejected with `int_too_large`. Python's JSON parser has the same limit, so they could not be decoded either.
- **Analytics decoding.** The analytics path encodes only. No decoder for floats is provided, because none is specified.
- **Hypothesis profiles.** The PHASE1_TEST_STRATEGY §3 profiles are still not configured, so property tests use Hypothesis defaults.
- **Schema registry scope.** The registry has no schemas registered by QEQ code. Registering the persisted types and committing their JSON Schemas is P1-I14.
