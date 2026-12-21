# P1-I07 — Acceptance evidence (author-produced)

| Field | Value |
|---|---|
| Produced | 2026-12-21, by the implementer (author role, PHASE1_ACCEPTANCE_CRITERIA §1), from a **local Linux x86-64 run** (CPython 3.13.18, `uv run --locked nox`) on a clean checkout of commit **`d9a33492dffb3c155505b7d06cfb52d2f9b2ea1c`** (branch `phase-1/P1-I07`, stacked on the verified P1-I06 head `2a854cf`; see ACCEPTANCE_EXCEPTIONS.md) |
| Commits | `d9a33492dffb3c155505b7d06cfb52d2f9b2ea1c` is the implementation. The next commit adds only this evidence file. Pull request #7 records that final head and its Windows and Linux CI runs |
| Status | **Self-reviewed; not independently reviewed. Not accepted by the owner.** Owner-local IG-3 not performed: owner-authorised exception, recorded in `ACCEPTANCE_EXCEPTIONS.md` |
| `uv.lock` | SHA-256 `2e868b7b00593fac694f82770edc4c87ad7a1c966e958495eb5dd228b1bd86a5`, unchanged from `main`. No dependency added or changed |

## 1. Test results

`912` tests: **912 passed, 0 failed, 0 skipped, 0 xfailed**.

| Test file | Tests |
|---|---|
| `tests/golden/test_loader.py` | 39 |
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
| `tests/unit/core/test_serialization.py` | 194 |
| `tests/unit/core/test_time.py` | 95 |
| `tests/unit/infra/test_config.py` | 61 |
| `tests/unit/infra/test_logging.py` | 66 |
| `tests/unit/test_bootstrap.py` | 11 |

### 1.1 What the tests cover (AC-P1-09)

| Requirement (task breakdown) | Tests |
|---|---|
| Version and variant bits | `test_version_variant_and_timestamp_bits` (200 values); every generated value in every test is a version-7, RFC-variant UUID |
| Timestamp equals the clock's milliseconds | `test_version_variant_and_timestamp_bits`, `test_timestamp_follows_a_stepping_clock`, `test_the_unix_epoch_itself_is_valid` |
| Monotonic within a millisecond (counter) | `test_counter_starts_below_2_pow_11_and_increments_within_a_millisecond`; `test_counter_rollover_moves_the_timestamp_ahead` (5000 values in one clock millisecond) |
| Clock going backwards | `test_clock_going_backwards_keeps_monotonicity_and_warns`: the last timestamp is kept, the counter increments, one WARNING is logged, `clock_regressions == 1` |
| Deterministic generator reproducible across runs and OSes | `test_deterministic_generator_matches_the_hand_derived_values`: the first two UUIDs for seed 42 were derived by hand from `sha256sum` output (documented in the test); `test_deterministic_generator_is_reproducible` (500 values); `test_property_seeded_source_follows_its_definition` rebuilds the stream with `hashlib` alone. The same tests run on Windows and Linux CI |
| Type confusion rejected by mypy | `tests/typing/ids_type_confusion.py`: 9 marked errors, checked by `nox -s typing_negative` (new gate). The checker's own tests show that a missing or an unexpected error fails |
| Type confusion rejected at run time | `test_the_ten_id_types_are_distinct`, `test_an_id_refuses_another_id_type` (all 10 types), `test_ids_wrap_only_uuid7` (string, int, None, version 3, NCS variant, nil) |
| Concurrency | `test_concurrent_callers_get_unique_increasing_values`: 8 threads × 400 values, all unique and increasing per thread |
| Failure handling | instants before 1970; a random source returning out-of-range, float, None or bool values; invalid bit counts and seeds |
| `ContentId` | equals `content_hash` and `Envelope.content_hash`; validation |
| Static rules RANDOMNESS, UUID-GEN (risk row) | `tests/static/test_randomness_and_uuid.py`: 10 injected uses (`random`, `numpy.random`, `secrets`, `os.urandom`, `uuid.uuid1/4/7`, `getattr`) are each reported at file, line and rule; nested scopes inside `SystemRandomSource` are not exempt |

### 1.2 Decisions taken under delegated authority

- **P1-D03 and P1-D26** (`PHASE1_ARCHITECTURE_DECISIONS.md` §3.20): the owner delegated them on 2026-12-21, and the implementer decided them. They are recorded as "decided under delegation", not owner-approved.
- **Gates added:**
  - `typing_negative` is scheduled for this increment (PHASE1_ACCEPTANCE_CRITERIA §2.1).
  - Rules RANDOMNESS and UUID-GEN implement PHASE1_TEST_STRATEGY §3 and the P1-I07 risk row.
  - The nox suite now has 13 sessions.

## Coverage (`nox -s coverage`)

`0 floor(s) missed in 35 file(s)`. No coverage exclusions were added.

| File | Statements | Missed | Branches | Missed branches | Line | Branch | Floor (line / branch) |
|---|---|---|---|---|---|---|---|
| `src/qeq/core/ids.py` | 156 | 0 | 28 | 0 | **100.0 %** | **100.0 %** | `qeq.core.ids`: 95 % / 90 % |
| `tools/check_static.py` | 163 | 1 | 56 | 1 | **99.4 %** | **98.2 %** | `tools/`: 85 % / 75 % |
| `tools/check_negative_typing.py` | 74 | 3 | 30 | 4 | **95.9 %** | **86.7 %** | `tools/`: 85 % / 75 % |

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
- **Static:** `0 problem(s) in 31 file(s); rules: WALL-CLOCK, RANDOMNESS, UUID-GEN`.
- **Negative typing:** `0 problem(s); 1 file(s), 9 expected error(s) reported`.
- **Audit:** 71 packages audited on this platform, 0 vulnerable.
