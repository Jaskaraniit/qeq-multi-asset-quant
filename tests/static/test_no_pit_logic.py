"""No point-in-time logic in the generic data records (P1-I12).

``available_at`` is data. No code in ``qeq.data.model`` may compare it with anything
(``<``, ``<=``, ``>``, ``>=``, ``==``, ``!=``, ``in``): deciding what a view may see is
the views' job (P2, P5). Presence checks (``is None`` / ``is not None``) are allowed,
because the record must know whether the value is there (DATA §5.2.1).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

MODEL = Path(__file__).resolve().parents[2] / "src" / "qeq" / "data" / "model"
FILES = sorted(MODEL.glob("*.py"))
_ORDERING = (ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq, ast.In, ast.NotIn)


def _mentions_available_at(node: ast.AST) -> bool:
    for child in ast.walk(node):
        if isinstance(child, ast.Attribute) and child.attr == "available_at":
            return True
        if isinstance(child, ast.Name) and child.id == "available_at":
            return True
    return False


def comparisons(source: str) -> list[int]:
    found: list[int] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Compare) and any(isinstance(op, _ORDERING) for op in node.ops):
            if any(_mentions_available_at(part) for part in (node.left, *node.comparators)):
                found.append(node.lineno)
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"min", "max", "sorted"}
            and any(_mentions_available_at(arg) for arg in node.args)
        ):
            found.append(node.lineno)
    return found


def test_the_model_package_has_the_record_modules() -> None:
    assert {p.name for p in FILES} >= {"market.py", "corporate_actions.py", "_common.py"}


@pytest.mark.parametrize("path", FILES, ids=[p.name for p in FILES])
def test_no_code_compares_available_at(path: Path) -> None:
    assert comparisons(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("def f(r, t):\n    return r.available_at <= t\n", [2]),
        ("def f(r, t):\n    return t > r.available_at\n", [2]),
        ("def f(available_at, e):\n    return available_at == e\n", [2]),
        ("def f(rs):\n    return max(r.available_at for r in rs)\n", [2]),
        ("def f(r):\n    return r.available_at is None\n", []),
        ("def f(r):\n    return r.event_time < r.other\n", []),
    ],
)
def test_the_check_reports_what_it_should(source: str, expected: list[int]) -> None:
    assert comparisons(source) == expected
