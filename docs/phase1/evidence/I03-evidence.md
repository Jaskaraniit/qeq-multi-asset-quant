# P1-I03 — Acceptance evidence (author-produced)

| Field | Value |
|---|---|
| Increment | P1-I03: errors, structured logging and correlation context |
| Produced | 2026-12-20, by Claude (author), from a **local Linux x86-64 run** (CPython 3.13.18, `uv run --locked nox`) on the P1-I03 working tree |
| Status | **Revised after independent review (recursive JSON conversion; free-text whole-word secret keys). Prepared for re-review. Not accepted.** Windows and Linux CI results, and the owner's Windows IG-3 run, are recorded in the pull request, not here |
| `uv.lock` | SHA-256 `2e868b7b00593fac694f82770edc4c87ad7a1c966e958495eb5dd228b1bd86a5`, unchanged from `main` |

## 1. Test results

294 tests: **294 passed, 0 failed, 0 errors, 0 skipped**. This is the JUnit report of `nox -s tests`, which runs with `PYTHONWARNDEFAULTENCODING=1` and treats warnings as errors.

| Test file | Tests |
|---|---|
| `tests/test_smoke.py` | 3 |
| `tests/tools/test_check_coverage.py` | 21 |
| `tests/tools/test_check_docs.py` | 62 |
| `tests/tools/test_import_contracts.py` | 44 |
| `tests/unit/core/test_errors.py` | 98 |
| `tests/unit/infra/test_logging.py` | 66 |

The property tests use Hypothesis's default 100 examples per test. Before this evidence run, the author also ran a one-off local stress pass of the five property tests at 3,000 examples each (generated secret keys, secret-like values including the whole-word keys `auth`, `session`, `otp` and `pin`, account numbers, and nested structures of non-JSON values carrying secrets): no failures, no secret in any emitted record, and every record was strict JSON.

## 2. Coverage (`nox -s coverage`)

Floors are from `PHASE1_ACCEPTANCE_CRITERIA.md` §4, applied per file by `tools/check_coverage.py`. Result: `0 floor(s) missed in 26 file(s)`.

| File | Statements | Missed | Branches | Missed branches | Line | Branch | Floor (line / branch) |
|---|---|---|---|---|---|---|---|
| `src/qeq/core/errors.py` | 163 | 0 | 52 | 0 | **100.0 %** | **100.0 %** | no floor in AC §4 (reported) |
| `src/qeq/infra/logging.py` | 160 | 0 | 74 | 0 | **100.0 %** | **100.0 %** | `qeq.infra.*`: 85 % / 75 % |
| `tools/check_coverage.py` | 98 | 2 | 30 | 2 | **98.0 %** | **93.3 %** | `tools/`: 85 % / 75 % |
| `tools/check_docs.py` | 554 | 27 | 264 | 30 | **95.1 %** | **88.6 %** | `tools/`: 85 % / 75 % (unchanged in P1-I03) |

No file or line is excluded from measurement. `tools/check_coverage.py` misses lines 72 and 143: line 72 skips a row of the §4 table with fewer than three cells, and line 143 is the `if __name__ == "__main__"` guard. The script is run as a subprocess by the `coverage` session, not under the test process. `tools/check_docs.py` is unchanged from P1-I02 and is listed because the `tools/` floor now applies to it.

## 3. Nox sessions

| Session | Result |
|---|---|
| `lint` | success |
| `format_check` | success |
| `types` | success |
| `contracts` | success |
| `docs_check` | success |
| `tests` | success |
| `coverage` | success |
| `lock_check` | success |
| `audit` | success |
| `build` | success |
| `evidence` | success |

## 4. Error codes

| Code | Class |
|---|---|
| `CONFIGURATION` | `ConfigurationError` |
| `CURRENCY_MISMATCH` | `CurrencyMismatchError` |
| `DOMAIN_VALIDATION` | `DomainValidationError` |
| `LOOK_AHEAD` | `LookAheadError` |
| `NOT_SUPPORTED` | `NotSupportedError` |
| `QEQ_ERROR` | `QeqError` |

## 5. Sample log line

This line is produced by the call documented in `docs/CONTRIBUTOR_GUIDE.md` §3.1. The test `test_contributor_guide_sample_line_is_what_the_code_emits` checks that the code still emits exactly this line.

```json
{"account_number": "****5678", "api_key": "[REDACTED]", "correlation_id": "run-2026-12-20-001", "event": "order.submitted", "level": "info", "logger": "qeq.execution", "note": "retry with password=[REDACTED]", "order_id": "ord-17", "timestamp": "2026-12-20T09:30:00.000000Z"}
```
