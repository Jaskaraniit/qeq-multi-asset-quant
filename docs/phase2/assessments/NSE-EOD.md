# Draft assessment: NSE end-of-day equity files

| Field | Value |
|---|---|
| Status | `proposed`. Written by the implementer, not approved |
| Dataset ID | `nse-eod` |
| Delivery | File import; QEQ does not download it |
| Merge gate NG-1 | **Not met** (checked on 2026-12-22). The decoder is kept in a separate draft pull request and is not part of the Phase 2 branches |

## What official documents say

| Document | Says |
|---|---|
| [NSE: readme of the new bhavcopy format](https://nsearchives.nseindia.com/content/new_bhavcopy_format_readme.xlsx) (no date found) | Which column of the new file replaces which column of the old one. Seen only as an extract in a search result; the file itself could not be opened |
| [SEBI: UDiFF guidance note V2023.10](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/UDiFF%20guidance%20document_Ver1.0.pdf), on NSE's site | Amounts are in rupees, up to six decimals (section 2.3.6). Dates are ISO 8601. `F` in the file name marks a final file. It does not define the fields and does not mention quantities, adjustment or sessions |
| [NSE: all reports](https://www.nseindia.in/all-reports), read on 2026-12-22 | The old files ended on 8 July 2024. The 52-week columns of another report are adjusted for corporate actions; for the unadjusted 52-week high and low it refers to the bhavcopy |
| [NSE circular 87/2024 (NSE/CMTR/62825), 8 July 2024](https://nsearchives.nseindia.com/content/circulars/CMTR62825.pdf) | Fields of a third file, the interim bhavcopy. No units, adjustment or session scope |

## What follows for each field

| Field | Old column | New column | Name confirmed | Unit | Adjustment basis | Session scope, source of the value |
|---|---|---|---|---|---|---|
| Open | `OPEN` | `OpnPric` | Yes | Rupees (new format only) | **No document** | **No document** |
| High | `HIGH` | `HghPric` | Yes | Rupees (new format only) | Indirect: NSE names the bhavcopy as the source of unadjusted 52-week highs | **No document** |
| Low | `LOW` | `LwPric` | Yes | Rupees (new format only) | Indirect, as for the high | **No document** |
| Close | `CLOSE` | `ClsPric` | Yes | Rupees (new format only) | **No document** | Closing-price rule by date, itself `unverified` |
| Last price | `LAST` | `LastPric` | Yes | Rupees (new format only) | **No document** | **No document** |
| Previous close | `PREVCLOSE` | `PrvsClsgPric` | Yes | Rupees (new format only) | **No document** | **No document** |
| Volume | `TOTTRDQTY` | `TtlTradgVol` | **No** | **No document** | **No document** | **No document** |
| Traded value | `TOTTRDVAL` | `TtlTrfVal` | **No** | Rupees (new format only) | Not applicable | **No document** |

Secondary sources call the volume "shares traded" and treat the file as unadjusted. That is plausible, but NG-1 asks for official exchange documents, so it does not count.

**What would close NG-1:** a document of NSE that states, for both formats, that open, high, low, close and volume are the values as traded, with the unit of the volume and the trading sessions covered. The field master of the UDiFF catalogue or a written answer from NSE could do it. The owner can also open the readme file above; if it says more than the extract, the table changes.

## Other questions

| Question | Answer |
|---|---|
| Availability | `MODELLED`. No publication time is documented, so the rule is the open of the next session |
| Revision basis | `LATEST_ONLY` |
| Revision risk | Low, by the provisional classification of DATA §5.2.3 |
| Delisted companies | A file for each day lists what traded on that day, so an unbroken archive contains them. This has to be shown for the owner's archive |
| Corporate actions | Not in the file; a separate source is needed |
| Licence | **Open.** The owner checks the exchange's terms |
