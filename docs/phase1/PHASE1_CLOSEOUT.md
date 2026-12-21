# QEQ — Phase 1 closeout

| Field | Value |
|---|---|
| Status | **Phase 1 implemented; not accepted.** Written by the implementer at the end of P1-I16 (2026-12-21) under the owner's written authorisation of 2026-12-21. **The owner has not accepted Phase 1**, and this document does not claim it. P1-I06 to P1-I16 were squash-merged into `main` in order under the owner's explicit merge authorisation of the same day (`evidence/ACCEPTANCE_EXCEPTIONS.md`, section 2). Merging is not acceptance: AC-P1-02 and AC-P1-17 are open, and other items wait for a reviewer (section 2) |
| Version | 0.2.0 (2026-12-21) |
| Related | `PHASE1_ACCEPTANCE_CRITERIA.md`, `PHASE1_TASK_BREAKDOWN.md`, `PHASE1_ARCHITECTURE_DECISIONS.md`, `evidence/` |

## 1. Increments

| Increment | Content | PR | State | CI (Windows and Linux) |
|---|---|---|---|---|
| P1-I01 to P1-I05 | Toolchain and gates; skeleton and contracts; errors and logging; configuration; time and calendars | #1 to #5 | Merged into `main` (P1-I05 at `f3cefb3`) | Green before merge |
| P1-I06 | Canonical serialization, hashing, golden cases | #6 | Merged as `b6467e7` | PR run 50884572348, `main` run 50910124131: success |
| P1-I07 | Typed IDs, UUIDv7 | #7 | Merged as `058c156` | PR run 50910661742, `main` run 50911205214: success |
| P1-I08 | Currency, Money, FxRate; Decimal policy P1-D04 | #8 | Merged as `f2ce669` | PR run 50911693700, `main` run 50912142773: success |
| P1-I09 | Quantity, Price, float boundary | #9 | Merged as `95eafed` | PR run 50912573842, `main` run 50913201544: success |
| P1-I10 | Asset classes, contract specs, instruments | #10 | Merged as `f7ef08f` | PR run 50913886941, `main` run 50914520807: success |
| P1-I11 | Equity and ETF modules | #11 | Merged as `a3c6f7e` | PR run 50915129208, `main` run 50915763872: success |
| P1-I12 | Market-data and corporate-action records | #12 | Merged as `f84c7fc` | PR run 50916381442, `main` run 50916941130: success |
| P1-I13 | Order, execution, position records | #13 | Merged as `7e54c6b` | PR run 50917549719, `main` run 50918026426: success |
| P1-I14 | Registry of all types, golden hashes, schema drift | #14 | Merged as `2b410f2` | PR run 50918574313, `main` run 50919229286: success |
| P1-I15 | Persistence ports, in-memory adapters, contract suite | #15 | Merged as `3073261` | PR run 50919956216, `main` run 50920428423: success |
| P1-I16 | Reproducibility, evidence pack, onboarding, closeout | #16 | Merged by the pull request that carries this version | Recorded in PR #16 |

**Owner-local IG-3 was not performed for P1-I06 to P1-I16.** The owner authorised this as an exception (`evidence/ACCEPTANCE_EXCEPTIONS.md`, section 1). GitHub's `windows-latest` job is CI evidence, not owner evidence.

## 2. Acceptance criteria and their evidence

"Met" below means that the implementer's evidence exists and shows the criterion holds. PHASE1_ACCEPTANCE_CRITERIA section 1 also requires an independent reviewer to check that evidence and the owner to accept it. **Neither has happened for P1-I07 to P1-I16.**

| Criterion | Status | Evidence |
|---|---|---|
| AC-P1-01 Locked install on Windows and Linux | Met in CI | Every CI run installs with `uv sync --locked` on both OSes; `I01-wheel-report.md` |
| AC-P1-02 `uv run nox` reproduces CI locally in PowerShell and bash | **Open: owner transcript needed** | Same commands in `QUICKSTART.md` and CI; the owner's run is the evidence |
| AC-P1-03 Import contracts | Met | 24 contracts kept in every run; violation tests from P1-I02 |
| AC-P1-04 Docs checker, 0 problems | Met | `docs_check` in every run |
| AC-P1-05 Errors, logs, redaction | Met | P1-I03 evidence; codes `NOT_FOUND` and `CONFLICT` added in P1-I15 |
| AC-P1-06 Configuration | Met | P1-I04 evidence |
| AC-P1-07 Time and clocks | Met | P1-I05 evidence; static rule WALL-CLOCK |
| AC-P1-08 Byte-identical hashes on Windows and Linux | Met in CI | Golden cases S, M, A and H pass on both OSes. The `repro` gate compares each platform with `tests/golden/hash_report.json` |
| AC-P1-09 Typed IDs, UUIDv7 | Met | `I07-evidence.md` |
| AC-P1-10 Money | Met | `I08-evidence.md`; ADR-0020 |
| AC-P1-11 One Decimal→float site | Met | Static rule FLOAT-BOUNDARY; `I09-evidence.md` |
| AC-P1-12 Multi-asset readiness; no asset-class names in kernel logic | Met | `I10-evidence.md` |
| AC-P1-13 Equity and ETF sizing toward zero; FX required | Met | `I11-evidence.md` (A006–A011) |
| AC-P1-14 No later-phase behaviour | **Implementer check done; reviewer checklist outstanding** | Static tests: no PIT logic in data records, no state code in `qeq.execution`. No adapters, network code or SQL |
| AC-P1-15 Every persisted type registered, round-trips, has a committed JSON Schema and golden hash | Met | `I14-evidence.md` |
| AC-P1-16 Persistence contract suite | Met | `I15-evidence.md`; `PERSISTENCE_CONTRACT.md` |
| AC-P1-17 Evidence pack produced by the owner on Windows from `QUICKSTART.md` | **Open: owner action** | The `evidence` session exists and runs in CI; the owner's own pack is the evidence |
| AC-P1-18 No copied code; licences listed | **Licences listed; reviewer attestation outstanding** (the criterion asks for a reviewer's; only the implementer's exists) | `evidence/I16-dependency-licences.md` |
| AC-P1-19 This traceability and the limitations | Met | This document |

