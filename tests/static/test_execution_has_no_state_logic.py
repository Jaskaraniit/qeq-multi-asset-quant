"""No order-state logic in qeq.execution in Phase 1 (P1-I13; EXEC §5.3, ADR-0016).

Order status is a projection of the execution-report journal and belongs to the OMS
(P9). This test reads every module under ``src/qeq/execution`` and reports:

* a class, function or variable whose name mentions a status, state or transition;
* a call of ``dataclasses.replace`` or ``object.__setattr__`` outside ``__post_init__``
  (that is how a record would be "moved" to a new state).
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

EXECUTION = Path(__file__).resolve().parents[2] / "src" / "qeq" / "execution"
FILES = sorted(EXECUTION.rglob("*.py"))
_STATEFUL = re.compile(r"status|state|transition|lifecycle", re.IGNORECASE)


def findings(source: str) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    tree = ast.parse(source)
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            names.append(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.append(node.id)
        elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
            names.append(node.attr)
        line = getattr(node, "lineno", 0)
        found.extend((line, f"name {name!r}") for name in names if _STATEFUL.search(name))
    for function in ast.walk(tree):
        if not isinstance(function, ast.FunctionDef) or function.name == "__post_init__":
            continue
        for node in ast.walk(function):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                target = node.func
                base = target.value.id if isinstance(target.value, ast.Name) else ""
                if (base, target.attr) in {("dataclasses", "replace"), ("object", "__setattr__")}:
                    found.append((node.lineno, f"{base}.{target.attr}"))
    return sorted(found)


def test_the_execution_package_has_the_order_records() -> None:
    assert any(p.name == "orders.py" for p in FILES)


@pytest.mark.parametrize("path", FILES, ids=[p.relative_to(EXECUTION).as_posix() for p in FILES])
def test_no_state_transition_code(path: Path) -> None:
    assert findings(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("class OrderStatus:\n    pass\n", [(1, "name 'OrderStatus'")]),
        ("def transition(o):\n    return o\n", [(1, "name 'transition'")]),
        ("def f(o):\n    o.state = 1\n", [(2, "name 'state'")]),
        (
            "import dataclasses\ndef cancel(o):\n    return dataclasses.replace(o, x=1)\n",
            [(3, "dataclasses.replace")],
        ),
        ("class R:\n    def __post_init__(self):\n        object.__setattr__(self, 'a', 1)\n", []),
        ("def f(o):\n    return o.quantity\n", []),
    ],
)
def test_the_check_reports_what_it_should(source: str, expected: list[tuple[int, str]]) -> None:
    assert findings(source) == expected
