# P1-I05 — Acceptance evidence (author-produced)

| Field | Value |
|---|---|
| Increment | P1-I05: time, clocks and calendar references |
| Produced | 2026-12-20, by the implementer (author role, PHASE1_ACCEPTANCE_CRITERIA §1), from a **local Linux x86-64 run** (CPython 3.13.18, `uv run --locked nox`) on a clean checkout of commit **`ad3ab9b4a642009d59885229c4d66a94c4d28706`** (branch `phase-1/P1-I05`, based on `main` at `b475008`) |
| Commits | `ad3ab9b4a642009d59885229c4d66a94c4d28706` is the corrected implementation. The next commit adds only this evidence file. Pull request #5 records that final head and its Windows and Linux CI runs |
| Status | **Corrected twice after independent review: the WALL-CLOCK exemption (§2.1, in `d1b2860`) and invalid `tzinfo` offsets (§1.2, in `ad3ab9b`). Prepared for re-review. Not accepted.** Owner-side Windows evidence (IG-3) is pending for this commit. The owner's IG-3 on the previous head `11e9af8` does not cover this correction |
| `uv.lock` | SHA-256 `2e868b7b00593fac694f82770edc4c87ad7a1c966e958495eb5dd228b1bd86a5`, unchanged from `main`. No dependency added or changed: `tzdata` (P1-D05) has been a locked runtime dependency since P1-I01 |
| `tzdata` | 2026.6 (IANA 2026f) |
| Owner decisions applied | P1-D02 (frozen, slotted dataclasses; ADR-0018), P1-D05 (`tzdata`), P1-D16 (aware datetimes normalised to UTC), P1-D21 (`Calendar` port methods), P1-D22 (`CalendarRef` format), P1-D23 (DST gap and overlap follow P1-D16 and PEP 495) |

## 1. Test results

`596` tests: **595 passed, 0 failed, 0 skipped, 1 xfailed**. The one xfail is the expected P1-D19 pending test from P1-I04 (`tests/unit/infra/test_config.py`), which is strict and excuses only the missing P1-I06 functionality.

| Test file | Tests |
|---|---|
| `tests/static/test_wall_clock.py` | 23 |
| `tests/test_smoke.py` | 3 |
| `tests/tools/test_check_coverage.py` | 21 |
| `tests/tools/test_check_docs.py` | 62 |
| `tests/tools/test_check_static.py` | 38 |
| `tests/tools/test_import_contracts.py` | 47 |
| `tests/unit/cli/test_main.py` | 9 |
| `tests/unit/core/test_calendar.py` | 62 |
| `tests/unit/core/test_errors.py` | 98 |
| `tests/unit/core/test_time.py` | 95 |
| `tests/unit/infra/test_config.py` | 61 |
| `tests/unit/infra/test_logging.py` | 66 |
| `tests/unit/test_bootstrap.py` | 11 |

New in P1-I05: `tests/unit/core/test_time.py`, `tests/unit/core/test_calendar.py`, `tests/static/test_wall_clock.py`, `tests/tools/test_check_static.py`.

### 1.1 What the new tests cover

| Requirement | Tests |
|---|---|
| Naive datetimes rejected | `test_naive_datetimes_are_rejected` (including a `tzinfo` whose `utcoffset()` is `None`, and `datetime.min`/`max`); property `test_property_naive_is_always_rejected` |
| Aware UTC and non-UTC handling; instant preserved | `test_utc_input_is_returned_unchanged`; `test_aware_non_utc_datetimes_are_converted` (IST +05:30, a fixed -03:30 offset, New York in winter and summer); properties `test_property_conversion_preserves_the_instant` (every zone in `tzdata`, both `fold` values, years 1 to 9999), `test_property_utc_to_zone_and_back_is_identity`, `test_property_fixed_offsets_preserve_the_instant` |
| DST gap and overlap (P1-D23) | `test_dst_overlap_and_gap_follow_pep_495`: 12 cases (New York, London, Sydney; both directions; `fold` 0 and 1), expected UTC values derived by hand from the 2026 transition dates; `test_every_minute_across_a_transition_round_trips` (6 transitions × 240 minutes) |
| Sub-microsecond rejected, never rounded | `test_sub_microsecond_precision_is_rejected_not_rounded`; out-of-range instants rejected |
| `SessionDate` never from a `datetime` | `test_session_date_cannot_be_built_from_a_datetime` (naive, UTC, New York); property `test_property_no_datetime_becomes_a_session_date`; `date` subclasses, strings and numbers rejected; strict `from_iso` |
| MIC validation | valid MICs; invalid length, lowercase and invalid characters (punctuation, accented, full-width, non-ASCII digits, whitespace, newline); non-`str` input; properties for acceptance exactly when the format matches |
| `CalendarRef` (P1-D22) | ID format, version ≥ 1, `bool`/`float`/`str`/`Decimal` versions rejected, versions distinguish references, ordering and hashing |
| `Calendar` port (P1-D21) | Declared members and parameters; a structural test double type-checks against the port |
| Clocks | `FixedClock` and `SteppingClock` are deterministic; `SteppingClock` rejects a non-positive step and stops at the end of the range; `SystemClock` returns a UTC instant between two wall-clock reads |
| No hidden wall-clock reads | `test_no_hidden_wall_clock_reads`: in a subprocess with `datetime.now`/`utcnow`/`today`, `date.today`, `time.time` and `time.time_ns` replaced by functions that raise, importing the core and using `FixedClock`, `SteppingClock`, `SessionDate` and `CalendarRef` works; only `SystemClock` reaches the wall clock (the control) |

