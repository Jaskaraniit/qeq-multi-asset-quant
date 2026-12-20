# QEQ — Phase 1 Acceptance Criteria

| Field | Value |
|---|---|
| Status | **Proposed — not authorised** |
| Version | 0.1.3 (2026-12-20) — §1 names the author by role; 0.1.2 (2026-12-19) — review corrections P1-01 to P1-05 |
| Related | [Plan](PHASE1_IMPLEMENTATION_PLAN.md) · [Tasks](PHASE1_TASK_BREAKDOWN.md) · [Test strategy](PHASE1_TEST_STRATEGY.md) · `DEVELOPMENT_ROADMAP.md` P1 · `TESTING_STRATEGY.md` §12–§13 |

## 1. Principles

- A criterion is met only by **evidence that was actually produced**: CI logs, the owner's local run, or review notes. A planned or described test is not evidence.
- The author (the implementer of the increment) prepares evidence. The independent reviewer checks it. **The owner accepts.** The author never records acceptance.
- Criteria are checked on Windows (PowerShell) and Linux, unless a criterion says otherwise.

## 2. General increment gate (applies to every increment)

| ID | Criterion | Evidence |
|---|---|---|
| IG-1 | The owner authorised the increment, and every decision it depends on is recorded | Authorisation message; `OPEN_DECISIONS.md` entries |
| IG-2 | CI passes on Windows and Linux for **every quality gate introduced so far** (§2.1). A gate becomes mandatory from the increment that introduces it, and every later increment must preserve it. No introduced gate may be removed, weakened, skipped or allowed to fail without a recorded owner decision | CI run links; CI configuration diff showing no gate removed or weakened |
| IG-3 | The owner's local evidence run (PowerShell) passes, with the same commit as CI | Evidence-pack summary (from P1-I16; before then, a transcript of `uv run nox`) |
| IG-4 | Tests required by the increment exist and ran; their count, and any skips with reasons, are reported | JUnit summary |
| IG-5 | Coverage targets met for the modules touched (§4) | Coverage report |
| IG-6 | No behaviour from later phases introduced (§5 checklist) | Reviewer checklist |
| IG-7 | No silent substitution, implicit currency or Money↔float conversion, wall-clock access or randomness outside the designated components | Static checks and tests named in the increment |
| IG-8 | Documentation updated (module docstrings, onboarding notes); any specification issue raised through the change process, not edited silently | Diff review |

### 2.1 Quality-gate introduction schedule

| Gate | Introduced by | Mandatory from |
|---|---|---|
| Lint and format check (ruff) | P1-I01 | P1-I01 |
| Type check (`mypy --strict`) | P1-I01 | P1-I01 |
| Tests (pytest; Windows and Linux matrix) | P1-I01 | P1-I01 |
| Lockfile check (`uv lock --check`) | P1-I01 | P1-I01 |
| Dependency audit (`pip-audit`) | P1-I01 | P1-I01 |
| Secret scan (gitleaks) | P1-I01 | P1-I01 |
| Import contracts C1–C7 (import-linter) | P1-I02 | P1-I02 |
| Documentation consistency check | P1-I02 | P1-I02 |
| Negative typing tests (`tests/typing/`) | P1-I07 | P1-I07 |
| Static architecture checks (`tests/static/`) | First increment that adds one (P1-I05) | That increment |
| Coverage thresholds (§4) | P1-I03 (first increment with kernel code) | P1-I03, for the modules touched |
| Golden-case loader validation (provenance and status fields) | P1-I06 | P1-I06 |
| JSON Schema drift check | P1-I14 | P1-I14 |
| Persistence contract suite | P1-I15 | P1-I15 |
| Evidence pack and cross-OS hash comparison | P1-I16 | P1-I16 |

A check that is not yet introduced is not a gate for an earlier increment, and its absence is not a failure. Once introduced, it is part of IG-2 for every later increment.

**Platforms.** Every gate in this table runs on **both** Windows and Linux on **every pull request** (P1-D09). A scheduled or nightly run never substitutes for a pull-request run on either platform. Changing this requires an explicit owner decision, requested before any CI change. Owner-side Windows evidence (IG-3) is required in addition to CI.

## 3. Phase-level acceptance criteria

