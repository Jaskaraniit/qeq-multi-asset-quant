"""No name, label or schema of the data layer promises a total return (AC-P2-15, P2-D17)."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FILES = sorted((ROOT / "src" / "qeq" / "data").rglob("*.py"))
SCHEMAS = sorted((ROOT / "schemas").glob("qeq.data.*.json"))
WORDS = re.compile(r"total[\s_-]*return", re.IGNORECASE)


def labels(source: str) -> list[str]:
    """Names and texts that hold the words. Comments may explain what is *not* meant."""
    found = []
    for node in ast.walk(ast.parse(source)):
        for name in ("id", "attr", "name", "arg"):
            value = getattr(node, name, None)
            if isinstance(value, str) and WORDS.search(value):
                found.append(value)
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            found += WORDS.findall(node.value)
    return found


@pytest.mark.parametrize("path", FILES, ids=[p.name for p in FILES])
def test_no_module_uses_the_label(path: Path) -> None:
    assert labels(path.read_text(encoding="utf-8")) == []


def test_no_schema_uses_the_label() -> None:
    assert SCHEMAS
    assert [p.name for p in SCHEMAS if WORDS.search(p.read_text(encoding="utf-8"))] == []


@pytest.mark.parametrize(
    "planted",
    ["def total_return(): ...", "label = 'Total Return'", "TotalReturn = 1", "x.total_return"],
)
def test_a_planted_label_is_found(planted: str) -> None:
    assert labels(planted)
