# P1-I04 — Acceptance evidence (author-produced)

| Field | Value |
|---|---|
| Increment | P1-I04: configuration and environment handling |
| Produced | 2026-12-20, by Claude (author), from a **local Linux x86-64 run** (CPython 3.13.18, `uv run --locked nox`) on the P1-I04 working tree |
| Status | **Revised after independent review. The P1-D19 xfail excuses only missing P1-I06 functionality; invalid UTF-8 files raise ConfigurationError; C10 also covers the root package `qeq` (contract `C10-root`). Prepared for re-review. Not accepted.** Windows and Linux CI results, the owner's PowerShell run of `qeq config show` and IG-3 are recorded in the pull request |
| `uv.lock` | SHA-256 `2e868b7b00593fac694f82770edc4c87ad7a1c966e958495eb5dd228b1bd86a5`, unchanged from `main` |
| Owner decisions applied | P1-D17 (composition root `qeq.bootstrap`, contract C10), P1-D18 (live flag file-only), P1-D19 (interim hash), P1-D20 (unknown `QEQ_*` variables rejected, three allowed) |

## 1. Test results

378 tests: **377 passed, 0 failed, 0 errors, 0 skipped, 1 xfailed (expected)**. This is the JUnit report of `nox -s tests`, which runs with `PYTHONWARNDEFAULTENCODING=1` and treats warnings as errors.

The expected failure is `test_config_hash_uses_the_p1_i06_canonical_encoding`. It is strict-xfail for `ImportError` and `AttributeError` only, so the only excused failure is the absence of P1-I06's `canonical_hash`.
- If `canonical_hash` exists and the hash differs, or the scheme was not switched, the test raises `AssertionError` and fails the suite.
- If everything matches, the test passes and strict xfail fails the suite until the marker is removed.
- Four further tests show these transitions, by inspecting the marker and by injecting a fake `canonical_hash` (owner decision P1-D19).

| Test file | Tests |
|---|---|
| `tests/test_smoke.py` | 3 |
| `tests/tools/test_check_coverage.py` | 21 |
| `tests/tools/test_check_docs.py` | 62 |
| `tests/tools/test_import_contracts.py` | 47 |
| `tests/unit/cli/test_main.py` | 9 |
| `tests/unit/core/test_errors.py` | 98 |
| `tests/unit/infra/test_config.py` | 61 |
| `tests/unit/infra/test_logging.py` | 66 |
| `tests/unit/test_bootstrap.py` | 11 |

## 2. Coverage (`nox -s coverage`)

Result: `0 floor(s) missed in 29 file(s)`.

| File | Statements | Missed | Branches | Missed branches | Line | Branch | Floor (line / branch) |
|---|---|---|---|---|---|---|---|
| `src/qeq/infra/config.py` | 178 | 2 | 48 | 0 | **98.9 %** | **100.0 %** | `qeq.infra.*`: 85 % / 75 % |
| `src/qeq/cli/main.py` | 35 | 0 | 2 | 0 | **100.0 %** | **100.0 %** | `qeq.cli`: 85 % / 75 % |
| `src/qeq/cli/__init__.py` | 0 | 0 | 0 | 0 | **100.0 %** | **100.0 %** | `qeq.cli`: 85 % / 75 % |
| `src/qeq/bootstrap.py` | 22 | 1 | 2 | 1 | **95.5 %** | **50.0 %** | none listed in AC §4 (reported) |

No file or line is excluded from measurement.
- **`config.py`** misses lines 212, 257: the `get_field_value` methods that pydantic-settings requires every source to define. QEQ's sources load the whole model in `__call__`, so pydantic-settings never calls them.
- **`bootstrap.py`** misses its `if __name__ == "__main__"` line, which runs only in subprocesses (tested in `tests/unit/test_bootstrap.py`, where it is not measured).

## 3. Nox sessions

Import contracts: `Contracts: 24 kept, 0 broken.` (C10 added: `C10` for the 15 packages and `C10-root` for the root package `qeq`).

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

## 4. `qeq config show` (author run, Linux, no `QEQ_*` variables set)

```json
{
  "config_file": null,
  "config_hash": "944b9a89491bc53f28ed599adbd6cbc7f2163f34fbc89c1cd90e3da4bde2274a",
  "hash_scheme": "qeq-config-json-v0",
  "values": {
    "execution": {
      "live": {
        "enabled": false
      }
    }
  }
}
```