| ID | Criterion | Requirement link | Verified by |
|---|---|---|---|
| AC-P1-01 | All dependencies install from `uv.lock` on Windows and Linux with Python 3.13; wheel report complete | OD-001, NFR-010 | P1-I01 evidence |
| AC-P1-02 | `uv run nox` reproduces the CI checks locally with identical commands in PowerShell and bash | NFR-010, TESTING §11 | Owner transcript |
| AC-P1-03 | Import contracts C1–C7 enforced, and a deliberate violation fails CI | NFR-011, REPO §4 | P1-I02 |
| AC-P1-04 | The docs consistency checker runs in CI with 0 problems on `docs/` | TESTING §9 | P1-I02 |
| AC-P1-05 | One error hierarchy with unique, stable codes; JSON logs with correlation IDs; secrets redacted | NFR-012, NFR-009 | P1-I03 |
| AC-P1-06 | Layered typed configuration rejects unknown keys and wrong types; secrets excluded from files, hash and output; `execution.live.enabled` defaults to false | SEC §4, EXEC §10 G1 | P1-I04 |
| AC-P1-07 | Naive datetimes rejected everywhere; wall-clock access only in `SystemClock`; DST behaviour identical on both OSes | ARCH §10 | P1-I05 |
| AC-P1-08 | Canonical encoding and SHA-256 hashes byte-identical on Windows and Linux for every golden case | NFR-003, P1-D08 | P1-I06, P1-I14, P1-I16 |
| AC-P1-09 | IDs typed and non-interchangeable; UUIDv7 conforms to RFC 9562; deterministic generator reproducible | ADR-0014 | P1-I07 |
| AC-P1-10 | `Money` rejects floats and cross-currency arithmetic; FX conversion only through `FxRate`; quantization requires an explicit rounding mode | ADR-0008, P1-D04 | P1-I08 |
| AC-P1-11 | Decimal→float conversion has exactly one call site (`to_analytics_float` and its array form) | ADR-0008 | P1-I09 static check |
| AC-P1-12 | The core types represent synthetic future, FX, option and fractional digital-asset specifications; no asset-class names in kernel logic | FR-PLAT-006, ADR-0017 | P1-I10 readiness suite |
| AC-P1-13 | Equity and ETF modules size orders by rounding toward zero to lots, and require FX for foreign-currency instruments | PORT §8 | P1-I11 goldens |
| AC-P1-14 | No later-phase behaviour: no ingestion, PIT filtering, metrics, optimisation, ledger posting, valuation, order state machine or network code; **no broker, market-data or execution adapters**. The in-memory **persistence** adapters required by P1-I15 are permitted | PHASE1_IMPLEMENTATION_PLAN §3.2 | Reviewer checklist §5; static tests |
| AC-P1-15 | Every persisted type is registered, round-trips exactly, has a committed JSON Schema and a golden hash | P1-D08 | P1-I14 |
| AC-P1-16 | Persistence protocols plus in-memory adapters pass the reusable contract suite; no overwrite of stored revisions | DATA §2 (D1), P1-D06 | P1-I15 |
| AC-P1-17 | The evidence pack is produced by the owner on Windows from a clean clone by following `QUICKSTART.md` alone | TESTING §12 | P1-I16 |
| AC-P1-18 | No code, file or artefact copied from any other project; dependency licences listed | OD-019 | Reviewer attestation; licence list |
| AC-P1-19 | Phase 1 closeout document traces every criterion above to its evidence and lists known limitations | NFR-014 | P1-I16 |

## 4. Coverage targets for Phase 1

Applied from TESTING §13, measured on the modules created in P1:

| Modules | Line | Branch |
|---|---|---|
| `qeq.core.money`, `qeq.core.quantity`, `qeq.core.serialization`, `qeq.core.ids`, `qeq.core.time` | ≥ 95 % | ≥ 90 % |
| `qeq.assets.*`, `qeq.data.model`, `qeq.execution.orders`, `qeq.accounting.positions` | ≥ 90 % | ≥ 80 % |
| `qeq.infra.*`, `qeq.cli`, `tools/` | ≥ 85 % | ≥ 75 % |

Coverage is a floor. A module that meets its target without the property or golden tests the strategy requires is not accepted.

## 5. Scope checklist for reviewers (IG-6, AC-P1-14)

- [ ] No module reads files, network or databases outside `qeq.infra` and `tools/`.
- [ ] No function compares `available_at` or knowledge times, and none filters by "as of".
- [ ] No financial metric, estimator or optimiser code.
- [ ] No ledger posting, NAV, P&L or valuation code.
- [ ] No order status transitions.
- [ ] No broker, market-data-provider or execution adapters. (In-memory persistence adapters in `qeq.infra.memory`, required by P1-I15, are permitted.)
- [ ] No `MarginModel` port or implementation; only the margin-model identifier field in `ContractSpec`.
- [ ] No asset-class name used in kernel logic (enums and registries excepted).
- [ ] No pandas, SciPy, CVXPY, SQLAlchemy or FastAPI dependency.

## 6. What acceptance of Phase 1 does not mean

Accepting Phase 1 does not authorise Phase 2, does not change any Phase 0 decision, and does not convert proposed Phase 0 golden values into verified ones. Those values are verified only when their own phases' tests run.

## Change log

| Version | Change |
|---|---|
| 0.1.3 (2026-12-20) | §1: the author is named by role (the implementer) instead of by tool name, at the owner's request. No criterion changed |
| 0.1.2 (2026-12-19) | §2.1: both platforms run every gate on every pull request; no nightly substitution without owner approval; IG-3 Windows evidence kept (P1-05) |
| 0.1.1 (2026-12-19) | IG-2 now applies the quality gates introduced so far, with a gate-introduction schedule (§2.1) (P1-01). AC-P1-14 and the §5 checklist prohibit broker, market-data and execution adapters and permit P1-I15's in-memory persistence adapters (P1-03). Checklist item for the absent `MarginModel` port (P1-02) |
| 0.1.0 (2026-12-19) | Initial proposal |
