"""Configuration schema versions 1 and 2 (P2-I01; P1-D25, P1-D32).

Version 1 had one public key, ``execution.live.enabled``, so it has exactly two possible
configurations. Their hashes were computed with coreutils ``sha256sum`` from hand-written
bytes, and equal the output of the version 1 code (commit 24f567c).
"""

from __future__ import annotations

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
