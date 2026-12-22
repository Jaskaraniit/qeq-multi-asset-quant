# P2-I05 — Evidence: dataset declarations, availability rules and assessments

| Field | Value |
|---|---|
| Status | **In review.** Written by the implementer; not reviewed independently and not accepted |
| Version | 0.1.0 (2026-12-22) |

| Requirement | Test |
|---|---|
| DC-05, AC-P2-07: 5 fields × 5 defects refused with the field named, no dataset created; five raw fields with sources accepted | `tests/data_canaries/test_dc_05_adjusted_volume.py`, 27 tests |
| The canary can fail: a variant that trusts the label "unadjusted" is caught | Same file |
| No code creates an approval; the only example in the package is a rejection | `tests/static/test_no_self_approval.py` |
| A decision needs a register entry and must match the stored assessment by hash; decisions are append-only versions | `tests/contracts/persistence/test_dataset_contract.py`, on both stores |
| Each change of the terms and each widening of the coverage is material; less coverage is not | `tests/unit/data/test_dataset.py` |
| A new assessment or declaration ends an approval | Contract suite |
| Availability: correction window, half day, clock change, next open without a document, never sooner than 30 minutes after the close, terms with effective dates | `tests/unit/data/test_dataset.py` |
| Daily data only | Same file |

**Draft assessments:** [files from the owner](../assessments/FILE-BARS.md) and [NSE end-of-day files](../assessments/NSE-EOD.md), both `proposed`.

**Limits.** The software checks that a decision names a register entry, not that the owner wrote it. `rejected` prevents new batches from P2-I10 on, when ingestion exists.
