# QEQ — Contributing

| Field | Value |
|---|---|
| Status | Onboarding document (P1-I16). The rules themselves are in `docs/CONTRIBUTOR_GUIDE.md`; this page is the workflow |
| Version | 0.1.0 (2026-12-21) |

## 1. Workflow

1. **Branch.** Start from `main` with a branch named `phase-<n>/<increment>`.
2. **Read the increment.** Read its row in the phase's task breakdown, and the decisions it depends on (`docs/OPEN_DECISIONS.md`). A decision nobody has taken is raised, never guessed.
3. **Implement.** Write the tests the increment requires, with hand-derived or independently computed expected values.
4. **Run the gates.** Run `uv run --locked nox` on a clean tree. Every session must pass.
5. **Write the evidence.** Write `docs/phase1/evidence/<increment>-evidence.md` from that run, as a separate commit.
6. **Open the pull request.** Wait until CI passes on Windows and Linux on the exact head.
7. **Merge.** The owner merges (squash) after review and the owner-local run (IG-3).

**Never:** rewrite pushed history, force-push, weaken a test or a gate, add an unexplained skip, or change `uv.lock` without a stated reason.

## 2. How to add a domain type

1. **Validate in the constructor.** Use a frozen, slotted dataclass, or an immutable class like `Money`. Reject bad input with `DomainValidationError`, giving a `field_path` and a `details["reason"]`. Never coerce: no floats for money, quantities or prices, no naive datetimes, and no defaults for units, currencies, modes or conventions.
2. **Add serialization.** Write an encoder and a decoder with a fixed field set, plus a `*_SCHEMA` constant at version 1. Register them in the module's `register_*` function and in `qeq.schema_catalog.build_schema_registry()` (add the schema to `P1_SCHEMAS`).
3. **Add instances.** Add a canonical instance to `canonical_instances()`, and a rich one with every optional field to `rich_instances()`.
4. **Add goldens.** Add a hash golden case in `tests/golden/cases/hashes/`, written from hand-typed field values. Add a Hypothesis strategy, built from the constructor, in `tests/property/test_roundtrip_all.py`.
5. **Regenerate.** Regenerate `schemas/` with `uv run python tools/export_schemas.py`, and `tests/golden/hash_report.json` with `uv run python tools/hash_report.py --out tests/golden/hash_report.json`. Commit both, with the reason.
6. **Run the readiness check.** If the type touches asset classes, extend `tests/unit/assets/test_multi_asset_readiness.py` so that every synthetic contract still works.
7. **Document it.** Cover the type in the contributor guide and in `docs/REPOSITORY_STRUCTURE.md`.

The completeness tests fail if you skip step 2, 3 or 4.

## 3. Changing an encoded form

Any change to an encoded form bumps the schema version (CONTRIBUTOR_GUIDE §14). Keep the old decoder registered, and record the decision. The `schema_drift` and `repro` gates fail until the committed files are regenerated, which makes the change visible in review.

## Change log

| Version | Change |
|---|---|
| 0.1.0 (2026-12-21) | Created by P1-I16 |
