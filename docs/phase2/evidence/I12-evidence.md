# P2-I12 — Evidence: point-in-time reader

| Field | Value |
|---|---|
| Status | **In review.** Written by the implementer; not reviewed independently and not accepted |
| Version | 0.1.0 (2026-12-22) |

## Properties

`tests/property/test_point_in_time.py`, on generated worlds with two venues, late holidays, special sessions, listings that begin and end, revisions that become public in any order, withdrawals, unknown times and refused rows.

| Property | Generated examples |
|---|---|
| Every cell equals an exhaustive reference reader that shares no code with `qeq.data.pit` | 1,000 |
| Bars and reasons are bit-identical without the facts that became public after K | 1,000 |
| The same for listings | 1,000 |
| The same for calendars | 1,000 |
| The same for corporate actions with changed, cancelled and undated states | 1,000 |
| The time of recording changes nothing | 200 |
| Every cell has one outcome; values and reasons never mix (`tests/property/test_cell_status.py`) | 300 |

Memberships and fixings follow with P2-I14 and P2-I15.

**Wrong readers that the tests catch**

| Mistake | Caught |
|---|---|
| Highest revision instead of the latest vintage | Yes, after a correction: the first form of the generated worlds missed it. They now give few bars several revisions each |
| Everything that is stored counts | Yes |
| Calendar as known today | Yes |
| No publication lag | Yes |
| Listing with an end announced later | Yes |

## Canaries

| Canary | Test | Wrong variant caught |
|---|---|---|
| DC-01 later facts | `tests/data_canaries/test_dc_01_later_facts.py`, in memory and on PostgreSQL | A reader of everything stored |
| DC-06 backfilled split | `tests/data_canaries/test_dc_06_backfilled_split.py` | A filter on the time of recording. The part about older snapshots follows in P2-I16 |
| DC-11 later delisting | `tests/data_canaries/test_dc_11_future_delisting.py` | The latest record |
| DC-12 early decision | `tests/data_canaries/test_dc_12_early_decision.py` | A general lag of 30 minutes |

## Other requirements

| Requirement | Test |
|---|---|
| Each of the seven reasons, worked out by hand | `tests/property/test_cell_status.py` |
| No code fills a gap; five planted violations are found | `tests/static/test_no_filling.py` |
| Execution view: open at the open, everything else at the close, one microsecond before is refused | `tests/integration/test_execution_view.py` |
| Engines cannot import the store or the reader (contract C12), with planted violations | `tests/tools/test_import_contracts.py` |

## Read of 500 listings × 10 years (AC-P2-20)

`benchmarks/pit_read.py`: 1,251,134 rows including 1 % corrections, 1,238,500 bars returned, five runs, each in a new process. Real Parquet files with their checksums, catalog in memory.

| Machine | Median | Limit |
|---|---|---|
| Development workspace, 2 CPUs | 1.54 s | 2.0 s |

The first version took 2.47 s. The figures of both CI platforms are in the evidence packs of the pull request's run, step `pit-read`. The run on the owner's machine is open, so AC-P2-20 is open.
