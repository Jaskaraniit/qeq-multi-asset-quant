"""Tests for tools/check_coverage.py (P1-I03 coverage gate)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import check_coverage as cc
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

CRITERIA = """# Criteria

## 3. Other

| A | 99 % | 99 % |

## 4. Coverage targets

| Modules | Line | Branch |
|---|---|---|
| `qeq.core.money`, `qeq.core.ids` | ≥ 95 % | ≥ 90 % |
| `qeq.assets.*` | ≥ 90 % | ≥ 80 % |
| `qeq.infra.*`, `qeq.cli`, `tools/` | ≥ 85 % | ≥ 75 % |
| `qeq.api` | ≥ 80 % | — |

## 5. Next
"""


def report(**files: tuple[int, int, int, int]) -> dict[str, Any]:
    """files: path -> (statements, covered_lines, branches, covered_branches)."""
    return {
        "files": {
            path.replace("__", "/").replace("_py", ".py"): {
                "summary": {
                    "num_statements": s,
                    "covered_lines": c,
                    "num_branches": b,
                    "covered_branches": cb,
                }
            }
            for path, (s, c, b, cb) in files.items()
        }
    }


def test_floors_are_read_from_section_4_only() -> None:
    floors = cc.parse_floors(CRITERIA)
    assert [(f.pattern, f.line, f.branch) for f in floors] == [
        ("qeq.core.money", 95, 90),
        ("qeq.core.ids", 95, 90),
        ("qeq.assets.*", 90, 80),
        ("qeq.infra.*", 85, 75),
        ("qeq.cli", 85, 75),
        ("tools/", 85, 75),
        ("qeq.api", 80, None),
    ]


def test_real_acceptance_criteria_floors() -> None:
    text = (REPO_ROOT / "docs/phase1/PHASE1_ACCEPTANCE_CRITERIA.md").read_text(encoding="utf-8")
    floors = {f.pattern: (f.line, f.branch) for f in cc.parse_floors(text)}
    assert floors["qeq.infra.*"] == (85.0, 75.0)
    assert floors["tools/"] == (85.0, 75.0)
    assert floors["qeq.core.money"] == (95.0, 90.0)
    assert floors["qeq.assets.*"] == (90.0, 80.0)


def test_the_floors_of_both_phases_apply_by_default(tmp_path: Path) -> None:
    path = tmp_path / "report.json"
    pit = {"src/qeq/data/pit/selection.py": report(x_py=(100, 94, 0, 0))["files"]["x.py"]}
    path.write_text(json.dumps({"files": pit}), encoding="utf-8")
    assert cc.main(["--report", str(path)]) == 1  # Phase 2 floor: 95 %
    text = (REPO_ROOT / "docs/phase2/PHASE2_ACCEPTANCE_CRITERIA.md").read_text(encoding="utf-8")
    phase_2 = {f.pattern: (f.line, f.branch) for f in cc.parse_floors(text)}
    phase_1 = cc.parse_floors(
        (REPO_ROOT / "docs/phase1/PHASE1_ACCEPTANCE_CRITERIA.md").read_text(encoding="utf-8")
    )
    for floor in phase_1:  # a Phase 1 row that comes first is never the weaker one
        line, branch = phase_2.get(floor.pattern, (0.0, 0.0))
        assert floor.line >= line
        assert (floor.branch or 0.0) >= (branch or 0.0)


@pytest.mark.parametrize(
    ("pattern", "path", "expected"),
    [
        ("qeq.core.money", "src/qeq/core/money.py", True),
        ("qeq.core.money", "src/qeq/core/money/rounding.py", True),
        ("qeq.core.money", "src/qeq/core/moneyx.py", False),
        ("qeq.assets.*", "src/qeq/assets/equity.py", True),
        ("qeq.assets.*", "src/qeq/assets.py", False),
        ("qeq.cli", "src/qeq/cli/__init__.py", True),
        ("tools/", "tools/check_docs.py", True),
        ("tools/", "src/tools/x.py", False),
    ],
)
def test_pattern_matching(pattern: str, path: str, expected: bool) -> None:
    assert cc.Floor(pattern, 1, 1).matches(path) is expected


def test_files_meeting_floors_pass() -> None:
    floors = cc.parse_floors(CRITERIA)
    files = cc.parse_report(
        report(
            src__qeq__infra__logging_py=(100, 85, 20, 15),  # exactly at the floor
            src__qeq__core__errors_py=(10, 1, 4, 0),  # no floor: reported, never fails
            src__qeq__api__x_py=(10, 8, 10, 0),  # branch floor "—": not checked
        )
    )
    lines, failures = cc.evaluate(floors, files)
    assert failures == 0
    assert any("core/errors.py" in line and "no floor" in line for line in lines)


@pytest.mark.parametrize(
    "numbers",
    [(100, 84, 20, 20), (100, 100, 20, 14)],  # line below 85; branch below 75
)
def test_files_below_a_floor_fail(numbers: tuple[int, int, int, int]) -> None:
    floors = cc.parse_floors(CRITERIA)
    lines, failures = cc.evaluate(floors, cc.parse_report(report(tools__t_py=numbers)))
    assert failures == 1
    assert lines[0].startswith("FAIL tools/t.py")


def test_most_specific_listed_row_wins_by_table_order() -> None:
    floors = cc.parse_floors(CRITERIA)
    lines, failures = cc.evaluate(
        floors, cc.parse_report(report(src__qeq__core__money_py=(100, 94, 0, 0)))
    )
    assert failures == 1
    assert "(>= 95)" in lines[0]


def test_windows_paths_and_empty_files() -> None:
    files = cc.parse_report(
        {"files": {"src\\qeq\\infra\\x.py": {"summary": {"num_statements": 0, "covered_lines": 0}}}}
    )
    assert files == [cc.FileCoverage("src/qeq/infra/x.py", 100.0, 100.0)]


@pytest.mark.parametrize(
    "bad",
    [{}, {"files": []}, {"files": {"a.py": {}}}, {"files": {"a.py": {"summary": {}}}}],
)
def test_malformed_reports_are_errors(tmp_path: Path, bad: dict[str, Any]) -> None:
    path = tmp_path / "cov.json"
    path.write_text(json.dumps(bad), encoding="utf-8")
    criteria = tmp_path / "c.md"
    criteria.write_text(CRITERIA, encoding="utf-8")
    assert cc.main(["--report", str(path), "--criteria", str(criteria)]) == 2


def test_criteria_without_section_4_is_an_error() -> None:
    with pytest.raises(ValueError, match=r"no '## 4\.' section"):
        cc.parse_floors("# x\n\n## 3. y\n")
    with pytest.raises(ValueError, match="no coverage floors"):
        cc.parse_floors("## 4. Coverage\n\ntext only\n\n## 5. z\n")


def test_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    criteria = tmp_path / "c.md"
    criteria.write_text(CRITERIA, encoding="utf-8")
    good = tmp_path / "good.json"
    good.write_text(json.dumps(report(tools__a_py=(10, 10, 2, 2))), encoding="utf-8")
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(report(tools__a_py=(10, 1, 2, 2))), encoding="utf-8")
    empty = tmp_path / "empty.json"
    empty.write_text(json.dumps({"files": {}}), encoding="utf-8")
    assert cc.main(["--report", str(good), "--criteria", str(criteria)]) == 0
    assert "0 floor(s) missed in 1 file(s)" in capsys.readouterr().out
    assert cc.main(["--report", str(bad), "--criteria", str(criteria)]) == 1
    assert cc.main(["--report", str(empty), "--criteria", str(criteria)]) == 2
    assert cc.main(["--report", str(tmp_path / "missing.json"), "--criteria", str(criteria)]) == 2
