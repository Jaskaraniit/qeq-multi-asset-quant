"""QEQ static architecture checks (P1-I05, P1-I07, P1-I09): rules no runtime test can catch.

Rule ``FLOAT-BOUNDARY`` (P1-I09; AC-P1-11, ADR-0008): conversion to binary floating
point happens only in ``qeq.core.analytics.to_analytics_float``, ``to_analytics_array``
and ``decimal_column_to_float64`` (the bodies of those top-level functions). Everywhere else
in ``src/qeq`` the checker reports:

* a call ``float(...)``, and ``float`` passed as a positional argument (``map(float, xs)``)
  to anything but ``isinstance`` and ``issubclass``;
* a call of a NumPy float type (``numpy.float64(...)``, ``numpy.float32``, ``numpy.double``
  ...);
* a ``dtype=`` keyword, or the first argument of ``.astype(...)``, that names a float type
  (``float``, a NumPy float type, or a string such as ``"float64"`` or ``"f8"``);
* a call of ``.__float__()``;
* any use of a PyArrow float type (``pyarrow.float64`` ...), and ``.cast(...)`` or
  ``target_type=`` with the name of a float type, because PyArrow's conversion from decimal
  is not correctly rounded (P2-D03).

The rule is syntactic: it does not know argument types, so it is stricter than "no
Decimal-to-float conversion" (any float conversion is reported). Float *annotations* and
``isinstance(x, float)`` checks are not conversions and are not reported.

Rule ``RANDOMNESS`` (P1-I07; PHASE1_TEST_STRATEGY §3, IG-7): randomness only through an
injected :class:`qeq.core.ports.RandomSource`. Forbidden in ``src/qeq``: the ``random``
module and ``numpy.random`` (any use, including the import), ``secrets.*``,
``os.urandom`` and ``os.getrandom``. Only the directly defined methods of
``qeq.core.ids.SystemRandomSource`` may use ``secrets``.

Rule ``UUID-GEN`` (P1-I07): UUIDs only through :class:`qeq.core.ports.IdGenerator`.
``uuid.uuid1``, ``uuid3``, ``uuid4``, ``uuid5``, ``uuid6``, ``uuid7``, ``uuid8`` and
``uuid.getnode`` are forbidden everywhere in ``src/qeq``; the QEQ generator builds the
UUIDv7 bits itself.

Rule ``WALL-CLOCK`` (AC-P1-07; PHASE1_TEST_STRATEGY §3): only
``qeq.core.time.SystemClock`` may read the wall clock. Everywhere else in
``src/qeq`` the following are forbidden:

* ``datetime.now``, ``datetime.utcnow`` and ``datetime.today`` (``datetime.datetime``);
* ``date.today`` (``datetime.date``);
* ``time.time`` and ``time.time_ns``.

The check reads the syntax tree of every ``.py`` file, so it sees through import
aliases (``import datetime as dt``; ``from datetime import datetime as DT``;
``from time import time as now``). It reports every *reference*, not only calls,
because a reference such as ``field(default_factory=time.time)`` reads the clock
later. It also reports ``getattr(obj, "<name>")`` with a literal name,
``from time import time`` and ``from datetime import *`` / ``from time import *``
(which would hide the source of a name).

The exemption covers only the body of a method defined directly in the top-level
class ``SystemClock`` of ``qeq/core/time.py``. It does not cover that class's own
body, a nested class, a nested function or lambda, or a method's decorators,
default values or annotations (those run when the module is imported).

Limits: an import made through ``importlib`` or ``__import__``, a lookup through
``builtins.getattr``, ``operator.attrgetter`` or ``vars()``, and a name rebound in a
way only visible at run time are not followed. Names are tracked per file, not
per scope, so a local variable that shadows an imported module is treated
conservatively as that module.

Usage::

    python tools/check_static.py [--root src/qeq]

Exit status: 0 = no problem, 1 = a rule is broken, 2 = usage error.
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

DEFAULT_ROOT = Path("src/qeq")
RULES = ("WALL-CLOCK", "RANDOMNESS", "UUID-GEN", "FLOAT-BOUNDARY")

#: Fully qualified names that read the wall clock.
FORBIDDEN: frozenset[str] = frozenset(
    {
        "datetime.datetime.now",
        "datetime.datetime.utcnow",
        "datetime.datetime.today",
        "datetime.date.today",
        "time.time",
        "time.time_ns",
    }
)
#: ``uuid`` functions that generate UUIDs (rule UUID-GEN).
UUID_GENERATORS: frozenset[str] = frozenset(
    {f"uuid.uuid{n}" for n in (1, 3, 4, 5, 6, 7, 8)} | {"uuid.getnode"}
)
#: Modules whose names the resolver tracks (top-level package names).
TRACKED_MODULES: frozenset[str] = frozenset(
    {"datetime", "time", "random", "secrets", "os", "numpy", "uuid", "pyarrow"}
)
#: The one place allowed to read the wall clock: (path relative to the root's
#: parent, i.e. ``qeq/...``, and the top-level class whose directly defined
#: methods may read it).
ALLOWED: tuple[PurePosixPath, str] = (PurePosixPath("qeq/core/time.py"), "SystemClock")
#: The one place allowed to draw operating-system randomness.
ALLOWED_RANDOMNESS: tuple[PurePosixPath, str] = (
    PurePosixPath("qeq/core/ids.py"),
    "SystemRandomSource",
)
#: The functions allowed to convert to float (rule FLOAT-BOUNDARY).
ALLOWED_FLOAT: tuple[PurePosixPath, frozenset[str]] = (
    PurePosixPath("qeq/core/analytics.py"),
    frozenset({"to_analytics_float", "to_analytics_array", "decimal_column_to_float64"}),
)
#: NumPy float types, fully qualified.
NUMPY_FLOATS: frozenset[str] = frozenset(
    f"numpy.{name}"
    for name in (
        "float16",
        "float32",
        "float64",
        "float128",
        "half",
        "single",
        "double",
        "longdouble",
        "float_",
    )
)
#: Arrow float types, fully qualified.
ARROW_FLOATS: frozenset[str] = frozenset(
    f"pyarrow.{name}" for name in ("float16", "float32", "float64")
)
_FLOAT_DTYPE_TEXT = re.compile(
    r"[<>=|]?(?:float(?:16|32|64|128)?|half|single|double|longdouble|f[248]?|d)"
)
_MESSAGES: dict[str, str] = {
    "FLOAT-BOUNDARY": "converts to float; only qeq.core.analytics.to_analytics_float/_array may",
    "WALL-CLOCK": "reads the wall clock; only SystemClock may (inject a Clock)",
    "RANDOMNESS": "draws randomness; only SystemRandomSource may (inject a RandomSource)",
    "UUID-GEN": "generates a UUID; use an IdGenerator",
}
_STAR_RULES: dict[str, str] = {
    "datetime": "WALL-CLOCK",
    "time": "WALL-CLOCK",
    "random": "RANDOMNESS",
    "secrets": "RANDOMNESS",
    "os": "RANDOMNESS",
    "numpy": "RANDOMNESS",
    "uuid": "UUID-GEN",
    "pyarrow": "FLOAT-BOUNDARY",
}


def rule_of(qualified: str | None) -> str | None:
    """The rule a fully qualified name breaks, or ``None``."""
    if qualified is None:
        return None
    if qualified in FORBIDDEN:
        return "WALL-CLOCK"
    if qualified in {
        "random",
        "numpy.random",
        "os.urandom",
        "os.getrandom",
    } or qualified.startswith(("random.", "numpy.random.", "secrets.")):
        return "RANDOMNESS"
    if qualified in UUID_GENERATORS:
        return "UUID-GEN"
    return None


@dataclass(frozen=True, order=True)
class Problem:
    path: str
    line: int
    col: int
    rule: str
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}:{self.col}: {self.rule} {self.message}"


class _StaticVisitor(ast.NodeVisitor):
    def __init__(
        self,
        display_path: str,
        allowed_classes: dict[str, str],
        allowed_functions: dict[str, frozenset[str]] | None = None,
    ) -> None:
        self.display_path = display_path
        self.allowed_classes = allowed_classes
        self.allowed_functions = allowed_functions or {}
        self.names: dict[str, str] = {}
        # Lexical scopes from the module down: ("class", name), ("def", name) or
        # ("lambda", "<lambda>").
        self.scopes: list[tuple[str, str]] = []
        self.problems: list[Problem] = []

    # -- name resolution ---------------------------------------------------
    def _qualify(self, node: ast.expr) -> str | None:
        if isinstance(node, ast.Name):
            return self.names.get(node.id)
        if isinstance(node, ast.Attribute):
            base = self._qualify(node.value)
            return None if base is None else f"{base}.{node.attr}"
        return None

    def _allowed(self, rule: str) -> bool:
        """True only in the body of a method defined directly in the rule's allowed class,
        or in the body of one of the rule's allowed top-level functions."""
        functions = self.allowed_functions.get(rule)
        if functions is not None:
            return (
                len(self.scopes) == 1
                and self.scopes[0][0] == "def"
                and self.scopes[0][1] in functions
            )
        allowed_class = self.allowed_classes.get(rule)
        return (
            allowed_class is not None
            and len(self.scopes) == 2
            and self.scopes[0] == ("class", allowed_class)
            and self.scopes[1][0] == "def"
        )

    def _report(self, node: ast.AST, what: str, rule: str) -> None:
        if self._allowed(rule):
            return
        self.problems.append(
            Problem(
                self.display_path,
                getattr(node, "lineno", 0),
                getattr(node, "col_offset", 0) + 1,
                rule,
                f"{what} {_MESSAGES[rule]}",
            )
        )

    # -- imports -------------------------------------------------------------
    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            top = alias.name.split(".")[0]
            if top in TRACKED_MODULES:
                if alias.asname is not None:
                    self.names[alias.asname] = alias.name
                else:
                    self.names[top] = top
            rule = rule_of(alias.name)
            if rule is not None:
                self._report(node, f"importing {alias.name}", rule)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        module = node.module
        if node.level != 0 or module is None or module.split(".")[0] not in TRACKED_MODULES:
            return
        for alias in node.names:
            if alias.name == "*":
                self._report(node, f"'from {module} import *'", _STAR_RULES[module.split(".")[0]])
                continue
            qualified = f"{module}.{alias.name}"
            self.names[alias.asname or alias.name] = qualified
            rule = rule_of(qualified) or rule_of(module)
            if rule is not None:
                self._report(node, f"importing {qualified}", rule)

    # -- scopes ----------------------------------------------------------------
    def _visit_in_scope(self, kind: str, name: str, body: list[ast.stmt] | ast.expr) -> None:
        self.scopes.append((kind, name))
        for child in body if isinstance(body, list) else [body]:
            self.visit(child)
        self.scopes.pop()

    def _visit_all(self, nodes: Sequence[ast.AST | None]) -> None:
        for child in nodes:
            if child is not None:
                self.visit(child)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        # Decorators, bases and keywords are evaluated in the enclosing scope.
        self._visit_all([*node.decorator_list, *node.bases, *node.keywords, *node.type_params])
        self._visit_in_scope("class", node.name, node.body)

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        # Decorators, defaults and annotations are evaluated where the function is
        # defined (for a method: when the class body runs, i.e. at import).
        self._visit_all([*node.decorator_list, node.args, node.returns, *node.type_params])
        self._visit_in_scope("def", node.name, node.body)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node)

    def visit_Lambda(self, node: ast.Lambda) -> None:
        self.visit(node.args)
        self._visit_in_scope("lambda", "<lambda>", node.body)

    # -- references ------------------------------------------------------------
    def visit_Attribute(self, node: ast.Attribute) -> None:
        qualified = self._qualify(node)
        rule = rule_of(qualified)
        if rule is not None:
            self._report(node, str(qualified), rule)
            return
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        qualified = self.names.get(node.id)
        rule = rule_of(qualified)
        if isinstance(node.ctx, ast.Load) and rule is not None:
            self._report(node, f"{qualified} (as {node.id!r})", rule)

    def _float_like(self, node: ast.expr) -> bool:
        if isinstance(node, ast.Name) and node.id == "float":
            return True
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return _FLOAT_DTYPE_TEXT.fullmatch(node.value) is not None
        return self._qualify(node) in NUMPY_FLOATS

    def _check_float(self, node: ast.Call) -> None:
        func = node.func
        if isinstance(func, ast.Name) and func.id == "float":
            self._report(node, "float(...)", "FLOAT-BOUNDARY")
        elif self._qualify(func) in NUMPY_FLOATS:
            self._report(node, f"{self._qualify(func)}(...)", "FLOAT-BOUNDARY")
        elif isinstance(func, ast.Attribute) and func.attr == "__float__":
            self._report(node, ".__float__()", "FLOAT-BOUNDARY")
        elif (
            isinstance(func, ast.Attribute)
            and func.attr == "astype"
            and node.args
            and self._float_like(node.args[0])
        ):
            self._report(node, ".astype(<float type>)", "FLOAT-BOUNDARY")
        elif self._qualify(func) in ARROW_FLOATS:
            self._report(node, f"{self._qualify(func)}()", "FLOAT-BOUNDARY")
        elif (
            isinstance(func, ast.Attribute)
            and func.attr == "cast"
            and any(self._float_like(argument) for argument in node.args)
        ):
            self._report(node, ".cast(<float type>)", "FLOAT-BOUNDARY")
        for keyword in node.keywords:
            if keyword.arg in {"dtype", "type", "target_type"} and self._float_like(keyword.value):
                self._report(node, f"{keyword.arg}=<float type>", "FLOAT-BOUNDARY")
        type_check = isinstance(func, ast.Name) and func.id in {"isinstance", "issubclass"}
        for argument in node.args:
            if not type_check and isinstance(argument, ast.Name) and argument.id == "float":
                self._report(argument, "float passed as a converter", "FLOAT-BOUNDARY")

    def visit_Call(self, node: ast.Call) -> None:
        self._check_float(node)
        func = node.func
        if (
            isinstance(func, ast.Name)
            and func.id == "getattr"
            and len(node.args) >= 2
            and isinstance(node.args[1], ast.Constant)
            and isinstance(node.args[1].value, str)
        ):
            base = self._qualify(node.args[0])
            target = None if base is None else f"{base}.{node.args[1].value}"
            rule = rule_of(target)
            if rule is not None:
                self._report(node, f"getattr {target}", rule)
        self.generic_visit(node)


