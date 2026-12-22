"""Tests for tools/check_docs.py: one positive and at least one negative case per rule."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import check_docs as cd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

README = """# Docs

| # | Document | Question |
|---|---|---|
| 1 | [PRD.md](PRD.md) | a |
| 2 | [QUANT_ENGINE_SPEC.md](QUANT_ENGINE_SPEC.md) | b |
| 3 | [REPOSITORY_STRUCTURE.md](REPOSITORY_STRUCTURE.md) | c |
| — | [adr/](adr/0001-first.md) | d |

`REPOSITORY_STRUCTURE.md` is one of the additions beyond the two required deliverables.

## 4. Conventions

| Abbreviation | Document |
|---|---|
| `QUANT` | [QUANT_ENGINE_SPEC.md](QUANT_ENGINE_SPEC.md) |
| `REPO` | [REPOSITORY_STRUCTURE.md](REPOSITORY_STRUCTURE.md) |

See QUANT §6.1, REPO §4 and §4 here. One ADR exists: 1 ADRs is a stated count.
"""

QUANT = """# Quant

## 3. Registry

### 3.4 Registry inventory

| Group | Section | IDs | Count |
|---|---|---|---|
| Metrics | §6 | `total_return@1` … `cagr@1` | 2 |
| — added later | §6.2 | `cagr@1` | 1 |
| Estimators | §7 | `cov_sample@1` | 1 |
| **Total registered IDs** | | | **3** |

## 6. Metrics

### 6.1 `total_return@1`

Text for P0 and P1.

### 6.2 `cagr@1`

Uses `total_return@1`.

## 7. Estimators

`cov_sample@1` is defined here.

## Change log

| Version | Change |
|---|---|
| 0.1 | Started with 9 registered IDs |
"""

REPO = """# Repo

## 4. Import contracts (enforced)

