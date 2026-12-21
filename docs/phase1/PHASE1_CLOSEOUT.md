# QEQ — Phase 1 closeout

| Field | Value |
|---|---|
| Status | **Phase 1 implemented; not accepted.** Written by the implementer at the end of P1-I16 (2026-12-21) under the owner's written authorisation of 2026-12-21. **The owner has not accepted Phase 1**, and this document does not claim it. P1-I06 to P1-I16 are open, stacked pull requests: the environment's safety check blocked the implementer's merges (`evidence/ACCEPTANCE_EXCEPTIONS.md`, section 2) |
| Version | 0.1.0 (2026-12-21) |
| Related | `PHASE1_ACCEPTANCE_CRITERIA.md`, `PHASE1_TASK_BREAKDOWN.md`, `PHASE1_ARCHITECTURE_DECISIONS.md`, `evidence/` |

## 1. Increments

| Increment | Content | PR | State | CI (Windows and Linux) on the PR head |
|---|---|---|---|---|
| P1-I01 to P1-I05 | Toolchain and gates; skeleton and contracts; errors and logging; configuration; time and calendars | #1 to #5 | Merged into `main` (P1-I05 at `f3cefb3`) | Green before merge |
| P1-I06 | Canonical serialization, hashing, golden cases | #6 | Open; merge blocked | Run 50884572348: success |
| P1-I07 | Typed IDs, UUIDv7 | #7 (stacked) | Open | Run 50888051702: success |
| P1-I08 | Currency, Money, FxRate; Decimal policy P1-D04 | #8 | Open | Run 50891176967: success |
| P1-I09 | Quantity, Price, float boundary | #9 | Open | Run 50893254826: success |
| P1-I10 | Asset classes, contract specs, instruments | #10 | Open | Run 50895235584: success |
| P1-I11 | Equity and ETF modules | #11 | Open | Run 50896594795: success |
| P1-I12 | Market-data and corporate-action records | #12 | Open | Run 50898270949: success |
| P1-I13 | Order, execution, position records | #13 | Open | Run 50900088428: success |
| P1-I14 | Registry of all types, golden hashes, schema drift | #14 | Open | Run 50901762560: success |
| P1-I15 | Persistence ports, in-memory adapters, contract suite | #15 | Open | Recorded in PR #15 |
| P1-I16 | Reproducibility, evidence pack, onboarding, closeout | #16 | Open | Recorded in PR #16 |

**Owner-local IG-3 was not performed for P1-I06 to P1-I16.** The owner authorised this as an exception (`evidence/ACCEPTANCE_EXCEPTIONS.md`, section 1). GitHub's `windows-latest` job is CI evidence, not owner evidence.

## 2. Acceptance criteria and their evidence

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
| AC-P1-14 No later-phase behaviour | Met (implementer review) | Static tests: no PIT logic in data records, no state code in `qeq.execution`. No adapters, network code or SQL |
| AC-P1-15 Every persisted type registered, round-trips, has a committed JSON Schema and golden hash | Met | `I14-evidence.md` |
| AC-P1-16 Persistence contract suite | Met | `I15-evidence.md`; `PERSISTENCE_CONTRACT.md` |
| AC-P1-17 Evidence pack produced by the owner on Windows from `QUICKSTART.md` | **Open: owner action** | The `evidence` session exists and runs in CI; the owner's own pack is the evidence |
| AC-P1-18 No copied code; licences listed | Met (implementer attestation) | `evidence/I16-dependency-licences.md` |
| AC-P1-19 This traceability and the limitations | Met | This document |

## 3. Decisions

- **Owner-approved, 2026-12-20:** P1-D01, P1-D02, P1-D05, P1-D08 to P1-D10, P1-D13 to P1-D16 and P1-D17 to P1-D25.
- **Decided by the implementer under the owner's delegation, 2026-12-21 (not owner approvals; the owner should review them):** P1-D03, P1-D04, P1-D06, P1-D07, P1-D11, P1-D12 and P1-D26 to P1-D34.
  - P1-D04 is stricter than first proposed: every lossy decimal signal is trapped.
  - P1-D11 keeps all 20 ADRs Proposed.

Details are in `PHASE1_ARCHITECTURE_DECISIONS.md`, sections 2 and 3.20 to 3.29.

## 4. Known limitations

- **Golden cases.** All golden cases are `proposed`. None is `verified` by a second person yet (PHASE1_TEST_STRATEGY §5); P1 acceptance requires that.
- **JSON Schemas.** They describe the encoded structure (keys and JSON types), not value ranges.
- **In-memory unit of work.** It copies the whole store on entry, which is unsuitable for volume.
- **Asset classes.** Only equities and ETFs have asset-class modules. Futures, FX, options and digital assets are representable (readiness suite) but have no modules until P11 and P12.
- **Records only.** There is no order state machine, ledger, valuation, PIT view, ingestion or adapter. These are by design (AC-P1-14).
- **Repository visibility.** The repository is public on GitHub, although earlier briefs (P1-D09) describe it as private. This was flagged to the owner earlier.

## 5. Handed to Phase 2

- **PostgreSQL adapters.** PostgreSQL `UnitOfWork`, `InstrumentRepository` and `ContractSpecRepository` must pass `tests/contracts/persistence` (`PERSISTENCE_CONTRACT.md`, section 3).
- **Repository ports.** Ports for market data and corporate actions, written as contract tests first.
- **Cross-record validation.** Duplicates, gaps, jumps and crossed quotes (V-rules other than V02 and V03).
- **Reference data.** Reference data for currencies beyond INR, USD and QEQT; calendars and schedules.

## 6. Owner actions

1. **Review the delegated decisions in §3.**
2. **Merge the stacked PRs in order.** Merge #6, #7, … #16, each pinned to its recorded head. After each squash merge, change the next PR's base to `main`.
3. **Produce the owner-local evidence.** On Windows, from a clean clone, run `QUICKSTART.md` and `uv run --locked nox -s evidence` (AC-P1-02, AC-P1-17, IG-3).
4. **Verify the golden cases.** Have the golden cases verified, or verify them, so they move from `proposed` to `verified`.
5. **Decide acceptance.** Decide Phase 1 acceptance, which by P1-D11 also decides the status of the ADRs it implements. Phase 2 has not been started.

## Change log

| Version | Change |
|---|---|
| 0.1.0 (2026-12-21) | Created by P1-I16 |
