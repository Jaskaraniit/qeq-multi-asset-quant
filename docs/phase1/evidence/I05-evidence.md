# P1-I05 — Acceptance evidence (author-produced)

| Field | Value |
|---|---|
| Increment | P1-I05: time, clocks and calendar references |
| Produced | 2026-12-20, by Claude (author), from a **local Linux x86-64 run** (CPython /home/claude/qeq-multi-asset-quant/tools/check_static.py, `uv run --locked nox`) on branch `phase-1/P1-I05`, based on `main` at `b475008` (P1-I04 merged). The exact commit, and the Windows and Linux CI results for it, are recorded in pull request #5 |
| Status | **Prepared for independent review. Not accepted.** Owner-side Windows evidence (IG-3) is pending |
| `uv.lock` | SHA-256 `2e868b7b00593fac694f82770edc4c87ad7a1c966e958495eb5dd228b1bd86a5`, unchanged from `main`. No dependency added or changed: `tzdata` (P1-D05) has been a locked runtime dependency since P1-I01 |
| `tzdata` | 2026.6 (IANA 2026f) |
| Owner decisions applied | P1-D02 (frozen, slotted dataclasses; ADR-0018), P1-D05 (`tzdata`), P1-D16 (aware datetimes normalised to UTC), P1-D21 (`Calendar` port methods), P1-D22 (`CalendarRef` format), P1-D23 (DST gap and overlap follow P1-D16 and PEP 495) |

## 1. Test results

`564` tests: **563 passed, 0 failed, 0 skipped, 1 xfailed**. The one xfail is the expected P1-D19 pending test from P1-I04 (`tests/unit/infra/test_config.py`), which is strict and excuses only the missing P1-I06 functionality.

| Test file | Tests |
|---|---|
| `tests/static/test_wall_clock.py` | 15 |
| `tests/test_smoke.py` | 3 |
| `tests/tools/test_check_coverage.py` | 21 |
| `tests/tools/test_check_docs.py` | 62 |
| `tests/tools/test_check_static.py` | 28 |
| `tests/tools/test_import_contracts.py` | 47 |
| `tests/unit/cli/test_main.py` | 9 |
| `tests/unit/core/test_calendar.py` | 62 |
| `tests/unit/core/test_errors.py` | 98 |
| `tests/unit/core/test_time.py` | 81 |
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

All ten are also added at once and reported together (10 problems). Further reads inside the real `SystemClock` stay allowed. The rule's own unit tests (`tests/tools/test_check_static.py`) cover every alias form, star imports, nested imports and code that must not be reported (`time.monotonic`, `clock.now()`, relative imports, names rebound locally).

## 3. Coverage (`nox -s coverage`)

Every file meets its floor: `0 floor(s) missed in 33 file(s)`.

| File | Statements | Missed | Branches | Missed branches | Line | Branch | Floor (line / branch) |
|---|---|---|---|---|---|---|---|
| `src/qeq/core/time.py` | 75 | 0 | 16 | 0 | **100.0 %** | **100.0 %** | `qeq.core.time`: 95 % / 90 % |
| `src/qeq/core/calendar.py` | 43 | 0 | 12 | 0 | **100.0 %** | **100.0 %** | none listed in AC §4 (reported) |
| `src/qeq/core/ports.py` | 6 | 0 | 0 | 0 | **100.0 %** | **100.0 %** | none listed in AC §4 (reported) |
| `tools/check_static.py` | 115 | 1 | 36 | 1 | **99.1 %** | **97.2 %** | `tools/`: 85 % / 75 % |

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
