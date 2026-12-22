# P2-I11 — Evidence: corporate actions and statistical rules

| Field | Value |
|---|---|
| Status | **In review.** Written by the implementer; not reviewed independently and not accepted |
| Version | 0.1.0 (2026-12-22) |

## Planted defects

`tests/fixtures/market_data/planted.py` holds one invented company per row, each with a year of prices at XNSE. The list was written before the rules were run. `tests/integration/test_statistics.py` compares the findings with it in both directions, in memory and on PostgreSQL. A dash means that nothing may be found; such a row is the clean twin of the one above it.

| Company | Findings |
|---|---|
| clean year | – |
| never a bar | V06 on 2024-01-01 |
| one session missing | V06 on 2024-03-12 |
| three sessions missing | V06 on 2024-03-12 |
| special saturday missing | V06 on 2024-03-02 |
| bars end early | V06 on 2024-12-26 |
| delisted | – |
| five quiet sessions | V07 on 2024-05-28 |
| four quiet sessions | – |
| same close with trades | – |
| rise of 30 percent | V08 on 2024-05-28 |
| rise of 4 percent | – |
| dividend not recorded | V08 on 2024-05-28 |
| dividend recorded | – |
| spin-off recorded | – |
| split not recorded | V08 on 2024-05-28, V09 on 2024-05-28 |
| split recorded | – |
| split absent in the price | V08 on 2024-05-28, V09 on 2024-05-28 |
| split cancelled | – |
| split of the wrong ratio | V08 on 2024-05-28, V09 on 2024-05-28 |
| reverse split recorded | – |
| bonus of one for one | – |
| ex-date without a bar | V06 on 2024-05-28 |
| above the band | V10 on 2024-05-28 |
| at the band | – |
| volume times 51 | V11 on 2024-05-28 |
| volume times 50 | – |
| volume after a split | – |
| second source differs | V12 on 2024-05-29 |
| second source nearly equal | – |

The test also checks that every rule V06 to V12 ran, that the bars are unchanged afterwards, and that a second run stores no new issue.

## Other requirements

| Requirement | Test |
|---|---|
| A split is invisible one microsecond before its public time and visible from then on | `tests/integration/test_corporate_action_store.py` |
| Changed terms and a cancellation are revisions; each earlier state stays visible at its time | Same file |
| Modelled public time: announcement, session before the ex-date, dated change, undated change, unknown | Same file, and `tests/integration/test_three_times.py` for the backfill table of P2-D04 |
| 18 kinds of invalid record, each with its reason | Same file |
| The same action twice in a file, or from two datasets, is refused | Same file |
| Factors of split, reverse split, bonus, stock dividend and dividend, by hand | `tests/unit/data/test_factors.py` |
| Selection of the visible revision on whole tables equals the definition for one record, for generated tables | `tests/property/data/test_vintages.py` |

## Known limits

- The thresholds are conventions. They were not fitted to real data, because no real dataset is approved.
- V09 does not see a small stock dividend that is missing in the price: below 20 % the difference looks like an ordinary move.
- V10 needs price bands from the caller. No source of bands is part of Phase 2.
- V07 and V11 look at one listing at a time. A whole market that stands still shows up in V06 or in the calendar check, not here.