def _python_files(root: Path) -> Iterator[Path]:
    yield from sorted(p for p in root.rglob("*.py") if "__pycache__" not in p.parts)


def check_tree(root: Path) -> tuple[list[Problem], int]:
    """Check every file under ``root`` (a ``qeq`` package directory) against every rule."""
    problems: list[Problem] = []
    files = 0
    for path in _python_files(root):
        files += 1
        relative = PurePosixPath(root.name, *path.relative_to(root).parts)
        display = relative.as_posix()
        allowed: dict[str, str] = {}
        functions: dict[str, frozenset[str]] = {}
        if relative == ALLOWED_FLOAT[0]:
            functions["FLOAT-BOUNDARY"] = ALLOWED_FLOAT[1]
        if relative == ALLOWED[0]:
            allowed["WALL-CLOCK"] = ALLOWED[1]
        if relative == ALLOWED_RANDOMNESS[0]:
            allowed["RANDOMNESS"] = ALLOWED_RANDOMNESS[1]
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=display)
        except SyntaxError as exc:
            problems.append(
                Problem(display, exc.lineno or 0, (exc.offset or 0), "SYNTAX", str(exc.msg))
            )
            continue
        visitor = _StaticVisitor(display, allowed, functions)
        visitor.visit(tree)
        problems.extend(visitor.problems)
    return sorted(problems), files


def check_wall_clock(root: Path) -> tuple[list[Problem], int]:
    """Only the WALL-CLOCK (and SYNTAX) problems of :func:`check_tree`."""
    problems, files = check_tree(root)
    return [p for p in problems if p.rule in {"WALL-CLOCK", "SYNTAX"}], files


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="the qeq package dir")
    args = parser.parse_args(argv)
    root: Path = args.root
    if not root.is_dir():
        print(f"error: {root} is not a directory", file=sys.stderr)
        return 2
    problems, files = check_tree(root)
    for problem in problems:
        print(problem)
    print(f"{len(problems)} problem(s) in {files} file(s); rules: {', '.join(RULES)}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
