# QEQ — Phase 1 Test Strategy

| Field | Value |
|---|---|
| Status | **Proposed — not authorised.** No test described here exists or has been run |
| Version | 0.1.2 (2026-12-19) — review corrections P1-01 to P1-05 |
| Parent | `TESTING_STRATEGY.md` (Phase 0, accepted) — this document specialises it for Phase 1 |
| Related | [Tasks](PHASE1_TASK_BREAKDOWN.md) · [Acceptance criteria](PHASE1_ACCEPTANCE_CRITERIA.md) |

## 1. Goals

1. Prove that every kernel type enforces its invariants, and rejects invalid input instead of repairing it.
2. Prove determinism: the same inputs give the same bytes and hashes, on Windows and Linux, run after run.
3. Prove the boundaries: module imports, the single Decimal→float path, wall-clock and randomness confinement, and no later-phase behaviour.
4. Establish conventions (fixtures, goldens, Hypothesis profiles, markers) that P2–P13 extend rather than replace.

## 2. Test layout

Phase 1 uses the layout of REPO §6:

| Folder | Phase 1 contents |
|---|---|
| `tests/unit/<module>/` | Example-based tests per module |
| `tests/property/<module>/` | Hypothesis tests |
| `tests/golden/` | `README.md`, `loader.py`, `cases/<area>/*.json` |
| `tests/contracts/persistence/` | Reusable adapter contract suite (P1-I15) |
| `tests/static/` | Static checks: forbidden calls, forbidden imports, asset-class names in kernel logic |
| `tests/typing/` | Files that must **fail** `mypy` (e.g. passing an `InstrumentId` where an `OrderId` is expected), checked by a dedicated nox session |
| `tests/tools/` | Tests for the docs checker and schema exporter |
| `tests/fixtures/` | Fixed clocks, deterministic ID generators, synthetic contract specifications |

Markers: `unit`, `property`, `golden`, `contract`, `static`, `slow`. The default run includes everything except `slow`.

## 3. Determinism controls

| Source of non-determinism | Control |
|---|---|
| Wall clock | Only `SystemClock` reads it. Tests use `FixedClock` or `SteppingClock`. A static test forbids `datetime.now`, `datetime.utcnow`, `date.today`, `time.time` and `time.time_ns` elsewhere |
| Randomness | Only through an injected generator. A static test forbids the `random` module and `numpy.random` global functions in `src/` |
| UUIDs | Only through `IdGenerator`. Tests use `DeterministicIdGenerator(seed)` |
| Hypothesis | Profiles: `dev` (100 examples, example database on); `ci` (`derandomize=True`, 200 examples, example database off, `print_blob=True`); `nightly` (2,000 examples). The CI profile is selected through the environment |
| Dictionary and set order | Canonical encoding sorts keys; tests never rely on set iteration order |
| Platform | Windows and Linux CI; byte-level golden comparisons; a cross-OS hash file comparison job (P1-I16) |
| Network | `pytest-socket` blocks network access in all tests (P1-D14) |
| Time zones | Pinned `tzdata`; DST tests run on both OSes |

## 4. Test types and their Phase 1 use

| Type | Phase 1 use | Examples |
|---|---|---|
| Example-based unit tests | Every constructor, rejection path and operation | `Money("1.10", INR) + Money("2", INR) == Money("3.10", INR)` |
| Property-based tests | Invariants and algebraic laws | Addition within one currency is associative and commutative; serialization round-trips exactly; quantity-for-exposure never exceeds the target exposure in absolute value; converting an aware datetime to UTC preserves the instant |
| Golden tests | Canonical bytes, hashes, hand-computed sizing | Envelope bytes for a fixed `Money`; SHA-256 of a fixed `ContractSpec`; equity sizing at a lot size |
| Static tests | Architectural rules no runtime test can catch | Forbidden calls, the single float boundary, no asset-class names in kernel logic, no PIT comparisons in `qeq.data.model`, no state transitions in `qeq.execution` |
| Negative typing tests | Type distinctions | ID confusion, `Price * Quantity`, a `float` passed to `Money` |
| Contract tests | Adapter interchangeability | The persistence suite, run against the in-memory persistence adapters (and against PostgreSQL in P2). Phase 1 has no broker, market-data or execution adapters to test |
| Tooling tests | Docs checker, schema exporter | Markdown fixtures with known defects |

