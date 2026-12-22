"""No code of QEQ makes an owner's decision (P2-I05; P2-D15).

A decision may be decoded, stored and compared. Building one, or changing one with
``dataclasses.replace``, would let software approve a dataset. The schema catalogue holds
one example of the stored form; it must be a rejection.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

from qeq.data.model.dataset import ApprovalDecision, Decision
from qeq.schema_catalog import instances

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = "src/qeq/schema_catalog.py"
#: Reads the member to compare it; nothing else may name it.
COMPARES = "src/qeq/data/model/dataset.py"


def findings(source: str) -> Iterator[str]:
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            name = getattr(node.func, "id", getattr(node.func, "attr", ""))
            if name == "ApprovalDecision":
                yield "builds an ApprovalDecision"
        if isinstance(node, ast.Attribute) and node.attr == "APPROVED":
            yield "names Decision.APPROVED"
        if isinstance(node, ast.Constant) and node.value == "approved":
            yield "holds the text 'approved'"


def test_no_module_builds_an_approval() -> None:
    found = {
        (path.relative_to(ROOT).as_posix(), finding)
        for folder in ("src", "tools", "migrations")
        for path in (ROOT / folder).rglob("*.py")
        for finding in findings(path.read_text(encoding="utf-8"))
    }
    assert found == {
        (EXAMPLE, "builds an ApprovalDecision"),
        (COMPARES, "names Decision.APPROVED"),
        (COMPARES, "holds the text 'approved'"),  # the enum's own value
    }


def test_the_example_of_the_schema_catalogue_is_a_rejection() -> None:
    for example in instances()[("qeq.data.approval_decision", 1)]:
        assert isinstance(example, ApprovalDecision)
        assert example.decision is Decision.REJECTED


def test_the_check_finds_an_approval() -> None:
    assert list(findings("x = ApprovalDecision(decision=Decision.APPROVED)")) == [
        "builds an ApprovalDecision",
        "names Decision.APPROVED",
    ]
