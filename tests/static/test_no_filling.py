"""No code of the data layer fills, interpolates or replaces a missing value (AC-P2-14)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[2] / "src" / "qeq"
FILES = sorted([*(SOURCE / "data").rglob("*.py"), *(SOURCE / "infra").rglob("*.py")])
FILLING = frozenset(
    {
        "ffill",
        "bfill",
        "pad",
        "fillna",
        "fill_null",
        "fill_null_forward",
        "fill_null_backward",
        "interpolate",
        "interp",
        "nan_to_num",
        "coalesce",
        "replace_with_mask",
    }
)


def filling(source: str) -> list[tuple[int, str]]:
    """Every use of a name from :data:`FILLING` as a function or method."""
    found = []
    for node in ast.walk(ast.parse(source)):
        name = node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", None)
        if name in FILLING and isinstance(node, ast.Attribute | ast.Name):
            found.append((node.lineno, str(name)))
        if isinstance(node, ast.ImportFrom):
            found += [(node.lineno, a.name) for a in node.names if a.name in FILLING]
    return found


@pytest.mark.parametrize("path", FILES, ids=[p.relative_to(SOURCE).as_posix() for p in FILES])
def test_no_module_fills_a_gap(path: Path) -> None:
    assert filling(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    "planted",
    [
        "import numpy as np\nx = np.nan_to_num(prices)\n",
        "x = table['close'].fill_null(0)\n",
        "from pyarrow.compute import coalesce\n",
        "x = frame.ffill()\n",
        "import numpy as np\nx = np.interp(days, known, prices)\n",
    ],
)
def test_a_planted_violation_is_found(planted: str) -> None:
    assert filling(planted)