## 3. Decisions

- **Owner-approved, 2026-12-20:** P1-D01, P1-D02, P1-D05, P1-D08 to P1-D10, P1-D13 to P1-D16 and P1-D17 to P1-D25.
- **Decided by the implementer under the owner's delegation, 2026-12-21 (not owner approvals; the owner should review them):** P1-D03, P1-D04, P1-D06, P1-D07, P1-D11, P1-D12 and P1-D26 to P1-D34.
  - P1-D04 is stricter than first proposed: every lossy decimal signal is trapped.
  - P1-D11 keeps all 20 ADRs Proposed.

Details are in `PHASE1_ARCHITECTURE_DECISIONS.md`, sections 2 and 3.20 to 3.29.

## 4. Known limitations

- **Golden cases.** All golden cases are `proposed`. That is 49 cases (S001–S010, M001–M008, A001–A011, H001–H020). Their expected values were derived by the implementer independently of the code under test, but no second person or independent method has verified them (PHASE1_TEST_STRATEGY §5), and Phase 1 acceptance requires that. Passing tests is not verification.
- **JSON Schemas.** They describe the encoded structure (keys and JSON types), not value ranges.
- **In-memory unit of work.** It copies the whole store on entry, which is unsuitable for volume.
- **Asset classes.** Only equities and ETFs have asset-class modules. Futures, FX, options and digital assets are representable (readiness suite) but have no modules until P11 and P12.
- **Records only.** There is no order state machine, ledger, valuation, PIT view, ingestion or adapter. These are by design (AC-P1-14).
- **Repository visibility.** The repository is **private** (checked through the GitHub API on 2026-12-21, during the merges). The implementer had observed it as public earlier in Phase 1 and did not change it. Whatever was visible while it was public may have been copied.

## 5. Handed to Phase 2

- **PostgreSQL adapters.** PostgreSQL `UnitOfWork`, `InstrumentRepository` and `ContractSpecRepository` must pass `tests/contracts/persistence` (`PERSISTENCE_CONTRACT.md`, section 3).
- **Repository ports.** Ports for market data and corporate actions, written as contract tests first.
- **Cross-record validation.** Duplicates, gaps, jumps and crossed quotes (V-rules other than V02 and V03).
- **Reference data.** Reference data for currencies beyond INR, USD and QEQT; calendars and schedules.

## 6. Owner actions

1. **Review the delegated decisions in §3.**
2. **Arrange an independent review** of P1-I07 to P1-I16, including the scope checklist (AC-P1-14) and the attestation (AC-P1-18).
3. **Produce the owner-local evidence.** On Windows, from a clean clone, run `QUICKSTART.md` and `uv run --locked nox -s evidence` (AC-P1-02, AC-P1-17, IG-3).
4. **Verify the golden cases.** Have the golden cases verified, or verify them, so they move from `proposed` to `verified`.
5. **Decide acceptance.** Decide Phase 1 acceptance, which by P1-D11 also decides the status of the ADRs it implements. Phase 2 has not been started.

## 7. Corrections to earlier evidence

- **P1-I12 evidence.** It says "no floor row" for the `qeq.data.model` files. PHASE1_ACCEPTANCE_CRITERIA section 4 does set a floor for `qeq.data.model` (90 % line, 80 % branch). The measured 100 % / 100 % meets it.
- **P1-I14 evidence and PR #14.** They gave the P1-I13 head as `5b51751`. The correct short SHA is `5b51717`; the evidence file is corrected.
- **Version 0.1.0 of this document.** It said the repository was public, that the pull requests were open, and that AC-P1-14 and AC-P1-18 were met on the implementer's word alone.
- **The licence list.** It left `colorama` without a licence and said the evidence pack would read it; the pack does not. The licence is now listed.

## Change log

| Version | Change |
|---|---|
| 0.2.0 (2026-12-21) | Merge record of PRs #6 to #15; AC-P1-14 and AC-P1-18 restated as awaiting a reviewer; golden status, visibility and owner actions corrected; section 7 added |
| 0.1.0 (2026-12-21) | Created by P1-I16 |
