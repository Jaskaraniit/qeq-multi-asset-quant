# Draft assessment: files supplied by the owner

| Field | Value |
|---|---|
| Status | `proposed`. Written by the implementer, not approved |
| Dataset ID | Chosen when the owner names a source, one per source |
| Delivery | File import (CSV or Parquet) with a declared mapping |

This is a pattern, not the assessment of a real source. QEQ does not know which files the owner will use.

| Question | Answer |
|---|---|
| Provider and product | **Open.** To be named by the owner |
| Adjustment basis of open, high, low, close, volume | **Open.** Each field needs a document of the provider. A label on the product page does not count |
| Session scope, source of the close | **Open.** May stay unknown, but then it is listed as a gap |
| Availability | `MODELLED`. Without a documented publication time: the open of the next session |
| Revision basis | `LATEST_ONLY` unless the provider supplies vintages |
| Revision risk | Low for daily prices and volumes of exchanges, by the provisional classification of DATA §5.2.3 |
| Delisted companies | **Open.** Without them, results have survivorship bias |
| Corporate actions | A separate file, with its own source |
| Licence | **Open.** The owner checks that local storage and research use are allowed |
