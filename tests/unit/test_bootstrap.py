"""Tests for qeq.bootstrap (P1-I04): the composition root and console-script entry point."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import qeq
from qeq import bootstrap

# Canonical configuration hash of the defaults (golden case S009, P1-D19/P1-D25).
DEFAULT_HASH = "a71206a3df7bcc557fe4116f0364383ca0767d1d8e2cdafdebd6b8a909358f96"


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    assert bootstrap.main(["--version"], environ={}) == 0
    assert capsys.readouterr().out == f"qeq {qeq.__version__}\n"


def test_config_show_defaults(capsys: pytest.CaptureFixture[str]) -> None:
    assert bootstrap.main(["config", "show"], environ={}) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown == {
        "config_file": None,
        "config_hash": DEFAULT_HASH,
        "hash_scheme": "qeq-canonical-json-v1",
        "values": {"execution": {"live": {"enabled": False}}},
    }


def test_config_show_with_file_option_and_env_variable(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "deploy.toml"
    path.write_text("[execution.live]\nenabled = true\n", encoding="utf-8")
    assert bootstrap.main(["config", "show", "--config", str(path)], environ={}) == 0
    by_option = json.loads(capsys.readouterr().out)
    assert by_option["values"]["execution"]["live"]["enabled"] is True
    assert by_option["config_file"] == str(path)
    assert bootstrap.main(["config", "show"], environ={"QEQ_CONFIG_FILE": str(path)}) == 0
    assert json.loads(capsys.readouterr().out) == by_option


@pytest.mark.parametrize(
    ("environ", "fragment"),
    [
        ({"QEQ_EXECUTION__LIVE__ENABLED": "true"}, "only in a configuration file"),
        ({"QEQ_UNKNOWN": "1"}, "unknown configuration environment variable QEQ_UNKNOWN"),
        ({"QEQ_CONFIG_FILE": "missing-qeq-file.toml"}, "configuration file not found"),
    ],
)
def test_configuration_errors_exit_2(
    environ: dict[str, str], fragment: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert bootstrap.main(["config", "show"], environ=environ) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error: [CONFIGURATION] ")
    assert fragment in captured.err


def test_usage_error_exits_2() -> None:
    assert bootstrap.main(["bogus"], environ={}) == 2


def _run(*args: str, **extra_env: str) -> subprocess.CompletedProcess[str]:
    # The platform's default text encoding is kept (cp1252 on Windows): no UTF-8 mode.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("QEQ_", "PYTHONUTF8"))}
    env.update(extra_env)
    return subprocess.run(  # noqa: S603 - fixed interpreter and arguments
        [sys.executable, "-m", "qeq.bootstrap", *args],
        capture_output=True,
        encoding="locale",  # explicitly the platform default (cp1252 on Windows)
        errors="replace",
        env=env,
        check=False,
    )


def test_process_config_show_reads_the_real_environment() -> None:
    result = _run("config", "show")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["config_hash"] == DEFAULT_HASH
    refused = _run("config", "show", QEQ_EXECUTION__LIVE__ENABLED="true")
    assert refused.returncode == 2
    assert "only in a configuration file" in refused.stderr


@pytest.mark.parametrize(("args", "code"), [(("--help",), 0), (("bogus",), 2), ((), 2)])
def test_process_help_and_usage_errors_render_in_the_default_encoding(
    args: tuple[str, ...], code: int
) -> None:
    result = _run(*args)
    assert result.returncode == code, result.stderr
    assert "Traceback" not in result.stdout + result.stderr
    assert "UnicodeEncodeError" not in result.stdout + result.stderr
