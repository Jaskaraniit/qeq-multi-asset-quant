"""Helpers for the integration and migration tests (P2-I01)."""

from __future__ import annotations

import secrets
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import Connection, Engine, NullPool, create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import DBAPIError

from qeq.infra.config import DatabaseConfig

REPO_ROOT = Path(__file__).resolve().parents[2]
LOCALE = (
    "TEMPLATE template0 ENCODING 'UTF8' LOCALE 'C' LOCALE_PROVIDER builtin BUILTIN_LOCALE 'C.UTF-8'"
)

#: PostgreSQL error codes used by the tests.
NO_PRIVILEGE = "42501"
APPEND_ONLY = "23001"
OVERLAP = "23P01"
SERIALIZATION_FAILURE = "40001"
STATEMENT_TIMEOUT = "57014"


def secret(url: URL) -> SecretStr:
    return SecretStr(url.render_as_string(hide_password=False))


def config_for(url: URL, **values: Any) -> DatabaseConfig:
    return DatabaseConfig(url=secret(url), **values)


@contextmanager
def connect(url: URL, *, autocommit: bool = False) -> Iterator[Connection]:
    """A plain connection for tests: no pool, closed at the end."""
    level = "AUTOCOMMIT" if autocommit else "READ COMMITTED"
    engine: Engine = create_engine(
        url,
        poolclass=NullPool,
        isolation_level=level,
        connect_args={"client_encoding": "utf8"},
    )
    with engine.connect() as connection:
        yield connection


def run(connection: Connection, *statements: str) -> None:
    for statement in statements:
        connection.execute(text(statement))


def rows(connection: Connection, statement: str) -> list[tuple[Any, ...]]:
    return [tuple(row) for row in connection.execute(text(statement))]


def refused(connection: Connection, statement: str) -> str:
    """Run a statement that must fail; return its error code and roll back."""
    with pytest.raises(DBAPIError) as caught, connection.begin_nested():
        connection.execute(text(statement))
    return str(getattr(caught.value.orig, "sqlstate", None))


def alembic_config(script_location: Path | None = None) -> Config:
    config = Config(str(REPO_ROOT / "alembic.ini"))
    if script_location is not None:
        config.set_main_option("script_location", str(script_location).replace("%", "%%"))
    return config


@dataclass(frozen=True, slots=True)
class TestServer:
    """The server under test. It creates databases and logins and drops them again."""

    __test__ = False
    url: URL

    @contextmanager
    def database(self, options: str = LOCALE, owner: str | None = None) -> Iterator[URL]:
        name = f"qeq_{secrets.token_hex(6)}_test"
        owned = f' OWNER "{owner}"' if owner else ""
        with connect(self.url, autocommit=True) as admin:
            run(admin, f'CREATE DATABASE "{name}"{owned} {options}')
            try:
                yield self.url.set(database=name)
            finally:
                run(admin, f'DROP DATABASE "{name}" WITH (FORCE)')

    @contextmanager
    def login(
        self, *roles: str, options: str = "", password: str | None = None
    ) -> Iterator[tuple[str, str]]:
        """A temporary login that is a member of ``roles``; yields its name and password."""
        name, password = f"qeq_test_{secrets.token_hex(6)}", password or secrets.token_hex(16)
        literal = password.replace("'", "''").replace(":", "\\:")  # SQL, then text()
        member = f" IN ROLE {', '.join(roles)}" if roles else ""
        with connect(self.url, autocommit=True) as admin:
            run(admin, f"CREATE ROLE {name} LOGIN {options} PASSWORD '{literal}'{member}")
            try:
                yield name, password
            finally:
                run(admin, f"DROP ROLE {name}")


def fingerprint(connection: Connection) -> Sequence[object]:
    """Every object that a migration may create, for before-and-after comparisons."""
    return [
        rows(
            connection, "SELECT oid, nspname, nspowner, nspacl::text FROM pg_namespace ORDER BY 1"
        ),
        rows(connection, "SELECT oid, relname, relkind, relacl::text FROM pg_class ORDER BY 1"),
        rows(connection, "SELECT oid, proname, prosrc, proacl::text FROM pg_proc ORDER BY 1"),
        rows(connection, "SELECT oid, tgname, tgenabled FROM pg_trigger ORDER BY 1"),
        rows(connection, "SELECT oid, extname, extversion FROM pg_extension ORDER BY 1"),
        rows(connection, "SELECT version_num FROM public.alembic_version"),
    ]
