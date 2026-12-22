# P2-I09 — Evidence: normalisation and blocking validation

| Field | Value |
|---|---|
| Status | **In review.** Written by the implementer; not reviewed independently and not accepted |
| Version | 0.1.0 (2026-12-22) |

## Rule matrix

`tests/integration/test_rules.py`. The manifest of planted rows was written before the rules were run. The findings equal it in both directions: 32 rows, of which 22 must be rejected.

| Rule | Rows that must be rejected | Clean twins that must pass |
|---|---|---|
| N01 identity | Unknown code, wrong venue; ISIN of another company (own test) | Code valid on the day; no ISIN on record |
| N02 currency | US dollars for an Indian listing | Rupees |
| V01 schema | No close, no volume, ten decimals, text in a price, broken date | Nine decimals, zeros after nine decimals |
| V02 consistency | Close above high, open below low, high below low | Close equal to the high, open equal to the low |
| V03 positivity | Low of zero, negative volume, negative turnover, all prices zero | Smallest price, volume of zero |
| V04 calendar | Holiday, Sunday, day outside the calendar | Same day in New York, special Saturday |
| V05 duplicates | Second of two equal rows, both of two different rows | First of two equal rows |

A row that breaks two rules is listed with both.

## Other requirements

| Requirement | Test |
|---|---|
| Accepted + rejected = input, and accepted values equal the input, for any generated file | `tests/property/test_row_accounting.py`; also a database check on `batch_report` |
| Threshold of 1 % below, at and above: 0 and 1 of 100 pass, 2 of 100 set the batch aside | `tests/integration/test_rules.py` |
| File-scope failures | Same file, six cases |
| Prices in minor units: only the declared factor changes them | Same file |
| DC-04 unknown session: 0 bars, every row rejected by V04, one suspected session | `tests/data_canaries/test_dc_04_unknown_session.py`. A rule set without V04 is caught |
| DC-10 reused ticker: each bar goes to the owner of its day, days between are rejected, never two owners | `tests/data_canaries/test_dc_10_reused_ticker.py`. A lookup without a date is caught |
| Reports, rejections and issues stored in PostgreSQL | `tests/integration/test_rules.py` |

Rules V06 to V12 come with P2-I11. The canaries DC-04 and DC-10 stop here before storing; P2-I10 adds the storing.
