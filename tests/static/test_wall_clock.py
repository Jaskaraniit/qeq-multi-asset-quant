"""Static gate WALL-CLOCK (AC-P1-07): only qeq.core.time.SystemClock reads the wall clock.

The real tree must pass. Each negative case copies ``src/qeq`` to a temporary
directory, adds one forbidden wall-clock read somewhere other than ``SystemClock``,
and checks that the gate names that file and line. The real tree is never changed.
"""

from __future__ import annotations

import hashlib
import shutil
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

import check_static
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_QEQ = REPO_ROOT / "src" / "qeq"


def _tree_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


@pytest.fixture(autouse=True, scope="module")
def _real_tree_is_unchanged() -> Iterator[None]:
    before = _tree_digest(SRC_QEQ)
    yield
    assert _tree_digest(SRC_QEQ) == before


def test_the_real_tree_passes() -> None:
    problems, files = check_static.check_wall_clock(SRC_QEQ)
    assert problems == []
    assert files >= 30


def test_the_gate_passes_through_its_command_line(capsys: pytest.CaptureFixture[str]) -> None:
    assert check_static.main(["--root", str(SRC_QEQ)]) == 0
    assert capsys.readouterr().out.startswith("0 problem(s) in ")


def test_system_clock_is_the_allowed_location() -> None:
    text = (SRC_QEQ / "core" / "time.py").read_text(encoding="utf-8")
    assert "return utc_instant(datetime.now(UTC))" in text
    assert (PurePosixPath("qeq/core/time.py"), "SystemClock") == check_static.ALLOWED


def _copy(tmp_path: Path) -> Path:
    root = tmp_path / "qeq"
    shutil.copytree(SRC_QEQ, root, ignore=shutil.ignore_patterns("__pycache__"))
    return root


def _append(path: Path, code: str) -> int:
    """Append ``code`` and return the 1-based line of its first line."""
    text = path.read_text(encoding="utf-8")
    if not text.endswith("\n"):
        text += "\n"
    first_line = text.count("\n") + 1
    path.write_text(text + code, encoding="utf-8", newline="")
    return first_line


# (file under qeq/, appended code, offset of the flagged line within it, expected name)
INJECTIONS = [
    pytest.param(
        "core/calendar.py",
        "def _leak() -> object:\n    return datetime.now()\n",
        1,
        "datetime.datetime.now",
        id="datetime.now-in-core.calendar",
    ),
    pytest.param(
        "core/time.py",
        "_LOADED_AT = datetime.now(UTC)\n",
        0,
        "datetime.datetime.now",
        id="import-time-read-in-time.py-outside-SystemClock",
    ),
    pytest.param(
        "core/time.py",
        "class _Clock:\n    def now(self) -> object:\n        return date.today()\n",
        2,
        "datetime.date.today",
        id="date.today-in-another-clock-class",
    ),
    pytest.param(
        "core/ports.py",
        "import datetime as _d\n\nTODAY = _d.date.today()\n",
        2,
        "datetime.date.today",
        id="aliased-module-date.today-in-core.ports",
    ),
    pytest.param(
        "infra/config.py",
        "import time as _t\n\n\ndef _stamp() -> int:\n    return _t.time_ns()\n",
        4,
        "time.time_ns",
        id="time.time_ns-in-infra.config",
    ),
    pytest.param(
        "infra/logging.py",
        "import time\n\n\ndef _stamp() -> float:\n    return time.time()\n",
        4,
        "time.time",
        id="time.time-in-infra.logging",
    ),
    pytest.param(
        "cli/main.py",
        "from time import time as _now\n",
        0,
        "time.time",
        id="from-time-import-time-in-cli.main",
    ),
    pytest.param(
        "bootstrap.py",
        "import datetime\n\n_utcnow = getattr(datetime.datetime, 'utcnow')\n",
        2,
        "datetime.datetime.utcnow",
        id="getattr-utcnow-in-bootstrap",
    ),
    pytest.param(
        "infra/__init__.py",
        "from dataclasses import field\nfrom datetime import datetime as _DT\n\n"
        "_F = field(default_factory=_DT.today)\n",
        3,
        "datetime.datetime.today",
        id="reference-not-call-in-default-factory",
    ),
    pytest.param(
        "core/calendar.py",
        "class SystemClock:\n    def now(self) -> object:\n        return datetime.now()\n",
        2,
        "datetime.datetime.now",
        id="a-SystemClock-in-another-module-is-not-allowed",
    ),
]