| # | Contract type | Rule |
|---|---|---|
| C1 | Independence | core imports nothing |
| C2 | Forbidden | quant imports only core |
| C6 | Forbidden (deferred) | broker SDKs |
| C8 | Forbidden (by convention + test) | metric names |
"""

BASE: dict[str, str] = {
    "README.md": README,
    "QUANT_ENGINE_SPEC.md": QUANT,
    "REPOSITORY_STRUCTURE.md": REPO,
    "DEVELOPMENT_ROADMAP.md": "# Roadmap\n\n### P0 — Start\n\n### P1 — Next\n",
    "OPEN_DECISIONS.md": "# OD\n\n| ID | Q |\n|---|---|\n| OD-001 | x |\n",
    "PRD.md": "# PRD\n\n| ID | R |\n|---|---|\n| FR-DATA-001 | x |\n| NFR-001 | y |\n",
    "PORTFOLIO_ENGINE_SPEC.md": "# Port\n\n`alloc_equal@1` is an allocation method.\n",
    "BACKTESTING_SPEC.md": "# BT\n\n`fill_next_open@1` per ADR-0001 and OD-001.\n",
    "adr/0001-first.md": "# ADR-0001\n\nSee [README](../README.md) and FR-DATA-001, NFR-001.\n",
}

PYPROJECT: dict[str, Any] = {
    "tool": {"importlinter": {"contracts": [{"id": "C1"}, {"id": "C2-a"}, {"id": "C2-b"}]}}
}


def make(**changes: str | None) -> cd.DocSet:
    texts = dict(BASE)
    for name, text in changes.items():
        path = name.replace("__", "/").replace("_md", ".md")
        if text is None:
            texts.pop(path, None)
        else:
            texts[path] = text
    return cd.DocSet.from_texts(texts)


def with_extra(path: str, text: str) -> cd.DocSet:
    return cd.DocSet.from_texts({**BASE, path: text})


def rules(problems: list[cd.Problem]) -> list[tuple[str, str, int]]:
    return [(p.rule, p.path, p.line) for p in problems]


# ------------------------------------------------------------------ the fixture is valid


def test_fixture_tree_has_no_problems() -> None:
    assert cd.run_checks(make(), PYPROJECT) == []


# ------------------------------------------------------------------ DOC-LINK (TESTING §9 item 1)


def test_links_valid_external_anchor_directory_and_code_are_accepted() -> None:
    text = (
        "[a](https://example.com) [b](#top) [c](adr/) [d](adr/0001-first.md#x)\n"
        "```\n[e](missing.md)\n```\n`[f](missing.md)`\n"
    )
    assert cd.check_links(with_extra("extra.md", text)) == []


def test_broken_link_is_reported_with_line() -> None:
    ds = with_extra("extra.md", "line one\n[gone](missing.md)\n")
    assert rules(cd.check_links(ds)) == [("DOC-LINK", "extra.md", 2)]


def test_link_leaving_docs_root_is_broken() -> None:
    ds = with_extra("extra.md", "[out](../pyproject.toml)\n")
    assert rules(cd.check_links(ds)) == [("DOC-LINK", "extra.md", 1)]


# ------------------------------------------------------------------ DOC-ID (item 2)


@pytest.mark.parametrize(
    "reference",
    ["ADR-0002", "P14", "OD-999", "FR-DATA-002", "NFR-009", "FR-DATA-001…003"],
)
def test_undefined_ids_are_reported(reference: str) -> None:
    ds = with_extra("extra.md", f"\n\nSee {reference}.\n")
    problems = cd.check_ids(ds)
    assert problems
    assert {(p.rule, p.path, p.line) for p in problems} == {("DOC-ID", "extra.md", 3)}


def test_defined_ids_are_accepted() -> None:
    ds = with_extra("extra.md", "ADR-0001, P0, P1, OD-001, FR-DATA-001, NFR-001.\n")
    assert cd.check_ids(ds) == []


def test_missing_defining_document_is_a_setup_problem() -> None:
    problems = cd.check_ids(make(DEVELOPMENT_ROADMAP_md=None))
    assert ("DOC-SETUP", "DEVELOPMENT_ROADMAP.md", 1) in rules(problems)


# ------------------------------------------------------------------ DOC-METRIC (item 3)


def test_registered_and_owned_ids_are_accepted() -> None:
    ds = with_extra("extra.md", "`cagr@1`, cov_sample@1, `alloc_equal@1`, `fill_next_open@1`\n")
    assert cd.check_metric_ids(ds) == []


def test_unregistered_metric_id_is_reported() -> None:
    ds = with_extra("extra.md", "\n`sharpe_ratio@1`\n")
    assert rules(cd.check_metric_ids(ds)) == [("DOC-METRIC", "extra.md", 2)]


def test_allocation_id_missing_from_its_owner_is_reported() -> None:
    ds = with_extra("extra.md", "`alloc_unknown@2`\n")
    [problem] = cd.check_metric_ids(ds)
    assert problem.rule == "DOC-METRIC"
    assert "PORTFOLIO_ENGINE_SPEC.md" in problem.message


def test_email_addresses_are_not_ids() -> None:
    assert cd.check_metric_ids(with_extra("extra.md", "noreply@example.com\n")) == []


# ------------------------------------------------------------------ DOC-SECTION


def test_valid_section_references_are_accepted() -> None:
    ds = with_extra(
        "extra.md", "QUANT §6.1\u2013§6.2, `REPO` §4, QUANT_ENGINE_SPEC §7, README §4\n"
    )
    assert cd.check_section_refs(ds) == []


@pytest.mark.parametrize(
    "reference", ["QUANT §9", "QUANT §6.1\u2013§6.4", "REPO §4, §5", "§2 of this document"]
)
def test_missing_sections_are_reported(reference: str) -> None:
    ds = with_extra("extra.md", f"# Extra\n\n## 1. Only section\n\n{reference}\n")
    assert rules(cd.check_section_refs(ds)) == [("DOC-SECTION", "extra.md", 5)]


@pytest.mark.parametrize("folder", cd.PHASE_FOLDERS)
def test_phase_document_stems_are_section_prefixes(folder: str) -> None:
    ds = with_extra(f"{folder}PHASEX_PLAN.md", "# Plan\n\n## 1. Only section\n\nPHASEX_PLAN §1\n")
    assert cd.check_section_refs(ds) == []
    ds = with_extra(f"{folder}PHASEX_PLAN.md", "# Plan\n\n## 1. Only section\n\nPHASEX_PLAN §9\n")
    assert rules(cd.check_section_refs(ds)) == [("DOC-SECTION", f"{folder}PHASEX_PLAN.md", 5)]


def test_abbreviation_to_unknown_document_is_reported() -> None:
    readme = README.replace("| `REPO` |", "| `GHOST` | [GHOST.md](GHOST.md) |\n| `REPO` |")
    problems = cd.check_section_refs(make(README_md=readme))
    assert [p.rule for p in problems] == ["DOC-SECTION"]
    assert "GHOST" in problems[0].message


def test_missing_abbreviation_table_is_a_setup_problem() -> None:
    readme = README.replace("| Abbreviation | Document |", "| Name | Document |")
    problems = cd.check_section_refs(make(README_md=readme))
    assert ("DOC-SETUP", "README.md", 1) in rules(problems)


# ------------------------------------------------------------------ DOC-CONTRACT (item 6)


def test_contract_mapping_is_accepted() -> None:
    assert cd.check_contracts(make(), PYPROJECT) == []


def test_documented_contract_without_import_linter_contract_is_reported() -> None:
    pyproject = {"tool": {"importlinter": {"contracts": [{"id": "C1"}]}}}
    problems = cd.check_contracts(make(), pyproject)
    assert [(p.rule, p.path) for p in problems] == [("DOC-CONTRACT", "REPOSITORY_STRUCTURE.md")]
    assert "C2" in problems[0].message


def test_test_enforced_contract_must_not_be_in_import_linter() -> None:
    pyproject = {
        "tool": {"importlinter": {"contracts": [{"id": "C1"}, {"id": "C2"}, {"id": "C8"}]}}
    }
    [problem] = cd.check_contracts(make(), pyproject)
    assert "C8" in problem.message


def test_deferred_contract_must_not_be_in_import_linter() -> None:
    pyproject = {
        "tool": {"importlinter": {"contracts": [{"id": "C1"}, {"id": "C2"}, {"id": "C6"}]}}
    }
    [problem] = cd.check_contracts(make(), pyproject)
    assert problem.path == "REPOSITORY_STRUCTURE.md"
    assert "C6" in problem.message


def test_undocumented_contract_is_reported() -> None:
    pyproject = {
        "tool": {"importlinter": {"contracts": [{"id": "C1"}, {"id": "C2"}, {"id": "C9"}]}}
    }
    [problem] = cd.check_contracts(make(), pyproject)
    assert problem.path == "pyproject.toml"
    assert "C9" in problem.message


def test_missing_pyproject_is_a_setup_problem() -> None:
    assert [p.rule for p in cd.check_contracts(make(), None)] == ["DOC-SETUP"]


# ------------------------------------------------------------------ DOC-INVENTORY (item 7)


def test_inventory_matches() -> None:
    assert cd.check_inventory(make()) == []


@pytest.mark.parametrize(
    ("old", "new", "fragment"),
    [
        ("`cagr@1` | 2 |", "`cagr@1` | 3 |", "states 3, sections contain 2"),
        ("`cagr@1` | 1 |", "`cagr@1` | 2 |", "states 2, sections contain 1"),
        ("**3** |", "**4** |", "total states 4"),
        ("| `cov_sample@1` | 1 |", "| `cov_other@1` | 1 |", "lists 'cov_other@1'"),
        ("| Estimators | §7 |", "| Estimators | §8 |", "not found"),
    ],
)
def test_inventory_mismatch_is_reported(old: str, new: str, fragment: str) -> None:
    assert old in QUANT
    problems = cd.check_inventory(make(QUANT_ENGINE_SPEC_md=QUANT.replace(old, new)))
    assert problems
    assert all(p.rule == "DOC-INVENTORY" for p in problems)
    assert any(fragment in p.message for p in problems)


# ------------------------------------------------------------------ DOC-COUNT (item 8)


def test_counts_are_accepted_and_change_logs_ignored() -> None:
    # README states "1 ADRs" and "two required deliverables"; the QUANT change log
    # states "9 registered IDs", which is history and is not checked.
    assert cd.check_counts(make()) == []


@pytest.mark.parametrize(
    "statement",
    [
        "3 ADRs",
        "2 metric IDs extra",
        "4 registered IDs",
        "one Mermaid diagrams",
        "5 Markdown files",
    ],
)
def test_wrong_counts_are_reported(statement: str) -> None:
    ds = with_extra("extra.md", f"\nThe set has {statement}.\n")
    problems = [p for p in cd.check_counts(ds) if p.path == "extra.md"]
    if statement.startswith("2 metric IDs"):
        assert problems == []  # 2 is correct: §6 holds two IDs
    else:
        assert rules(problems) == [("DOC-COUNT", "extra.md", 2)]


def test_correct_diagram_and_file_counts_are_accepted() -> None:
    ds = with_extra("extra.md", "```mermaid\nflowchart LR\n```\n\n1 diagrams; 10 Markdown files\n")
    assert [p for p in cd.check_counts(ds) if p.path == "extra.md"] == []


def test_historical_records_are_not_count_checked() -> None:
    ds = with_extra("PHASE0_RECORD.md", "At the time there were 3 ADRs.\n")
    assert cd.check_counts(ds) == []


def test_required_deliverables_count() -> None:
    readme = README.replace("the two required", "the three required")
    problems = cd.check_counts(make(README_md=readme))
    assert [(p.rule, p.path) for p in problems] == [("DOC-COUNT", "README.md")]


# ------------------------------------------------------------------ command line


def _write_tree(root: Path, texts: dict[str, str]) -> None:
    for rel, text in texts.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


def _pyproject_file(path: Path) -> Path:
    path.write_text(
        '[[tool.importlinter.contracts]]\nid = "C1"\n\n'
        '[[tool.importlinter.contracts]]\nid = "C2"\n',
        encoding="utf-8",
    )
    return path


def _digest(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        h.update(p.relative_to(root).as_posix().encode())
        if p.is_file():
            h.update(p.read_bytes())
            h.update(str(p.stat().st_mtime_ns).encode())
    return h.hexdigest()


def test_cli_exit_zero_on_valid_tree(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write_tree(tmp_path / "docs", BASE)
    pyproject = _pyproject_file(tmp_path / "pyproject.toml")
    assert cd.main(["--docs", str(tmp_path / "docs"), "--pyproject", str(pyproject)]) == 0
    assert capsys.readouterr().out.startswith("0 problem(s) in 9 Markdown file(s)")


def test_cli_exit_one_with_sorted_located_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write_tree(tmp_path / "docs", {**BASE, "z.md": "\n[x](nope.md)\n", "a.md": "OD-777\n"})
    pyproject = _pyproject_file(tmp_path / "pyproject.toml")
    args = ["--docs", str(tmp_path / "docs"), "--pyproject", str(pyproject)]
    assert cd.main(args) == 1
    first = capsys.readouterr().out
    assert first.splitlines()[:2] == [
        "a.md:1: DOC-ID undefined open decision 'OD-777'",
        "z.md:2: DOC-LINK broken link 'nope.md'",
    ]
    assert cd.main(args) == 1
    assert capsys.readouterr().out == first  # deterministic


def test_cli_exit_two_on_missing_docs(tmp_path: Path) -> None:
    assert cd.main(["--docs", str(tmp_path / "absent")]) == 2


def test_cli_does_not_modify_the_docs(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    _write_tree(docs, {**BASE, "z.md": "[x](nope.md)\n"})
    before = _digest(docs)
    cd.main(["--docs", str(docs), "--pyproject", str(_pyproject_file(tmp_path / "p.toml"))])
    assert _digest(docs) == before


def test_real_documentation_tree_passes(capsys: pytest.CaptureFixture[str]) -> None:
    code = cd.main(
        ["--docs", str(REPO_ROOT / "docs"), "--pyproject", str(REPO_ROOT / "pyproject.toml")]
    )
    assert code == 0, capsys.readouterr().out


# ------------------------------------------------------------------ DOC-CONTRACT: graph (C7, C9)

ARCH_GRAPH = """# Arch

