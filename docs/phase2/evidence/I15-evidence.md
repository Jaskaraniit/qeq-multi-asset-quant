# P2-I15 — Evidence: FX fixings and rate series

| Field | Value |
|---|---|
| Status | **In review.** Written by the implementer; not reviewed independently and not accepted |
| Version | 0.1.0 (2026-12-23) |

All values are invented. No published fixing or rate is in the repository, and no source is assessed.

| Requirement (AC-P2-17, P2-D21) | Test |
|---|---|
| Source, event time, `available_at` and `recorded_at` on every value | `tests/integration/test_fx.py`, in memory and on PostgreSQL |
| A fixing is invisible one microsecond before its publication and visible from then on; its day is not enough | Same file |
| Later facts change no fixing, 1,000 generated examples with corrections and withdrawals | `tests/property/test_point_in_time.py`; DC-01 now also asks for a fixing, a rate and the members of a universe |
| A weekend is bridged only within `max_age`; beyond it the read is an error | `tests/integration/test_fx.py` |
| Converting without naming a fixing fails | Same file |
| Hand-worked conversions with asymmetric numbers: ties, a debt, an inverse, a wrong direction, a cross rate | `tests/golden/cases/fx/X001` to `X006`, status `proposed` |
| Per cent and fraction are not confused; a negative rate stays negative | `X007` to `X009` |
| 11 kinds of refused record; 17 invalid definitions; a series cannot change its unit | `tests/integration/test_fx.py` |
| No conversion outside `qeq.data.fx` | `tests/static/test_no_implicit_conversion.py`, with three planted violations |
| Files of values are checked like files of bars | `tests/integration/test_fx.py`, `tests/unit/data/test_stored_table.py` |

## Known limits

- When a source publishes is written in the definition of its series. Until a source is assessed, nobody has checked that time.
- A value dated on a holiday is stored as given. There is no calendar for fixings, so a missing day is not reported; `max_age` is the only guard on age.
- A file whose bytes equal those of an earlier file is the same batch and changes nothing (P2-D09).
