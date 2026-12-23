"""Quality-gate sessions for QEQ (P1-I01).

Run with ``uv run nox``. Every session runs in the project's locked uv
environment (``python=False``): nox creates no virtual environments of its own,
so the tool versions are exactly those pinned in ``uv.lock``.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import nox

nox.options.default_venv_backend = "none"
nox.options.error_on_missing_interpreters = True
nox.options.sessions = [
    "lint",
    "format_check",
    "types",
    "contracts",
    "static",
    "typing_negative",
    "schema_drift",
    "docs_check",
    "tests",
    "coverage",
    "integration",
    "migrations",
    "lock_check",
    "audit",
    "build",
    "repro",
    "evidence",
]

ROOT = Path(__file__).parent.resolve()

# Tests that need a PostgreSQL 17 server have their own sessions (P2-I01). The marker
# "database" is set by tests/integration/database_fixtures.py from what a test uses. The
# tests are left out of the other sessions, not skipped: a plain "pytest" run includes them
# and fails without a server.
MIGRATION_TESTS = "tests/integration/migrations"
WITHOUT_DATABASE = ("-m", "not database")
DATABASE_TESTS = ("-m", "database", f"--ignore={MIGRATION_TESTS}")


@nox.session(python=False)
def lint(session: nox.Session) -> None:
    """Static lint with ruff."""
    session.run("ruff", "check", ".")


@nox.session(python=False)
def format_check(session: nox.Session) -> None:
    """Formatting check with ruff (no files are changed)."""
    session.run("ruff", "format", "--check", "--diff", ".")


@nox.session(python=False)
def types(session: nox.Session) -> None:
    """Strict type check of the whole package (P1-D13)."""
    session.run("mypy")


@nox.session(python=False)
def contracts(session: nox.Session) -> None:
    """Import contracts C1-C5, C7 and C9-C11 (REPOSITORY_STRUCTURE §4) with import-linter.

    C6 is deferred to P10 by owner decision (no broker SDK named until OD-011).
    """
    session.run("lint-imports", "--no-cache")


@nox.session(python=False)
def static(session: nox.Session) -> None:
    """Static architecture checks (tools/check_static.py, P1-I05).

    Rules WALL-CLOCK (AC-P1-07; P1-I05), RANDOMNESS and UUID-GEN (IG-7; P1-I07),
    FLOAT-BOUNDARY (AC-P1-11; P1-I09).
    Mandatory gate from P1-I05 onward; its negative tests are in tests/static/.
    """
    session.run(
        sys.executable,
        str(ROOT / "tools" / "check_static.py"),
        "--root",
        str(ROOT / "src" / "qeq"),
        external=True,
    )


@nox.session(python=False)
def schema_drift(session: nox.Session) -> None:
    """JSON Schema drift gate (tools/export_schemas.py --check, P1-I14).

    The committed schemas/ must equal the export of every registered P1 type, so a
    change to an encoded form cannot land without a schema-version decision.
    """
    session.run(
        sys.executable,
        str(ROOT / "tools" / "export_schemas.py"),
        "--check",
        "--out",
        str(ROOT / "schemas"),
    )


@nox.session(python=False)
def typing_negative(session: nox.Session) -> None:
    """Negative typing tests (tools/check_negative_typing.py, P1-I07).

    Code in tests/typing/ must fail mypy --strict exactly where it is marked
    '# expect[code]'. Mandatory gate from P1-I07 (PHASE1_ACCEPTANCE_CRITERIA §2.1).
    """
    session.run(
        sys.executable,
        str(ROOT / "tools" / "check_negative_typing.py"),
        "--dir",
        str(ROOT / "tests" / "typing"),
        "--config",
        str(ROOT / "pyproject.toml"),
        external=True,
    )


@nox.session(python=False)
def docs_check(session: nox.Session) -> None:
    """Documentation consistency checks (TESTING_STRATEGY §9, P1-I02)."""
    session.run(sys.executable, str(ROOT / "tools" / "check_docs.py"), external=True)


@nox.session(python=False)
def tests(session: nox.Session) -> None:
    """Every test that needs no database; network access is blocked by pytest-socket."""
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    # PYTHONWARNDEFAULTENCODING makes Python warn on every text I/O call that
    # relies on the OS code page; pytest turns warnings into errors, so such a
    # call fails the tests on every OS, not only on Windows.
    session.run(
        "pytest",
        *WITHOUT_DATABASE,
        f"--junitxml={reports / 'junit.xml'}",
        *session.posargs,
        env={"PYTHONWARNDEFAULTENCODING": "1"},
    )


@nox.session(python=False)
def coverage(session: nox.Session) -> None:
    """Line and branch coverage with per-module floors (acceptance criteria §4 of both phases).

    Introduced by P1-I03. Floors are read from the acceptance criteria by
    tools/check_coverage.py; the HTML-free JSON report is kept in reports/. Since P2-I03
    this runs every test, including those that need PostgreSQL 17: without them the
    database adapters would look untested.
    """
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    report = reports / "coverage.json"
    session.run(sys.executable, str(ROOT / "tools" / "check_database.py"), external=True)
    session.run(
        "pytest",
        "--cov=src/qeq",
        "--cov=tools",
        "--cov-branch",
        f"--cov-report=json:{report}",
        "--cov-report=term-missing:skip-covered",
        "-q",
        env={"PYTHONWARNDEFAULTENCODING": "1"},
    )
    session.run(
        sys.executable,
        str(ROOT / "tools" / "check_coverage.py"),
        "--report",
        str(report),
        external=True,
    )


def _database_tests(session: nox.Session, name: str, *selection: str) -> None:
    """Check the server first, then run the tests; no server is an error (P2-D08)."""
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    session.run(sys.executable, str(ROOT / "tools" / "check_database.py"), external=True)
    session.run(
        "pytest",
        *selection,
        f"--junitxml={reports / f'junit-{name}.xml'}",
        "--durations=5",
        env={"PYTHONWARNDEFAULTENCODING": "1"},
    )


@nox.session(python=False)
def integration(session: nox.Session) -> None:
    """Integration tests against a real PostgreSQL 17 (P2-I01; AC-P2-01, AC-P2-02).

    Needs QEQ_TEST_DATABASE_URL; see docs/onboarding/DATABASE.md.
    """
    _database_tests(session, "integration", *DATABASE_TESTS)


@nox.session(python=False)
def migrations(session: nox.Session) -> None:
    """Migration tests against a real PostgreSQL 17 (P2-I01; P2-D07).

    An empty database, repeated and simultaneous upgrades, refused downgrades, creation of
    a migration, and no difference between the database and the declared metadata.
    """
    _database_tests(session, "migrations", MIGRATION_TESTS)


@nox.session(python=False)
def lock_check(session: nox.Session) -> None:
    """Fail if uv.lock does not match pyproject.toml."""
    session.run("uv", "lock", "--check", external=True)


def _platform_label() -> str:
    return f"{sys.platform}-{platform.machine().lower()}"


def _split_requirement_blocks(text: str) -> list[list[str]]:
    """Split a uv-exported requirements file into one block per requirement.

    A block is the requirement line plus its ``--hash`` continuation lines.
    Comment lines are dropped.
    """
    blocks: list[list[str]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if line[0].isspace():
            if not blocks:
                raise ValueError(f"continuation line before any requirement: {line!r}")
            blocks[-1].append(line)
        else:
            blocks.append([line])
    return blocks


@nox.session(python=False)
def audit(session: nox.Session) -> None:
    """Audit the locked dependencies that apply to the platform this session runs on.

    ``uv export`` writes the whole universal lock (all groups, both platforms,
    with environment markers). This session evaluates each marker for the
    running interpreter and platform, writes the platform's own requirement
    set, audits exactly that set with pip-audit, and fails unless every
    applicable package was audited. Coverage is therefore per platform: the
    Windows CI job audits the Windows set and the Linux job the Linux set.
    Evidence is written to ``reports/audit-<platform>.*``.
    """
    from packaging.requirements import Requirement  # locked via nox and pip-audit
    from packaging.utils import canonicalize_name

    label = _platform_label()
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    universal = reports / "audit-universal-requirements.txt"
    session.run(
        "uv",
        "export",
        "--locked",
        "--all-groups",
        "--no-emit-project",
        "--format",
        "requirements-txt",
        "--output-file",
        str(universal),
        "--quiet",
        external=True,
    )

    applicable: dict[str, str] = {}
    excluded: list[str] = []
    kept: list[str] = []
    for block in _split_requirement_blocks(universal.read_text(encoding="utf-8")):
        req = Requirement(block[0].rstrip(" \\"))
        name = canonicalize_name(req.name)
        pins = [s.version for s in req.specifier if s.operator == "=="]
        if len(pins) != 1:
            session.error(f"requirement is not pinned exactly: {block[0]!r}")
        if req.marker is None or req.marker.evaluate():
            applicable[name] = pins[0]
            kept.extend(block)
        else:
            excluded.append(f"{name}=={pins[0]} ; {req.marker}")

    platform_reqs = reports / f"audit-{label}-requirements.txt"
    platform_reqs.write_text("\n".join(kept) + "\n", encoding="utf-8")
    result_json = reports / f"audit-{label}.json"
    session.run(
        "pip-audit",
        "--requirement",
        str(platform_reqs),
        "--disable-pip",
        "--require-hashes",
        "--strict",
        "--progress-spinner",
        "off",
        "--format",
        "json",
        "--output",
        str(result_json),
    )

    result = json.loads(result_json.read_text(encoding="utf-8"))
    audited = {
        canonicalize_name(d["name"]): d["version"]
        for d in result["dependencies"]
        if "skip_reason" not in d
    }
    skipped = [d for d in result["dependencies"] if "skip_reason" in d]
    vulnerable = [d for d in result["dependencies"] if d.get("vulns")]
    summary = [
        f"platform           {label} (Python {sys.version.split()[0]})",
        f"universal lock     {len(applicable) + len(excluded)} packages exported",
        f"applicable here    {len(applicable)}",
        f"excluded by marker {len(excluded)}: {', '.join(excluded) or 'none'}",
        f"audited            {len(audited)}",
        f"skipped by audit   {len(skipped)}",
        f"vulnerable         {len(vulnerable)}",
    ]
    (reports / f"audit-{label}-summary.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")
    session.log("dependency audit coverage:\n" + "\n".join(summary))
    if skipped or audited != applicable:
        missing = sorted(set(applicable) - set(audited))
        session.error(f"audit coverage incomplete; not audited: {missing}; skipped: {skipped}")
    if vulnerable:
        session.error(f"known vulnerabilities: {[d['name'] for d in vulnerable]}")


@nox.session(python=False)
def build(session: nox.Session) -> None:
    """Build sdist and wheel with Hatchling, then import the wheel in a clean venv."""
    dist = ROOT / "dist"
    shutil.rmtree(dist, ignore_errors=True)
    session.run("uv", "build", "--out-dir", str(dist), external=True)
    wheels = sorted(dist.glob("qeq-*.whl"))
    if len(wheels) != 1:
        session.error(f"expected exactly one wheel in {dist}, found {wheels}")
    with tempfile.TemporaryDirectory() as tmp:
        venv = Path(tmp) / "venv"
        session.run("uv", "venv", "--python", "3.13", "--quiet", str(venv), external=True)
        scripts = "Scripts" if sys.platform == "win32" else "bin"
        python = venv / scripts / ("python.exe" if sys.platform == "win32" else "python")
        session.run(
            "uv",
            "pip",
            "install",
            "--python",
            str(python),
            "--quiet",
            str(wheels[0]),
            external=True,
        )
        session.run(
            str(python),
            "-c",
            "import qeq, sys; print('qeq', qeq.__version__, 'on', sys.version.split()[0])",
            external=True,
        )


def _git_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"],  # noqa: S607 - git resolved from PATH by design
            cwd=ROOT,
            capture_output=True,
            encoding="utf-8",
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _tzdata_version() -> str:
    """The installed tzdata package and IANA release (P1-D05); DST tests rely on it."""
    from importlib import import_module
    from importlib.metadata import PackageNotFoundError, version

    try:
        package = version("tzdata")
    except PackageNotFoundError:
        return "not installed"
    iana = getattr(import_module("tzdata"), "IANA_VERSION", "unknown")
    return f"{package} (IANA {iana})"


GOLDEN_SUITES = (
    "tests/golden",
    "tests/unit/test_schema_catalog.py",
    "tests/unit/core/test_serialization.py",
    "tests/unit/core/test_money.py",
    "tests/unit/assets/test_multi_asset_readiness.py",
    "tests/unit/assets/test_equity.py",
)


@nox.session(python=False)
def repro(session: nox.Session) -> None:
    """Reproducibility gate (P1-I16; AC-P1-08, NFR-003).

    Runs the hash report and the golden suites twice, each in its own process; the two
    reports must be byte-identical and equal to the committed
    tests/golden/hash_report.json. CI runs this on Windows and Linux against the same
    committed file, which compares the platforms with each other.
    """
    reports = ROOT / "reports"
    tool = str(ROOT / "tools" / "hash_report.py")
    runs = [reports / "hashes-run1.json", reports / "hashes-run2.json"]
    for path in runs:
        session.run(sys.executable, tool, "--out", str(path))
        session.run(sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *GOLDEN_SUITES)
    session.run(sys.executable, tool, "--same", str(runs[0]), str(runs[1]))
    session.run(
        sys.executable, tool, "--check", str(ROOT / "tests" / "golden" / "hash_report.json")
    )
    platform_name = f"hashes-{sys.platform}.json"
    shutil.copyfile(runs[0], reports / platform_name)
    session.log(f"hash report for this platform: reports/{platform_name}")


def _tool_output(*command: str) -> str:
    """The first line that a command prints, or its last error line."""
    # The commands are fixed lists built in this file, never user input.
    result = subprocess.run(command, cwd=ROOT, capture_output=True, encoding="utf-8", check=False)  # noqa: S603
    lines = (result.stdout or result.stderr).strip().splitlines()
    return lines[0 if result.returncode == 0 else -1] if lines else "no output"


def _environment() -> list[tuple[str, str]]:
    uv_version = subprocess.run(
        ["uv", "--version"],  # noqa: S607 - uv resolved from PATH by design
        capture_output=True,
        encoding="utf-8",
        check=False,
    ).stdout.strip()
    return [
        ("commit", _git_commit()),
        ("platform", f"{platform.platform()} ({platform.machine()})"),
        ("python", f"{sys.version.split()[0]} ({sys.executable})"),
        ("uv", uv_version or "not found"),
        ("uv.lock sha256", hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest()),
        ("tzdata", _tzdata_version()),
        ("database server", _tool_output(sys.executable, "tools/check_database.py")),
        ("migration head", _tool_output(sys.executable, "-m", "alembic", "heads")),
        ("CI", os.environ.get("GITHUB_ACTIONS", "false")),
    ]


def _step(name: str, command: list[str], out: Path) -> tuple[str, int, str]:
    """Run one evidence step, store its output, and return (name, exit code, last line)."""
    # The commands are fixed lists built in this file, never user input.
    result = subprocess.run(command, cwd=ROOT, capture_output=True, encoding="utf-8", check=False)  # noqa: S603
    text = result.stdout + result.stderr
    (out / f"{name}.log").write_text(text, encoding="utf-8", newline="\n")
    last = next((line for line in reversed(text.splitlines()) if line.strip()), "")
    return name, result.returncode, last.strip()


@nox.session(python=False)
def evidence(session: nox.Session) -> None:
    """The evidence pack (P1-I16; database steps P2-I01): evidence/<date>-<commit>/ with a summary.

    Checks that the working tree is clean, records the environment, and runs every
    evidence step in its own process: the tests without and with a database (JUnit XML),
    coverage floors, import
    contracts, the docs check, the dependency audit, the hash report, the time of the
    point-in-time read (AC-P2-20) and the secret scan. A step that cannot run (for
    example gitleaks not on PATH) is recorded as NOT RUN, and the session fails: an
    incomplete pack is never reported as complete.
    """
    status = subprocess.run(
        ["git", "status", "--porcelain"],  # noqa: S607 - git resolved from PATH by design
        cwd=ROOT,
        capture_output=True,
        encoding="utf-8",
        check=False,
    ).stdout
    commit = _git_commit()
    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    out = ROOT / "evidence" / f"{stamp}-{commit[:12]}"
    out.mkdir(parents=True, exist_ok=True)
    py = sys.executable
    # Each test step adds to the same measurement; the last report covers all of them.
    measure = [
        "--cov=src/qeq",
        "--cov=tools",
        "--cov-branch",
        "--cov-append",
        f"--cov-report=json:{out / 'coverage.json'}",
    ]
    (ROOT / ".coverage").unlink(missing_ok=True)
    steps: list[tuple[str, int, str]] = [
        ("clean-tree", 0 if not status.strip() else 1, status.strip() or "clean")
    ]
    steps.append(
        _step(
            "tests",
            [
                py,
                "-m",
                "pytest",
                *WITHOUT_DATABASE,
                "-q",
                "-p",
                "no:cacheprovider",
                f"--junitxml={out / 'junit.xml'}",
                *measure,
            ],
            out,
        )
    )
    for name, selection in (
        ("integration", list(DATABASE_TESTS)),
        ("migrations", [MIGRATION_TESTS]),
    ):
        junit = f"--junitxml={out / f'junit-{name}.xml'}"
        command = [py, "-m", "pytest", "-q", "-p", "no:cacheprovider", *selection, junit, *measure]
        steps.append(_step(name, command, out))
    steps.append(
        _step(
            "coverage-floors",
            [py, "tools/check_coverage.py", "--report", str(out / "coverage.json")],
            out,
        )
    )
    steps.append(_step("contracts", ["lint-imports"], out))
    steps.append(_step("docs", [py, "tools/check_docs.py"], out))
    steps.append(_step("audit", [py, "-m", "nox", "-s", "audit"], out))
    steps.append(
        _step(
            "hash-report",
            [py, "tools/hash_report.py", "--check", "tests/golden/hash_report.json"],
            out,
        )
    )
    # A measurement, not a gate: a shared runner can be slow. The line says if the limit is met.
    steps.append(_step("pit-read", [py, "benchmarks/pit_read.py", "--record"], out))
    gitleaks = shutil.which("gitleaks")
    if gitleaks is None:
        steps.append(("secret-scan", 127, "NOT RUN: gitleaks is not on PATH"))
    else:
        steps.append(
            _step("secret-scan", [gitleaks, "git", "--redact", "--exit-code", "1", "."], out)
        )
    environment = _environment()
    passed = sum(code == 0 for _, code, _ in steps)
    complete = passed == len(steps)
    lines = [
        "# QEQ evidence pack",
        "",
        f"Result: **{'PASS' if complete else 'FAIL'}** ({passed} of {len(steps)} steps passed)",
        "",
        "| Item | Value |",
        "|---|---|",
        *[f"| {key} | {value} |" for key, value in environment],
        "",
        "| Step | Exit code | Last line of output |",
        "|---|---|---|",
        *[f"| {name} | {code} | {last.replace('|', '/')} |" for name, code, last in steps],
        "",
    ]
    (out / "SUMMARY.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    (out / "environment.json").write_text(
        json.dumps(dict(environment), indent=2) + "\n", encoding="utf-8"
    )
    session.log(f"evidence pack: {out.relative_to(ROOT)}\n" + "\n".join(lines))
    if not complete:
        session.error("the evidence pack is incomplete or a step failed; see SUMMARY.md")
