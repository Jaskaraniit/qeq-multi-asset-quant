# Phase 1 — acceptance exceptions and merge status

| Field | Value |
|---|---|
| Status | Live record, updated by every increment from P1-I07 onward |
| Version | 0.2.0 (2026-12-21) |
| Source | The owner's written authorisation of 2026-12-21 ("full autonomous Phase 1 completion"). It delegated the pending decisions P1-D03, P1-D04, P1-D06, P1-D07, P1-D11 and P1-D12. It also allowed each increment to proceed on GitHub Windows and Linux CI evidence when the owner's local PowerShell run (IG-3) cannot be obtained, provided the missing run is recorded here and never presented as performed |

## 1. IG-3 exceptions

IG-3 is "the owner's local evidence run (PowerShell) passes, with the same commit as CI" (PHASE1_ACCEPTANCE_CRITERIA §2). For the increments below, **no owner-local PowerShell run was performed**. In its place there is the GitHub Actions `windows-latest` job, which runs the same `uv run --locked nox` sessions on a GitHub-hosted Windows runner. That job is CI evidence (IG-2). It is not owner evidence, and nothing in this repository claims that the owner ran these commands.

| Increment | Recorded PR head (before retargeting) | Windows CI evidence (GitHub-hosted) | Owner-local IG-3 |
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
| P1-I15 | `d9d18c545f296fe7b8e521a20b5415f64d8cfef5` | [Run 50902793192](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50902793192), `windows-latest`: success | **Not performed** (owner-authorised exception) |
| P1-I16 | `7bd1416585ddbb57800c0a7bce01c387a4c7d961` | [Run 50904562139](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50904562139), `windows-latest`: success | **Not performed** (owner-authorised exception) |

## 2. Merges and stacked branches

**What happened first.** On 2026-12-21 this environment's safety check blocked the implementer's first squash merge of PR #6, as it had blocked the PR #2 and PR #4 merges earlier. The implementer attempted no other route. Each later increment was built on a branch stacked on the previous increment's verified head, with its pull request targeting that branch.

**The merges.** Later the same day the owner explicitly authorised the implementer to retarget and squash-merge PRs #6 to #16 in order. For each PR from #7 on:
1. `main` was at the expected commit, its tree was identical to the previous increment's reviewed tree, and its push CI was green on Windows and Linux.
2. The PR's base was changed to `main`.
3. `main` was merged into the PR branch by an ordinary merge commit (no rebase, no force-push). A squash merge leaves the branch's original commits outside `main`'s ancestry, so without this step the PR conflicted in several documents and showed the earlier increments again. The merge commit's tree is identical to the recorded head's tree.
4. The new diff to `main` was compared with the increment's own reviewed diff (identical), and the merge preview's tree with the recorded head's tree (identical).
5. CI passed again on Windows and Linux on the new head, and the PR was squash-merged pinned to that head.

| Increment | PR | Recorded head | Merged head | Squash commit on `main` | Merged (UTC, 2026-12-21) | CI on the merged head | CI on `main` after the merge |
|---|---|---|---|---|---|---|---|
| P1-I06 | #6 | `2a854cf` | `2a854cf` | `b6467e7d926c12a6c4e3fb033f09f8d6e24794de` | 22:04:25 | [50884572348](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50884572348) | [50910124131](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50910124131) |
| P1-I07 | #7 | `2328af4` | `ddbafe7` | `058c1566d484552b84b2ce2b2312249e7d3a0718` | 22:10:07 | [50910661742](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50910661742) | [50911205214](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50911205214) |
| P1-I08 | #8 | `9602bbd` | `46a5f72` | `f2ce66909f62993c5cb5eef6c317fc9cf25188fa` | 22:15:05 | [50911693700](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50911693700) | [50912142773](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50912142773) |
| P1-I09 | #9 | `3c4c2a3` | `aae7c43` | `95eafed7e01d4352ba488c4140b9258fa233bfd2` | 22:20:47 | [50912573842](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50912573842) | [50913201544](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50913201544) |
| P1-I10 | #10 | `cc3aee0` | `b35e648` | `f7ef08f28c50050428a217793e7ea5f2ce9ede9e` | 22:27:50 | [50913886941](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50913886941) | [50914520807](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50914520807) |
| P1-I11 | #11 | `bb3471c` | `064731e` | `a3c6f7e2e1933d87a7348e28e723be818bc71eb6` | 22:34:36 | [50915129208](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50915129208) | [50915763872](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50915763872) |
| P1-I12 | #12 | `17ab9d6` | `6799903` | `f84c7fc45454d8a105e54c39adf8c2451dea9b69` | 22:41:07 | [50916381442](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50916381442) | [50916941130](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50916941130) |
| P1-I13 | #13 | `5b51717` | `7ad23c4` | `7e54c6bcfc2edb64afcc2618d7ce6f903b78605b` | 22:47:08 | [50917549719](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50917549719) | [50918026426](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50918026426) |
| P1-I14 | #14 | `52c4b06` | `cc883f9` | `2b410f2ee86f5c00c83f98b841695dced14c680d` | 22:53:57 | [50918574313](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50918574313) | [50919229286](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50919229286) |
| P1-I15 | #15 | `d9d18c5` | `dcdd45c` | `3073261894354e4837a001b5f9ef34864e2c028c` | 23:00:50 | [50919956216](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50919956216) | [50920428423](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/50920428423) |
| P1-I16 | #16 | `7bd1416` | recorded in PR #16 | recorded in PR #16 | recorded in PR #16 | recorded in PR #16 | recorded in PR #16 |

Every run listed succeeded on both `windows-latest` and `ubuntu-latest`. A file cannot contain its own merge commit, so the P1-I16 details are in PR #16. Its merged head also contains the documentation corrections of `../PHASE1_CLOSEOUT.md`, section 7.

## Change log

| Version | Change |
|---|---|
| 0.2.0 (2026-12-21) | Section 2 rewritten as the merge record of PRs #6 to #15, with the retargeting procedure actually used. It replaces the earlier advice, which wrongly said a retargeted PR would show only its own changes without further steps. The mistyped short SHA `5b51751` (P1-I13 head) is gone; the correct one is `5b51717`. P1-I15 and P1-I16 CI runs recorded |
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
