"""Tests for qeq.cli.main (P1-I04): the CLI skeleton with an injected configuration loader."""

from __future__ import annotations

import json
from typing import ClassVar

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


class Data:
    """Data commands without a database."""

    problems: ClassVar[list[str]] = []

    def __init__(self, path: str | None) -> None:
        if path is not None:
            raise ConfigurationError("no folder")

    def __enter__(self) -> Data:
        return self

    def __exit__(self, *error: object) -> None:
        return None

    def verify(self) -> list[str]:
        return self.problems


def run(*args: str, loader: object = None) -> object:
    calls: list[str | None] = []

    def load(path: str | None) -> ConfigView:
        calls.append(path)
        if isinstance(loader, Exception):
            raise loader
        return VIEW

    result = CliRunner().invoke(build_app(load, Data), list(args))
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


def test_data_verify(monkeypatch: pytest.MonkeyPatch) -> None:
    result = run("data", "verify")
    assert (result.exit_code, result.output) == (0, "0 problem(s)\n")  # type: ignore[attr-defined]
    monkeypatch.setattr(Data, "problems", ["x.parquet: changed"])
    result = run("data", "verify")
    assert result.exit_code == 1  # type: ignore[attr-defined]
    assert result.output == "x.parquet: changed\n1 problem(s)\n"  # type: ignore[attr-defined]
    result = run("data", "verify", "--config", "x")
    assert result.exit_code == 2  # type: ignore[attr-defined]
    assert "error: [CONFIGURATION] no folder" in result.output  # type: ignore[attr-defined]
