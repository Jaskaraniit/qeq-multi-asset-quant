"""qeq.bootstrap: the composition root and ``qeq`` console-script entry point (P1-I04).

The process entry point referred to in SYSTEM_ARCHITECTURE §5.2 ("qeq.app, or the
process entry point, wires adapters into ports"). It is the only module that connects
adapters (``qeq.infra``) to the interfaces (``qeq.cli``). No ``qeq`` package may import it
(contract C10, owner decision P1-D17). It reads the process environment here and passes it
on explicitly, so that library code never reads ``os.environ`` itself.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path

from qeq.cli.main import ConfigView, DataCommands, build_app
from qeq.core.errors import ConfigurationError
from qeq.infra.config import public_values, resolved_config

__all__ = ["data_commands", "load_config_view", "main"]


def load_config_view(config_file: str | None, environ: Mapping[str, str]) -> ConfigView:
    resolved = resolved_config(config_file, environ=environ)
    return ConfigView(
        values=dict(public_values(resolved.settings)),
        config_hash=resolved.config_hash,
        hash_scheme=resolved.hash_scheme,
        config_file=resolved.config_file,
    )


@contextmanager
def data_commands(config_file: str | None, environ: Mapping[str, str]) -> Iterator[DataCommands]:
    """The data commands, connected to the database and to the folder ``QEQ_DATA_ROOT``."""
    # Imported here: only these commands need PostgreSQL and Arrow.
    from qeq.app.market_data import MarketData
    from qeq.core.time import SystemClock
    from qeq.infra.db.engine import create_engine_from
    from qeq.infra.db.facts import PostgresStore
    from qeq.infra.store.curated import FileCuratedStore
    from qeq.schema_catalog import build_schema_registry

    root = environ.get("QEQ_DATA_ROOT")
    if not root or not Path(root).is_dir():
        raise ConfigurationError(
            "QEQ_DATA_ROOT must name an existing folder", details={"reason": "no_data_root"}
        )
    settings = resolved_config(config_file, environ=environ).settings
    engine = create_engine_from(settings.database)
    try:
        store = PostgresStore(engine, build_schema_registry(), SystemClock())
        yield MarketData(store.unit_of_work, FileCuratedStore(Path(root)))
    finally:
        engine.dispose()


def main(argv: Sequence[str] | None = None, environ: Mapping[str, str] | None = None) -> int:
    """Run the CLI and return its exit status (0 success, 2 usage or QEQ error)."""
    env = dict(os.environ) if environ is None else dict(environ)
    app = build_app(lambda path: load_config_view(path, env), lambda path: data_commands(path, env))
    args = list(sys.argv[1:] if argv is None else argv)
    code: object = 0
    try:
        app(args=args, prog_name="qeq")
    except SystemExit as exit_:  # Click ends with SystemExit in standalone mode
        code = exit_.code
    return code if isinstance(code, int) else (0 if code is None else 2)


if __name__ == "__main__":
    sys.exit(main())
