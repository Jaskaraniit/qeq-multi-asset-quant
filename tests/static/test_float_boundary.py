"""Static gate FLOAT-BOUNDARY (P1-I09; AC-P1-11; ADR-0008).

Decimal-to-float conversion has exactly one place: ``to_analytics_float``,
``to_analytics_array`` and ``decimal_column_to_float64`` in ``qeq.core.analytics``. Each negative
case copies ``src/qeq``, adds one float conversion and checks that the gate reports that file,
line and rule. The real tree is never changed.
"""

from __future__ import annotations

import ast
import shutil
from pathlib import Path, PurePosixPath

import check_static
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_QEQ = REPO_ROOT / "src" / "qeq"


def _copy(tmp_path: Path) -> Path:
    root = tmp_path / "qeq"
    shutil.copytree(SRC_QEQ, root, ignore=shutil.ignore_patterns("__pycache__"))
    return root


def _append(path: Path, code: str) -> int:
    text = path.read_text(encoding="utf-8")
    if not text.endswith("\n"):
        text += "\n"
    first_line = text.count("\n") + 1
    path.write_text(text + code, encoding="utf-8", newline="")
    return first_line


def test_the_analytics_functions_are_the_allowed_location() -> None:
    assert (
        PurePosixPath("qeq/core/analytics.py"),
        frozenset({"to_analytics_float", "to_analytics_array", "decimal_column_to_float64"}),
    ) == check_static.ALLOWED_FLOAT


def test_the_real_tree_converts_to_float_only_at_the_boundary() -> None:
    # Independently of the checker: walk every file and list float(...) calls.
    calls: list[tuple[str, str]] = []
    for path in sorted(SRC_QEQ.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function in ast.walk(tree):
            if isinstance(function, ast.FunctionDef):
                for node in ast.walk(function):
                    if (
                        isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Name)
                        and node.func.id == "float"
                    ):
                        calls.append((path.relative_to(SRC_QEQ).as_posix(), function.name))
    assert calls == [("core/analytics.py", "to_analytics_float")]
    problems, _ = check_static.check_tree(SRC_QEQ)
    assert problems == []


# (file, appended code, [(line offset, what)])
CASES = [
    pytest.param("core/money.py", "_X = float('1.5')\n", [(0, "float(...)")], id="float-call"),
    pytest.param(
        "core/quantity.py",
        "def _f(x: object) -> list[float]:\n    return list(map(float, [x]))\n",
        [(1, "float passed as a converter")],
        id="map-float",
    ),
    pytest.param(
        "core/money.py",
        "import numpy as np\n\n_Y = np.float64(3)\n",
        [(2, "numpy.float64(...)")],
        id="numpy-float64",
    ),
    pytest.param(
        "core/money.py",
        "from numpy import double as _d\n\n_Y = _d(3)\n",
        [(2, "numpy.double(...)")],
        id="numpy-double-alias",
    ),
    pytest.param(
        "core/serialization.py",
        "import numpy\n\n_Z = numpy.asarray([1], dtype='float64')\n",
        [(2, "dtype=<float type>")],
        id="dtype-string",
    ),
    pytest.param(
        "core/serialization.py",
        "import numpy\n\n_Z = numpy.zeros(3, dtype=float)\n",
        [(2, "dtype=<float type>")],
        id="dtype-builtin",
    ),
    pytest.param(
        "core/time.py",
        "import numpy as np\n\n_A = np.arange(3).astype(np.float32)\n",
        [(2, ".astype(<float type>)")],
        id="astype",
    ),
    pytest.param(
        "core/time.py",
        "import numpy as np\n\n_A = np.arange(3).astype('f8')\n",
        [(2, ".astype(<float type>)")],
        id="astype-f8",
    ),
    pytest.param(
        "core/money.py",
        "from decimal import Decimal as _D\n\n_B = _D(1).__float__()\n",
        [(2, ".__float__()")],
        id="dunder-float",
    ),
    pytest.param(
        "core/analytics.py",
        "def to_other(x: object) -> float:\n    return float(str(x))\n",
        [(1, "float(...)")],
        id="another-function-in-analytics",
    ),
    pytest.param(
        "data/facts.py",
        "import pyarrow as pa\n\n_A = pa.array([1]).cast(pa.float64())\n",
        [(2, "pyarrow.float64()")],
        id="arrow-cast",
    ),
    pytest.param(
        "data/facts.py",
        "import pyarrow as pa\n\n_A = pa.array([1]).cast('double')\n",
        [(2, ".cast(<float type>)")],
        id="arrow-cast-text",
    ),
    pytest.param(
        "data/facts.py",
        "import pyarrow.compute as pc\n\n_A = pc.cast([1], target_type='float32')\n",
        [(2, "target_type=<float type>")],
        id="arrow-target-type",
    ),
    pytest.param(
        "data/facts.py",
        "from pyarrow import float32 as f\n\n_A = f()\n",
        [(2, "pyarrow.float32()")],
        id="arrow-type-alias",
    ),
    pytest.param(
        "core/analytics.py",
        "_C = float(1)\n",
        [(0, "float(...)")],
        id="analytics-module-level",
    ),
]


@pytest.mark.parametrize(("relative", "code", "expected"), CASES)
def test_float_conversions_are_reported(
    tmp_path: Path, relative: str, code: str, expected: list[tuple[int, str]]
) -> None:
    root = _copy(tmp_path)
    first = _append(root / relative, code)
    problems, _ = check_static.check_tree(root)
    found = [(p.path, p.line, p.rule) for p in problems if p.rule == "FLOAT-BOUNDARY"]
    assert found == [
        (f"qeq/{relative}", first + offset, "FLOAT-BOUNDARY") for offset, _ in expected
    ]
    for problem, (_, what) in zip(
        [p for p in problems if p.rule == "FLOAT-BOUNDARY"], expected, strict=True
    ):
        assert what in problem.message


def test_nested_functions_inside_the_boundary_are_not_exempt(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    path = root / "core" / "analytics.py"
    text = path.read_text(encoding="utf-8")
    marker = "    result = float(candidate)\n"
    assert marker in text
    patched = text.replace(marker, marker + "    _inner = lambda: float(1)  # noqa: E731\n", 1)
    path.write_text(patched, encoding="utf-8", newline="")
    problems, _ = check_static.check_tree(root)
    assert [(p.rule, p.message.split(" ")[0]) for p in problems] == [
        ("FLOAT-BOUNDARY", "float(...)")
    ]


@pytest.mark.parametrize(
    "code",
    [
        "def _g(x: object) -> bool:\n    return isinstance(x, float)\n",
        "def _h(x: float) -> float:\n    return x\n",
        "import numpy as np\n\n_K = np.zeros(2, dtype=np.int64)\n",
        "import numpy as np\n\n_L = np.dtype(np.float64)\n",
    ],
    ids=["isinstance", "annotation", "int-dtype", "dtype-object"],
)
def test_non_conversions_are_not_reported(tmp_path: Path, code: str) -> None:
    root = _copy(tmp_path)
    _append(root / "core" / "money.py", code)
    problems, _ = check_static.check_tree(root)
    assert problems == []
