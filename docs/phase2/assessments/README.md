# Dataset assessments

Drafts under decision P2-D15. Each says what is known about a dataset and what is not. **All have status `proposed`. None is approved, and no provider or dataset may be used for authoritative research, analytics or backtesting.**

| Dataset | Draft | Can it be registered? |
|---|---|---|
| Files that the owner supplies, in a declared layout | [FILE-BARS.md](FILE-BARS.md) | Only after the owner names the source and each of the five bar fields has a document that says it is raw |
| NSE end-of-day equity files | [NSE-EOD.md](NSE-EOD.md) | See the draft: it depends on merge gate NG-1 |

An approval is an entry in `docs/OPEN_DECISIONS.md`, written by the owner, that names the dataset, its coverage and its methodology. The software stores the decision, checks that it matches the assessment, and never makes one. Entries for approvals are numbered `P2-A001` onwards. None exists.
