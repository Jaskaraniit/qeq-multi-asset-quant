# QEQ

QEQ is an independent quantitative research and trading platform. It is in **Phase 1** (engineering foundation). Phase 1 is authorised increment by increment; increments **P1-I01** (toolchain, quality gates, CI), **P1-I02** (package skeleton, import contracts, documentation checker), **P1-I03** (error hierarchy, structured logging, correlation IDs, secret redaction) **P1-I04** (layered configuration, `qeq` command), **P1-I05** (UTC instants, session dates, clocks, exchange and calendar references) **P1-I06** (canonical serialization, content hashing, golden cases), **P1-I07** (typed identifiers, UUIDv7 generation), **P1-I08** (currencies, exact money, FX rates; Decimal policy P1-D04), **P1-I09** (quantities, prices, the Decimal-to-float boundary), **P1-I10** (asset classes, contract specifications, instruments; multi-asset readiness suite), **P1-I11** (equity and ETF modules: exposure, sizing, validation, short sales), **P1-I12** (market-data and corporate-action records), **P1-I13** (order, execution and position records), **P1-I14** (schema registry of every P1 type, golden hashes, JSON Schema drift gate), **P1-I15** (persistence ports, in-memory adapters, contract suite) and **P1-I16** (reproducibility gate, evidence pack, onboarding, Phase 1 closeout) are in this repository. Start with `docs/onboarding/QUICKSTART.md`; see `docs/phase1/evidence/ACCEPTANCE_EXCEPTIONS.md` for their merge status. There is no business logic yet.

- Design documentation: [`docs/README.md`](docs/README.md)
- Phase 1 plan: [`docs/phase1/PHASE1_IMPLEMENTATION_PLAN.md`](docs/phase1/PHASE1_IMPLEMENTATION_PLAN.md)
- Dependency and wheel report: [`docs/phase1/evidence/I01-wheel-report.md`](docs/phase1/evidence/I01-wheel-report.md)
- Contributor guide (errors, logging, correlation IDs, secret redaction, configuration, `qeq` command): [`docs/CONTRIBUTOR_GUIDE.md`](docs/CONTRIBUTOR_GUIDE.md)

## Requirements

| Tool | Version | Notes |
|---|---|---|
| Python | 3.13 (any 3.13.x) | `uv` can install it for you |
| uv | 0.11 or later | https://docs.astral.sh/uv/getting-started/installation/ |
| Git | any recent | On Windows, keep `core.autocrlf=false` for this repository; `.gitattributes` fixes line endings |
| gitleaks | 8.30.1 | Optional locally (pre-commit downloads its own copy); CI installs it |

Supported platforms: Windows x86-64 and Linux x86-64.

## Quick start — Windows (PowerShell)

```powershell
# 1. Install uv (once)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# 2. Clone and enter the repository
git clone https://github.com/Jaskaraniit/qeq-multi-asset-quant.git
Set-Location qeq-multi-asset-quant

# 3. Install Python 3.13 and every locked dependency exactly as locked
uv python install 3.13
uv sync --locked

# 4. Run every quality gate
uv run nox

# 5. Optional: install the git hooks
uv run pre-commit install
```

