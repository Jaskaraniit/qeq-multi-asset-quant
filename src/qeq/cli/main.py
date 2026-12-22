"""qeq.cli.main: the ``qeq`` command-line interface (P1-I04; data commands since P2-I07).

Commands: ``qeq --version``, ``qeq config show`` and ``qeq data verify``. Exit status: 0 on
success, 1 if a check found a problem, 2 on a usage error or a QEQ error (printed as
``error: [CODE] message`` on stderr).

Within ``qeq`` the CLI imports only the root package and ``qeq.core`` (contracts C4 and
C9), so it never loads configuration itself. The composition root ``qeq.bootstrap``
loads it and passes a plain :class:`ConfigView` in through :func:`build_app`.
"""

# No "from __future__ import annotations": Typer reads the parameter annotations at runtime.

import json
from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from typing import Annotated, Protocol

import typer

import qeq
from qeq.core.errors import QeqError

__all__ = ["ConfigView", "DataCommands", "build_app"]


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


class DataCommands(Protocol):
    """What the ``qeq data`` commands call. The composition root provides it."""

    def verify(self) -> Sequence[str]: ...


@contextmanager
def _errors() -> Iterator[None]:
    """Print a QEQ error and end with status 2."""
    try:
        yield
    except QeqError as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(code=2) from None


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
