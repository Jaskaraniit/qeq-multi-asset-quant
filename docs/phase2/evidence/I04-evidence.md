# P2-I04 — Evidence: calendars, session phases and closing-price rules

| Field | Value |
|---|---|
| Status | **In review.** Written by the implementer; not reviewed independently and not accepted |
| Version | 0.1.0 (2026-12-22) |

## What the tests show (AC-P2-05)

All in `tests/integration/test_calendars.py`, each against the in-memory store and PostgreSQL 17, with the real seed files.

| Requirement | Test |
|---|---|
| NSE on 2 March 2024 and 1 February 2026; before, on and after 3 August and 7 December 2026; a US half day; both US clock changes | `test_golden_days` (golden cases C001 and C002, UTC times worked out by hand, status `proposed`) |
| Closing method before, on and after both changes; `unspecified` for an unknown group; a day without a rule, or with two, raises | `test_the_closing_method_of_each_day`, `test_two_rules_for_one_day_raise` |
| US trade date before and after 6 December 2026 | `test_the_us_trade_date_changes_with_overnight_trading` |
| A holiday announced late (15 January 2026, announced on 12 January) | `test_a_holiday_announced_late` |
| Nothing is known before its announcement, and an unknown weekday raises instead of counting as a holiday | `test_only_announced_sessions_and_hours_are_known` |
| An old version keeps its old answer | `test_an_old_version_keeps_its_old_answer` |
| Properties: ranges join without gap or overlap, sessions never overlap, a later rule changes no earlier session | `tests/property/data/test_calendar_properties.py` |

BSE has the same sessions as NSE in its seed. The two weekend sessions of BSE that AC-P2-05 names are golden case C003, added in P2-I16. Its hours come from the seed, which cites no BSE document.

## Difference report

`python tools/check_calendars.py`: 0 unexplained differences, checked by a test on every CI run.

| Venue | Sessions 2015 to 2027 | Differences from `exchange-calendars` 4.13.4 | Explained by |
|---|---|---|---|
| NSE, BSE (library: BSE, to the end of 2026) | 2,973 | 120 each | 3 budget sessions, 2 disaster-recovery sessions, 12 Muhurat sessions, 103 days on which the closing auction ends after 15:30 |
| NYSE, NYSE American, NYSE Arca, Nasdaq, Cboe BZX | 3,268 | 0 | – |

Agreement with the library is no proof. For the years marked `unverified` the holidays were taken from the library's list, so the comparison says nothing about them.

## Sources, and what has none

| Venue | Verified years | Single days verified | Day verified, hours not | Single days without a document |
|---|---|---|---|---|
| NSE | 2018, 2025, 2026, 2027 | 2026-01-15, 2026-02-01, 2026-11-08 | 2024-03-02 | 21 |
| BSE | none | none | none | 25 |
| NYSE, NYSE American, NYSE Arca | 2025, 2026, 2027 | none | none | 2 each |
| Nasdaq, Cboe BZX | none | none | none | 2 each |

**The acceptance point "every session outside the regular pattern cites a document" is not met.** The eight other NSE circulars with yearly holiday lists could not be opened in this session. The regular hours, the closing-price rules and the hours from 7 December 2026 also have no document that was read; they are marked `unverified` in the seeds. Each venue's seed file names the reason beside each entry. An `unverified` entry works in the software, but no result that rests on it may be called documented.

| Document | Title | Published |
|---|---|---|
| `nse-cmtr36475` | [NSE circular 71/2017: trading holidays 2018](https://nsearchives.nseindia.com/content/circulars/CMTR36475.pdf) | 2017-12-12 |
| `nse-msd60929` | [NSE circular 16/2024: live session on 2 March 2024](https://nsearchives.nseindia.com/content/circulars/MSD60929.pdf) | 2024-02-29 |
| `nse-cmtr65587` | [NSE circular 170/2024: trading holidays 2025](https://nsearchives.nseindia.com/content/circulars/CMTR65587.pdf) | 2024-12-13 |
| `nse-faop71777` | [NSE circular 212/2025: trading holidays 2026](https://nsearchives.nseindia.com/content/circulars/FAOP71777.pdf) | 2025-12-12 |
| `nse-cmtr72260` | [NSE circular 07/2026: trading holiday on 15 January 2026](https://nsearchives.nseindia.com/content/circulars/CMTR72260.pdf) | 2026-01-12 |
| `nse-faop72352` | [NSE circular 07/2026: live session on 1 February 2026](https://nsearchives.nseindia.com/content/circulars/FAOP72352.pdf) | 2026-01-16 |
| `nse-cmtr76941` | [NSE circular 149/2026: Muhurat trading on 8 November 2026](https://nsearchives.nseindia.com/content/circulars/CMTR76941.pdf) | 2026-10-19 |
| `nse-faop78112` | [NSE circular 179/2026: trading holidays 2027](https://nsearchives.nseindia.com/content/circulars/FAOP78112.pdf) | 2026-12-22 |
| `nyse-2024-11-08` | [NYSE Group holiday and early closings calendar for 2025 to 2027](https://www.nyse.com/trade/hours-calendars) | 2024-11-08 |
| `nyse-extended-faq` | [NYSE extended hours trading: questions and answers](https://www.nyse.com/publicdocs/nyse/NYSE_Extended_Hours_Trading_FAQ.pdf) | Not stated |

## Known limits

- Muhurat trading on 29 October 2027 has no announced hours, so the day is closed until a later version adds them.
- Extended US hours are the present ones for all years; the hours of Cboe BZX and the NYSE floor outside 09:30 to 16:00 are not recorded.
- No list of the securities in the Indian closing auction is stored. Every Indian listing therefore gets `unspecified` from 3 August 2026 until its membership is recorded.
