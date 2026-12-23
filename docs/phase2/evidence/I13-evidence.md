# P2-I13 — Evidence: price adjustment

| Field | Value |
|---|---|
| Status | **In review.** Written by the implementer; not reviewed independently and not accepted |
| Version | 0.1.0 (2026-12-23) |

## Worked cases

The expected numbers in `tests/golden/cases/adjustment/` were worked out by hand before the code was run. All 14 are `proposed`: nobody other than the implementer has verified them, so AC-P2-24 is open. `tests/unit/data/test_adjust.py` compares exact fractions, in every order of the actions, and then the rounding to `float64`.

| Case | What | Working |
|---|---|---|
| J001 | A split of one share into two | Factor 1/2: 100/2 = 50, 102/2 = 51. Volumes 1000 x 2 = 2000. |
| J002 | One share for ten | Factor 10: 5 x 10 = 50, 5.2 x 10 = 52. Volumes 1000 / 10 = 100. |
| J003 | A bonus of one new share for each share held is 2:1 | Holder of 1 has 2 afterwards, so 1/2: 300/2 = 150, 303/2 = 151.5. Volumes x 2. |
| J004 | A dividend of 2 on a close of 100 | (100 - 2)/100 = 49/50. 98 x 49/50 = 4802/50 = 2401/25 = 96.04; 100 x 49/50 = 98. The adjusted return over the ex-date is 99/98 - 1 = 1.0204 %, while a holder earned (99 + 2)/100 - 1 = 1 %. |
| J005 | A special dividend of 10 on a close of 200 | (200 - 10)/200 = 19/20. 200 x 19/20 = 190. |
| J006 | A split, and two sessions later a dividend | Split 1/2 for day 1. Dividend (50 - 1)/50 = 49/50 for days 1 to 3. Day 1: 100 x 1/2 x 49/50 = 49. Days 2 and 3: 50 x 49/50 = 49. Volume of day 1 x 2. |
| J007 | A split and a dividend with one ex-date; the dividend is per new share | One old share becomes two and receives 2 x 1 = 2. (100 - 2)/100 x 1/2 = 49/100. 100 x 49/100 = 49. Volumes x 2. |
| J008 | The same payment stated per old share gives the same factor | One old share receives 2. (100 - 2)/100 x 1/2 = 49/100. Volumes x 2. |
| J009 | A stock dividend of five percent | 20 shares become 21: 42 x 20/21 = 40. Volumes 1000 x 21/20 = 1050. |
| J010 | A factor without a finite decimal form stays exact | (30 - 1)/30 = 29/30. 10 x 29/30 = 29/3; 30 x 29/30 = 29. |
| J011 | A regular and a special dividend with one ex-date are one payment | (100 - 2 - 8)/100 = 9/10. 100 x 9/10 = 90. |
| J012 | The method without adjustment changes nothing | No action is applied. |
| J013 | The split method leaves a dividend out | A cash dividend is not among the actions of this method. |
| J014 | Nothing lies before an ex-date on the first day | Prices of the ex-date itself are not adjusted, and there is none before. |

## Other requirements

| Requirement | Test |
|---|---|
| Each refusal has its own reason, and no series is returned | `tests/unit/data/test_adjust.py`, 11 cases |
| Over an ex-date the adjusted ratio is P(e)/(P(e−1) − D) for a dividend and P(e)·n/(P(e−1)·d) for a split; on other days it is the raw one; the order of the actions does not matter | `tests/property/data/test_adjustment.py`, generated |
| A split that is public but not effective changes nothing; it counts once the bar of the ex-date is public | `tests/integration/test_adjusted_reads.py` |
| Later facts change no earlier series; raw rows are unchanged | Same file |
| An adjusted panel as raw input fails type checking and at run time; there is no default method | `tests/typing/adjusted_as_raw.py`, `tests/unit/data/test_adjust.py` |
| No name, text or schema of the data layer contains the words "total return"; four planted labels are found | `tests/static/test_no_total_return_label.py` |
| DC-13 rights issue: refused inside the range, with the ID of the action; normal outside. A method that passes over it is caught | `tests/data_canaries/test_dc_13_rights_issue.py` |

## Known limits

- Rights issues, spin-offs, mergers and returns of capital stop the calculation. A listing with one of them has no adjusted series over that range.
- Results were not compared with any provider's adjusted series. Such a comparison would inform, not prove, and needs real data.
