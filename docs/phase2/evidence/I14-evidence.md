# P2-I14 — Evidence: universes and completeness

| Field | Value |
|---|---|
| Status | **In review.** Written by the implementer; not reviewed independently and not accepted |
| Version | 0.1.0 (2026-12-23) |

## Survivors against the full list (DC-14)

`tests/data_canaries/test_dc_14_survivor_universe.py`, in memory and on PostgreSQL. Three invented companies; C traded in 2018 and was delisted in 2021.

| List | Members on 1 June 2018 | Completeness |
|---|---|---|
| All companies | ALPHA, BETA, C | `unknown`: nobody recorded evidence |
| Only today's listings | ALPHA, BETA | `incomplete`: "1 listings of XNSE in 2018 are no members: C" |

The difference is exactly C.

## Other requirements

| Requirement | Test |
|---|---|
| A member that was delisted later is there on every tested day before its end | `tests/integration/test_universe.py` |
| An end is hidden one microsecond before it is known, and visible from then on; a membership announced after K is invisible | Same file |
| Later facts change no membership, 1,000 generated examples, compared with a direct reading of the definition | `tests/property/test_point_in_time.py` |
| Rules use only sessions that were public at K; equal values always give the same order; two currencies are refused | `tests/integration/test_universe.py` |
| `complete` without evidence is refused; a whole-market list that lacks a known listing is `incomplete` even against a record | Same file |
| Completeness of an archive: no declared file, every session, one session missing, a record without a listing, a provider without delisted companies, a calendar that covers a part of the year | Same file |
| 11 kinds of invalid record, each with its reason | Same file |
| The three times of start and end | `tests/integration/test_three_times.py` |

## Known limits

- A file whose bytes equal those of an earlier file is the same batch and changes nothing (P2-D09). A list that returns to exactly an earlier state must therefore come in a file that differs in some other way, for example with one more record. The same holds for files of bars and of corporate actions.
- A whole-market list is compared with the listings that QEQ knows. A company that QEQ never heard of cannot be missed by this check, so passing it gives `unknown`, never `complete`.
- Index constituents have high revision risk (DATA §5.2.3), and no source is assessed.
