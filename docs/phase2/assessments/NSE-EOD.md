# Draft assessment: NSE end-of-day equity files

| Field | Value |
|---|---|
| Status | `proposed`. Written by the implementer, not approved |
| Dataset ID | `nse-eod` |
| Delivery | File import; QEQ does not download it |

| Question | Answer |
|---|---|
| Adjustment basis of open, high, low, close, volume | **Not verified yet.** Merge gate NG-1 of P2-I08 asks for official exchange documents. Until then the fields are `unspecified` and the dataset cannot be registered |
| Session scope, unit of volume | **Not verified yet** |
| Source of the close | Depends on the date (P2-D13): the average price of the last 30 minutes until 2026-07-31, then a closing auction for some securities. The rules in QEQ's seeds are `unverified` |
| Availability | `MODELLED`. No publication time is documented here, so the rule is the open of the next session |
| Revision basis | `LATEST_ONLY` |
| Revision risk | Low, by the provisional classification of DATA §5.2.3 |
| Delisted companies | A file for each day lists what traded on that day, so an unbroken archive contains them. This has to be shown for the owner's archive |
| Corporate actions | Not in the file; a separate source is needed |
| Licence | **Open.** The owner checks the exchange's terms |
