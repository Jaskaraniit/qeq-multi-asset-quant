"""Tests for the golden-case loader (P1-D10, P1-D24 clarification 13)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest
from loader import CASES_ROOT, GoldenCaseError, load_case, load_cases


def _valid(**overrides: object) -> dict[str, object]:
    case: dict[str, object] = {
        "id": "S999-example",
        "description": "an example",
        "inputs": {"value": 1},
        "expected": {"canonical_utf8": "1"},
        "tolerance_tier": "exact",
        "provenance": "written by hand",
        "status": "proposed",
    }
    case.update(overrides)
    return case


def _write(tmp_path: Path, case: object, name: str = "S999-example.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(case), encoding="utf-8")
    return path


def test_the_serialization_cases_load() -> None:
    cases = load_cases("serialization")
    assert [case.id for case in cases] == sorted(case.id for case in cases)
    assert len(cases) == 11
    assert {case.status for case in cases} == {"proposed"}
    assert all(case.tolerance_tier == "exact" for case in cases)
    assert all(
        "sha256sum" in case.provenance or "never hashed" in case.provenance for case in cases
    )
    assert CASES_ROOT.name == "cases"


def test_a_valid_case_loads(tmp_path: Path) -> None:
    case = load_case(_write(tmp_path, _valid()))
    assert (case.id, case.status, case.verified_by, case.verified_on) == (
        "S999-example",
        "proposed",
        None,
        None,
    )


def test_a_verified_case_carries_its_verifier(tmp_path: Path) -> None:
    case = load_case(
        _write(
            tmp_path,
            _valid(status="verified", verified_by="reviewer", verified_on="2026-12-20"),
        )
    )
    assert case.verified_by == "reviewer"
    assert case.verified_on == date(2026, 12, 20)


@pytest.mark.parametrize("field", ["provenance", "id", "description", "inputs", "expected"])
def test_a_missing_field_is_rejected(tmp_path: Path, field: str) -> None:
    case = _valid()
    del case[field]
    with pytest.raises(GoldenCaseError, match=f"missing field.*{field}"):
        load_case(_write(tmp_path, case))


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"provenance": ""}, "provenance must be a non-empty string"),
        ({"provenance": "   "}, "provenance must be a non-empty string"),
        ({"provenance": 7}, "provenance must be a non-empty string"),
        ({"extra": 1}, "unknown field"),
        ({"tolerance_tier": "tight"}, "tolerance_tier"),
        ({"status": "accepted"}, "status must be one of"),
        ({"inputs": [1]}, "inputs must be an object"),
        ({"expected": "1"}, "expected must be an object"),
        ({"id": "S998-other"}, "match the file name"),
        ({"id": "s999-example"}, "match the file name"),
        ({"status": "verified"}, "needs verified_by and verified_on"),
        ({"status": "verified", "verified_by": "x"}, "needs verified_by and verified_on"),
        (
            {"status": "verified", "verified_by": "x", "verified_on": "20-12-2026"},
            "YYYY-MM-DD",
        ),
        (
            {"status": "verified", "verified_by": "x", "verified_on": "2026-02-30"},
            "not a valid date",
        ),
        (
            {"status": "verified", "verified_by": "", "verified_on": "2026-12-20"},
            "verified_by must be a non-empty string",
        ),
        ({"verified_by": "x", "verified_on": "2026-12-20"}, "only for verified cases"),
    ],
)
def test_invalid_cases_are_rejected(
    tmp_path: Path, overrides: dict[str, object], message: str
) -> None:
    with pytest.raises(GoldenCaseError, match=message):
        load_case(_write(tmp_path, _valid(**overrides)))


@pytest.mark.parametrize("field", ["tolerance_tier", "status"])
@pytest.mark.parametrize("bad", [["exact"], {"a": 1}, 1, None, True], ids=repr)
def test_non_string_tier_or_status_is_a_golden_case_error(
    tmp_path: Path, field: str, bad: object
) -> None:
    # Regression: an array or object used to escape as a raw TypeError (unhashable).
    with pytest.raises(GoldenCaseError, match=f"{field} must be one of"):
        load_case(_write(tmp_path, _valid(**{field: bad})))


def test_duplicate_keys_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "S999-example.json"
    path.write_text('{"id": "S999-example", "id": "S999-example"}', encoding="utf-8")
    with pytest.raises(GoldenCaseError, match="duplicate key 'id'"):
        load_case(path)


def test_non_object_and_invalid_json_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(GoldenCaseError, match="a case is a JSON object"):
        load_case(_write(tmp_path, [1, 2]))
    path = tmp_path / "S999-example.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(GoldenCaseError, match="invalid JSON"):
        load_case(path)


def test_invalid_utf8_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "S999-example.json"
    path.write_bytes(b'{"id": "\xff"}')
    with pytest.raises(GoldenCaseError, match="not UTF-8"):
        load_case(path)


def test_an_empty_area_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "empty").mkdir()
    with pytest.raises(GoldenCaseError, match="no golden cases"):
        load_cases("empty", root=tmp_path)


def test_cases_are_sorted_by_id(tmp_path: Path) -> None:
    area = tmp_path / "area"
    area.mkdir()
    for case_id in ("S002-b", "S001-a"):
        _write(area, _valid(id=case_id), f"{case_id}.json")
    assert [case.id for case in load_cases("area", root=tmp_path)] == ["S001-a", "S002-b"]
