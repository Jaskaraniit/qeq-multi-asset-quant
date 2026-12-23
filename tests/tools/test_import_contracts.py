"""Import contracts C1-C5, C7 and C9 (REPOSITORY_STRUCTURE §4) are enforced by import-linter.

C9 encodes the directed graph of SYSTEM_ARCHITECTURE §5.2 (one contract per
package). The graph used by these tests is parsed from that document, so the
tests follow the documentation, not a copy of it.

Each negative test copies ``src/qeq`` into a temporary directory, adds one
deliberate violation to the copy, and runs import-linter on the copy with the
repository's own contract configuration. The real source tree is never
modified (checked by ``test_source_tree_untouched``). C6 is deferred to P10 by
owner decision and has no contract or test yet.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import check_docs
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src" / "qeq"
PYPROJECT = REPO_ROOT / "pyproject.toml"

_LINT = (
    "import sys; from importlinter.cli import lint_imports_command; "
    "sys.exit(lint_imports_command())"
)


def _graph() -> dict[str, set[str]]:
    graph, _ = check_docs.architecture_graph(check_docs.DocSet.load(REPO_ROOT / "docs"))
    assert graph is not None
    return graph


GRAPH = _graph()
PACKAGES = sorted(GRAPH)


def _tree_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*.py")):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _copy_tree(tmp_path: Path) -> Path:
    src_root = tmp_path / "src"
    shutil.copytree(SRC, src_root / "qeq", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(PYPROJECT, tmp_path / "pyproject.toml")
    return src_root


_SUMMARY = re.compile(r"Contracts: (\d+) kept, (\d+) broken\.")


def _lint(tmp_path: Path, *contracts: str) -> subprocess.CompletedProcess[str]:
    """Run import-linter on the copy and check that it really evaluated the contracts.

    The child writes UTF-8 (PYTHONIOENCODING) and the output is decoded as UTF-8,
    whatever the OS code page. A run that ends without import-linter's contract
    summary (for example a file it could not read) fails the test here, so an error
    can never pass as a detected violation.
    """
    env = {**os.environ, "PYTHONPATH": str(tmp_path / "src"), "PYTHONIOENCODING": "utf-8"}
    args = [sys.executable, "-c", _LINT, "--no-cache", "--no-logo"]
    for contract in contracts:
        args += ["--contract", contract]
    result = subprocess.run(  # noqa: S603 - fixed interpreter and arguments
        args,
        cwd=tmp_path,
        env=env,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    summary = _SUMMARY.search(result.stdout)
    assert summary is not None, (
        f"import-linter did not evaluate contracts:\n{result.stdout}\n{result.stderr}"
    )
    expected = len(contracts) or _contract_count()
    assert int(summary.group(1)) + int(summary.group(2)) == expected, result.stdout
    assert result.returncode == (1 if int(summary.group(2)) else 0), result.stdout
    return result


def _contract_count() -> int:
    config = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    return len(config["tool"]["importlinter"]["contracts"])


def _add_import(src_root: Path, module_file: str, target: str) -> None:
    path = src_root / "qeq" / module_file
    text = path.read_text(encoding="utf-8") + f"\nimport {target}  # violation\n"
    path.write_text(text, encoding="utf-8", newline="")  # no CRLF translation on Windows


def test_contracts_hold_on_the_real_tree(tmp_path: Path) -> None:
    _copy_tree(tmp_path)
    result = _lint(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert ", 0 broken" in result.stdout


def test_every_allowed_edge_passes_all_contracts(tmp_path: Path) -> None:
    """No contract over-restricts: all direct imports the graph allows are accepted."""
    src_root = _copy_tree(tmp_path)
    for package in PACKAGES:
        for target in sorted(GRAPH[package]):
            _add_import(src_root, f"{package}/__init__.py", f"qeq.{target}")
    result = _lint(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert ", 0 broken" in result.stdout


# (contract id, file that gets the violating import, imported module)
VIOLATIONS = [
    ("C1", "core/__init__.py", "qeq.quant"),
    ("C2", "quant/__init__.py", "qeq.data"),
    ("C3", "risk/__init__.py", "qeq.infra"),
    ("C4-api", "api/__init__.py", "qeq.quant"),
    ("C4-cli", "cli/__init__.py", "qeq.infra"),
    ("C5", "backtest/__init__.py", "qeq.execution.live"),
    ("C12", "backtest/__init__.py", "qeq.data.curated"),
    ("C12", "research/__init__.py", "qeq.data.pit.reader"),
    ("C5", "backtest/__init__.py", "qeq.execution.paper"),
    ("C7", "assets/__init__.py", "qeq.portfolio"),
    ("C7", "cli/__init__.py", "qeq.api"),
    ("C7", "research/__init__.py", "qeq.validation"),  # siblings may not import each other
    # Regressions from the P1-I02 review: allowed by the earlier ":" layers.
    ("C9-portfolio", "portfolio/__init__.py", "qeq.risk"),
    ("C9-assets", "assets/__init__.py", "qeq.accounting"),
    ("C7", "assets/__init__.py", "qeq.accounting"),
    # P2-I01: third-party packages outside their adapter.
    ("C11-db", "data/__init__.py", "sqlalchemy"),
    ("C11-db", "app/__init__.py", "alembic"),
    ("C11-db", "cli/__init__.py", "psycopg"),
    ("C11-db", "infra/__init__.py", "sqlalchemy"),  # inside infra, but not in infra.db
    ("C11-later", "quant/__init__.py", "pandas"),
    ("C11-later", "execution/__init__.py", "httpx"),
    ("C11-later", "data/__init__.py", "requests"),
]


@pytest.mark.parametrize(("contract", "module_file", "target"), VIOLATIONS)
def test_deliberate_violation_is_detected(
    tmp_path: Path, contract: str, module_file: str, target: str
) -> None:
    src_root = _copy_tree(tmp_path)
    _add_import(src_root, module_file, target)
    result = _lint(tmp_path, contract)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "1 broken" in result.stdout
    assert f"qeq.{module_file.removesuffix('/__init__.py').replace('/', '.')}" in result.stdout
    assert target in result.stdout


def _first_forbidden(package: str) -> str:
    return next(p for p in PACKAGES if p != package and p not in GRAPH[package])


@pytest.mark.parametrize("package", PACKAGES)
def test_each_package_rejects_a_direct_import_the_graph_forbids(
    tmp_path: Path, package: str
) -> None:
    target = f"qeq.{_first_forbidden(package)}"
    src_root = _copy_tree(tmp_path)
    _add_import(src_root, f"{package}/__init__.py", target)
    result = _lint(tmp_path, f"C9-{package}")
    assert result.returncode == 1, result.stdout + result.stderr
    assert target in result.stdout


# Each class of dependency that only C9 enforces (downward or sideways in C7's
# layers, but not an edge of SYSTEM_ARCHITECTURE §5.2).
C9_ONLY = [
    ("portfolio", "risk"),  # engine -> lower engine
    ("execution", "quant"),  # engine -> lower engine
    ("validation", "data"),  # skips a layer; reachable only indirectly
    ("backtest", "core"),  # allowed: listed as a positive control below
    ("data", "core"),  # allowed: positive control
    ("infra", "backtest"),  # adapter -> engine not in the graph
    ("infra", "quant"),
    ("research", "risk"),
]

# Forbidden edges that C7 also rejects (upward or between siblings): C9 must reject
# them on its own as well, so neither contract depends on the other.
C9_AND_C7 = [
    ("app", "infra"),  # app wires adapters but does not import infra (ARCH §5.2)
    ("risk", "data"),
    ("execution", "portfolio"),  # siblings
    ("data", "execution"),  # siblings
]


@pytest.mark.parametrize(("source", "target"), C9_AND_C7)
def test_c9_and_c7_both_reject(tmp_path: Path, source: str, target: str) -> None:
    assert target not in GRAPH[source]
    src_root = _copy_tree(tmp_path)
    _add_import(src_root, f"{source}/__init__.py", f"qeq.{target}")
    assert _lint(tmp_path, f"C9-{source}").returncode == 1
    assert _lint(tmp_path, "C7").returncode == 1


@pytest.mark.parametrize(("source", "target"), C9_ONLY)
def test_c9_specific_dependency_classes(tmp_path: Path, source: str, target: str) -> None:
    src_root = _copy_tree(tmp_path)
    _add_import(src_root, f"{source}/__init__.py", f"qeq.{target}")
    full = _lint(tmp_path)
    if target in GRAPH[source]:
        assert full.returncode == 0, full.stdout  # positive control: allowed edge
    else:
        assert full.returncode == 1, full.stdout
        own = _lint(tmp_path, f"C9-{source}")
        assert own.returncode == 1, own.stdout
        # C7 alone does not catch these (they point down its layers): C9 is needed.
        assert _lint(tmp_path, "C7").returncode == 0


@pytest.fixture(scope="module", autouse=True)
def _real_tree_is_never_modified() -> object:
    before = _tree_digest(SRC)
    yield None
    assert _tree_digest(SRC) == before


def test_copies_stay_valid_utf8_after_edits(tmp_path: Path) -> None:
    """Regression for IG-3 on Windows: edited copies must remain UTF-8.

    The package docstrings contain non-ASCII text (e.g. the section sign). Writing
    them back in the OS code page produced invalid UTF-8 that import-linter could
    not read.
    """
    src_root = _copy_tree(tmp_path)
    edited = src_root / "qeq" / "data" / "__init__.py"
    original = edited.read_bytes()
    assert any(b > 0x7F for b in original), "fixture needs a non-ASCII docstring"
    _add_import(src_root, "data/__init__.py", "qeq.core")
    _add_import(src_root, "data/__init__.py", "qeq.assets")
    edited.read_bytes().decode("utf-8")  # raises if not UTF-8
    assert edited.read_bytes().startswith(original)


def test_source_tree_untouched(tmp_path: Path) -> None:
    before = _tree_digest(SRC)
    src_root = _copy_tree(tmp_path)
    _add_import(src_root, "core/__init__.py", "qeq.quant")
    assert _lint(tmp_path, "C1").returncode == 1
    assert _tree_digest(SRC) == before


# ---------------------------------------------------------------- C10 and the root package
# C10: neither the root package qeq (src/qeq/__init__.py) nor any of the 15 packages may
# import the composition root qeq.bootstrap (owner decision P1-D17).


def _without_incidental_root_import(src_root: Path) -> None:
    """Remove qeq.cli.main's import of the root package from the copy.

    Without this, a root -> bootstrap import is also caught indirectly
    (qeq.cli.main -> qeq -> qeq.bootstrap). The regression must prove that the root
    package itself is covered, not that an unrelated import chain happens to exist.
    """
    main = src_root / "qeq" / "cli" / "main.py"
    text = main.read_text(encoding="utf-8")
    assert "\nimport qeq\n" in text
    text = text.replace("\nimport qeq\n", "\n").replace("qeq.__version__", '"0.0.0"')
    main.write_text(text, encoding="utf-8", newline="")


def test_root_package_importing_bootstrap_is_rejected(tmp_path: Path) -> None:
    src_root = _copy_tree(tmp_path)
    _without_incidental_root_import(src_root)
    assert _lint(tmp_path).returncode == 0  # the edited copy is clean by itself
    _add_import(src_root, "__init__.py", "qeq.bootstrap")
    result = _lint(tmp_path)  # every contract
    assert result.returncode == 1, result.stdout + result.stderr
    assert "qeq -> qeq.bootstrap" in result.stdout
    root_only = _lint(tmp_path, "C10-root")
    assert root_only.returncode == 1, root_only.stdout
    assert "1 broken" in root_only.stdout


def test_root_package_contract_holds_on_the_real_tree(tmp_path: Path) -> None:
    _copy_tree(tmp_path)
    result = _lint(tmp_path, "C10-root")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "1 kept, 0 broken" in result.stdout


def test_bootstrap_itself_may_import_packages(tmp_path: Path) -> None:
    # The root-package contract must not reach qeq.bootstrap (a self-import false
    # positive): the composition root importing any package stays allowed.
    src_root = _copy_tree(tmp_path)
    bootstrap = src_root / "qeq" / "bootstrap.py"
    text = bootstrap.read_text(encoding="utf-8") + "\nimport qeq.quant  # allowed\n"
    bootstrap.write_text(text, encoding="utf-8", newline="")
    result = _lint(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
