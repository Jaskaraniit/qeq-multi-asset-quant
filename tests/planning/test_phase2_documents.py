"""Do the five Phase 2 planning documents agree with each other? (PR #17, planning evidence)

``tools/check_docs.py`` checks links, IDs and sections. This test checks the content that
has to match: increments, dependencies, decisions, acceptance criteria, data canaries,
requirements and the status labels in the decision register.
"""

from __future__ import annotations

import re
from itertools import pairwise
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCS = {
    "plan": "docs/phase2/PHASE2_IMPLEMENTATION_PLAN.md",
    "tasks": "docs/phase2/PHASE2_TASK_BREAKDOWN.md",
    "criteria": "docs/phase2/PHASE2_ACCEPTANCE_CRITERIA.md",
    "tests": "docs/phase2/PHASE2_TEST_STRATEGY.md",
    "decisions": "docs/phase2/PHASE2_ARCHITECTURE_DECISIONS.md",
    "register": "docs/OPEN_DECISIONS.md",
    "prd": "docs/PRD.md",
}
FIVE = ("plan", "tasks", "criteria", "tests", "decisions")
INCREMENTS = set(range(1, 20))
SECTION_ROWS = (
    "Objective",
    "Scope",
    "Dependencies",
    "Files",
    "Interfaces",
    "Tests",
    "Acceptance",
    "Evidence",
    "Risks and failure conditions",
    "Out of scope",
)
DECISION_ROWS = ("Alternatives", "Reasons", "Consequences", "Migration", "Tests")


def load() -> dict[str, str]:
    return {name: (ROOT / path).read_text(encoding="utf-8") for name, path in DOCS.items()}


def numbers(text: str, prefix: str) -> set[int]:
    """``P2-I06, I08`` or ``I01 to I03`` as a set of numbers."""
    found: set[int] = set()
    for first, last in re.findall(rf"{prefix}(\d\d)(?:\s*to\s*(?:P2-)?{prefix}(\d\d))?", text):
        found |= set(range(int(first), int(last or first) + 1))
    return found


def rows(text: str, first: str, cells: int) -> list[tuple[str, ...]]:
    """Table rows whose first cell matches ``first`` and that have ``cells`` cells."""
    out = []
    for line in text.splitlines():
        parts = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip())[1:-1]]
        if len(parts) == cells and re.fullmatch(first, parts[0]):
            out.append(tuple(parts))
    return out


def between(text: str, start: str, end: str) -> str:
    return text.split(start, 1)[1].split(end, 1)[0]


def check_increments(d: dict[str, str]) -> list[str]:
    out: list[str] = []
    overview = {
        int(r[0][-2:]): (r[1], numbers(r[2], "I"), numbers(r[3], "D"))
        for r in rows(between(d["tasks"], "## Overview", "```mermaid"), r"P2-I\d\d", 4)
    }
    if set(overview) != INCREMENTS:
        out.append(f"overview increments: {sorted(set(overview) ^ INCREMENTS)}")
    scope = numbers(between(d["plan"], "### 3.1 In scope", "### 3.2"), "I")
    if scope != INCREMENTS:
        out.append(f"plan scope increments: {sorted(scope ^ INCREMENTS)}")
    graph: dict[int, set[int]] = {i: set() for i in INCREMENTS}
    for line in between(d["tasks"], "```mermaid", "```").splitlines():
        chain = [int(n) for n in re.findall(r"I(\d\d)", line)]
        for before, after in pairwise(chain):
            graph.setdefault(after, set()).add(before)
    sections = {
        int(n): (title, body)
        for n, title, body in re.findall(
            r"^## P2-I(\d\d) — (.+?)\n(.*?)(?=^## )", d["tasks"], re.M | re.S
        )
    }
    if set(sections) != INCREMENTS:
        out.append(f"increment sections: {sorted(set(sections) ^ INCREMENTS)}")
    for i, (title, deps, _) in overview.items():
        if deps != graph.get(i):
            out.append(f"I{i:02d}: dependencies differ between table and graph")
        if any(dep >= i for dep in deps):
            out.append(f"I{i:02d}: depends on a later increment")
        if i not in sections:
            continue
        name, body = sections[i]
        if re.sub(r" \(.*conditional.*\)", "", title) != re.sub(r" \(conditional\)", "", name):
            out.append(f"I{i:02d}: title differs")
        fields = {r[0]: r[1] for r in rows(body, ".+", 2)}
        out += [f"I{i:02d}: no row {r!r}" for r in SECTION_ROWS if r not in fields]
        own = numbers(fields.get("Dependencies", "").split("(")[0], "I")
        if own != deps:
            out.append(f"I{i:02d}: dependencies differ between table and section")
    return out