### 1.2 Correction: invalid `tzinfo` offsets

**Defect.**
- In `11e9af8`, `utc_instant()` called `dt.utcoffset()` without a guard.
- A `tzinfo` that returns an offset Python rejects caused a raw error instead of a typed one: a non-`timedelta` raised `TypeError`, and an offset not strictly between −24 h and +24 h raised `ValueError`.
- The same errors escaped through `FixedClock` and `SteppingClock`. This was contrary to P1-D02 and ADR-0018.

**Fix.**
- `utc_instant()` now converts exactly those two exceptions from `utcoffset()` into `DomainValidationError`, at the caller's field path, with reason `invalid_offset`. The original context is suppressed (`from None`).
- A naive datetime, where `utcoffset()` returns `None`, is still reported as `naive_datetime`.
- No other exception is caught, and valid normalisation is unchanged.

**Tests** (`tests/unit/core/test_time.py`):

| Test | Cases | Asserted |
|---|---|---|
| `test_the_test_tzinfo_triggers_pythons_own_offset_validation` | +24 h, −24 h, `5` | The test `tzinfo` makes Python itself raise `ValueError`, `ValueError` and `TypeError` |
| `test_utc_instant_rejects_an_invalid_offset` | same | `DomainValidationError`, field `instant`, reason `invalid_offset`, no exception context |
| `test_fixed_clock_rejects_an_invalid_offset` | same | `DomainValidationError`, field `instant`, reason `invalid_offset` |
| `test_stepping_clock_rejects_an_invalid_offset` | same | `DomainValidationError`, field `start`, reason `invalid_offset` |
| `test_a_naive_datetime_is_not_an_invalid_offset` | `utcoffset()` returns `None` | reason `naive_datetime` |
| `test_a_valid_30_second_offset_converts_exactly` | UTC+00:00:30 | 09:15:00.123456 local is 09:14:30.123456 UTC |

**Reproduction.** The nine rejection cases fail without the fix, with raw `ValueError` or `TypeError`, and pass with it.

## 2. Static check WALL-CLOCK (`nox -s static`, `tools/check_static.py`)

Real tree: `0 problem(s) in 30 file(s); rules: WALL-CLOCK`.

Negative tests (`tests/static/test_wall_clock.py`) copy `src/qeq` to a temporary directory, add one forbidden read, and check that the gate reports exactly that file and line, and that the command exits with status 1:

| Case | Where | Form |
|---|---|---|
| 1 | `qeq/core/calendar.py` | `datetime.now()` in a function |
| 2 | `qeq/core/time.py`, outside `SystemClock` | module-level `datetime.now(UTC)` (an import-time read) |
| 3 | `qeq/core/time.py`, in another clock class | `date.today()` |
| 4 | `qeq/core/ports.py` | `import datetime as _d` then `_d.date.today()` |
| 5 | `qeq/infra/config.py` | `import time as _t` then `_t.time_ns()` |
| 6 | `qeq/infra/logging.py` | `time.time()` |
| 7 | `qeq/cli/main.py` | `from time import time as _now` |
| 8 | `qeq/bootstrap.py` | `getattr(datetime.datetime, 'utcnow')` |
| 9 | `qeq/infra/__init__.py` | a reference, not a call: `field(default_factory=_DT.today)` |
| 10 | `qeq/core/calendar.py` | a class named `SystemClock` outside `qeq/core/time.py` |

