# P1-I16 — Acceptance evidence (author-produced)

| Field | Value |
|---|---|
| Produced | 2026-12-21, by the implementer (author role, PHASE1_ACCEPTANCE_CRITERIA §1), from a **local Linux x86-64 run** (CPython 3.13.18, `uv run --locked nox`) on a clean checkout of commit **`411060b030f9967a330dd9479241554778698ef6`** (branch `phase-1/P1-I16`, stacked on the verified P1-I15 head `d9d18c5`; see ACCEPTANCE_EXCEPTIONS.md) |
| Commits | `a4105dd` is the implementation and `411060b` (this run) its correction (section 1.4). The next commit adds only this evidence file. Pull request #16 records that final head and its Windows and Linux CI runs |
| Status | **Self-reviewed; not independently reviewed. Not accepted by the owner.** Owner-local IG-3 not performed: owner-authorised exception, recorded in `ACCEPTANCE_EXCEPTIONS.md` |
| `uv.lock` | SHA-256 `2e868b7b00593fac694f82770edc4c87ad7a1c966e958495eb5dd228b1bd86a5`, unchanged from `main`. No dependency added or changed |

## 1. Test results

`1559` tests: **1559 passed, 0 failed, 0 skipped, 0 xfailed**.

| Test file | Tests |
|---|---|
| `tests/contracts/persistence/test_persistence_contract.py` | 12 |
| `tests/golden/test_loader.py` | 39 |
| `tests/property/assets/test_sizing_props.py` | 3 |
| `tests/property/core/test_money_props.py` | 12 |
| `tests/property/core/test_quantity_props.py` | 7 |
| `tests/property/test_roundtrip_all.py` | 3 |
| `tests/static/test_execution_has_no_state_logic.py` | 11 |
| `tests/static/test_float_boundary.py` | 18 |
| `tests/static/test_no_asset_class_names.py` | 20 |
| `tests/static/test_no_pit_logic.py` | 11 |
| `tests/static/test_randomness_and_uuid.py` | 13 |
| `tests/static/test_wall_clock.py` | 23 |
| `tests/test_smoke.py` | 3 |
| `tests/tools/test_check_coverage.py` | 21 |
| `tests/tools/test_check_docs.py` | 62 |
| `tests/tools/test_check_negative_typing.py` | 8 |
| `tests/tools/test_check_static.py` | 38 |
| `tests/tools/test_export_schemas.py` | 5 |
| `tests/tools/test_hash_report.py` | 4 |
| `tests/tools/test_import_contracts.py` | 47 |
| `tests/unit/accounting/test_positions.py` | 15 |
| `tests/unit/assets/test_base.py` | 56 |
| `tests/unit/assets/test_equity.py` | 29 |
| `tests/unit/assets/test_etf.py` | 1 |
| `tests/unit/assets/test_instrument.py` | 24 |
| `tests/unit/assets/test_multi_asset_readiness.py` | 17 |
| `tests/unit/cli/test_main.py` | 9 |
| `tests/unit/core/test_analytics.py` | 48 |
| `tests/unit/core/test_calendar.py` | 62 |
| `tests/unit/core/test_errors.py` | 98 |
| `tests/unit/core/test_ids.py` | 62 |
| `tests/unit/core/test_money.py` | 153 |
| `tests/unit/core/test_quantity.py` | 34 |
| `tests/unit/core/test_serialization.py` | 194 |
| `tests/unit/core/test_time.py` | 95 |
| `tests/unit/data/test_corporate_actions.py` | 45 |
| `tests/unit/data/test_market.py` | 35 |
| `tests/unit/execution/test_orders.py` | 59 |
| `tests/unit/infra/test_config.py` | 61 |
| `tests/unit/infra/test_logging.py` | 66 |
| `tests/unit/test_bootstrap.py` | 11 |
| `tests/unit/test_schema_catalog.py` | 25 |

### 1.1 What the tests cover (task breakdown P1-I16)

