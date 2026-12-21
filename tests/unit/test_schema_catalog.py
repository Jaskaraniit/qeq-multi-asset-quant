"""Registry completeness, golden hashes and round trips of every P1 type (P1-I14)."""

from __future__ import annotations

import ast
import hashlib
from pathlib import Path

import pytest
from loader import GoldenCase, load_cases

from qeq.schema_catalog import (
    P1_SCHEMAS,
    build_schema_registry,
    canonical_instances,
    rich_instances,
)

SRC = Path(__file__).resolve().parents[2] / "src" / "qeq"
CASES = load_cases("hashes")
#: Envelopes that are hashed but never stored or decoded, so not registered: the
#: resolved-configuration hash envelope (P1-D19, P1-D25; qeq.infra.config).
HASH_ONLY: frozenset[str] = frozenset({"qeq.infra.config.QeqSettings"})


def schema_constants() -> set[str]:
    """Every ``*_SCHEMA = "<name>"`` constant in ``src/qeq``, read from the source."""
    names: set[str] = set()
    for path in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.AnnAssign | ast.Assign):
                targets = [node.target] if isinstance(node, ast.AnnAssign) else node.targets
                value = node.value
                for target in targets:
                    if (
                        isinstance(target, ast.Name)
                        and target.id.endswith("_SCHEMA")
                        and isinstance(value, ast.Constant)
                        and isinstance(value.value, str)
                    ):
                        names.add(value.value)
    return names


def test_every_schema_constant_is_registered() -> None:
    registry = build_schema_registry()
    assert registry.registered() == P1_SCHEMAS
    assert schema_constants() - HASH_ONLY == {name for name, _ in P1_SCHEMAS}
    assert schema_constants() >= HASH_ONLY


def test_a_missing_registration_is_detected() -> None:
    registry = build_schema_registry()
    assert len(registry.registered()) == 20
    missing = {name for name, _ in P1_SCHEMAS} - {name for name, _ in registry.registered()[1:]}
    assert missing == {P1_SCHEMAS[0][0]}


def test_every_schema_has_instances_and_a_golden_hash() -> None:
    names = {name for name, _ in P1_SCHEMAS}
    assert set(canonical_instances()) == names
    assert set(rich_instances()) == names
    assert {str(case.inputs["schema"]) for case in CASES} == names


@pytest.mark.parametrize("case", CASES, ids=[case.id for case in CASES])
def test_golden_hash(case: GoldenCase) -> None:
    schema = str(case.inputs["schema"])
    produced = build_schema_registry().encode(schema, 1, canonical_instances()[schema]).to_bytes()
    expected = case.expected["canonical_utf8"]
    assert isinstance(expected, str)
    assert produced == expected.encode("utf-8")
    assert hashlib.sha256(produced).hexdigest() == case.expected["sha256"]


@pytest.mark.parametrize("which", [canonical_instances, rich_instances], ids=["canonical", "rich"])
def test_instances_round_trip(which: object) -> None:
    assert callable(which)
    registry = build_schema_registry()
    for schema, value in which().items():
        data = registry.encode(schema, 1, value).to_bytes()
        assert registry.decode(data) == value
        assert registry.encode(schema, 1, registry.decode(data)).to_bytes() == data
