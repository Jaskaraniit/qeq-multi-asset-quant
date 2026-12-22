"""The migration files themselves (P2-I01; P2-D07). No database is needed.

A merged migration may already have run somewhere, so it must never change. Its SHA-256 is
recorded in ``migrations/checksums.json``: a new migration adds a line, an edited one fails.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory

REPO_ROOT = Path(__file__).resolve().parents[3]
VERSIONS = REPO_ROOT / "migrations" / "versions"
SCRIPTS = ScriptDirectory.from_config(Config(str(REPO_ROOT / "alembic.ini")))


def test_every_migration_equals_its_recorded_checksum() -> None:
    recorded = json.loads((VERSIONS.parent / "checksums.json").read_text(encoding="utf-8"))
    actual = {
        path.name: hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for path in sorted(VERSIONS.glob("*.py"))
    }
    assert actual == recorded


def test_revisions_form_one_numbered_line_that_matches_the_file_names() -> None:
    revisions = list(reversed(list(SCRIPTS.walk_revisions())))
    numbers = [f"{n:04d}" for n in range(1, len(revisions) + 1)]
    assert [script.revision for script in revisions] == numbers
    assert [script.down_revision for script in revisions] == [None, *numbers[:-1]]
    assert [Path(script.path).name[:4] for script in revisions] == numbers


def test_no_migration_can_be_reversed() -> None:
    for script in SCRIPTS.walk_revisions():
        with pytest.raises(NotImplementedError, match="forward-only"):
            script.module.downgrade()


def test_the_alembic_configuration_holds_no_database_url() -> None:
    config = Config(str(REPO_ROOT / "alembic.ini"))
    assert config.get_main_option("sqlalchemy.url") is None
