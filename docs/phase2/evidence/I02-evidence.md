# P2-I02 — Evidence: the three times and corporate actions, version 2

| Field | Value |
|---|---|
| Status | **In review.** Written by the implementer; not reviewed independently and not accepted |
| Version | 0.1.0 (2026-12-22) |

## Hash report before and after

`tools/hash_report.py --check` against the report of P2-I01 found one difference, an added line. No existing hash changed.

| Key | Before | After |
|---|---|---|
| 28 existing keys, including `schema:qeq.data.corporate_action` (version 1) | Unchanged | Unchanged |
| `schema:qeq.data.corporate_action:v2` | Absent | `f195363251976456f5beb65161515952fe3ce7eabae33351363d1edd115617ca` |

The new value equals golden case H021, whose bytes were typed by hand and hashed without QEQ code. H021 is `proposed`.

## What the tests show

| Requirement | Test |
|---|---|
| Presence rules, and `recorded_at` only from the injected clock | `tests/unit/data/test_knowledge.py` |
| Observed facts are not available after they were recorded; modelled ones may be | Same file |
| Bars, fixings and rates are never available before their event; announced events may be | Same file |
| A date and an instant are never converted into each other | Same file |
| Version 1 bytes still decode, with class `unknown`; version 1 refuses fields it cannot hold | `tests/unit/data/test_corporate_actions.py` |
| Round trip, golden hash and JSON Schema of version 2 | `tests/unit/test_schema_catalog.py`, `schemas/` |

## Not tested here

Visibility at a knowledge time belongs to P2-I03 and P2-I12. The stored times of each kind of record are tested where that record is first stored.