@pytest.mark.parametrize(("relative", "code", "offset", "name"), INJECTIONS)
def test_a_forbidden_read_is_detected(
    tmp_path: Path, relative: str, code: str, offset: int, name: str
) -> None:
    root = _copy(tmp_path)
    assert check_static.check_wall_clock(root)[0] == [], "the copy starts clean"
    first = _append(root / relative, code)

    problems, _ = check_static.check_wall_clock(root)

    assert [(p.path, p.line, p.rule) for p in problems] == [
        (f"qeq/{relative}", first + offset, "WALL-CLOCK")
    ]
    assert name in problems[0].message
    assert check_static.main(["--root", str(root)]) == 1


def test_every_negative_case_is_detected_together(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _copy(tmp_path)
    for param in INJECTIONS:
        relative, code, _, _ = param.values
        assert isinstance(relative, str)
        assert isinstance(code, str)
        _append(root / relative, "\n" + code)
    assert check_static.main(["--root", str(root)]) == 1
    output = capsys.readouterr().out
    assert output.splitlines()[-1].startswith(f"{len(INJECTIONS)} problem(s) in ")


_SYSTEM_CLOCK_LINE = "        return utc_instant(datetime.now(UTC))\n"


def _insert_after_system_clock_read(root: Path, code: str) -> int:
    """Insert ``code`` after the read in ``SystemClock.now``; return its first line."""
    time_py = root / "core" / "time.py"
    text = time_py.read_text(encoding="utf-8")
    assert text.count(_SYSTEM_CLOCK_LINE) == 1
    before = text[: text.index(_SYSTEM_CLOCK_LINE) + len(_SYSTEM_CLOCK_LINE)]
    time_py.write_text(text.replace(_SYSTEM_CLOCK_LINE, _SYSTEM_CLOCK_LINE + code), "utf-8")
    return before.count("\n") + 1


def test_direct_reads_in_system_clock_methods_stay_allowed(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    _insert_after_system_clock_read(
        root,
        "\n    def today(self) -> object:\n        return date.today()\n"
        "\n    async def anow(self) -> object:\n        return datetime.now(UTC)\n"
        "\n    def several(self) -> object:\n"
        "        return [datetime.now(UTC) for _ in range(2)]\n",
    )
    assert check_static.check_wall_clock(root)[0] == []


# Code placed inside SystemClock (after ``now``) that must NOT inherit the exemption;
# the offset is the flagged line relative to the first inserted line.
NESTED_IN_SYSTEM_CLOCK = [
    pytest.param(
        "\n    class _Nested:\n        value = datetime.utcnow\n",
        2,
        "datetime.datetime.utcnow",
        id="nested-class-attribute",
    ),
    pytest.param(
        "\n    class _Nested:\n        def now(self) -> object:\n"
        "            return datetime.now(UTC)\n",
        3,
        "datetime.datetime.now",
        id="method-of-a-nested-class",
    ),
    pytest.param(
        "\n    def later(self) -> object:\n        def inner() -> object:\n"
        "            return datetime.now(UTC)\n\n        return inner\n",
        3,
        "datetime.datetime.now",
        id="nested-function-in-a-method",
    ),
    pytest.param(
        "\n    def later(self) -> object:\n        return lambda: date.today()\n",
        2,
        "datetime.date.today",
        id="lambda-in-a-method",
    ),
    pytest.param(
        "\n    _read = datetime.now\n",
        1,
        "datetime.datetime.now",
        id="class-body-reference",
    ),
    pytest.param(
        "\n    def at(self, when: object = datetime.now(UTC)) -> object:\n        return when\n",
        1,
        "datetime.datetime.now",
        id="default-argument-evaluated-at-import",
    ),
    pytest.param(
        "\n    @staticmethod\n    def _alias() -> object:\n        import time as _t\n\n"
        "        def stamp() -> float:\n            return _t.time()\n\n        return stamp\n",
        6,
        "time.time",
        id="aliased-import-in-a-nested-function",
    ),
    pytest.param(
        "\n    class _Nested:\n        f = getattr(datetime, 'utcnow')\n",
        2,
        "getattr datetime.datetime.utcnow",
        id="getattr-in-a-nested-class",
    ),
]


@pytest.mark.parametrize(("code", "offset", "name"), NESTED_IN_SYSTEM_CLOCK)
def test_nested_scopes_inside_system_clock_are_rejected(
    tmp_path: Path, code: str, offset: int, name: str
) -> None:
    root = _copy(tmp_path)
    first = _insert_after_system_clock_read(root, code)

    problems, _ = check_static.check_wall_clock(root)

    assert [(p.path, p.line, p.rule) for p in problems] == [
        ("qeq/core/time.py", first + offset, "WALL-CLOCK")
    ]
    assert name in problems[0].message
    assert check_static.main(["--root", str(root)]) == 1
