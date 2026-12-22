# P2-I08 — Evidence: provider interface and file import

| Field | Value |
|---|---|
| Status | **In review, and incomplete.** The NSE decoder is not in this increment, because merge gate NG-1 is not met. Written by the implementer; not reviewed independently and not accepted |
| Version | 0.1.0 (2026-12-22) |

## Merge gate NG-1: not met

No official document was found that states the adjustment basis of open, close or volume, or the unit of the volume. The [draft assessment](../assessments/NSE-EOD.md) lists every field, what was found, and what would close the gate. The plan says that the decoder is then not merged. It exists as a draft pull request of its own, outside the chain of Phase 2 branches, so that nothing depends on it. Even there, its fields are `unspecified` and the dataset cannot be registered.

## What the tests show

| Requirement | Test |
|---|---|
| One contract for every adapter: exact values, repeatable, unreadable numbers reported by row, unknown columns stop the file, other files refused | `tests/contracts/providers/provider_suite.py`, run for CSV and Parquet |
| Rows in = rows out + rows reported, for any content | Property test in `tests/unit/data/test_providers.py`; `DecodedBatch` refuses a lost or doubled record |
| Numbers go from text to `Decimal`, never through a float; Parquet float columns are refused | Same file |
| Byte order mark, line ends, quotes, blank lines, extra and nameless columns, encodings | Same file |
| Archives: exactly one file, limits on size and ratio, no nesting, the name inside is never used | Same file |
| Units are applied exactly by a declared factor | Same file |
| A mapping is written once under its name; a change needs a new version | `tests/contracts/persistence/test_dataset_contract.py`, on both stores |

All files in the tests are synthetic, with invented symbols.
