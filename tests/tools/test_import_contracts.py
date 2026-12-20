"""Import contracts C1-C5 and C7 (REPOSITORY_STRUCTURE §4) are enforced by import-linter.

Each negative test copies ``src/qeq`` into a temporary directory, adds one
deliberate violation to the copy, and runs import-linter on the copy with the
repository's own contract configuration. The real source tree is never
modified (checked by ``test_source_tree_untouched``). C6 is deferred to P10 by
owner decision and has no contract or test yet.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src" / "qeq"
PYPROJECT = REPO_ROOT / "pyproject.toml"

_LINT = (
    "import sys; from importlinter.cli import lint_imports_command; "
    "sys.exit(lint_imports_command())"
)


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


def _lint(tmp_path: Path, *contracts: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(tmp_path / "src")}
    args = [sys.executable, "-c", _LINT, "--no-cache", "--no-logo"]
    for contract in contracts:
        args += ["--contract", contract]
    return subprocess.run(  # noqa: S603 - fixed interpreter and arguments
        args, cwd=tmp_path, env=env, capture_output=True, text=True, check=False
    )


def _add_import(src_root: Path, module_file: str, target: str) -> None:
    path = src_root / "qeq" / module_file
    path.write_text(path.read_text(encoding="utf-8") + f"\nimport {target}  # violation\n")


def test_contracts_hold_on_the_real_tree(tmp_path: Path) -> None:
    _copy_tree(tmp_path)
    result = _lint(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "7 kept, 0 broken" in result.stdout


# (contract id, file that gets the violating import, imported module)
VIOLATIONS = [
    ("C1", "core/__init__.py", "qeq.quant"),
    ("C2", "quant/__init__.py", "qeq.data"),
    ("C3", "risk/__init__.py", "qeq.infra"),
    ("C4-api", "api/__init__.py", "qeq.quant"),
    ("C4-cli", "cli/__init__.py", "qeq.infra"),
    ("C5", "backtest/__init__.py", "qeq.execution.live"),
    ("C5", "backtest/__init__.py", "qeq.execution.paper"),
    ("C7", "assets/__init__.py", "qeq.portfolio"),
    ("C7", "cli/__init__.py", "qeq.api"),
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


def test_source_tree_untouched(tmp_path: Path) -> None:
    before = _tree_digest(SRC)
    src_root = _copy_tree(tmp_path)
    _add_import(src_root, "core/__init__.py", "qeq.quant")
    assert _lint(tmp_path, "C1").returncode == 1
    assert _tree_digest(SRC) == before
