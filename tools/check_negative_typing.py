"""Negative typing check (P1-I07): code in ``tests/typing/`` must fail to type-check.

Each ``*.py`` file marks the lines where ``mypy --strict`` (project configuration) must
report an error with ``# expect[<code>]`` or ``# expect[<code>, <code>]``. The check
fails if an expected error is missing (a confusion the types should prevent became
legal), if mypy reports an unmarked error (a mistake in the file), if a file has no
expectation, or if mypy crashes.

Usage::

    python tools/check_negative_typing.py [--dir tests/typing] [--config pyproject.toml]

Exit status: 0 = every expectation met exactly, 1 = a mismatch, 2 = usage error.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

DEFAULT_DIR = Path("tests/typing")
DEFAULT_CONFIG = Path("pyproject.toml")
_EXPECT = re.compile(r"#\s*expect\[([a-z0-9_,\s-]+)\]")
_ERROR = re.compile(r"^(?P<path>.+?):(?P<line>\d+): error: .*\[(?P<code>[a-z0-9-]+)\]$")


def expectations(path: Path) -> set[tuple[int, str]]:
    """The ``(line, error code)`` pairs a file marks with ``# expect[...]``."""
    expected: set[tuple[int, str]] = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        match = _EXPECT.search(line)
        if match:
            for code in match.group(1).split(","):
                expected.add((number, code.strip()))
    return expected


def mypy_errors(path: Path, config: Path) -> tuple[set[tuple[int, str]], list[str]]:
    """Run mypy on ``path``; return its ``(line, code)`` errors and any unparsed output.

    mypy runs in a subprocess with UTF-8 output. ``PYTHONWARNDEFAULTENCODING`` is not
    passed on: mypy's own code opens files without an explicit encoding, which that
    setting would report, and that is not a property of the code under test.
    """
    env = {k: v for k, v in os.environ.items() if k != "PYTHONWARNDEFAULTENCODING"}
    env["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run(  # noqa: S603 - fixed arguments, current interpreter
        [
            sys.executable,
            "-m",
            "mypy",
            "--config-file",
            str(config),
            "--cache-dir",
            os.devnull,
            "--no-error-summary",
            str(path),
        ],
        capture_output=True,
        encoding="utf-8",
        env=env,
        check=False,
        timeout=600,
    )
    stdout, stderr, status = result.stdout, result.stderr, result.returncode
    found: set[tuple[int, str]] = set()
    other: list[str] = []
    for line in stdout.splitlines():
        match = _ERROR.match(line)
        if match:
            found.add((int(match.group("line")), match.group("code")))
        elif ": note: " not in line and line.strip():
            other.append(line)
    if status not in (0, 1) or stderr.strip():
        other.append(f"mypy exited with status {status}: {stderr.strip()}")
    return found, other


def check(directory: Path, config: Path) -> tuple[list[str], int, int]:
    """Check every file; return (problems, files checked, expectations met)."""
    problems: list[str] = []
    files = sorted(directory.glob("*.py"))
    met = 0
    for path in files:
        name = path.as_posix()
        expected = expectations(path)
        if not expected:
            problems.append(f"{name}: no '# expect[...]' marker; a negative typing file needs one")
            continue
        found, other = mypy_errors(path, config)
        problems.extend(f"{name}: unparsed mypy output: {line}" for line in other)
        for line, code in sorted(expected - found):
            problems.append(f"{name}:{line}: expected mypy error [{code}] was not reported")
        for line, code in sorted(found - expected):
            problems.append(f"{name}:{line}: unexpected mypy error [{code}]")
        met += len(expected & found)
    return problems, len(files), met


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args(argv)
    directory: Path = args.dir
    config: Path = args.config
    if not directory.is_dir() or not config.is_file():
        print(
            f"error: need a directory ({directory}) and a config file ({config})", file=sys.stderr
        )
        return 2
    problems, files, met = check(directory, config)
    for problem in problems:
        print(problem)
    if files == 0:
        print(f"error: no negative typing files in {directory}", file=sys.stderr)
        return 2
    print(f"{len(problems)} problem(s); {files} file(s), {met} expected error(s) reported")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