## Quick start — Linux (bash)

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
git clone https://github.com/Jaskaraniit/qeq-multi-asset-quant.git
cd qeq-multi-asset-quant
uv python install 3.13
uv sync --locked
uv run nox
uv run pre-commit install   # optional
```

## Quality gates

`uv run nox` runs every session below in the project's locked environment. Since P2-I01, `integration`, `migrations` and `evidence` need a local PostgreSQL 17 and the variable `QEQ_TEST_DATABASE_URL`; see `docs/onboarding/DATABASE.md`. Run one with `uv run nox -s <name>`; list them with `uv run nox -l`.

| Session | What it checks | Gate since |
|---|---|---|
| `lint` | `ruff check` | P1-I01 |
| `format_check` | `ruff format --check` | P1-I01 |
| `types` | `mypy --strict` on `src`, `tests`, `tools`, `migrations` and `noxfile.py` | P1-I01 |
| `contracts` | Import contracts C1–C5, C7 and C9–C11 of `docs/REPOSITORY_STRUCTURE.md` §4 (import-linter): the full `docs/SYSTEM_ARCHITECTURE.md` §5.2 package graph plus the named rules, and third-party packages only in their adapter (C11). C6 is deferred to P10 until OD-011 names the broker SDK | P1-I02 |
| `static` | Static architecture checks (`tools/check_static.py`): WALL-CLOCK (only `qeq.core.time.SystemClock` reads the wall clock), RANDOMNESS (only `qeq.core.ids.SystemRandomSource` draws OS randomness; no `random`, `numpy.random`, `secrets`, `os.urandom` elsewhere) and UUID-GEN (no `uuid.uuid4` and the like; use an `IdGenerator`), FLOAT-BOUNDARY (Decimal-to-float conversion only in `qeq.core.analytics`). Negative tests in `tests/static/` | P1-I05; P1-I07; P1-I09 |
| `typing_negative` | Negative typing tests (`tools/check_negative_typing.py`): code in `tests/typing/` must fail `mypy --strict` exactly where marked, e.g. passing an `InstrumentId` where an `OrderId` is required | P1-I07 |
| `schema_drift` | JSON Schema drift (`tools/export_schemas.py --check`): the committed `schemas/` must equal the export of every registered P1 type, so an encoded form cannot change without a schema-version decision | P1-I14 |
| `docs_check` | Documentation consistency (`tools/check_docs.py`, `docs/TESTING_STRATEGY.md` §9) | P1-I02 |
| `tests` | pytest without the database tests (network blocked by pytest-socket) | P1-I01 |
| `coverage` | Line and branch coverage of `src/qeq` and `tools/`; per-module floors read from §4 of both phases' acceptance criteria by `tools/check_coverage.py`. Runs every test, so it needs PostgreSQL 17 (P2-I03) | P1-I03 |
| `integration` | `tests/integration/` on a real PostgreSQL 17: server guard, engine, append-only protection, range constraints. No server is an error, never a skip | P2-I01 |
| `migrations` | `tests/integration/migrations/` on a real PostgreSQL 17: empty database, repeated and simultaneous upgrades, refused downgrades, creating a migration, no schema drift | P2-I01 |
| `lock_check` | `uv lock --check`: `uv.lock` matches `pyproject.toml` | P1-I01 |
| `audit` | `pip-audit` on the locked packages that apply to **the platform it runs on** (markers evaluated; fails unless every applicable package was audited). Windows and Linux are each audited by their own CI job. Evidence: `reports/audit-<platform>.*`. Needs network | P1-I01 |
| `build` | Builds sdist and wheel with Hatchling and imports the wheel in a clean environment | P1-I01 |
| `repro` | Reproducibility (`tools/hash_report.py`): the hash report and the golden suites run twice in separate processes; the reports must be byte-identical and equal to the committed `tests/golden/hash_report.json` on every platform (AC-P1-08) | P1-I16 |
| `evidence` | The evidence pack in `evidence/<date>-<commit>/`: clean-tree check, environment, all tests (JUnit), coverage floors, contracts, docs, audit, hash report and secret scan, with `SUMMARY.md`. A step that cannot run is NOT RUN and fails the session | P1-I16 |

The secret scan (gitleaks) runs in CI on both platforms and as a pre-commit hook. To run it by hand with a local gitleaks binary:

```powershell
gitleaks git --redact --verbose .
```

CI (`.github/workflows/ci.yml`) runs every session on `windows-latest` and `ubuntu-latest` for every pull request and every push to `main` (owner decision P1-D09). There is no nightly-only Windows run.

## Adding or changing a dependency

Only dependencies approved by the owner may be added (P1-D14). After editing `pyproject.toml`, run `uv lock`, regenerate the wheel report (see the report for the commands) and commit both. `uv sync --locked` and `lock_check` fail if `uv.lock` is out of date.

## Licence

None yet. The repository is private (OD-018); a licence will be chosen before it is made public.
