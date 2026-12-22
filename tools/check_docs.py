"""QEQ documentation consistency checker (P1-I02).

Implements the documentation checks of ``docs/TESTING_STRATEGY.md`` §9 that
apply in Phase 1 (items 1-3 and 6-8) plus the section-reference check named
in ``docs/phase1/PHASE1_TASK_BREAKDOWN.md`` (P1-I02):

=================  ==========================================================
Rule               What fails
=================  ==========================================================
``DOC-LINK``       §9 item 1: a relative Markdown link whose target does not
                   exist.
``DOC-ID``         §9 item 2: a reference to an undefined ADR, phase
                   (``P0``-``P13``), open decision (``OD-...``) or requirement
                   (``FR-...``, ``NFR-...``).
``DOC-METRIC``     §9 item 3: a versioned ID (``name@N``) that is not defined
                   in the QUANT registry sections; ``alloc_...`` and ``fill_...``
                   IDs must appear in their owning documents (PORT, BT).
``DOC-SECTION``    A ``§`` reference to a section number that the target
                   document does not have.
``DOC-CONTRACT``   §9 item 6 (documentation side): every import contract in
                   REPO §4 that import-linter enforces (C1-C7) has a matching
                   contract in ``pyproject.toml``; C8 (custom test) and
                   contracts marked deferred (C6) have none; no undocumented
                   contract exists. The C9 contracts equal the directed graph
                   of SYSTEM_ARCHITECTURE §5.2, one per package, and every
                   graph edge points down the C7 layers. Enforcement itself is
                   the ``contracts`` nox session (import-linter).
``DOC-INVENTORY``  §9 item 7: the QUANT §3.4 inventory counts differ from the
                   IDs actually present in the sections they summarise.
``DOC-COUNT``      §9 item 8: a living document states a count of ADRs, metric
                   IDs, registered IDs, diagrams, Markdown files or required
                   deliverables that differs from the computed count.
``DOC-SETUP``      A document or table that a rule depends on is missing.
=================  ==========================================================

Items 4 and 5 of §9 start in P3 (they need the code registry) and are not
implemented here.

The checker only reads files. It makes no network access, writes nothing, and
its output is sorted, so the same tree always gives the same output.

Usage::

    python tools/check_docs.py [--docs DOCS_DIR] [--pyproject PYPROJECT]

Exit status: 0 = no problems, 1 = problems found, 2 = usage or I/O error.
"""

from __future__ import annotations

import argparse
import bisect
import io
import re
import sys
import tomllib
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

# --------------------------------------------------------------------------- model

ROADMAP = "DEVELOPMENT_ROADMAP.md"
OPEN_DECISIONS = "OPEN_DECISIONS.md"
PRD = "PRD.md"
QUANT = "QUANT_ENGINE_SPEC.md"
PORT = "PORTFOLIO_ENGINE_SPEC.md"
BT = "BACKTESTING_SPEC.md"
REPO = "REPOSITORY_STRUCTURE.md"
README = "README.md"

# Point-in-time records: their counts describe the tree when they were written,
# so DOC-COUNT does not apply to them (all other rules do).
HISTORICAL_PREFIXES = ("PHASE0_", "phase1/evidence/", "phase2/evidence/")

# Folders of phase planning documents; their stems work as section-reference prefixes.
PHASE_FOLDERS = ("phase1/", "phase2/")

NUMBER_WORDS = {
    word: value
    for value, word in enumerate(
        [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
            "twenty",
        ]
    )
}


@dataclass(frozen=True, order=True)
class Problem:
    """One finding, ordered by location so that output is deterministic."""

    path: str
    line: int
    rule: str
    message: str

    def format(self) -> str:
        return f"{self.path}:{self.line}: {self.rule} {self.message}"


