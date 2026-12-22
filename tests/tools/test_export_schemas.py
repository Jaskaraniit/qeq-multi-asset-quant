"""Tests for tools/export_schemas.py, the JSON Schema drift gate (P1-I14)."""

from __future__ import annotations

import json
from pathlib import Path

import export_schemas as es
import pytest

from qeq.schema_catalog import SCHEMAS

REPO = Path(__file__).resolve().parents[2]


def test_the_committed_schemas_are_in_step(capsys: pytest.CaptureFixture[str]) -> None:
    assert es.main(["--check", "--out", str(REPO / "schemas")]) == 0
    assert (
        capsys.readouterr().out.strip().endswith(f"0 problem(s); {len(SCHEMAS)} schema(s) checked")
    )


def test_write_then_check_and_detect_drift(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "schemas"
    (out).mkdir()
    (out / "stale.json").write_text("{}", encoding="utf-8")
    assert es.main(["--out", str(out)]) == 0
    assert not (out / "stale.json").exists()
    assert es.main(["--check", "--out", str(out)]) == 0
    money = out / "qeq.core.money.v1.json"
    money.write_text(
        money.read_text(encoding="utf-8").replace('"integer"', '"string"'), encoding="utf-8"
    )
    (out / "qeq.core.price.v1.json").unlink()
    (out / "extra.v1.json").write_text("{}", encoding="utf-8")
    capsys.readouterr()
    assert es.main(["--check", "--out", str(out)]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert any(line.startswith("missing:") and "qeq.core.price.v1.json" in line for line in lines)
    assert any(line.startswith("extra:") and "extra.v1.json" in line for line in lines)
    assert any(line.startswith("differs:") and "qeq.core.money.v1.json" in line for line in lines)
    assert lines[-1] == f"3 problem(s); {len(SCHEMAS)} schema(s) checked"


def test_check_needs_a_directory(tmp_path: Path) -> None:
    assert es.main(["--check", "--out", str(tmp_path / "absent")]) == 2


def test_inference() -> None:
    schema = es.infer(
        [{"a": None, "b": [1], "c": {"x": "s"}}, {"a": {"k": True}, "b": [], "c": {"x": "t"}}]
    )
    properties = schema["properties"]
    assert isinstance(properties, dict)
    assert properties["a"]["type"] == ["null", "object"]
    assert properties["a"]["properties"] == {"k": {"type": "boolean"}}
    assert properties["b"] == {"type": "array", "items": {"type": "integer"}}
    assert es.infer([[]]) == {"type": "array", "items": {}}
    with pytest.raises(ValueError, match="disagree"):
        es.infer([{"a": 1}, {"b": 1}])


def test_an_optional_field_is_nullable() -> None:
    document = json.loads(
        (REPO / "schemas" / "qeq.data.bar_observation.v1.json").read_text(encoding="utf-8")
    )
    data = document["properties"]["data"]["properties"]
    assert data["vwap"]["type"] == ["null", "object"]
    assert data["available_at"]["type"] == ["null", "string"]
    assert document["properties"]["schema"] == {"const": "qeq.data.bar_observation"}
    assert document["additionalProperties"] is False
