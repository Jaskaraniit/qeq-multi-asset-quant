"""Tests for tools/check_negative_typing.py (P1-I07 negative typing gate)."""

from __future__ import annotations

import re
from pathlib import Path

import check_negative_typing as cnt
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG = REPO_ROOT / "pyproject.toml"

_HEADER = (
    "from qeq.core.ids import InstrumentId, OrderId\n\n\ndef place(o: OrderId) -> None: ...\n\n\n"
)


def _dir(tmp_path: Path, body: str) -> Path:
    directory = tmp_path / "typing"
    directory.mkdir()
    (directory / "case.py").write_text(_HEADER + body, encoding="utf-8")
    return directory


def test_the_repository_cases_pass(capsys: pytest.CaptureFixture[str]) -> None:
    assert cnt.main(["--dir", str(REPO_ROOT / "tests/typing"), "--config", str(CONFIG)]) == 0
    # Counted from the files themselves, so adding a case file does not break this test.
    files = sorted((REPO_ROOT / "tests/typing").glob("*.py"))
    marker = re.compile(r"#\s*expect\[([a-z0-9, -]+)\]\s*$")
    markers = sum(
        len(found.group(1).split(","))
        for path in files
        for line in path.read_text(encoding="utf-8").splitlines()
        if (found := marker.search(line))
    )
    assert len(files) >= 2
    assert markers >= 23
    expected = f"0 problem(s); {len(files)} file(s), {markers} expected error(s)"
    assert capsys.readouterr().out.startswith(expected)


def test_expectations_parse_one_or_several_codes(tmp_path: Path) -> None:
    path = tmp_path / "x.py"
    path.write_text(
        "a  # expect[arg-type]\nb\nc  # expect[assignment, call-arg]\n", encoding="utf-8"
    )
    assert cnt.expectations(path) == {(1, "arg-type"), (3, "assignment"), (3, "call-arg")}


def test_a_met_expectation_passes(tmp_path: Path) -> None:
    directory = _dir(
        tmp_path, "def f(i: InstrumentId) -> None:\n    place(i)  # expect[arg-type]\n"
    )
    assert cnt.check(directory, CONFIG) == ([], 1, 1)


def test_a_missing_error_fails(tmp_path: Path) -> None:
    # The marked line is correct code, so mypy reports nothing there.
    directory = _dir(tmp_path, "def f(o: OrderId) -> None:\n    place(o)  # expect[arg-type]\n")
    problems, _, met = cnt.check(directory, CONFIG)
    assert met == 0
    assert problems == [
        f"{(directory / 'case.py').as_posix()}:8: expected mypy error [arg-type] was not reported"
    ]


def test_an_unexpected_error_fails(tmp_path: Path) -> None:
    directory = _dir(
        tmp_path,
        "def f(i: InstrumentId) -> None:\n    place(i)  # expect[arg-type]\n    place(i)\n",
    )
    problems, _, _ = cnt.check(directory, CONFIG)
    assert problems == [f"{(directory / 'case.py').as_posix()}:9: unexpected mypy error [arg-type]"]


def test_a_file_without_expectations_fails(tmp_path: Path) -> None:
    directory = _dir(tmp_path, "x = 1\n")
    problems, files, _ = cnt.check(directory, CONFIG)
    assert files == 1
    assert "no '# expect[...]' marker" in problems[0]


def test_a_syntax_error_is_reported(tmp_path: Path) -> None:
    directory = _dir(tmp_path, "def broken(:  # expect[syntax]\n")
    problems, _, _ = cnt.check(directory, CONFIG)
    assert problems  # mypy's syntax error is not the expected code: reported


def test_exit_statuses(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = _dir(tmp_path, "def f(o: OrderId) -> None:\n    place(o)  # expect[arg-type]\n")
    assert cnt.main(["--dir", str(bad), "--config", str(CONFIG)]) == 1
    empty = tmp_path / "empty"
    empty.mkdir()
    assert cnt.main(["--dir", str(empty), "--config", str(CONFIG)]) == 2
    assert cnt.main(["--dir", str(tmp_path / "missing"), "--config", str(CONFIG)]) == 2
    assert "error:" in capsys.readouterr().err
