"""No asset-class names in kernel logic (P1-I10; AC-P1-12, ADR-0017).

Kernel modules (``qeq.core`` and the asset-agnostic ``qeq.assets.base`` and
``qeq.assets.instrument``) must not branch on a specific asset class. This test reads
their syntax trees and reports every reference to an ``AssetClass`` member and every
string literal equal to an asset-class value. Excluded, as the task breakdown allows:
``qeq/core/enums.py`` (where the members are defined) and docstrings. Module
registries (P1-I11 onward) will be listed here when they exist.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from qeq.core.enums import AssetClass

SRC = Path(__file__).resolve().parents[2] / "src" / "qeq"
KERNEL = sorted(
    [p for p in (SRC / "core").glob("*.py") if p.name != "enums.py"]
    + [SRC / "assets" / "base.py", SRC / "assets" / "instrument.py"]
)
VALUES = {member.value for member in AssetClass}
NAMES = {member.name for member in AssetClass}


def _docstrings(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                ids.add(id(body[0].value))
    return ids


def findings(source: str) -> list[tuple[int, str]]:
    tree = ast.parse(source)
    docs = _docstrings(tree)
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
            if node.value.lower() in VALUES:
                found.append((node.lineno, f"literal {node.value!r}"))
        elif (
            isinstance(node, ast.Attribute)
            and node.attr in NAMES
            and isinstance(node.value, ast.Name)
            and node.value.id == "AssetClass"
        ):
            found.append((node.lineno, f"AssetClass.{node.attr}"))
    return found


def test_the_kernel_covers_core_and_the_asset_agnostic_modules() -> None:
    names = {p.relative_to(SRC).as_posix() for p in KERNEL}
    assert {"core/money.py", "core/quantity.py", "assets/base.py", "assets/instrument.py"} <= names
    assert "core/enums.py" not in names


@pytest.mark.parametrize("path", KERNEL, ids=[p.relative_to(SRC).as_posix() for p in KERNEL])
def test_no_asset_class_names_in_kernel_logic(path: Path) -> None:
    assert findings(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("def f(c):\n    return c == AssetClass.EQUITY\n", [(2, "AssetClass.EQUITY")]),
        ("def f(c):\n    return c == 'future'\n", [(2, "literal 'future'")]),
        ("X = {'FX': 1}\n", [(1, "literal 'FX'")]),
        ('"""Equity docstring mentions equity."""\nX = 1\n', []),
        ("X = 'futures'\n", []),
        ("X = other.EQUITY\n", []),
    ],
)
def test_the_check_reports_what_it_should(source: str, expected: list[tuple[int, str]]) -> None:
    assert findings(source) == expected
