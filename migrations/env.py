"""Alembic environment (P2-I01). Run with ``uv run alembic upgrade head``.

* The database URL is the secret ``database.migration_url`` of the QEQ configuration.
* The server is checked before anything runs: PostgreSQL 17, UTF-8, built-in C.UTF-8.
* A session lock keeps two migration runs on one database apart.
* Each migration runs in its own transaction and is applied completely or not at all.
* Offline mode (``--sql``) is refused, because it cannot check the server.
"""

from __future__ import annotations

import os
from typing import Any

from alembic import context
from alembic.operations.ops import MigrationScript
from sqlalchemy import Connection, text

from qeq.core.errors import ConfigurationError
from qeq.infra.config import resolved_config
from qeq.infra.db.engine import check_server, create_migration_engine
from qeq.infra.db.schema import METADATA, SCHEMAS

# Any fixed number works; it only has to be the same for every migration run.
_LOCK_KEY = 7_163_205_017


def _number_revisions(migration_context: Any, _: Any, directives: list[MigrationScript]) -> None:
    """Name revisions 0001, 0002, ... so that files sort in the order they apply."""
    head = migration_context.opts["script"].get_current_head()
    for directive in directives:
        directive.rev_id = f"{int(head or 0) + 1:04d}"


def _include_name(name: str | None, type_: str, _: Any) -> bool:
    """Compare the default schema and QEQ's schemas, nothing else."""
    return type_ != "schema" or name is None or name in SCHEMAS


def _report(ctx: Any, step: Any, heads: Any, run_args: Any) -> None:
    """Say which migration was applied; Alembic itself is silent without a logging setup."""
    context.config.print_stdout("Applied migration %s", step.up_revision_id)


def _run(connection: Connection) -> None:
    check_server(connection)
    connection.execute(text("SELECT pg_advisory_lock(:key)"), {"key": _LOCK_KEY})
    connection.commit()  # the lock belongs to the session and outlives this transaction
    context.configure(
        connection=connection,
        target_metadata=METADATA,
        include_schemas=True,
        include_name=_include_name,
        compare_server_default=True,
        transaction_per_migration=True,
        process_revision_directives=_number_revisions,
        on_version_apply=_report,
    )
    with context.begin_transaction():
        context.run_migrations()


def main() -> None:
    if context.is_offline_mode():
        raise ConfigurationError("offline migrations (--sql) are not supported")
    config = resolved_config(environ=os.environ).settings.database
    engine = create_migration_engine(config)
    with engine.connect() as connection:
        _run(connection)


main()