## 5. Modules

### 5.2 Allowed dependencies

```mermaid
flowchart LR
    core["core"]
    assets["assets"] --> core
    accounting["accounting"] --> core & assets
    risk["risk"] --> core & accounting
```
"""

REPO_GRAPH = REPO.replace(
    "| C8 |",
    "| C7 | Layers | layered |\n| C9 | Forbidden (one contract per package) | graph |\n| C8 |",
)


def graph_pyproject(**overrides: Any) -> dict[str, Any]:
    allowed = {
        "core": set(),
        "assets": {"core"},
        "accounting": {"core", "assets"},
        "risk": {"core", "accounting"},
    }
    contracts: list[dict[str, Any]] = [{"id": "C1"}, {"id": "C2"}]
    contracts.append(
        {
            "id": "C7",
            "type": "layers",
            "layers": ["qeq.risk", "qeq.accounting", "qeq.assets", "qeq.core"],
        }
    )
    for node, deps in allowed.items():
        contracts.append(
            {
                "id": f"C9-{node}",
                "type": "forbidden",
                "source_modules": [f"qeq.{node}"],
                "forbidden_modules": sorted(
                    f"qeq.{n}" for n in allowed if n != node and n not in deps
                ),
                "allow_indirect_imports": True,
            }
        )
    by_id = {c["id"]: c for c in contracts}
    for cid, change in overrides.items():
        key = cid.replace("_", "-")
        if change is None:
            del by_id[key]
        else:
            by_id[key] = {**by_id[key], **change}
    return {"tool": {"importlinter": {"contracts": list(by_id.values())}}}


def graph_docs() -> cd.DocSet:
    return make(REPOSITORY_STRUCTURE_md=REPO_GRAPH, SYSTEM_ARCHITECTURE_md=ARCH_GRAPH)


def test_graph_parsed_from_architecture() -> None:
    graph, _ = cd.architecture_graph(graph_docs())
    assert graph == {
        "core": set(),
        "assets": {"core"},
        "accounting": {"core", "assets"},
        "risk": {"core", "accounting"},
    }


def test_graph_contracts_match() -> None:
    ds = graph_docs()
    pyproject = graph_pyproject()
    assert cd.check_graph_contracts(ds, pyproject) == []
    assert cd.check_contracts(ds, pyproject) == []


@pytest.mark.parametrize(
    ("overrides", "fragment"),
    [
        ({"C9_risk": None}, "C9-risk: missing"),
        # allows risk -> assets, which the graph does not
        ({"C9_risk": {"forbidden_modules": []}}, "not forbidden but should be: ['qeq.assets']"),
        # forbids accounting -> assets, which the graph allows
        (
            {"C9_accounting": {"forbidden_modules": ["qeq.assets", "qeq.risk"]}},
            "forbidden but allowed: ['qeq.assets']",
        ),
        ({"C9_assets": {"allow_indirect_imports": False}}, "allow_indirect_imports"),
        ({"C9_assets": {"type": "layers"}}, "must be a forbidden contract"),
        ({"C7": {"layers": ["qeq.risk", "qeq.accounting : qeq.assets", "qeq.core"]}}, "(':')"),
        (
            {"C7": {"layers": ["qeq.risk", "qeq.assets", "qeq.accounting", "qeq.core"]}},
            "allows accounting -> assets",
        ),
        ({"C7": {"layers": ["qeq.accounting", "qeq.assets", "qeq.core"]}}, "'risk'"),
    ],
)
def test_graph_contract_drift_is_reported(overrides: dict[str, Any], fragment: str) -> None:
    problems = cd.check_graph_contracts(graph_docs(), graph_pyproject(**overrides))
    assert problems, fragment
    assert all(p.rule == "DOC-CONTRACT" and p.path == "pyproject.toml" for p in problems)
    assert any(fragment in p.message for p in problems), [p.message for p in problems]


def test_unknown_graph_package_is_reported() -> None:
    pyproject = graph_pyproject()
    contracts = pyproject["tool"]["importlinter"]["contracts"]
    contracts.append({"id": "C9-ghost", "type": "forbidden"})
    problems = cd.check_graph_contracts(graph_docs(), pyproject)
    assert any("no package 'ghost'" in p.message for p in problems)


def test_problem_line_points_at_the_contract() -> None:
    text = (
        '[[tool.importlinter.contracts]]\nid = "C1"\n\n'
        '[[tool.importlinter.contracts]]\nid = "C9-risk"\n'
    )
    problems = cd.check_graph_contracts(
        graph_docs(), graph_pyproject(C9_risk={"forbidden_modules": []}), text
    )
    assert [p.line for p in problems] == [5]


def test_missing_architecture_graph_is_a_setup_problem() -> None:
    problems = cd.check_graph_contracts(make(REPOSITORY_STRUCTURE_md=REPO_GRAPH), graph_pyproject())
    assert [p.rule for p in problems] == ["DOC-SETUP"]
