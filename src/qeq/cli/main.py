"""qeq.cli.main: the ``qeq`` command-line interface (P1-I04; data commands since P2-I07).

Commands: ``qeq --version``, ``qeq config show``, ``qeq data ingest`` and ``qeq data
verify``. Exit status: 0 on success, 1 if a check found a problem or a batch was set aside,
2 on a usage error or a QEQ error (printed as ``error: [CODE] message`` on stderr).

Within ``qeq`` the CLI imports only the root package and ``qeq.core`` (contracts C4 and
C9), so it never loads configuration itself. The composition root ``qeq.bootstrap``
loads it and passes a plain :class:`ConfigView` in through :func:`build_app`.
"""

# No "from __future__ import annotations": Typer reads the parameter annotations at runtime.

import json
from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Protocol

import typer

import qeq
from qeq.core.errors import QeqError

__all__ = ["ConfigView", "DataCommands", "IngestOptions", "IngestSummary", "build_app"]


@dataclass(frozen=True)
class ConfigView:
    """What ``qeq config show`` prints: non-secret values only."""

    values: dict[str, object]
    config_hash: str
    hash_scheme: str
    config_file: str | None

    def to_json(self) -> str:
        return json.dumps(
            {
                "config_file": self.config_file,
                "config_hash": self.config_hash,
                "hash_scheme": self.hash_scheme,
                "values": self.values,
            },
            indent=2,
            sort_keys=True,
        )


ConfigOption = Annotated[
    str | None,
    typer.Option("--config", help="TOML configuration file (default: $QEQ_CONFIG_FILE, if set)."),
]


@dataclass(frozen=True)
class IngestOptions:
    """What ``qeq data ingest`` was given."""

    dataset: str
    mapping: str | None
    files: tuple[Path, ...]
    correction: str
    document: str | None
    document_date: date | None
    complete: tuple[tuple[str, date, date], ...]
    expected_day: date | None
    again: bool


@dataclass(frozen=True)
class IngestSummary:
    values: dict[str, object]
    committed: bool


class Correction(StrEnum):
    """The values of ``--correction``."""

    PROVIDER = "provider"
    MAPPING = "mapping"
    MANUAL = "manual"


class DataCommands(Protocol):
    """What the ``qeq data`` commands call. The composition root provides it."""

    def verify(self) -> Sequence[str]: ...
    def ingest(self, options: IngestOptions) -> IngestSummary: ...


@contextmanager
def _errors() -> Iterator[None]:
    """Print a QEQ error and end with status 2."""
    try:
        yield
    except QeqError as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(code=2) from None


def _day(text: str | None) -> date | None:
    try:
        return None if text is None else date.fromisoformat(text)
    except ValueError:
        raise typer.BadParameter(f"{text!r} is not a date such as 2024-03-01") from None


def _scope(text: str) -> tuple[str, date, date]:
    parts = text.split(":")
    first, last = (_day(parts[1]), _day(parts[2])) if len(parts) == 3 else (None, None)
    if first is None or last is None:
        raise typer.BadParameter(f"{text!r} is not a scope such as XNSE:2024-03-01:2024-03-01")
    return parts[0], first, last


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"qeq {qeq.__version__}")
        raise typer.Exit()


def build_app(
    load_config: Callable[[str | None], ConfigView],
    load_data: Callable[[str | None], AbstractContextManager[DataCommands]],
) -> typer.Typer:
    """Build the CLI. ``load_config(path)`` returns the view for an optional file path, and
    ``load_data(path)`` connects the data commands; it is called only when one runs."""
    app = typer.Typer(
        name="qeq",
        help="QEQ: quantitative research and trading platform.",
        no_args_is_help=True,
        add_completion=False,
        pretty_exceptions_enable=False,
    )
    config_app = typer.Typer(help="Inspect the resolved configuration.", no_args_is_help=True)
    app.add_typer(config_app, name="config")

    @app.callback()
    def main(
        version: Annotated[
            bool,
            typer.Option(
                "--version", callback=_version_callback, is_eager=True, help="Show the version."
            ),
        ] = False,
    ) -> None:
        """QEQ command-line interface."""

    @config_app.command("show")
    def show(config: ConfigOption = None) -> None:
        """Print the resolved configuration (secrets omitted) and its hash, as JSON."""
        with _errors():
            view = load_config(config)
        typer.echo(view.to_json())

    data_app = typer.Typer(help="Market data.", no_args_is_help=True)
    app.add_typer(data_app, name="data")

    @data_app.command("ingest")
    def ingest(
        files: Annotated[
            list[Path], typer.Argument(exists=True, dir_okay=False, help="Files of one batch.")
        ],
        dataset: Annotated[str, typer.Option(help="ID of a registered dataset.")],
        mapping: Annotated[
            str | None,
            typer.Option(help="Mapping name and version, e.g. syn/1. Needed for bars only."),
        ] = None,
        correction: Annotated[
            Correction, typer.Option(help="Why the files come: decides from when changes count.")
        ] = Correction.PROVIDER,
        document: Annotated[str | None, typer.Option(help="Source of a manual correction.")] = None,
        document_date: Annotated[
            str | None, typer.Option(help="Date on which that document was published.")
        ] = None,
        complete: Annotated[
            list[str] | None,
            typer.Option(
                help="VENUE:FIRST:LAST for which the files are complete. Only there "
                "are missing bars recorded as withdrawn."
            ),
        ] = None,
        expected_day: Annotated[
            str | None, typer.Option(help="The only session date that the files may hold.")
        ] = None,
        again: Annotated[
            bool, typer.Option("--again", help="Process committed files once more.")
        ] = False,
        config: ConfigOption = None,
    ) -> None:
        """Take files to stored bars or facts. Repeating the command changes nothing."""
        options = IngestOptions(
            dataset,
            mapping,
            tuple(files),
            correction.value,
            document,
            _day(document_date),
            tuple(_scope(text) for text in complete or ()),
            _day(expected_day),
            again,
        )
        with _errors(), load_data(config) as commands:
            summary = commands.ingest(options)
        typer.echo(json.dumps(summary.values, indent=2, sort_keys=True))
        if not summary.committed:
            raise typer.Exit(code=1)

    @data_app.command("verify")
    def verify(config: ConfigOption = None) -> None:
        """Check every registered data file. Reports problems and repairs nothing."""
        with _errors(), load_data(config) as commands:
            problems = commands.verify()
        for problem in problems:
            typer.echo(problem)
        typer.echo(f"{len(problems)} problem(s)")
        if problems:
            raise typer.Exit(code=1)

    return app