def check_decisions(d: dict[str, str]) -> list[str]:
    out: list[str] = []
    overview = rows(between(d["tasks"], "## Overview", "```mermaid"), r"P2-I\d\d", 4)
    used = {int(r[0][-2:]): numbers(r[3], "D") for r in overview}
    summary = rows(between(d["decisions"], "## 2. Summary", "## 3."), r"P2-D\d\d", 4)
    if {int(r[0][-2:]) for r in summary} != set(range(1, 26)):
        out.append("summary does not list P2-D01 to P2-D25")
    register = {r[0]: r[2] for r in rows(d["register"], r"P2-D\d\d", 4)}
    for ident, _, _, where in summary:
        number = int(ident[-2:])
        out += [
            f"{ident}: I{i:02d} does not cite it"
            for i in numbers(where, "I")
            if number not in used.get(i, set())
        ]
        body = re.search(
            rf"^### 3\.{number} {ident} — .*?(?=^### |^## )", d["decisions"], re.M | re.S
        )
        if body is None:
            out.append(f"{ident}: no section 3.{number}")
        elif number != 1:
            fields = {r[0] for r in rows(body[0], ".+", 2)}
            out += [f"{ident}: no row {r!r}" for r in DECISION_ROWS if r not in fields]
        # P2-D15 is the only owner approval; the others must never be shown as one.
        expected = "**Approved** (owner" if ident == "P2-D15" else "Decided (delegated"
        label = register.get(ident, "")
        if expected not in label or (ident != "P2-D15" and "Approved" in label):
            out.append(f"{ident}: wrong label in the register")
    return out


def check_criteria(d: dict[str, str]) -> list[str]:
    out: list[str] = []
    table = rows(d["criteria"], r"AC-P2-\d\d", 5)
    if [r[0] for r in table] != [f"AC-P2-{i:02d}" for i in range(1, 26)]:
        out.append("criteria are not AC-P2-01 to AC-P2-25")
    out += [f"{r[0]}: no objective check" for r in table if len(r[4]) < 10]
    for name in FIVE:
        unknown = numbers(d[name], "AC-P2-") - set(range(1, 26))
        out += [f"{name}: undefined AC-P2-{n:02d}" for n in unknown]
    coverage = {
        fr: numbers(r[1], "I")
        for r in rows(d["tasks"].split("## Requirement coverage", 1)[1], r"N?FR-.+", 2)
        for fr in re.findall(r"N?FR-(?:DATA-)?\d+", r[0])
    }
    for ident, _, requirement, verified, _ in table:
        for fr in re.findall(r"FR-DATA-\d+", requirement):
            missing = numbers(verified.split("(")[0], "I") - coverage.get(fr, set())
            out += [f"{ident}: {fr} coverage lacks I{i:02d}" for i in missing]
    planned = set(re.findall(r"^\| (FR-DATA-\d+) \|.*\| P2 \|", d["prd"], re.M))
    for name, found in (
        ("tasks", {fr for fr in coverage if fr.startswith("FR-")}),
        ("criteria", set(re.findall(r"FR-DATA-\d+", " ".join(r[2] for r in table)))),
    ):
        if found != planned:
            out.append(f"{name}: requirements differ from the PRD: {sorted(found ^ planned)}")
    return out


