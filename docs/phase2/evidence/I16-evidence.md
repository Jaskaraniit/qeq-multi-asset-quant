# P2-I16 — Evidence: snapshots and reconstruction

| Field | Value |
|---|---|
| Status | **In review.** Written by the implementer; not reviewed independently and not accepted. Gate NG-4 is for the reviewer to decide |
| Version | 0.1.0 (2026-12-23) |

All data, and all approvals in these tests, are synthetic. No real dataset is assessed or approved.

## Gate NG-4 and AC-P2-18

Every row marked "both stores" runs in memory and on PostgreSQL, with real Parquet files, on Windows and Linux in CI.

| Requirement | Test |
|---|---|
| One committed ID for the end-to-end fixture | Both stores. `test_the_id_is_the_committed_one_for_every_batch_split`; golden case `S001`, status `proposed` |
| The same ID for one batch, two batches and another order of batches | Same test |
| The same ID for any order of rows and files | `test_the_order_of_rows_and_files_does_not_matter`, 25 generated orders |
| The same ID after a rebuild from raw files and reference data into an empty store | Both stores. `test_a_rebuild_from_raw_files_gives_the_same_id`; six batches, among them a correction by the provider, a manual correction and a file that was set aside |
| The rebuild can fail | A target that loses one batch gives another ID, and the report names the bars and raw files of that dataset |
| Every single change gives another ID | 18 changes, each with the manifest entries that must differ, and the knowledge ceiling |
| Unrelated facts change nothing | `test_facts_that_no_read_can_reach_change_nothing` |
| Wrong and incomplete data | Both stores. `S002`: a price wrong by a factor of ten and no file for 2025. Stable ID, rebuilds to the same ID, and still `incomplete` and `ASSESSMENT_PENDING` |
| Four separate statements | `tests/integration/test_snapshot_labels.py`: a successful rebuild changes only the first |

The tests are in `tests/integration/test_snapshot_rebuild.py` unless another file is named.

## Other requirements

| Requirement | Test |
|---|---|
| Later data leave an old snapshot as it was | Both stores; eight kinds of later facts, compared over every reader. Also after each of the 18 changes |
| DC-06: an older snapshot does not contain a split that was loaded later | `tests/data_canaries/test_dc_06_backfilled_split.py` |
| A question after the ceiling is an error in each of 11 reading functions | `test_a_question_after_the_ceiling_is_an_error` |
| A fact with a time of recording below the ceiling, from a clock that ran backwards, is noticed | `test_a_clock_that_ran_backwards_is_noticed` |
| A file in use cannot be deleted | `test_columns_agree_and_a_file_in_use_cannot_go`, on PostgreSQL |
| Authoritative use: no decision, approval after the snapshot, withdrawal, rejection, newer assessment, other mapping, venue, asset class, first or last day, declaration, rule, high-risk restated values, actions without a source | `tests/integration/test_authoritative_gate.py`; each alone, with its exact message |
| No availability rule gives a time before the documented one (AC-P2-13) | `tests/integration/test_availability_rules.py`: five rules on every session of every calendar seed |

## What the golden cases show

The snapshot ID is computed outside QEQ from the manifest, with Python's `json` and `hashlib`. So are the hash of one partition and one raw-file checksum, from typed-in values. The other hashes inside the manifest come from the program. They show that nothing changes between platforms, not that each of them is right.

## Reading speed (AC-P2-20)

The benchmark of P2-I12 runs in every evidence pack. Limit: median of 2.0 s. Shared runners differ from run to run.

| Commit of | Linux runner | Windows runner |
|---|---|---|
| P2-I12 | 1.30 s | 1.76 s |
| P2-I13 | 0.82 s | 1.71 s |
| P2-I14 | 0.81 s | **2.31 s, not met** |
| P2-I15 | 1.47 s | See the review report |

The Windows runner of P2-I14 was slow as a whole: the job took 62 minutes, against 42 for P2-I13. The limit was still missed, so the criterion is not met. P2-I16 makes the read faster in two places, writing plain text in the canonical encoder and filling the panel. Results and hashes are the same. On the implementer's machine the median went from 1.42–1.52 s to 1.33–1.41 s, which is less than the spread between runners. The run on the owner's machine is still missing.

## Known limits

- A rebuild needs the reference data. Corporate actions and memberships are copied, so their files are only checked for presence and checksum, not read again.
- Whether a rebuild was run is not stored; the report is a return value. The restore drill of P2-I19 covers backups.
- Making a snapshot hashes every row: about 27 seconds for 500 listings over ten years on the implementer's machine. If other writers commit at the same time, it is repeated at most twice.
- Completeness reads the reports of all batches for each venue and year. With thousands of batches this will be slow; it has not been measured.
- Instruments, listings and calendars are not datasets. No approval covers them, and several calendars are not verified against official documents (I04 evidence).
- There is no command for snapshots yet (P2-I19).
