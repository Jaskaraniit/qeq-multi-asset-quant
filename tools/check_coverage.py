"""QEQ coverage gate (P1-I03, P2-I03): per-module floors from the acceptance criteria.

Reads the floors from the tables in §4 of ``docs/phase1/PHASE1_ACCEPTANCE_CRITERIA.md``
and ``docs/phase2/PHASE2_ACCEPTANCE_CRITERIA.md`` (the single source of truth) and a
coverage.py JSON report, and checks every measured file against the row that names it:

* ```qeq.core.money``` names ``src/qeq/core/money.py`` or the package ``src/qeq/core/money/``;
* ```qeq.assets.*``` names every file under ``src/qeq/assets/``;
* ```tools/``` names every file under ``tools/``.

If rows of both phases name a file, the first in that order applies. Each file must meet
both its line and its branch floor (a file with no branches has 100 % branch coverage). A
file in no row is reported with "no floor" and never fails. A row whose modules do not
exist yet is skipped; it applies automatically once they do.

Usage::

    python tools/check_coverage.py --report reports/coverage.json

Exit status: 0 = every floor met, 1 = a floor missed, 2 = usage or input error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

CRITERIA = (
    Path("docs/phase1/PHASE1_ACCEPTANCE_CRITERIA.md"),
    Path("docs/phase2/PHASE2_ACCEPTANCE_CRITERIA.md"),
)


@dataclass(frozen=True)
class Floor:
    pattern: str  # as written in the table, e.g. "qeq.infra.*" or "tools/"
    line: float
    branch: float | None

    def matches(self, path: str) -> bool:
        if self.pattern.endswith("/"):
            return path.startswith(self.pattern)
        dotted = self.pattern.removesuffix(".*")
        base = "src/" + dotted.replace(".", "/")
        if self.pattern.endswith(".*"):
            return path.startswith(base + "/")
        return path == base + ".py" or path.startswith(base + "/")


@dataclass(frozen=True)
class FileCoverage:
    path: str
    line: float
    branch: float


def _percent(cell: str) -> float | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", cell)
    return float(m.group(1)) if m else None


def parse_floors(text: str) -> list[Floor]:
    """Rows of the §4 coverage table, in table order."""
    m = re.search(r"^## 4\..*?$(.*?)^## ", text, re.M | re.S)
    if m is None:
        raise ValueError("no '## 4.' section in the acceptance criteria")
    floors: list[Floor] = []
    for row in re.finditer(r"^\|(.+)\|\s*$", m.group(1), re.M):
        cells = [c.strip() for c in row.group(1).split("|")]
        if len(cells) < 3:
            continue
        line = _percent(cells[1])
        if line is None:
            continue  # header or separator
        branch = _percent(cells[2])
        for pattern in re.findall(r"`([^`]+)`", cells[0]):
            floors.append(Floor(pattern, line, branch))
    if not floors:
        raise ValueError("no coverage floors found in §4")
    return floors


def parse_report(report: Mapping[str, object]) -> list[FileCoverage]:
    files = report.get("files")
    if not isinstance(files, dict):
        raise ValueError("coverage report has no 'files' mapping")
    out: list[FileCoverage] = []
    for raw_path, data in files.items():
        summary = data.get("summary") if isinstance(data, dict) else None
        if not isinstance(summary, dict):
            raise ValueError(f"no summary for {raw_path}")
        statements = int(summary["num_statements"])
        branches = int(summary.get("num_branches", 0))
        line = 100.0 * int(summary["covered_lines"]) / statements if statements else 100.0
        branch = 100.0 * int(summary.get("covered_branches", 0)) / branches if branches else 100.0
        path = PurePosixPath(str(raw_path).replace("\\", "/")).as_posix()
        out.append(FileCoverage(path, line, branch))
    return sorted(out, key=lambda f: f.path)


def evaluate(floors: Sequence[Floor], files: Sequence[FileCoverage]) -> tuple[list[str], int]:
    """Return report lines and the number of floors missed."""
    lines: list[str] = []
    failures = 0
    for f in files:
        floor = next((fl for fl in floors if fl.matches(f.path)), None)
        if floor is None:
            lines.append(f"     {f.path}: line {f.line:.1f} %, branch {f.branch:.1f} % (no floor)")
            continue
        branch_floor = floor.branch if floor.branch is not None else 0.0
        ok = f.line >= floor.line and f.branch >= branch_floor
        failures += 0 if ok else 1
        lines.append(
            f"{'ok  ' if ok else 'FAIL'} {f.path}: line {f.line:.1f} % (>= {floor.line:g}), "
            f"branch {f.branch:.1f} % (>= {branch_floor:g}) [{floor.pattern}]"
        )
    return lines, failures


def main(argv: Sequence[str] | None = None) -> int:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="QEQ per-module coverage gate")
    parser.add_argument("--report", type=Path, required=True, help="coverage.py JSON report")
    parser.add_argument("--criteria", type=Path, action="append", help="default: both phases")
    args = parser.parse_args(argv)
    try:
        floors = [
            floor
            for path in args.criteria or [root / criteria for criteria in CRITERIA]
            for floor in parse_floors(path.read_text(encoding="utf-8"))
        ]
        files = parse_report(json.loads(args.report.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not files:
        print("error: the coverage report lists no files", file=sys.stderr)
        return 2
    lines, failures = evaluate(floors, files)
    print("\n".join(lines))
    print(f"{failures} floor(s) missed in {len(files)} file(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
