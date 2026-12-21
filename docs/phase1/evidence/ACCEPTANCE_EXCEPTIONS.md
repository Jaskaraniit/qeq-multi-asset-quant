# Phase 1 — acceptance exceptions and merge status

| Field | Value |
|---|---|
| Status | Live record, updated by every increment from P1-I07 onward |
| Version | 0.1.9 (2026-12-21) |
| Source | The owner's written authorisation of 2026-12-21 ("full autonomous Phase 1 completion"). It delegated the pending decisions P1-D03, P1-D04, P1-D06, P1-D07, P1-D11 and P1-D12. It also allowed each increment to proceed on GitHub Windows and Linux CI evidence when the owner's local PowerShell run (IG-3) cannot be obtained, provided the missing run is recorded here and never presented as performed |

## 1. IG-3 exceptions

IG-3 is "the owner's local evidence run (PowerShell) passes, with the same commit as CI" (PHASE1_ACCEPTANCE_CRITERIA §2). For the increments below, **no owner-local PowerShell run was performed**. In its place there is the GitHub Actions `windows-latest` job, which runs the same `uv run --locked nox` sessions on a GitHub-hosted Windows runner. That job is CI evidence (IG-2). It is not owner evidence, and nothing in this repository claims that the owner ran these commands.

| Increment | Final PR head | Windows CI evidence (GitHub-hosted) | Owner-local IG-3 |
|---|---|---|---|
| P1-I06 | `2a854cfc4318f46f5c92e60ce145e0e47a1c02c9` | [Run 50884572348](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50884572348), `windows-latest`: success | **Not performed** (owner-authorised exception) |
| P1-I07 | `2328af41a6c863789f7346f0d180c158be0a61dd` | [Run 50888051702](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50888051702), `windows-latest`: success | **Not performed** (owner-authorised exception) |
| P1-I08 | `9602bbd2782102e0d4c2b74c8396d331f8dba2d7` | [Run 50891176967](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50891176967), `windows-latest`: success | **Not performed** (owner-authorised exception) |
| P1-I09 | `3c4c2a31e208093e88e8e879999713ced4981cc2` | [Run 50893254826](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50893254826), `windows-latest`: success | **Not performed** (owner-authorised exception) |
| P1-I10 | `cc3aee06eb1e3fe765be7079c3c200b3f708c99a` | [Run 50895235584](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50895235584), `windows-latest`: success | **Not performed** (owner-authorised exception) |
| P1-I11 | `bb3471cbe99804d79d3ca4a330b6a03d04d64234` | [Run 50896594795](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50896594795), `windows-latest`: success | **Not performed** (owner-authorised exception) |
| P1-I12 | `17ab9d62e26409310f36a63a7a9be57a7ed249cb` | [Run 50898270949](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50898270949), `windows-latest`: success | **Not performed** (owner-authorised exception) |
| P1-I13 | `5b517175601b55bed6963df0b66715ca98bd960e` | [Run 50900088428](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50900088428), `windows-latest`: success | **Not performed** (owner-authorised exception) |
| P1-I14 | `52c4b0634cff8580e1adee5439c4df8e1c117e9a` | [Run 50901762560](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50901762560), `windows-latest`: success | **Not performed** (owner-authorised exception) |
| P1-I15 | `d9d18c545f296fe7b8e521a20b5415f64d8cfef5` | recorded in PR #15 | **Not performed** (owner-authorised exception) |
| P1-I16 | recorded in PR #16 | recorded in PR #16 | **Not performed** (owner-authorised exception) |

## 2. Merges and stacked branches

The owner also authorised the implementer to merge each verified increment. On 2026-12-21 this environment's safety check blocked the implementer's squash merge of PR #6, as it had blocked the PR #2 and PR #4 merges earlier. The implementer did not attempt any other route.

To continue the sequence without merging, each later increment is built on a branch **stacked** on the previous increment's verified head:
- its pull request targets the previous increment's branch, not `main`, so its diff shows only its own changes;
- CI runs on every pull request, whatever its base.

| Increment | Branch | Based on | PR base | Merged |
|---|---|---|---|---|
| P1-I06 | `phase-1/P1-I06` | `main` @ `f3cefb3` | `main` | **No**: the merge was blocked; it waits for the owner |
| P1-I07 | `phase-1/P1-I07` | `phase-1/P1-I06` @ `2a854cf` | `phase-1/P1-I06` | No |
| P1-I08 | `phase-1/P1-I08` | `phase-1/P1-I07` @ `2328af4` | `phase-1/P1-I07` | No |
| P1-I09 | `phase-1/P1-I09` | `phase-1/P1-I08` @ `9602bbd` | `phase-1/P1-I08` | No |
| P1-I10 | `phase-1/P1-I10` | `phase-1/P1-I09` @ `3c4c2a3` | `phase-1/P1-I09` | No |
| P1-I11 | `phase-1/P1-I11` | `phase-1/P1-I10` @ `cc3aee0` | `phase-1/P1-I10` | No |
| P1-I12 | `phase-1/P1-I12` | `phase-1/P1-I11` @ `bb3471c` | `phase-1/P1-I11` | No |
| P1-I13 | `phase-1/P1-I13` | `phase-1/P1-I12` @ `17ab9d6` | `phase-1/P1-I12` | No |
| P1-I14 | `phase-1/P1-I14` | `phase-1/P1-I13` @ `5b51751` | `phase-1/P1-I13` | No |
| P1-I15 | `phase-1/P1-I15` | `phase-1/P1-I14` @ `52c4b06` | `phase-1/P1-I14` | No |
| P1-I16 | `phase-1/P1-I16` | `phase-1/P1-I15` @ `d9d18c5` | `phase-1/P1-I15` | No |

**Owner action.** Merge the PRs in order: #6, then each stacked PR, pinned to its recorded head. After a squash merge of the base PR, change the next PR's base to `main` (GitHub offers this). Its diff then still shows only its own changes, because the squashed content is already on `main`.

## Change log

| Version | Change |
|---|---|
| 0.1.9 (2026-12-21) | P1-I16: the P1-I14 run and the P1-I15 head recorded; rows for P1-I16 |
| 0.1.8 (2026-12-21) | P1-I15: the P1-I14 head recorded; rows for P1-I15 |
| 0.1.7 (2026-12-21) | P1-I14: the P1-I13 head and CI run recorded; rows for P1-I14 |
| 0.1.6 (2026-12-21) | P1-I13: the P1-I12 head and CI run recorded; rows for P1-I13 |
| 0.1.5 (2026-12-21) | P1-I12: the P1-I11 head and CI run recorded; rows for P1-I12 |
| 0.1.4 (2026-12-21) | P1-I11: the P1-I10 head and CI run recorded; rows for P1-I11 |
| 0.1.3 (2026-12-21) | P1-I10: the P1-I09 head and CI run recorded; rows for P1-I10 |
| 0.1.2 (2026-12-21) | P1-I09: the P1-I08 head and CI run recorded; rows for P1-I09 |
| 0.1.1 (2026-12-21) | P1-I08: the P1-I07 head and CI run recorded; rows for P1-I08 |
| 0.1.0 (2026-12-21) | Created by P1-I07: IG-3 exceptions for P1-I06 and P1-I07; the blocked P1-I06 merge and the stacked-branch procedure |
