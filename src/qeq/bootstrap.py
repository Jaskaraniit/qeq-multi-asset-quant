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
from typing import TYPE_CHECKING

from qeq.cli.main import ConfigView, DataCommands, IngestOptions, IngestSummary, build_app
from qeq.core.errors import ConfigurationError
from qeq.infra.config import public_values, resolved_config

if TYPE_CHECKING:
    from qeq.app.market_data import MarketData

__all__ = ["data_commands", "load_config_view", "main"]


def load_config_view(config_file: str | None, environ: Mapping[str, str]) -> ConfigView:
    resolved = resolved_config(config_file, environ=environ)
    return ConfigView(
        values=dict(public_values(resolved.settings)),
        config_hash=resolved.config_hash,
        hash_scheme=resolved.hash_scheme,
        config_file=resolved.config_file,
    )


class _Commands:
    """Turns the plain values of the CLI into requests, and results into plain values."""

    def __init__(self, data: MarketData) -> None:
        self._data = data

    def verify(self) -> Sequence[str]:
        return self._data.verify()

    def ingest(self, options: IngestOptions) -> IngestSummary:
        from qeq.app.market_data.ingest import IngestFile, IngestRequest
        from qeq.data.model.batch import BatchState
        from qeq.data.model.commit import Correction, Document, Scope

        document = None
        if options.document is not None and options.document_date is not None:
            document = Document(options.document, options.document_date)
        result = self._data.ingest(
            IngestRequest(
                dataset_id=options.dataset,
                mapping=options.mapping,
                files=tuple(IngestFile(p.name, p.read_bytes()) for p in options.files),
                correction=Correction(options.correction),
                document=document,
                complete=tuple(Scope(*scope) for scope in options.complete),
                expected_day=options.expected_day,
                again=options.again,
            )
        )
        report, commit = result.report, result.commit
        values: dict[str, object] = {
            "batch_id": result.batch_id,
            "state": result.state.value,
            "already_done": result.already_done,
            "issues": [f"{i.finding.rule}: {i.finding.reason}" for i in result.issues],
        }
        if report is not None:
            values |= {
                "records": report.records,
                "accepted": report.accepted,
                "rejected": report.rejected,
                "quarantined": report.quarantined,
            }
        if commit is not None:
            values |= {
                name: getattr(commit, name)
                for name in ("first", "corrected", "withdrawn", "unchanged", "outdated")
            }
        return IngestSummary(values, result.state is BatchState.COMMITTED)


@contextmanager
def data_commands(config_file: str | None, environ: Mapping[str, str]) -> Iterator[DataCommands]:
    """The data commands, connected to the database and to the folder ``QEQ_DATA_ROOT``."""
    # Imported here: only these commands need PostgreSQL and Arrow.
    from qeq.app.market_data import MarketData
    from qeq.core.ids import SystemRandomSource, Uuid7Generator
    from qeq.core.time import SystemClock
    from qeq.infra.db.engine import create_engine_from
    from qeq.infra.db.facts import PostgresStore
    from qeq.infra.store.curated import FileCuratedStore, FileValueStore
    from qeq.infra.store.raw import FileRawStore
    from qeq.schema_catalog import build_schema_registry

    root = environ.get("QEQ_DATA_ROOT")
    if not root or not Path(root).is_dir():
        raise ConfigurationError(
            "QEQ_DATA_ROOT must name an existing folder", details={"reason": "no_data_root"}
        )
    settings = resolved_config(config_file, environ=environ).settings
    engine = create_engine_from(settings.database)
    try:
        registry, clock = build_schema_registry(), SystemClock()
        store = PostgresStore(engine, registry, clock)
        data = MarketData(
            store.unit_of_work,
            FileRawStore(Path(root), registry),
            FileCuratedStore(Path(root)),
            FileValueStore(Path(root)),
            clock,
            Uuid7Generator(clock, SystemRandomSource()),
        )
        yield _Commands(data)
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
