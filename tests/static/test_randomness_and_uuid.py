"""Static gates RANDOMNESS and UUID-GEN (P1-I07; IG-7; PHASE1_TEST_STRATEGY §3).

Randomness only through an injected RandomSource (the OS CSPRNG only in
``qeq.core.ids.SystemRandomSource``), and UUIDs only through an IdGenerator. Each
negative case copies ``src/qeq``, adds one forbidden use and checks that the gate
reports that file, line and rule. The real tree is never changed.
"""

from __future__ import annotations

import shutil
from pathlib import Path, PurePosixPath

import check_static
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_QEQ = REPO_ROOT / "src" / "qeq"


def _copy(tmp_path: Path) -> Path:
    root = tmp_path / "qeq"
    shutil.copytree(SRC_QEQ, root, ignore=shutil.ignore_patterns("__pycache__"))
    return root


def _append(path: Path, code: str) -> int:
    text = path.read_text(encoding="utf-8")
    if not text.endswith("\n"):
        text += "\n"
    first_line = text.count("\n") + 1
    path.write_text(text + code, encoding="utf-8", newline="")
    return first_line


def test_the_real_tree_passes_every_rule() -> None:
    problems, _ = check_static.check_tree(SRC_QEQ)
    assert problems == []


def test_system_random_source_is_the_allowed_location() -> None:
    assert (
        PurePosixPath("qeq/core/ids.py"),
        "SystemRandomSource",
    ) == check_static.ALLOWED_RANDOMNESS
    text = (SRC_QEQ / "core" / "ids.py").read_text(encoding="utf-8")
    assert "return secrets.randbits(_check_bits(k))" in text


# (file, appended code, [(line offset, rule)], name in message)
CASES = [
    pytest.param(
        "core/calendar.py", "import random\n", [(0, "RANDOMNESS")], "random", id="import-random"
    ),
    pytest.param(
        "core/time.py",
        "from random import choice as _pick\n\n_X = _pick([1, 2])\n",
        [(0, "RANDOMNESS"), (2, "RANDOMNESS")],
        "random.choice",
        id="from-random-import",
    ),
    pytest.param(
        "infra/config.py",
        "import numpy as _np\n\n_R = _np.random.default_rng()\n",
        [(2, "RANDOMNESS")],
        "numpy.random",
        id="numpy-random-attribute",
    ),
    pytest.param(
        "infra/logging.py",
        "from numpy.random import default_rng\n",
        [(0, "RANDOMNESS")],
        "numpy.random.default_rng",
        id="from-numpy-random",
    ),
    pytest.param(
        "bootstrap.py",
        "import secrets\n\n_T = secrets.token_hex(8)\n",
        [(2, "RANDOMNESS")],
        "secrets.token_hex",
        id="secrets-outside-the-allowed-class",
    ),
    pytest.param(
        "cli/main.py",
        "import os as _os\n\n_B = _os.urandom(16)\n",
        [(2, "RANDOMNESS")],
        "os.urandom",
        id="os-urandom",
    ),
    pytest.param(
        "core/ids.py",
        "\n\nclass _Other:\n    def bits(self) -> int:\n        return secrets.randbits(8)\n",
        [(4, "RANDOMNESS")],
        "secrets.randbits",
        id="secrets-in-another-class-of-ids-py",
    ),
    pytest.param(
        "core/ports.py",
        "import uuid\n\n_U = uuid.uuid4()\n",
        [(2, "UUID-GEN")],
        "uuid.uuid4",
        id="uuid4",
    ),
    pytest.param(
        "core/ids.py",
        "\nfrom uuid import uuid1 as _u1\n",
        [(1, "UUID-GEN")],
        "uuid.uuid1",
        id="from-uuid-import-uuid1-in-ids-py",
    ),
    pytest.param(
        "core/serialization.py",
        "import uuid as _uuid\n\n_F = getattr(_uuid, 'uuid7')\n",
        [(2, "UUID-GEN")],
        "uuid.uuid7",
        id="getattr-uuid7",
    ),
]


@pytest.mark.parametrize(("relative", "code", "expected", "name"), CASES)
def test_a_forbidden_use_is_detected(
    tmp_path: Path, relative: str, code: str, expected: list[tuple[int, str]], name: str
) -> None:
    root = _copy(tmp_path)
    assert check_static.check_tree(root)[0] == []
    first = _append(root / relative, code)
    problems, _ = check_static.check_tree(root)
    assert [(p.path, p.line, p.rule) for p in problems] == [
        (f"qeq/{relative}", first + offset, rule) for offset, rule in expected
    ]
    assert name in problems[-1].message
    assert check_static.main(["--root", str(root)]) == 1


def test_nested_scopes_inside_system_random_source_are_rejected(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    ids_py = root / "core" / "ids.py"
    text = ids_py.read_text(encoding="utf-8")
    marker = "        return secrets.randbits(_check_bits(k))\n"
    assert text.count(marker) == 1
    extra = (
        marker + "\n    def later(self) -> object:\n        return lambda: secrets.randbits(8)\n"
    )
    ids_py.write_text(text.replace(marker, extra), encoding="utf-8", newline="")
    problems, _ = check_static.check_tree(root)
    assert [(p.rule, p.message.split(" draws")[0]) for p in problems] == [
        ("RANDOMNESS", "secrets.randbits")
    ]
