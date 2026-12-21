"""Unit tests for tools/check_static.py (rule WALL-CLOCK, P1-I05)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import check_static as cs
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _problems(tmp_path: Path, code: str, relative: str = "qeq/somewhere.py") -> list[str]:
    root = tmp_path / "qeq"
    path = tmp_path / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(code, encoding="utf-8")
    problems, _ = cs.check_wall_clock(root)
    return [f"{p.line}:{p.rule}:{p.message.split(' reads')[0]}" for p in problems]


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("import datetime\nx = datetime.datetime.now()\n", ["2:WALL-CLOCK:datetime.datetime.now"]),
        (
            "import datetime as d\nx = d.datetime.utcnow()\n",
            ["2:WALL-CLOCK:datetime.datetime.utcnow"],
        ),
        ("import datetime\nx = datetime.date.today()\n", ["2:WALL-CLOCK:datetime.date.today"]),
        (
            "from datetime import datetime\nx = datetime.today()\n",
            ["2:WALL-CLOCK:datetime.datetime.today"],
        ),
        ("from datetime import date as D\nx = D.today()\n", ["2:WALL-CLOCK:datetime.date.today"]),
        ("import time\nx = time.time()\n", ["2:WALL-CLOCK:time.time"]),
        ("import time as t\nx = t.time_ns()\n", ["2:WALL-CLOCK:time.time_ns"]),
        (
            "from time import time_ns as ns\nx = ns()\n",
            ["1:WALL-CLOCK:importing time.time_ns", "2:WALL-CLOCK:time.time_ns (as 'ns')"],
        ),
        ("from time import *\n", ["1:WALL-CLOCK:'from time import *'"]),
        ("from datetime import *\n", ["1:WALL-CLOCK:'from datetime import *'"]),
        (
            "import datetime\nf = getattr(datetime.date, 'today')\n",
            ["2:WALL-CLOCK:getattr datetime.date.today"],
        ),
        ("import time\nf = time.time\n", ["2:WALL-CLOCK:time.time"]),
        (
            "def f():\n    import time\n    return time.time()\n",
            ["3:WALL-CLOCK:time.time"],
        ),
    ],
)
def test_forbidden_forms_are_reported(tmp_path: Path, code: str, expected: list[str]) -> None:
    assert _problems(tmp_path, code) == expected


@pytest.mark.parametrize(
    "code",
    [
        "from datetime import UTC, date, datetime, timedelta\n"
        "x = datetime(2026, 1, 1, tzinfo=UTC)\ny = date.fromisoformat('2026-01-01')\n"
        "z = datetime.fromtimestamp(0, UTC)\n",
        "import time\nx = time.monotonic()\ny = time.perf_counter()\nz = time.sleep\n",
        "def f(clock):\n    return clock.now()\n",
        "class C:\n    def now(self):\n        return self.today\n",
        "now = 1\ntoday = now\ntime = 2\n",
        "from .time import SystemClock\nfrom . import time\nx = time.time\n",
        "import os.path\nx = os.path.join('a', 'b')\n",
        "import datetime\nf = getattr(datetime.date, name)\ng = getattr(datetime)\n",
        "import collections\nx = collections.Counter()\n",
        "import time\ntime_value = 3\nclass T:\n    time = time_value\n",
    ],
)
def test_allowed_code_is_not_reported(tmp_path: Path, code: str) -> None:
    assert _problems(tmp_path, code) == []


def test_only_system_clock_in_core_time_is_allowed(tmp_path: Path) -> None:
    code = (
        "from datetime import UTC, datetime\n\n"
        "class SystemClock:\n    def now(self):\n        return datetime.now(UTC)\n\n"
        "class FixedClock:\n    def now(self):\n        return datetime.now(UTC)\n"
    )
    assert _problems(tmp_path, code, "qeq/core/time.py") == ["9:WALL-CLOCK:datetime.datetime.now"]
    other = tmp_path / "other"
    other.mkdir()
    assert _problems(other, code, "qeq/core/clock.py") == [
        "5:WALL-CLOCK:datetime.datetime.now",
        "9:WALL-CLOCK:datetime.datetime.now",
    ]


def test_syntax_errors_are_reported(tmp_path: Path) -> None:
    assert _problems(tmp_path, "def broken(:\n") == ["1:SYNTAX:invalid syntax"]


def test_problems_print_with_location(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = tmp_path / "qeq"
    (root / "core").mkdir(parents=True)
    (root / "core" / "x.py").write_text("import time\n\nT = time.time()\n", encoding="utf-8")
    (root / "__pycache__").mkdir()
    (root / "__pycache__" / "ignored.py").write_text("import time\ntime.time()\n", encoding="utf-8")
    assert cs.main(["--root", str(root)]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[0] == (
        "qeq/core/x.py:3:5: WALL-CLOCK time.time reads the wall clock; "
        "only SystemClock may (inject a Clock)"
    )
    assert (
        out[1]
        == "1 problem(s) in 1 file(s); rules: WALL-CLOCK, RANDOMNESS, UUID-GEN, FLOAT-BOUNDARY"
    )


def test_missing_root_is_a_usage_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cs.main(["--root", str(tmp_path / "missing")]) == 2
    assert "is not a directory" in capsys.readouterr().err


def test_runs_as_a_script() -> None:
    result = subprocess.run(
        [sys.executable, "tools/check_static.py"],
        capture_output=True,
        encoding="utf-8",
        cwd=REPO_ROOT,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.splitlines()[-1].startswith("0 problem(s) in ")


_SYSTEM_CLOCK = (
    "import time\nfrom datetime import UTC, date, datetime\n\n"
    "class SystemClock:\n    def now(self):\n        return datetime.now(UTC)\n"
)


@pytest.mark.parametrize(
    ("extra", "expected_line"),
    [
        ("    class Inner:\n        x = datetime.utcnow\n", 9),
        ("    class Inner:\n        def now(self):\n            return datetime.now()\n", 10),
        (
            "    def f(self):\n        def g():\n"
            "            return time.time()\n        return g\n",
            10,
        ),
        ("    def f(self):\n        return lambda: time.time_ns()\n", 9),
        ("    x = datetime.now\n", 8),
        ("    def f(self, t=date.today()):\n        return t\n", 8),
        (
            "    def f(self) -> None:\n        pass\n    @staticmethod\n    @lambda f: time.time\n"
            "    def g():\n        pass\n",
            11,
        ),
    ],
)
def test_only_direct_methods_of_system_clock_are_exempt(
    tmp_path: Path, extra: str, expected_line: int
) -> None:
    code = _SYSTEM_CLOCK + "\n" + extra
    [problem] = _problems(tmp_path, code, "qeq/core/time.py")
    assert problem.split(":")[0] == str(expected_line)


def test_exempt_method_bodies(tmp_path: Path) -> None:
    code = _SYSTEM_CLOCK + (
        "\n    async def anow(self):\n        return time.time()\n"
        "\n    def many(self):\n        return [date.today() for _ in range(2)]\n"
    )
    assert _problems(tmp_path, code, "qeq/core/time.py") == []


def test_a_system_clock_nested_in_another_class_is_not_exempt(tmp_path: Path) -> None:
    code = (
        "from datetime import datetime\n\nclass Outer:\n    class SystemClock:\n"
        "        def now(self):\n            return datetime.now()\n"
    )
    assert _problems(tmp_path, code, "qeq/core/time.py") == ["6:WALL-CLOCK:datetime.datetime.now"]


def test_a_class_decorator_or_base_is_outside_the_class(tmp_path: Path) -> None:
    code = (
        "from datetime import datetime\n\ndef deco(x):\n    return lambda c: c\n\n"
        "@deco(datetime.now())\nclass SystemClock:\n    def now(self):\n"
        "        return datetime.now()\n"
    )
    assert _problems(tmp_path, code, "qeq/core/time.py") == ["6:WALL-CLOCK:datetime.datetime.now"]
