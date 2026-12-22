"""Tests for tools/hash_report.py, the reproducibility gate (P1-I16)."""

from __future__ import annotations

import json
from pathlib import Path

import hash_report as hr
import pytest

from qeq.schema_catalog import SCHEMAS

REPO = Path(__file__).resolve().parents[2]
COMMITTED = REPO / "tests" / "golden" / "hash_report.json"


def test_the_report_matches_the_committed_baseline(capsys: pytest.CaptureFixture[str]) -> None:
    assert hr.main(["--check", str(COMMITTED)]) == 0
    assert capsys.readouterr().out.strip().endswith(f"0 difference(s) against {COMMITTED}")


def test_the_baseline_agrees_with_the_independent_goldens() -> None:
    values = json.loads(COMMITTED.read_text(encoding="utf-8"))
    # S011 (config defaults, version 2, hand-written) and the hand-derived seed-42 UUIDs (P1-I07).
    assert (
        values["config:default"]
        == "aee6790c1bc590f6f6d1ab741fff10bdbb0358ce62b83435a7bfa6f98bc0519a"
    )
    assert values["ids:seed-42"].startswith(
        "019b76da-a800-705b-ba2f-68b196d243d2,019b76da-a801-7408-bb0e-ab1a2631a880,"
    )
    # IEEE 754: 0.1 is 0x3FB999999999999A; the largest double is 0x7FEFFFFFFFFFFFFF.
    assert values["analytics:0.1"] == "3fb999999999999a"
    assert values["analytics:1.7976931348623157E+308"] == "7fefffffffffffff"
    assert values["analytics:5E-324"] == "0000000000000001"
    assert len([k for k in values if k.startswith("schema:")]) == len(SCHEMAS)


def test_write_same_and_differences(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    first, second = tmp_path / "a" / "one.json", tmp_path / "two.json"
    assert hr.main(["--out", str(first)]) == 0
    assert hr.main(["--out", str(second)]) == 0
    assert hr.main(["--same", str(first), str(second)]) == 0
    values = json.loads(second.read_text(encoding="utf-8"))
    values["config:default"] = "0" * 64
    values.pop("ids:seed-42")
    values["extra:key"] = "x"
    second.write_text(json.dumps(values), encoding="utf-8")
    capsys.readouterr()
    assert hr.main(["--same", str(first), str(second)]) == 1
    out = capsys.readouterr().out
    assert "missing: ids:seed-42" in out
    assert "extra: extra:key" in out
    assert "differs: config:default" in out
    reordered = tmp_path / "reordered.json"
    reordered.write_text(
        json.dumps(json.loads(first.read_text(encoding="utf-8"))), encoding="utf-8"
    )
    assert hr.main(["--same", str(first), str(reordered)]) == 1  # same values, other bytes


def test_bad_input(tmp_path: Path) -> None:
    assert hr.main(["--check", str(tmp_path / "absent.json")]) == 2
    broken = tmp_path / "broken.json"
    broken.write_text("[1, 2]", encoding="utf-8")
    assert hr.main(["--check", str(broken)]) == 2
    with pytest.raises(SystemExit):
        hr.main([])