@dataclass(frozen=True)
class Doc:
    path: str  # POSIX path relative to the docs root
    text: str
    _line_starts: tuple[int, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        starts = [0] + [m.end() for m in re.finditer(r"\n", self.text)]
        object.__setattr__(self, "_line_starts", tuple(starts))

    def line_of(self, offset: int) -> int:
        return bisect.bisect_right(self._line_starts, offset)

    @property
    def stem(self) -> str:
        return PurePosixPath(self.path).stem


@dataclass(frozen=True)
class DocSet:
    """All Markdown documents under the docs root, plus the other paths there."""

    docs: Mapping[str, Doc]
    paths: frozenset[str]  # every file and directory, POSIX, relative to the root

    @classmethod
    def from_texts(cls, texts: Mapping[str, str], extra_paths: Iterable[str] = ()) -> DocSet:
        docs = {p: Doc(p, t) for p, t in texts.items()}
        paths: set[str] = set(texts) | set(extra_paths)
        for p in list(paths):
            parent = PurePosixPath(p).parent
            while str(parent) != ".":
                paths.add(str(parent))
                parent = parent.parent
        return cls(docs, frozenset(paths))

    @classmethod
    def load(cls, root: Path) -> DocSet:
        texts: dict[str, str] = {}
        others: list[str] = []
        for path in sorted(root.rglob("*")):
            rel = path.relative_to(root).as_posix()
            if path.is_file() and path.suffix == ".md":
                texts[rel] = path.read_text(encoding="utf-8")
            else:
                others.append(rel)
        return cls.from_texts(texts, others)

    def get(self, path: str) -> Doc | None:
        return self.docs.get(path)

    def __iter__(self) -> Iterator[Doc]:
        return iter(self.docs[p] for p in sorted(self.docs))


def _setup(path: str, message: str) -> Problem:
    return Problem(path, 1, "DOC-SETUP", message)


# --------------------------------------------------------------------------- text helpers

_FENCE = re.compile(r"^(```|~~~)[^\n]*\n.*?^\1[ \t]*$", re.M | re.S)
_INLINE_CODE = re.compile(r"`[^`\n]*`")


def mask_code(text: str, *, inline: bool = False) -> str:
    """Blank fenced (and optionally inline) code, keeping offsets and newlines."""

    def blank(m: re.Match[str]) -> str:
        return re.sub(r"[^\n]", " ", m.group(0))

    text = _FENCE.sub(blank, text)
    return _INLINE_CODE.sub(blank, text) if inline else text


_HEADING = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$", re.M)
_NUMBERED = re.compile(r"(\d+(?:\.\d+)*)\.?(?:\s|$)")


@dataclass(frozen=True)
class Section:
    number: str | None
    title: str
    level: int
    start: int
    own_end: int  # next heading of any level
    end: int  # next heading of the same or a higher level


def sections(doc: Doc) -> list[Section]:
    text = mask_code(doc.text)
    heads = [(m.start(), len(m.group(1)), m.group(2)) for m in _HEADING.finditer(text)]
    out: list[Section] = []
    for i, (start, level, title) in enumerate(heads):
        own_end = heads[i + 1][0] if i + 1 < len(heads) else len(text)
        end = next((s for s, lv, _ in heads[i + 1 :] if lv <= level), len(text))
        m = _NUMBERED.match(title)
        out.append(Section(m.group(1) if m else None, title, level, start, own_end, end))
    return out


def section_numbers(doc: Doc) -> set[str]:
    return {s.number for s in sections(doc) if s.number and s.level >= 2}


def find_section(doc: Doc, number: str) -> Section | None:
    return next((s for s in sections(doc) if s.number == number and s.level >= 2), None)


def table_rows(text: str, start: int = 0, end: int | None = None) -> list[tuple[int, list[str]]]:
    """Return (offset, cells) for each Markdown table data row in text[start:end]."""
    rows: list[tuple[int, list[str]]] = []
    stop = len(text) if end is None else end
    for m in re.finditer(r"^\|(.*)\|[ \t]*$", text[start:stop], re.M):
        cells = [c.strip() for c in m.group(1).split("|")]
        if all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
            continue
        rows.append((start + m.start(), cells))
    return rows


def parse_count(token: str) -> int | None:
    token = token.strip("*").lower()
    if token.isdigit():
        return int(token)
    return NUMBER_WORDS.get(token)


# --------------------------------------------------------------------------- rule 1: links

_LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")


def check_links(ds: DocSet) -> list[Problem]:
    problems: list[Problem] = []
    for doc in ds:
        for m in _LINK.finditer(mask_code(doc.text, inline=True)):
            target = m.group(1)
            if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("#"):
                continue  # absolute URL, mailto:, or in-page anchor
            file_part = target.split("#", 1)[0].split("?", 1)[0]
            resolved = _normalise(PurePosixPath(doc.path).parent / file_part)
            if resolved is None or resolved not in ds.paths:
                problems.append(
                    Problem(doc.path, doc.line_of(m.start()), "DOC-LINK", f"broken link '{target}'")
                )
    return problems


def _normalise(path: PurePosixPath) -> str | None:
    parts: list[str] = []
    for part in path.parts:
        if part in ("", "."):
            continue
        if part == "..":
            if not parts:
                return None  # leaves the docs root
            parts.pop()
        else:
            parts.append(part)
    return "/".join(parts)


# --------------------------------------------------------------------------- rule 2: IDs


@dataclass(frozen=True)
class Definitions:
    adrs: frozenset[str]
    phases: frozenset[int]
    ods: frozenset[str]
    requirements: frozenset[str]


def collect_definitions(ds: DocSet) -> tuple[Definitions, list[Problem]]:
    problems: list[Problem] = []
    adrs = frozenset(
        m.group(1) for p in ds.paths if (m := re.fullmatch(r"adr/(\d{4})-[^/]+\.md", p))
    )
    if not adrs:
        problems.append(_setup("adr/", "no ADR files (adr/NNNN-*.md) found"))

    phases: set[int] = set()
    if (roadmap := ds.get(ROADMAP)) is None:
        problems.append(_setup(ROADMAP, "missing; phases cannot be checked"))
    else:
        for s in sections(roadmap):
            if (m := re.match(r"P(\d+)\b", s.title)) and s.level >= 2:
                phases.add(int(m.group(1)))

    ods: set[str] = set()
    if (od := ds.get(OPEN_DECISIONS)) is None:
        problems.append(_setup(OPEN_DECISIONS, "missing; OD references cannot be checked"))
    else:
        ods = {m.group(1) for m in re.finditer(r"^\|\s*(OD-\d{3})\b", od.text, re.M)}

    reqs: set[str] = set()
    if (prd := ds.get(PRD)) is None:
        problems.append(_setup(PRD, "missing; requirement references cannot be checked"))
    else:
        reqs = {
            m.group(1)
            for m in re.finditer(r"^\|\s*(FR-[A-Z]+-\d{3}|NFR-\d{3})\s*\|", prd.text, re.M)
        }
    return Definitions(adrs, frozenset(phases), frozenset(ods), frozenset(reqs)), problems


_ADR_REF = re.compile(r"\bADR-(\d{4})\b")
_PHASE_REF = re.compile(r"(?<![\w.])P(\d{1,3})\b(?!\.\d)")
_OD_REF = re.compile(r"\bOD-\d{3}\b")
_REQ_REF = re.compile(r"\b(?:FR-[A-Z]+-\d{3}|NFR-\d{3})\b")
_REQ_RANGE = re.compile(
    r"\b(FR-[A-Z]+|NFR)-(\d{3})\s*(?:\u2026|\.\.\.|\u2013|to)\s*(?:\1-)?(\d{3})\b"
)


def check_ids(ds: DocSet) -> list[Problem]:
    defs, problems = collect_definitions(ds)
    for doc in ds:
        text = doc.text
        if defs.adrs:
            for m in _ADR_REF.finditer(text):
                if m.group(1) not in defs.adrs:
                    problems.append(_id(doc, m, f"undefined ADR '{m.group(0)}'"))
        if defs.phases:
            for m in _PHASE_REF.finditer(text):
                if int(m.group(1)) not in defs.phases:
                    problems.append(_id(doc, m, f"undefined phase '{m.group(0)}'"))
        if defs.ods:
            for m in _OD_REF.finditer(text):
                if m.group(0) not in defs.ods:
                    problems.append(_id(doc, m, f"undefined open decision '{m.group(0)}'"))
        if defs.requirements:
            for m in _REQ_REF.finditer(text):
                if m.group(0) not in defs.requirements:
                    problems.append(_id(doc, m, f"undefined requirement '{m.group(0)}'"))
            for m in _REQ_RANGE.finditer(text):
                for number in (m.group(2), m.group(3)):
                    rid = f"{m.group(1)}-{number}"
                    if rid not in defs.requirements:
                        problems.append(_id(doc, m, f"undefined requirement range end '{rid}'"))
    return problems


def _id(doc: Doc, m: re.Match[str], message: str) -> Problem:
    return Problem(doc.path, doc.line_of(m.start()), "DOC-ID", message)


# --------------------------------------------------------------------------- QUANT registry

_VERSIONED_ID = re.compile(r"(?<![\w.@/-])([a-z][a-z0-9_]*@\d+)\b")
_SECTION_TOKEN = re.compile(r"§(\d+(?:\.\d+)*)(?:\s*[\u2013-]\s*§?(\d+(?:\.\d+)*))?")


@dataclass(frozen=True)
class InventoryRow:
    offset: int
    group: str
    sections: tuple[str, ...]
    ids_cell: str
    count: int | None
    is_total: bool
    is_breakdown: bool  # rows starting with "—" refine a group and are not summed


def expand_section_token(first: str, last: str | None) -> list[str]:
    if last is None:
        return [first]
    a, b = first.split("."), last.split(".")
    if len(a) != len(b) or a[:-1] != b[:-1] or int(b[-1]) < int(a[-1]):
        return [first, last]
    prefix = a[:-1]
    return [".".join([*prefix, str(n)]) for n in range(int(a[-1]), int(b[-1]) + 1)]


def inventory_rows(quant: Doc) -> list[InventoryRow] | None:
    sec = find_section(quant, "3.4")
    if sec is None:
        return None
    rows: list[InventoryRow] = []
    for offset, cells in table_rows(quant.text, sec.start, sec.own_end):
        if len(cells) < 4 or cells[0].lower() == "group":
            continue
        group, section_cell, ids_cell, count_cell = cells[:4]
        tokens = list(_SECTION_TOKEN.finditer(section_cell))
        # "§6 (summary table §6.23)": the first token names the section summarised
        nums = expand_section_token(tokens[0].group(1), tokens[0].group(2)) if tokens else []
        rows.append(
            InventoryRow(
                offset=offset,
                group=group,
                sections=tuple(nums),
                ids_cell=ids_cell,
                count=parse_count(count_cell),
                is_total="total" in group.lower(),
                is_breakdown=group.startswith("\u2014"),
            )
        )
    return rows


def ids_in(text: str) -> set[str]:
    return {m.group(1) for m in _VERSIONED_ID.finditer(text)}


def section_ids(quant: Doc, number: str, exclude: Iterable[str]) -> set[str] | None:
    """IDs in section `number` (with subsections), minus subsections in `exclude`."""
    sec = find_section(quant, number)
    if sec is None:
        return None
    text = quant.text
    found = ids_in(text[sec.start : sec.end])
    for other in exclude:
        sub = find_section(quant, other)
        if sub is not None and sec.start < sub.start < sec.end:
            found -= ids_in(text[sub.start : sub.end])
    return found


def registry_groups(quant: Doc) -> list[tuple[InventoryRow, set[str] | None]]:
    """Each §3.4 row with the IDs found for it.

    A group row counts the distinct IDs mentioned anywhere in its section(s),
    excluding nested sections that are themselves group rows (§7 excludes §7.1
    and §7.2). A breakdown row ("— added in ...") counts only IDs named in the
    headings of its sections, because those sections also mention earlier IDs.
    Rows without a section reference are not checked mechanically.
    """
    rows = inventory_rows(quant) or []
    group_rows = [r for r in rows if not r.is_total and r.sections]
    top_sections = [s for r in group_rows if not r.is_breakdown for s in r.sections]
    out: list[tuple[InventoryRow, set[str] | None]] = []
    for row in group_rows:
        found: set[str] | None = set()
        for number in row.sections:
            if row.is_breakdown:
                got = heading_ids(quant, number)
            else:
                others = [s for s in top_sections if s != number]
                got = section_ids(quant, number, others)
            if got is None or found is None:
                found = None
            else:
                found |= got
        out.append((row, found))
    return out


def heading_ids(quant: Doc, number: str) -> set[str] | None:
    """IDs named in the headings of section `number` and its subsections."""
    sec = find_section(quant, number)
    if sec is None:
        return None
    return {
        vid for s in sections(quant) if sec.start <= s.start < sec.end for vid in ids_in(s.title)
    }


def registry_ids(quant: Doc) -> set[str]:
    ids: set[str] = set()
    for row, found in registry_groups(quant):
        if not row.is_breakdown and found:
            ids |= found
    return ids


# --------------------------------------------------------------------------- rule 3: metric IDs

OWNERS = {"alloc_": PORT, "fill_": BT}


def check_metric_ids(ds: DocSet) -> list[Problem]:
    quant = ds.get(QUANT)
    if quant is None:
        return [_setup(QUANT, "missing; metric IDs cannot be checked")]
    defined = registry_ids(quant)
    if not defined:
        return [_setup(QUANT, "no registered IDs found via the §3.4 inventory")]
    owner_ids = {
        prefix: ids_in(doc.text) if (doc := ds.get(owner)) else set()
        for prefix, owner in OWNERS.items()
    }
    problems: list[Problem] = []
    for doc in ds:
        for m in _VERSIONED_ID.finditer(doc.text):
            vid = m.group(1)
            prefix = next((p for p in OWNERS if vid.startswith(p)), None)
            if prefix is not None:
                if doc.path != OWNERS[prefix] and vid not in owner_ids[prefix]:
                    problems.append(
                        Problem(
                            doc.path,
                            doc.line_of(m.start()),
                            "DOC-METRIC",
                            f"'{vid}' is not defined in its owning document {OWNERS[prefix]}",
                        )
                    )
            elif vid not in defined:
                problems.append(
                    Problem(
                        doc.path,
                        doc.line_of(m.start()),
                        "DOC-METRIC",
                        f"'{vid}' is not a registered ID in {QUANT} (§3.4 sections)",
                    )
                )
    return problems


# --------------------------------------------------------------------------- section references


def abbreviations(ds: DocSet) -> tuple[dict[str, str], list[Problem]]:
    """Map reference prefixes to documents.

    Prefixes are the abbreviations defined in the docs README table whose header
    starts with "Abbreviation", plus the stem of every top-level and phase-planning
    (``PHASE_FOLDERS``) document (e.g. ``SYSTEM_ARCHITECTURE``).
    """
    mapping: dict[str, str] = {}
    for doc in ds:
        if doc.path.count("/") == 0 or doc.path.startswith(PHASE_FOLDERS):
            mapping.setdefault(doc.stem, doc.path)
    readme = ds.get(README)
    if readme is None:
        return mapping, [_setup(README, "missing; section-reference abbreviations unknown")]
    rows = table_rows(readme.text)
    header = next((i for i, (_, c) in enumerate(rows) if c[0].lower().startswith("abbrev")), None)
    if header is None:
        return mapping, [_setup(README, "no 'Abbreviation' table for section references")]
    problems: list[Problem] = []
    for offset, cells in rows[header + 1 :]:
        abbr = cells[0].strip("`")
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", abbr):
            break  # end of the abbreviation table
        link = re.search(r"\]\(([^)#]+)", cells[1]) if len(cells) > 1 else None
        target = link.group(1) if link else (cells[1].strip("`") if len(cells) > 1 else "")
        if target not in ds.docs:
            problems.append(
                Problem(
                    README,
                    readme.line_of(offset),
                    "DOC-SECTION",
                    f"abbreviation '{abbr}' points to unknown document '{target}'",
                )
            )
            continue
        mapping[abbr] = target
    return mapping, problems


def check_section_refs(ds: DocSet) -> list[Problem]:
    mapping, problems = abbreviations(ds)
    keys = sorted(mapping, key=len, reverse=True)
    prefix = (
        r"(?:`?(?P<pfx>" + "|".join(map(re.escape, keys)) + r")(?:\.md)?`?\s+)?" if keys else ""
    )
    pattern = re.compile(
        prefix + r"(?<![\w§])§(?P<first>\d+(?:\.\d+)*)"
        r"(?P<rest>(?:\s*[\u2013-]\s*§?\d+(?:\.\d+)*)?(?:,\s*§\d+(?:\.\d+)*(?:\s*[\u2013-]\s*§?\d+(?:\.\d+)*)?)*)"
    )
    numbers_cache: dict[str, set[str]] = {}
    for doc in ds:
        for m in pattern.finditer(mask_code(doc.text)):
            pfx = m.groupdict().get("pfx")
            target = mapping[pfx] if pfx else doc.path
            if target not in numbers_cache:
                numbers_cache[target] = section_numbers(ds.docs[target])
            wanted = [m.group("first"), *re.findall(r"§?(\d+(?:\.\d+)*)", m.group("rest") or "")]
            for number in wanted:
                if number not in numbers_cache[target]:
                    problems.append(
                        Problem(
                            doc.path,
                            doc.line_of(m.start()),
                            "DOC-SECTION",
                            f"'{m.group(0).strip()}': {target} has no section {number}",
                        )
                    )
    return problems


# --------------------------------------------------------------------------- rule 6: contracts


def check_contracts(
    ds: DocSet, pyproject: Mapping[str, object] | None, pyproject_text: str = ""
) -> list[Problem]:
    repo = ds.get(REPO)
    if repo is None:
        return [_setup(REPO, "missing; import contracts cannot be checked")]
    sec = next((s for s in sections(repo) if "import contracts" in s.title.lower()), None)
    if sec is None:
        return [_setup(REPO, "no 'Import contracts' section")]
    documented: dict[str, tuple[int, bool]] = {}
    for offset, cells in table_rows(repo.text, sec.start, sec.end):
        if len(cells) >= 2 and re.fullmatch(r"C\d+", cells[0]):
            kind = cells[1].lower()
            # C8 is enforced by a custom test; a "deferred" contract has no target yet
            # (C6 until OD-011). Neither may appear in the import-linter configuration.
            by_test = "convention" in kind or "test" in kind or "deferred" in kind
            documented[cells[0]] = (repo.line_of(offset), by_test)
    if not documented:
        return [_setup(REPO, "no contract rows (C1, C2, \u2026) in the import-contracts table")]
    if pyproject is None:
        return [_setup("pyproject.toml", "not found; import-linter contracts cannot be checked")]

    tool = pyproject.get("tool")
    linter = tool.get("importlinter") if isinstance(tool, dict) else None
    contracts = linter.get("contracts") if isinstance(linter, dict) else None
    if not isinstance(contracts, list):
        return [Problem("pyproject.toml", 1, "DOC-CONTRACT", "no [tool.importlinter] contracts")]
    ids = [str(c.get("id", "")) for c in contracts if isinstance(c, dict)]

    def family(cid: str) -> str:
        return cid.split("-", 1)[0]

    problems: list[Problem] = []
    for cid in sorted(documented, key=lambda c: int(c[1:])):
        line, by_test = documented[cid]
        mapped = [i for i in ids if family(i) == cid]
        if by_test and mapped:
            problems.append(
                Problem(
                    REPO,
                    line,
                    "DOC-CONTRACT",
                    f"{cid} is enforced by a custom test or deferred, but pyproject.toml defines "
                    f"import-linter contract(s) {mapped}",
                )
            )
        if not by_test and not mapped:
            problems.append(
                Problem(REPO, line, "DOC-CONTRACT", f"{cid} has no import-linter contract")
            )
    for i in ids:
        if family(i) not in documented:
            problems.append(
                Problem(
                    "pyproject.toml",
                    _contract_line(pyproject_text, i),
                    "DOC-CONTRACT",
                    f"import-linter contract '{i or '(no id)'}' is not documented in {REPO} §4",
                )
            )
    return problems


# --------------------------------------------------------------------------- rule 6: graph

ARCH = "SYSTEM_ARCHITECTURE.md"
GRAPH_FAMILY = "C9"  # one forbidden contract per package: C9-<package>
_MERMAID = re.compile(r"^```mermaid[ \t]*\n(.*?)^```", re.M | re.S)
_GRAPH_LINE = re.compile(r"^\s*(\w+)(?:\[[^\]]*\])?\s*(?:-->\s*(.+?))?\s*$")


def architecture_graph(ds: DocSet) -> tuple[dict[str, set[str]] | None, int]:
    """The 'may import' graph of SYSTEM_ARCHITECTURE §5.2 and the line it starts on."""
    arch = ds.get(ARCH)
    if arch is None:
        return None, 1
    sec = find_section(arch, "5.2")
    if sec is None:
        return None, 1
    m = _MERMAID.search(arch.text, sec.start, sec.own_end)
    if m is None:
        return None, arch.line_of(sec.start)
    graph: dict[str, set[str]] = {}
    for line in m.group(1).splitlines():
        g = _GRAPH_LINE.match(line)
        if g is None or g.group(1) in ("flowchart", "graph"):
            continue
        targets = {t.strip() for t in g.group(2).split("&")} if g.group(2) else set()
        graph.setdefault(g.group(1), set()).update(targets)
        for t in targets:
            graph.setdefault(t, set())
    return (graph or None), arch.line_of(m.start())


def _contract_line(text: str, cid: str) -> int:
    m = re.search(rf'^id\s*=\s*"{re.escape(cid)}"', text, re.M)
    return text.count("\n", 0, m.start()) + 1 if m else 1


def check_graph_contracts(
    ds: DocSet, pyproject: Mapping[str, object] | None, pyproject_text: str = ""
) -> list[Problem]:
    """C7 and C9 must match the SYSTEM_ARCHITECTURE §5.2 graph exactly.

    * C9: for every package there is one forbidden contract ``C9-<package>`` whose
      source is that package and whose forbidden set is every other package the
      graph does not allow it to import (direct imports, so indirect imports are
      allowed); there is no C9 contract for an unknown package.
    * C7: every package of the graph is in a layer, no layer lets siblings import
      each other (no ``:``), and every edge of the graph points to a lower layer, so
      C7 never forbids an import the graph allows.
    """
    repo = ds.get(REPO)
    if repo is None or pyproject is None:
        return []  # reported by check_contracts
    documented = {
        cells[0] for _, cells in table_rows(repo.text) if cells and re.fullmatch(r"C\d+", cells[0])
    }
    tool = pyproject.get("tool")
    linter = tool.get("importlinter") if isinstance(tool, dict) else None
    raw = linter.get("contracts") if isinstance(linter, dict) else None
    contracts = {
        str(c.get("id")): c for c in (raw if isinstance(raw, list) else []) if isinstance(c, dict)
    }
    has_c7 = isinstance(contracts.get("C7"), dict) and contracts["C7"].get("type") == "layers"
    if GRAPH_FAMILY not in documented and not has_c7:
        return []
    graph, graph_line = architecture_graph(ds)
    if graph is None:
        return [Problem(ARCH, graph_line, "DOC-SETUP", "no Mermaid graph in §5.2")]
    nodes = set(graph)
    problems: list[Problem] = []

    def report(cid: str, message: str) -> None:
        line = _contract_line(pyproject_text, cid)
        problems.append(Problem("pyproject.toml", line, "DOC-CONTRACT", f"{cid}: {message}"))

    if GRAPH_FAMILY in documented:
        for node in sorted(nodes):
            cid = f"{GRAPH_FAMILY}-{node}"
            c = contracts.get(cid)
            if c is None:
                report(cid, f"missing; {ARCH} §5.2 has package '{node}'")
                continue
            expected = {f"qeq.{n}" for n in nodes - graph[node] - {node}}
            actual = c.get("forbidden_modules")
            actual_set = {str(x) for x in actual} if isinstance(actual, list) else set()
            if c.get("type") != "forbidden" or c.get("source_modules") != [f"qeq.{node}"]:
                report(cid, f"must be a forbidden contract with source ['qeq.{node}']")
            if actual_set != expected:
                missing = sorted(expected - actual_set)
                extra = sorted(actual_set - expected)
                report(
                    cid,
                    f"forbidden modules differ from {ARCH} §5.2; "
                    f"not forbidden but should be: {missing}; forbidden but allowed: {extra}",
                )
            if c.get("allow_indirect_imports") is not True:
                report(cid, "must set allow_indirect_imports = true (the graph is direct)")
        for cid in sorted(contracts):
            if cid.startswith(f"{GRAPH_FAMILY}-") and cid[len(GRAPH_FAMILY) + 1 :] not in nodes:
                report(cid, f"no package '{cid[len(GRAPH_FAMILY) + 1 :]}' in {ARCH} §5.2")

    if has_c7:
        layers = contracts["C7"].get("layers")
        index: dict[str, int] = {}
        for i, layer in enumerate(layers if isinstance(layers, list) else []):
            text = str(layer)
            if ":" in text:
                report("C7", f"layer '{text}' lets siblings import each other (':')")
            for name in re.split(r"[|:]", text):
                index[name.strip().removeprefix("qeq.")] = i
        for node in sorted(nodes - set(index)):
            report("C7", f"package '{node}' of {ARCH} §5.2 is in no layer")
        for src in sorted(nodes):
            for dst in sorted(graph[src]):
                if src in index and dst in index and index[src] >= index[dst]:
                    report(
                        "C7",
                        f"{ARCH} §5.2 allows {src} -> {dst}, but layer {index[src]} "
                        f"is not above layer {index[dst]}",
                    )
    return problems


# --------------------------------------------------------------------------- rule 7: inventory


def check_inventory(ds: DocSet) -> list[Problem]:
    quant = ds.get(QUANT)
    if quant is None:
        return [_setup(QUANT, "missing; registry inventory cannot be checked")]
    rows = inventory_rows(quant)
    if not rows:
        return [_setup(QUANT, "no §3.4 registry inventory table")]
    problems: list[Problem] = []

    def report(row: InventoryRow, message: str) -> None:
        problems.append(Problem(QUANT, quant.line_of(row.offset), "DOC-INVENTORY", message))

    summed = 0
    union: set[str] = set()
    for row, found in registry_groups(quant):
        if found is None:
            report(row, f"'{row.group}': section(s) {', '.join(row.sections)} not found")
            continue
        if row.count is not None and row.count != len(found):
            report(row, f"'{row.group}': states {row.count}, sections contain {len(found)} IDs")
        listed = ids_in(row.ids_cell)
        for vid in sorted(listed - found):
            report(row, f"'{row.group}': lists '{vid}', which is not in its section(s)")
        if not row.is_breakdown:
            summed += row.count or 0
            union |= found
    total = next((r for r in rows if r.is_total), None)
    if total is None:
        problems.append(Problem(QUANT, 1, "DOC-INVENTORY", "no total row in §3.4"))
    elif total.count != summed or total.count != len(union):
        report(
            total,
            f"total states {total.count}; group counts sum to {summed}; "
            f"{len(union)} distinct IDs found",
        )
    return problems


# --------------------------------------------------------------------------- rule 8: counts

_COUNT_WORD = r"(\d+|" + "|".join(NUMBER_WORDS) + r")"


def computed_counts(ds: DocSet) -> dict[str, int | None]:
    quant = ds.get(QUANT)
    groups = registry_groups(quant) if quant else []
    first = next((f for r, f in groups if not r.is_breakdown), None)
    return {
        "ADRs": sum(1 for p in ds.paths if re.fullmatch(r"adr/\d{4}-[^/]+\.md", p)),
        "metric IDs": len(first) if first is not None else None,
        "registered IDs": len(registry_ids(quant)) if quant else None,
        "diagrams": sum(len(re.findall(r"^```mermaid[ \t]*$", d.text, re.M | re.I)) for d in ds),
        "Markdown files": len(ds.docs),
        "required deliverables": required_deliverables(ds),
    }


def required_deliverables(ds: DocSet) -> int | None:
    """Numbered rows of the README document table minus the named additions."""
    readme = ds.get(README)
    if readme is None:
        return None
    numbered = [c for _, c in table_rows(readme.text) if c and re.fullmatch(r"\d+", c[0])]
    para = re.search(r"^.*additions beyond the.*$", readme.text, re.M)
    if not numbered or para is None:
        return None
    additions = set(re.findall(r"`([^`]+\.md)`", para.group(0)))
    return len(numbered) - len(additions)


_COUNT_PATTERNS: Sequence[tuple[str, re.Pattern[str]]] = [
    ("ADRs", re.compile(_COUNT_WORD + r"\s+ADRs\b", re.I)),
    ("metric IDs", re.compile(_COUNT_WORD + r"\s+metric IDs\b", re.I)),
    ("registered IDs", re.compile(_COUNT_WORD + r"\s+registered IDs\b", re.I)),
    ("diagrams", re.compile(_COUNT_WORD + r"\s+(?:Mermaid\s+)?diagrams\b", re.I)),
    ("Markdown files", re.compile(_COUNT_WORD + r"\s+Markdown files\b", re.I)),
    ("required deliverables", re.compile(_COUNT_WORD + r"\s+required deliverables\b", re.I)),
]


def check_counts(ds: DocSet) -> list[Problem]:
    counts = computed_counts(ds)
    problems: list[Problem] = []
    for doc in ds:
        if doc.path.startswith(HISTORICAL_PREFIXES):
            continue
        text = mask_code(doc.text)
        logs = [(s.start, s.end) for s in sections(doc) if "change log" in s.title.lower()]
        for kind, pattern in _COUNT_PATTERNS:
            for m in pattern.finditer(text):
                if any(a <= m.start() < b for a, b in logs):
                    continue
                stated = parse_count(m.group(1))
                actual = counts[kind]
                if actual is None:
                    problems.append(
                        Problem(
                            doc.path,
                            doc.line_of(m.start()),
                            "DOC-SETUP",
                            f"cannot compute the number of {kind}",
                        )
                    )
                elif stated != actual:
                    problems.append(
                        Problem(
                            doc.path,
                            doc.line_of(m.start()),
                            "DOC-COUNT",
                            f"states {stated} {kind}; computed {actual}",
                        )
                    )
    return problems


# --------------------------------------------------------------------------- driver

Rule = Callable[[DocSet], list[Problem]]
RULES: Sequence[tuple[str, Rule]] = [
    ("DOC-LINK", check_links),
    ("DOC-ID", check_ids),
    ("DOC-METRIC", check_metric_ids),
    ("DOC-SECTION", check_section_refs),
    ("DOC-INVENTORY", check_inventory),
    ("DOC-COUNT", check_counts),
]


def run_checks(
    ds: DocSet, pyproject: Mapping[str, object] | None, pyproject_text: str = ""
) -> list[Problem]:
    found: set[Problem] = set()
    for _, rule in RULES:
        found.update(rule(ds))
    found.update(check_contracts(ds, pyproject, pyproject_text))
    found.update(check_graph_contracts(ds, pyproject, pyproject_text))
    return sorted(found)


def main(argv: Sequence[str] | None = None) -> int:
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="QEQ documentation consistency checker")
    parser.add_argument("--docs", type=Path, default=repo_root / "docs")
    parser.add_argument("--pyproject", type=Path, default=repo_root / "pyproject.toml")
    args = parser.parse_args(argv)
    # Messages quote document text; never fail on a console that cannot show it.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="backslashreplace")
    try:
        if not args.docs.is_dir():
            print(f"error: docs directory not found: {args.docs}", file=sys.stderr)
            return 2
        ds = DocSet.load(args.docs)
        pyproject_text = (
            args.pyproject.read_text(encoding="utf-8") if args.pyproject.is_file() else ""
        )
        pyproject = tomllib.loads(pyproject_text) if pyproject_text else None
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    problems = run_checks(ds, pyproject, pyproject_text)
    for problem in problems:
        print(problem.format())
    print(
        f"{len(problems)} problem(s) in {len(ds.docs)} Markdown file(s); "
        f"rules: {', '.join([name for name, _ in RULES] + ['DOC-CONTRACT'])}"
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