| Requirement | Evidence |
|---|---|
| `evidence` session: clean-tree check; environment report (OS, Python, uv, lock hash, git commit); JUnit XML for all suites; coverage; contracts; docs check; audit; secret scan; output in `evidence/<date>-<commit>/` with a summary | `noxfile.py` `evidence`. In this run it wrote `evidence/20261221T213336Z-411060b030f9/SUMMARY.md` with **PASS, 8 of 8 steps**: clean-tree, tests (1559 passed), coverage floors (0 missed), contracts (24 kept), docs, audit, hash report (0 differences), secret scan. Here gitleaks was put on `PATH` for the run. Without it, the step is recorded as NOT RUN and the session fails. CI now runs it after the secret scan and uploads the pack |
| `repro` session: golden and hash tests twice in separate processes, outputs compared; CI compares the Windows and Linux hash files | `noxfile.py` `repro`. In this run: hash report twice, golden suites twice (457 passed each time), 0 differences between the runs, and 0 differences against `tests/golden/hash_report.json`. Each platform compares with that one committed baseline, so CI on Windows and Linux compares them with each other (P1-D34). `tests/tools/test_hash_report.py` checks the baseline against the independent goldens (S009, the hand-derived seed-42 UUIDs, IEEE 754 values) |
| Onboarding documents, including "how to add a domain type" | `docs/onboarding/QUICKSTART.md` (PowerShell and bash), `CONTRIBUTING.md` section 2, `ARCHITECTURE_MAP.md` |
| Phase 1 closeout: traceability, limitations, items handed to P2 | `docs/phase1/PHASE1_CLOSEOUT.md` |
| Licence list (AC-P1-18) | `docs/phase1/evidence/I16-dependency-licences.md` |

### 1.2 Decisions

- **P1-D11** (option b: all 20 ADRs stay Proposed until the owner accepts the implementing phase) and **P1-D34** (PHASE1_ARCHITECTURE_DECISIONS section 3.29) were decided under the owner's delegation; they are not owner approvals.
- **No delegated decision remains open.**

### 1.3 Not met by this increment

- **AC-P1-02 and AC-P1-17** need the owner's own run on Windows, from `QUICKSTART.md`. They are recorded as open owner actions in PHASE1_CLOSEOUT section 6, not as met.

### 1.4 Correction

The first implementation commit, `a4105dd`, added the ignore rule `evidence/`, which also matched `docs/phase1/evidence/`. The licence list was therefore left out of that commit. `411060b` anchors the rule to the root (`/evidence/`) and commits the list. This evidence comes from a fresh run on `411060b`. Nothing was rewritten or force-pushed.

## Coverage (`nox -s coverage`)

`0 floor(s) missed in 53 file(s)`. No coverage exclusions were added.

| File | Statements | Missed | Branches | Missed branches | Line | Branch | Floor (line / branch) |
|---|---|---|---|---|---|---|---|
| `tools/hash_report.py` | 68 | 1 | 16 | 1 | **98.5 %** | **93.8 %** | `tools/`: 85 % / 75 % |
| `src/qeq/infra/memory/store.py` | 145 | 0 | 42 | 0 | **100.0 %** | **100.0 %** | `qeq.infra.*`: 85 % / 75 % |

## Nox sessions

| Session | Result |
|---|---|
| `lint` | success |
| `format_check` | success |
| `types` | success |
| `contracts` | success |
| `static` | success |
| `typing_negative` | success |
| `schema_drift` | success |
| `docs_check` | success |
| `tests` | success |
| `coverage` | success |
| `lock_check` | success |
| `audit` | success |
| `build` | success |
| `repro` | success |
| `evidence` | success |

- **Contracts:** `Contracts: 24 kept, 0 broken.`.
- **Static:** `0 problem(s) in 47 file(s); rules: WALL-CLOCK, RANDOMNESS, UUID-GEN, FLOAT-BOUNDARY`.
- **Negative typing:** `0 problem(s); 3 file(s), 35 expected error(s) reported`.
- **Audit:** 71 packages audited on this platform, 0 vulnerable.
