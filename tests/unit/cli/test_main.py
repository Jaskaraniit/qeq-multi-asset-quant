"""Tests for qeq.cli.main (P1-I04): the CLI skeleton with an injected configuration loader."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import ClassVar

import pytest
from typer.testing import CliRunner

import qeq
from qeq.cli.main import ConfigView, IngestOptions, IngestSummary, build_app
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
    asked: ClassVar[list[IngestOptions]] = []

    def __init__(self, path: str | None) -> None:
        if path is not None:
            raise ConfigurationError("no folder")

    def __enter__(self) -> Data:
        return self

    def __exit__(self, *error: object) -> None:
        return None

    def verify(self) -> list[str]:
        return self.problems

    def ingest(self, options: IngestOptions) -> IngestSummary:
        self.asked.append(options)
        return IngestSummary({"batch_id": "b"}, committed=options.dataset != "bad")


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


def test_data_ingest(tmp_path: Path) -> None:
    file = tmp_path / "bars.csv"
    file.write_text("x", encoding="utf-8")
    base = ["data", "ingest", str(file), "--mapping", "syn/1", "--dataset"]
    result = run(*base, "syn-bars")
    assert result.exit_code == 0  # type: ignore[attr-defined]
    assert json.loads(result.output) == {"batch_id": "b"}  # type: ignore[attr-defined]
    assert Data.asked[-1] == IngestOptions(
        "syn-bars", "syn/1", (file,), "provider", None, None, (), None, False
    )
    more = "--correction manual --document X --document-date 2024-04-01 --expected-day 2024-03-01"
    scope = "--complete XNSE:2024-03-01:2024-03-04 --again"
    assert run(*base, "bad", *more.split(), *scope.split()).exit_code == 1  # type: ignore[attr-defined]
    asked = Data.asked[-1]
    assert (asked.correction, asked.document, asked.again) == ("manual", "X", True)
    assert asked.document_date == date(2024, 4, 1)
    assert asked.expected_day == date(2024, 3, 1)
    assert asked.complete == (("XNSE", date(2024, 3, 1), date(2024, 3, 4)),)


@pytest.mark.parametrize(
    "wrong",
    [
        ["--expected-day", "1 March"],
        ["--complete", "XNSE"],
        ["--complete", "XNSE:a:b"],
        ["--correction", "other"],
    ],
)
def test_data_ingest_refuses_bad_options(tmp_path: Path, wrong: list[str]) -> None:
    file = tmp_path / "bars.csv"
    file.write_text("x", encoding="utf-8")
    base = ["data", "ingest", str(file), "--mapping", "syn/1", "--dataset", "syn-bars"]
    assert run(*base, *wrong).exit_code == 2  # type: ignore[attr-defined]
    assert run("data", "ingest", str(tmp_path / "none"), *base[3:]).exit_code == 2  # type: ignore[attr-defined]
