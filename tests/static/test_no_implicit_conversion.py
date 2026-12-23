"""Bar readers and the adjustment never convert a currency (P2-I15; AC-P2-17, P2-D21)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parents[2] / "src" / "qeq" / "data"
#: The only package of the data layer that knows how to convert.
CONVERTER = DATA / "fx"
FILES = sorted(p for p in DATA.rglob("*.py") if CONVERTER not in p.parents)
NAMES = frozenset({"convert", "inverted", "invert", "cross", "FxRate", "FxReader", "Fixing"})

#: The ports name what a reader of fixings returns, and a snapshot opens that reader.
NAMED = {("ports.py", "Fixing"), ("snapshot.py", "FxReader")}


def conversions(source: str) -> list[str]:
    """Every use of a conversion, or import of what converts."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Attribute) and node.attr in NAMES:
            found.append(node.attr)
        elif isinstance(node, ast.Name) and node.id in NAMES:
            found.append(node.id)
        elif isinstance(node, ast.ImportFrom):
            found += [a.name for a in node.names if a.name in NAMES]
    return found


@pytest.mark.parametrize("path", FILES, ids=[p.relative_to(DATA).as_posix() for p in FILES])
def test_no_module_converts(path: Path) -> None:
    found = conversions(path.read_text(encoding="utf-8"))
    assert [f for f in found if (path.name, f) not in NAMED] == []


@pytest.mark.parametrize(
    "planted",
    [
        "price = rate.convert(money, rounding=r)",
        "from qeq.data.fx.reader import convert",
        "fixing = FxReader(facts, store, 'fx').fixing('USD', 'INR')",
    ],
)
def test_a_planted_conversion_is_found(planted: str) -> None:
    assert conversions(planted)
