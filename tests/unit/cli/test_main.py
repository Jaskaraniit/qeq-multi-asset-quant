"""Tests for qeq.cli.main (P1-I04): the CLI skeleton with an injected configuration loader."""

from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

import qeq
from qeq.cli.main import ConfigView, build_app
from qeq.core.errors import ConfigurationError

VIEW = ConfigView(
    values={"execution": {"live": {"enabled": False}}},
    config_hash="abc123",
    hash_scheme="qeq-canonical-json-v1",
    config_file=None,
)


def run(*args: str, loader: object = None) -> object:
    calls: list[str | None] = []

    def load(path: str | None) -> ConfigView:
        calls.append(path)
        if isinstance(loader, Exception):
            raise loader
        return VIEW

    result = CliRunner().invoke(build_app(load), list(args))
    result.calls = calls  # type: ignore[attr-defined]
    return result


def test_version() -> None:
    result = run("--version")
    assert result.exit_code == 0  # type: ignore[attr-defined]
    assert result.output == f"qeq {qeq.__version__}\n"  # type: ignore[attr-defined]


def test_config_show_prints_sorted_json() -> None:
    result = run("config", "show")
    assert result.exit_code == 0  # type: ignore[attr-defined]
    assert json.loads(result.output) == {  # type: ignore[attr-defined]
        "config_file": None,
        "config_hash": "abc123",
        "hash_scheme": "qeq-canonical-json-v1",
        "values": {"execution": {"live": {"enabled": False}}},
    }
    assert result.output == VIEW.to_json() + "\n"  # type: ignore[attr-defined]
    assert result.calls == [None]  # type: ignore[attr-defined]


def test_config_show_passes_the_file_option() -> None:
    result = run("config", "show", "--config", "C:\\deploy\\qeq.toml")
    assert result.calls == ["C:\\deploy\\qeq.toml"]  # type: ignore[attr-defined]


def test_configuration_error_exits_2_with_code_on_stderr() -> None:
    result = run("config", "show", loader=ConfigurationError("bad config"))
    assert result.exit_code == 2  # type: ignore[attr-defined]
    assert result.stderr == "error: [CONFIGURATION] bad config\n"  # type: ignore[attr-defined]
    assert result.stdout == ""  # type: ignore[attr-defined]


@pytest.mark.parametrize("args", [(), ("config",), ("bogus",), ("config", "show", "--nope")])
def test_usage_errors_exit_2(args: tuple[str, ...]) -> None:
    assert run(*args).exit_code == 2  # type: ignore[attr-defined]


def test_help_exits_0() -> None:
    result = run("--help")
    assert result.exit_code == 0  # type: ignore[attr-defined]
    assert "config" in result.output  # type: ignore[attr-defined]