All ten are also added at once and reported together (10 problems).

### 2.1 Correction after independent review

**Defect.** In the first submission (`986bbb1`), the exemption tested `class_stack[:1] == ["SystemClock"]`. Anything lexically inside `SystemClock` was exempt, including a nested class such as `class _Nested: value = datetime.utcnow`. A test asserted that behaviour.

**Fix.** The visitor now tracks every lexical scope: class, function and lambda. A read is exempt only in the body of a method defined directly in the top-level `SystemClock` of `qeq/core/time.py`. Each of the following is checked:
- the class body;
- nested classes, functions and lambdas;
- a method's decorators, default values and annotations, which are evaluated at import;
- a class's decorators and bases, which are evaluated outside the class.

**Regression tests.** Each of the following inserts code into `SystemClock` in a copy of the real tree and requires exactly one problem, at the inserted file and line:

| Case | Inserted into `SystemClock` |
|---|---|
| `nested-class-attribute` | `class _Nested: value = datetime.utcnow` |
| `method-of-a-nested-class` | a nested class whose method calls `datetime.now(UTC)` |
| `nested-function-in-a-method` | a function defined inside a method |
| `lambda-in-a-method` | `lambda: date.today()` |
| `class-body-reference` | `_read = datetime.now` |
| `default-argument-evaluated-at-import` | `def at(self, when=datetime.now(UTC))` |
| `aliased-import-in-a-nested-function` | `import time as _t` and `_t.time()` in a nested function |
| `getattr-in-a-nested-class` | `getattr(datetime, 'utcnow')` in a nested class |

- **Still allowed:** reads in methods defined directly in `SystemClock`, including an `async` method and a comprehension inside a method (`test_direct_reads_in_system_clock_methods_stay_allowed`).
- **Snippet tests** in `tests/tools/test_check_static.py` cover the same scopes. They also cover a `SystemClock` nested inside another class and a class decorator.
- **Reproduction:** all 16 new cases fail against the checker of `986bbb1`, and all pass now. The rule's own unit tests (`tests/tools/test_check_static.py`) cover every alias form, star imports, nested imports and code that must not be reported (`time.monotonic`, `clock.now()`, relative imports, names rebound locally).

## 3. Coverage (`nox -s coverage`)

Every file meets its floor: `0 floor(s) missed in 33 file(s)`.

| File | Statements | Missed | Branches | Missed branches | Line | Branch | Floor (line / branch) |
|---|---|---|---|---|---|---|---|
| `src/qeq/core/time.py` | 78 | 0 | 16 | 0 | **100.0 %** | **100.0 %** | `qeq.core.time`: 95 % / 90 % |
| `src/qeq/core/calendar.py` | 43 | 0 | 12 | 0 | **100.0 %** | **100.0 %** | none listed in AC §4 (reported) |
| `src/qeq/core/ports.py` | 6 | 0 | 0 | 0 | **100.0 %** | **100.0 %** | none listed in AC §4 (reported) |
| `tools/check_static.py` | 133 | 1 | 42 | 1 | **99.2 %** | **97.6 %** | `tools/`: 85 % / 75 % |

No coverage exclusions were added.

## 4. Nox sessions

`uv run --locked nox` runs 12 sessions. `static` is new in P1-I05 and is a mandatory gate on Windows and Linux from now on.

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

Import contracts: `Contracts: 24 kept, 0 broken.` (unchanged from P1-I04).

## 5. Limitations

- **Time zones at run time.** On Linux, `zoneinfo.ZoneInfo(key)` reads the operating system's database before it falls back to `tzdata`. P1-I05 creates no zones in QEQ code, and its tests load zones from the `tzdata` package directly, so both platforms test the same data. When QEQ first creates zones (exchange time zones, P2), it must load them from `tzdata` too. `qeq.core` cannot, because REPOSITORY_STRUCTURE §5 allows it only the standard library.
- **Hypothesis profiles.** The `dev`/`ci`/`nightly` profiles of PHASE1_TEST_STRATEGY §3 are not configured yet (also true of P1-I03), so property tests use Hypothesis defaults (100 examples, random seed). The DST cases are fixed examples and do not depend on the seed.
- **Static rule reach.** WALL-CLOCK cannot follow imports made through `importlib` or `__import__`.
- **`qeq.infra.logging` clock.** Logging still takes its own clock callable (P1-I03). Wiring it to the `Clock` port belongs to a later increment.
