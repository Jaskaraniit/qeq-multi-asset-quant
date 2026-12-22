# P2-I10 — Evidence: ingestion pipeline and revisions

| Field | Value |
|---|---|
| Status | **In review.** Written by the implementer; not reviewed independently and not accepted |
| Version | 0.1.0 (2026-12-22) |

## Gate NG-3

The gate asks for DC-07 with two operating-system processes and points 1 to 8 of the failure matrix, on both platforms with the real store. The tests below do this. They run in the CI jobs of both platforms against PostgreSQL 17; the pull request links the run. Whether the gate is passed is for the reviewer to say.

| Part | Test |
|---|---|
| DC-07: 20 rounds, both processes released at the same moment. One batch, one commit and one set of rows per round; exactly one process reports that it did the work; same logical hash as one process alone | `tests/data_canaries/test_dc_07_concurrent_ingest.py` |
| DC-07 with files that are set aside: both processes report the same verdict | Same file. This case failed at first and was fixed |
| Points 1 to 8: the process is killed (`os._exit`) at the point. 0 rows visible at points 1 to 7, all rows at point 8; `verify` finds nothing; the same command again gives the logical hash of an uninterrupted run | `tests/integration/faults/test_ingestion_faults.py` |

| Point | Where the process dies |
|---|---|
| 1 | Raw file half written |
| 2 | Raw file stored, batch not recorded |
| 3 | Batch recorded |
| 4 | Rows examined, verdict not stored |
| 5 | Curated file half written |
| 6 | Curated file published, not registered |
| 7 | Registered in a transaction that is not committed |
| 8 | Committed, result not reported |

## Other requirements

| Requirement | Test |
|---|---|
| DC-02: a close of 101.50 is known until the changed file arrives, 101.05 from then on. A store that keeps only the last value is caught | `tests/data_canaries/test_dc_02_provider_correction.py` |
| DC-03: 2015 data loaded in 2026 has no `OBSERVED` row. Taking the receipt as public time is caught | `tests/data_canaries/test_dc_03_backfill_class.py` |
| Same file twice, overlapping files, changed value, mapping repair after a provider correction, withdrawn and returning bar, partial file, manual correction with document, older file processed again | `tests/integration/test_revisions.py`, in memory and on PostgreSQL |
| Order and repetition of files with different bars do not change the content, for generated splits | `tests/property/test_ingestion.py` |
| The three times of each kind of backfilled record, against values worked out by hand (AC-P2-03; corporate actions and universes follow in P2-I11 and P2-I14) | `tests/integration/test_three_times.py` |
| Every stored row leads to its raw file, mapping, rule set and calendars (AC-P2-06) | `tests/e2e/test_lineage.py` |
| `qeq data ingest`: repeated, set aside (exit status 1), manual correction | `tests/integration/faults/test_ingestion_faults.py` |

## Lineage example

From `tests/e2e/test_lineage.py`: a stored bar names its batch; the batch names the SHA-256 of its raw file and mapping `syn/1`; its report names rule set `blocking/1` and version 1 of the calendars `xnse` and `xnys`. The test opens the raw file, whose checksum is verified on reading, and finds the closing price in it.

## Throughput

`benchmarks/ingestion.py`, development workspace with 2 CPUs, in-memory catalog, real files. For orientation only; no requirement depends on it.

| File | Rows | Time | Rows per second |
|---|---|---|---|
| 200 sessions of 200 listings | 40,000 | 3.2 s | 12,400 |
| One further session | 200 | 0.2 s | 990 |

## Known limits

- The records in the file are compared with every stored revision of the days concerned, read from Parquet. The cost of a daily file therefore grows with the files of its partitions. Merging partitions is out of scope.
- A process killed at point 2 leaves a raw file that no batch names, and at point 6 a curated file that is not registered. Both are harmless and found by `qeq data verify` or the next run. Removing them is part of P2-I19.