def check_canaries(d: dict[str, str]) -> list[str]:
    out: list[str] = []
    table = rows(d["tests"], r"DC-\d\d", 7)
    if [r[0] for r in table] != [f"DC-{i:02d}" for i in range(1, 15)]:
        out.append("canaries are not DC-01 to DC-14")
    model = (ROOT / "tests/planning/test_phase2_design_model.py").read_text(encoding="utf-8")
    for ident, trap, setup, expected, test, increment, modelled in table:
        number = ident[-2:]
        if min(len(trap), len(setup), len(expected)) < 15 or f"test_dc_{number}_" not in test:
            out.append(f"{ident}: incomplete definition")
        i = increment[-2:]
        section = re.search(rf"^## P2-I{i} — .*?(?=^## )", d["tasks"], re.M | re.S)
        if section is None or int(number) not in numbers(section[0], "DC-"):
            out.append(f"{ident}: not in the acceptance of P2-I{i}")
        if (modelled == "Yes") != (f"def test_dc_{number}_" in model):
            out.append(f"{ident}: design-model column is wrong")
    return out


def check_gates(d: dict[str, str]) -> list[str]:
    """What planning could not show stays a merge gate of the increment that can."""
    out: list[str] = []
    planned = {"NG-1": "P2-I08", "NG-2": "P2-I07", "NG-3": "P2-I10", "NG-4": "P2-I16"}
    table = {r[0][:4]: r[1] for r in rows(d["criteria"], r"NG-\d .+", 3)}
    if table != planned:
        out.append(f"gates differ: {table}")
    for gate, increment in planned.items():
        section = re.search(rf"^## {increment} — .*?(?=^## )", d["tasks"], re.M | re.S)
        if section is None or f"| Merge gate | **{gate}**" not in section[0]:
            out.append(f"{gate}: not a merge gate of {increment}")
    if "approves no particular provider or dataset" not in d["register"]:
        out.append("D15: the limit of the owner's approval is missing")
    return out


def check_labels(d: dict[str, str]) -> list[str]:
    out: list[str] = []
    package = {
        next((r[1] for r in rows(d[name], "Package", 2)), f"missing in {name}") for name in FIVE
    }
    if len(package) != 1:
        out.append(f"package line differs: {sorted(package)}")
    if "**Not met.** Phase 1 is merged" not in d["plan"]:
        out.append("plan: Phase 1 must be shown as merged and not accepted")
    return out


def problems(d: dict[str, str]) -> list[str]:
    checks = (
        check_increments,
        check_decisions,
        check_criteria,
        check_canaries,
        check_gates,
        check_labels,
    )
    return [p for check in checks for p in check(d)]


def test_the_five_documents_agree() -> None:
    assert problems(load()) == []


@pytest.mark.parametrize(
    ("document", "old", "new", "expected"),
    [
        ("tasks", "    I12 --> I15\n", "", "I15: dependencies differ between table and graph"),
        ("tasks", "| Dependencies | P2-I06 |", "| Dependencies | P2-I05 |", "I07: dependencies"),
        ("plan", "P2-I17, P2-I18 |", "P2-I17 |", "plan scope increments: [18]"),
        ("tests", "| `test_dc_13_rights_issue.py` | P2-I13 |", "| `x` | P2-I14 |", "DC-13"),
        ("criteria", "| AC-P2-25 |", "| AC-P2-26 |", "criteria are not"),
        ("tasks", "| FR-DATA-007 | P2-I04 |", "| FR-DATA-007 | P2-I03 |", "AC-P2-05: FR-DATA-007"),
        ("register", "**Approved** (owner", "**Proposed** (", "P2-D15: wrong label"),
        ("register", "this decision approves no particular", "this decision approves the", "D15"),
        ("tasks", "| Merge gate | **NG-1**", "| Note | NG-1", "NG-1: not a merge gate"),
        ("criteria", "| NG-4 Real store: snapshot proof | P2-I16 |", "| Later | P2-I19 |", "gates"),
        ("decisions", "14 data canaries (DC-01", "15 data canaries (DC-01", "package line differs"),
        ("plan", "**Not met.** Phase 1 is merged", "Met. Phase 1 is accepted", "plan: Phase 1"),
    ],
)
def test_a_planted_disagreement_is_found(document: str, old: str, new: str, expected: str) -> None:
    documents = load()
    assert documents[document].count(old) == 1
    documents[document] = documents[document].replace(old, new)
    assert any(p.startswith(expected) for p in problems(documents))
