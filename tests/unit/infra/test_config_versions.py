"""Configuration schema versions 1 and 2 (P2-I01; P1-D25, P1-D32).

Version 1 had one public key, ``execution.live.enabled``, so it has exactly two possible
configurations. Their hashes were computed with coreutils ``sha256sum`` from hand-written
bytes.

The original version 1 code is kept in the history of ``main``, at ``VERSION_1_COMMIT``. A
test takes it from there and runs it on the original version 1 defaults file. Nothing here
converts a version 2 hash or version 2 settings to version 1; no such function exists.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from qeq.core.serialization import envelope
from qeq.infra.config import (
    CONFIG_SCHEMA,
    CONFIG_SCHEMA_VERSION,
    DatabaseConfig,
    resolved_config,
)

VERSION_1 = [
    (False, "a71206a3df7bcc557fe4116f0364383ca0767d1d8e2cdafdebd6b8a909358f96"),
    (True, "6a454d77a764bde024fc2e55150b0a34fe83e9adbf256dcadeb94a4f6a8b3081"),
]


REPO_ROOT = Path(__file__).resolve().parents[3]
VERSION_1_COMMIT = "24f567cd56745698b05410482faf57b107d7a829"
_REPORT = """
import json, os, sys
from qeq.infra import config
resolved = config.resolved_config(sys.argv[1], environ={})
print(json.dumps({
    "file": os.path.realpath(config.__file__),
    "version": config.CONFIG_SCHEMA_VERSION,
    "values": config.public_values(resolved.settings),
    "hash": resolved.config_hash,
}))
"""


@pytest.fixture(scope="module")
def version_1(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The original version 1 source and defaults file, from Git. No history is an error."""
    archive = subprocess.run(  # noqa: S603 - fixed arguments
        ["git", "archive", "--format=tar", VERSION_1_COMMIT, "src", "configs"],  # noqa: S607
        cwd=REPO_ROOT,
        capture_output=True,
        check=True,
    ).stdout
    folder = tmp_path_factory.mktemp("version1")
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(folder, filter="data")
    return folder


@pytest.mark.parametrize(("enabled", "digest"), VERSION_1)
def test_the_original_version_1_code_gives_the_version_1_hash(
    version_1: Path, tmp_path: Path, enabled: bool, digest: str
) -> None:
    original = (version_1 / "configs/defaults/qeq.toml").read_text(encoding="utf-8")
    assert original.count("enabled = false") == 1
    file = tmp_path / "qeq.toml"
    file.write_text(
        original.replace("enabled = false", f"enabled = {str(enabled).lower()}"), encoding="utf-8"
    )
    result = subprocess.run(  # noqa: S603 - fixed interpreter and code
        [sys.executable, "-c", _REPORT, str(file)],
        env={**os.environ, "PYTHONPATH": str(version_1 / "src")},
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert Path(report["file"]).is_relative_to(version_1.resolve())  # not today's code
    assert report["version"] == 1
    assert report["values"] == {"execution": {"live": {"enabled": enabled}}}
    assert report["hash"] == digest


@pytest.mark.parametrize(("enabled", "digest"), VERSION_1)
def test_a_version_1_hash_is_reproducible_from_its_envelope(enabled: bool, digest: str) -> None:
    data = {"execution": {"live": {"enabled": enabled}}}
    assert envelope(CONFIG_SCHEMA, 1, data).content_hash() == digest


@pytest.mark.parametrize(("enabled", "digest"), VERSION_1)
def test_a_version_1_file_still_loads_but_has_a_version_2_hash(
    tmp_path: Path, enabled: bool, digest: str
) -> None:
    file = tmp_path / "version1.toml"
    file.write_text(f"[execution.live]\nenabled = {str(enabled).lower()}\n", encoding="utf-8")
    resolved = resolved_config(file, environ={})
    assert resolved.settings.execution.live.enabled is enabled
    assert resolved.settings.database == DatabaseConfig()
    assert CONFIG_SCHEMA_VERSION == 2
    assert resolved.config_hash != digest
