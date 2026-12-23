"""No code path rewrites or deletes a raw or curated file (P2-I06; acceptance point)."""

from __future__ import annotations

import ast
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "src" / "qeq"
CHANGES = {"unlink", "rmtree", "remove", "rmdir", "replace", "rename", "truncate", "removedirs"}
#: Modules that work with files. ``replace`` is also a method of ``str`` and a function of
#: ``dataclasses``, so only calls on ``os``, ``shutil`` and paths in the file layer count.
FILE_LAYER = SOURCE / "infra" / "store"


def calls(path: Path) -> list[tuple[str, str]]:
    """``(function, name)`` for each use of something that can change or remove a file: a
    call, or the function handed on without calling it."""
    found: list[tuple[str, str]] = []
    for function in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(function, ast.FunctionDef):
            continue
        for node in ast.walk(function):
            if isinstance(node, ast.Attribute) and node.attr in CHANGES:
                found.append((function.name, ast.unparse(node)))
    return found


def test_only_temporary_files_are_removed_or_renamed() -> None:
    found = {(path.name, *call) for path in FILE_LAYER.rglob("*.py") for call in calls(path)}
    assert found == {
        ("files.py", "publish", "os.rename"),  # Windows: fails if the name exists
        ("files.py", "publish", "os.unlink"),  # the temporary name, after the hard link
        ("files.py", "remove", "path.unlink"),  # called with temporary names only
    }


def test_a_function_that_is_only_handed_on_is_found(tmp_path: Path) -> None:
    source = tmp_path / "module.py"
    source.write_text("def clean(path):\n    retry(path.unlink)\n", encoding="utf-8")
    assert calls(source) == [("clean", "path.unlink")]


def test_no_other_module_touches_files() -> None:
    for path in SOURCE.rglob("*.py"):
        if FILE_LAYER in path.parents:
            continue
        for _, call in calls(path):
            assert not call.startswith(("os.", "shutil.")), f"{path}: {call}"
            assert not call.endswith((".unlink", ".rmdir", ".rename")), f"{path}: {call}"