## 5. Golden-test conventions (P1-D10)

- **Format.** One JSON file per case. Required fields: `id`, `description`, `inputs`, `expected`, `tolerance_tier` (from QUANT §4.3; Phase 1 cases are exact, so `exact`), `provenance`, `status`.
- **Provenance.** Where the expected value came from: a hand calculation shown step by step, a published standard (e.g. an RFC example), or an independent derivation. The expected value is never copied from the output of the code under test.
- **Status.** `proposed` until someone other than the implementer, or an independent method, confirms it; then `verified`, with the verifier and date. Phase 1 acceptance requires that every Phase 1 golden case is `verified`.
- **Phase 0 values.** The proposed values in the Phase 0 specifications (G1–G7, HRP-E*, VT-E*, PORT-E1, ES-*) are **not** used or marked verified in Phase 1. They belong to P3–P9.
- **Changes.** Changing an expected value needs a reason in the commit and a reviewer's sign-off. Silent updates of baselines are not allowed (TESTING §7).

## 6. Invariant catalogue (minimum per type)

| Type | Invariants tested |
|---|---|
| `utc_instant` / `SessionDate` | Naive rejected; aware converted with the instant preserved; no sub-microsecond precision; `SessionDate` never built from a datetime |
| IDs | Correct version and variant; type distinctness; deterministic sequence reproducible |
| `Currency` | Code format; precision in range; kind valid |
| `Money` | No float, NaN, infinity or bool input; single-currency operations; explicit rounding for quantization; signed zero normalised |
| `FxRate` | Positive rate; base ≠ quote; conversion only base → quote; inversion explicit |
| `Quantity` / `Price` | Unit and convention required; no cross-unit arithmetic; increments respected where a contract is given |
| `ContractSpec` | Positive multiplier and increments; ordered tick table; valid effective dates; settlement currency present; no defaulted units |
| `Instrument` / `Listing` / identifiers | Valid validity ranges; MIC format; asset class present |
| `BarObservation` | OHLC consistency; positivity unless explicitly allowed; availability-class rules for `available_at` |
| `CorporateAction` | Valid ratios (> 0); cash amount with currency; ex-date present |
| `OrderIntent` | Positive quantity on increment; a limit order has a limit price; mode explicit |
| `Fill` / `ExecutionReportRecord` | Positive quantities; execution ID or deterministic synthetic ID rule (EXEC §5.2) |
| `Position` / `CashBalance` | Quantity unit matches the contract; single currency |
| Configuration | Unknown keys rejected; strict types; secrets excluded |

## 7. Execution and reporting

- **Locally:**
  - PowerShell: `uv run nox` (all sessions) and `uv run nox -s evidence` (from P1-I16).
  - Bash: the same commands.
- **CI:** every pull request runs the full default suite on Windows **and** Linux (P1-D09), plus every quality gate introduced so far, on both platforms. Budget constraints do not allow Windows to move to a nightly schedule; a revised policy needs explicit owner approval first. P1-I01 establishes the initial gates; P1-I02 adds import contracts and the documentation check; later gates are added on the schedule in `PHASE1_ACCEPTANCE_CRITERIA.md` §2.1. No introduced gate is skipped or allowed to fail. The `nightly` Hypothesis profile and the cross-OS hash comparison also run on a schedule, **in addition to**, never instead of, the per-pull-request runs on both platforms. Owner-side Windows evidence remains required at each increment acceptance (IG-3).
- **Reporting:** each increment reports the number of tests run per type, skips with reasons, coverage per module, and the platforms run on. Results not actually produced are never reported.

## 8. Exit conditions for Phase 1 testing

- Every criterion in `PHASE1_ACCEPTANCE_CRITERIA.md` §3 has evidence.
- All Phase 1 golden cases are `verified`.
- No test is marked `xfail` or skipped without a recorded reason and an owner-visible issue.
- The owner's Windows evidence pack matches CI.

## Change log

| Version | Change |
|---|---|
| 0.1.2 (2026-12-19) | §7 CI policy aligned with P1-D09; scheduled runs are additional only (P1-05) |
| 0.1.1 (2026-12-19) | CI gate timing aligned with the acceptance criteria (P1-01); contract-test scope clarified to persistence adapters only (P1-03) |
| 0.1.0 (2026-12-19) | Initial proposal |
