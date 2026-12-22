# P2-I07 — Evidence: curated store

| Field | Value |
|---|---|
| Status | **In review.** Written by the implementer; not reviewed independently and not accepted |
| Version | 0.1.0 (2026-12-22) |

## Merge gate NG-2

The gate asks for DC-08 and DC-09 against the real store on both platforms. The tests run in CI on Windows and Linux with PostgreSQL 17 and real files. The reviewer decides about the gate, from the CI run of this pull request.

| Canary | Test | Can it fail? |
|---|---|---|
| DC-08: killed between publishing and registering | `tests/data_canaries/test_dc_08_crash_before_register.py` | Yes: a reader of folders would show the uncommitted file |
| DC-09: altered or deleted file | `tests/data_canaries/test_dc_09_altered_file.py`, with the exit status of `qeq data verify` | Yes: a reader without checksums returns six rows without a complaint |

## Crash matrix

`tests/integration/test_curated_store.py::test_the_crash_matrix` kills a second process with `os._exit`.

| Killed | Rows visible | Files left | Second run |
|---|---|---|---|
| While writing to staging | 0 | 1 | Same logical hash as an uninterrupted run |
| After staging | 0 | 1 | Same |
| After publishing, before registering (point 6) | 0 | 1 | Same |
| Transaction open, not committed (point 7) | 0 | 1 | Same |
| Committed, answer lost (point 8) | 12 | 0 | Not needed |

## Other requirements

| Requirement | Test |
|---|---|
| Exact round trip; excess digits, floats and NaN refused | `tests/unit/data/test_bar_table.py` |
| Column conversion equals `float(Decimal)` bit for bit, also beyond 2⁵³ | `tests/unit/core/test_analytics.py`, property test |
| PyArrow casts to float refused | `tests/static/test_float_boundary.py`, four new cases |
| Logical hash: equal to the general encoder, a fixed value from `sha256sum`, unchanged by order, batch and `recorded_at`, changed by every value | `tests/unit/data/test_bar_table.py`. The fixed value is checked on both platforms |
| Row identities unique within a file, across files, batches and simultaneous transactions; a planted duplicate stops the read and is reported | `tests/integration/test_uniqueness.py`. Two processes at once: DC-07 in P2-I10 |

## Timings

`benchmarks/curated_store.py`, 1,260,000 rows, on the implementer's Linux container with two cores. Not from the owner's machine and not from CI.

| Step | Result |
|---|---|
| Logical hash | 24.0 s. The limit in the plan is 60 s |
| Stage: write, read back, hash twice | 54.5 s |
| Read with checksum and uniqueness check | 0.67 s |
| Convert five columns to `float64` | 0.07 s |
| File size, prices without repetition | 37.0 MB |

## Limits

Each read loads whole files into memory. Compaction is out of scope. A power failure is not tested.
