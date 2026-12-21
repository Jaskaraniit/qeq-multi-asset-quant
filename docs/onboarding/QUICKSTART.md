# QEQ — Quickstart (PowerShell and bash)

| Field | Value |
|---|---|
| Status | Onboarding document (P1-I16). Follow it alone to reproduce the Phase 1 evidence pack (AC-P1-17) |
| Version | 0.1.0 (2026-12-21) |

## 1. Prerequisites

- **Git**, and **uv** 0.11 or later (`https://docs.astral.sh/uv/`). uv installs Python 3.13 itself.
- **gitleaks** 8.x on `PATH`, for the secret scan of the evidence pack. Without it the pack is marked incomplete; nothing is skipped silently.

## 2. Clone and install

PowerShell:

```powershell
git clone https://github.com/Jaskaraniit/qeq-multi-asset-quant.git
Set-Location qeq-multi-asset-quant
uv sync --locked
```

bash:

```bash
git clone https://github.com/Jaskaraniit/qeq-multi-asset-quant.git
cd qeq-multi-asset-quant
uv sync --locked
```

## 3. Run every quality gate

The command is the same in both shells:

```bash
uv run --locked nox
```

It runs all 15 sessions: `lint`, `format_check`, `types`, `contracts`, `static`, `typing_negative`, `schema_drift`, `docs_check`, `tests`, `coverage`, `lock_check`, `audit`, `build`, `repro` and `evidence`. Each one prints `success` or stops with the reason. To run a single session, use `uv run --locked nox -s tests`.

## 4. Produce the evidence pack

```bash
uv run --locked nox -s evidence
```

The pack is written to `evidence/<UTC date>-<commit>/`:
- `SUMMARY.md`: the result, the environment, and each step's exit code;
- `junit.xml` and `coverage.json`;
- one log per step.

The working tree must be clean (`git status` shows nothing), or the `clean-tree` step fails. Attach the pack to the pull request; it is not committed.

## 5. Reproducibility check

```bash
uv run --locked nox -s repro
```

This writes the hash report twice, each time in its own process, and compares the two copies. It then compares the report with `tests/golden/hash_report.json`. CI does the same on Windows and Linux against that one file, so equal results on both mean the platforms agree byte for byte (AC-P1-08).

## Change log

| Version | Change |
|---|---|
| 0.1.0 (2026-12-21) | Created by P1-I16 |
