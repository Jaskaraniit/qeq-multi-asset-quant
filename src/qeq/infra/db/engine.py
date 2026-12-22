"""qeq.infra.db.engine: engines and the server check (P2-I01; P2-D07, P2-D08).

* :func:`create_engine_from` gives the application's engine: serialisable transactions, a
  bounded pool, a statement timeout and UTC sessions.
* :func:`create_migration_engine` gives the engine of ``migrations/env.py``, with its own
  login and no pool.
* :func:`check_server` accepts only a PostgreSQL 17 database with UTF-8 encoding and the
  built-in ``C.UTF-8`` collation, so that text sorts the same on Windows and Linux.

Creating an engine opens no connection. A database URL is a secret: no function here puts
one, or a statement's parameter values, into an error or a log.
"""

from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass
from typing import Any, Final

from pydantic import SecretStr
from sqlalchemy import Connection, Engine, NullPool, create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

from qeq.core.errors import ConfigurationError
from qeq.infra.config import DatabaseConfig

__all__ = [
    "BUILTIN_LOCALE",
    "SUPPORTED_MAJOR",
    "ServerInfo",
    "check_server",
    "create_engine_from",
    "create_migration_engine",
    "parse_database_url",
]

#: The one supported major version (P2-D07). Changing it is a decision, not a fix.
SUPPORTED_MAJOR: Final = 17
BUILTIN_LOCALE: Final = "C.UTF-8"

_DRIVER: Final = "postgresql+psycopg"
_BACKENDS: Final = frozenset({"postgresql", _DRIVER})
#: Connection parameters that QEQ sets itself; a URL that also sets one is ambiguous.
_RESERVED: Final = frozenset({"options", "connect_timeout", "application_name", "client_encoding"})
#: Migrations wait this long for a lock, including the one that keeps two runs apart.
_MIGRATION_LOCK_TIMEOUT_MS: Final = 60_000


@dataclass(frozen=True, slots=True)
class ServerInfo:
    """What :func:`check_server` found."""

    version: str
    major: int
    encoding: str
    locale_provider: str
    locale: str | None


def parse_database_url(value: SecretStr | None, key: str) -> URL:
    """Validate a database URL. Errors name the configuration key, never the value."""

    def fail(problem: str) -> ConfigurationError:
        return ConfigurationError(f"{key}: {problem}", details={"key": key, "problem": problem})

    if value is None or not value.get_secret_value():
        raise fail("is not set")
    url: URL | None = None
    # Reported below, not inside an "except" block: there the new error would keep this one,
    # which can quote the password ("postgresql://user:password" reads it as a port).
    with suppress(ArgumentError, ValueError):
        url = make_url(value.get_secret_value())
    if url is None:
        raise fail("is not a valid database URL")
    if url.drivername not in _BACKENDS:
        raise fail(f"must start with postgresql:// or {_DRIVER}://")
    if not url.host or not url.database or not url.username:
        raise fail("must name a user, a host and a database")
    clash = sorted(_RESERVED & set(url.query))
    if clash:
        raise fail(f"must not set {', '.join(clash)}; QEQ sets it")
    return url.set(drivername=_DRIVER)


def _connect_args(config: DatabaseConfig, name: str, **settings: str | int) -> dict[str, Any]:
    options = {"timezone": "UTC", **settings}
    return {
        "application_name": name,
        # Text is readable whatever the database's encoding, so check_server can report it.
        "client_encoding": "utf8",
        "connect_timeout": config.connect_timeout_seconds,
        "options": " ".join(f"-c {key}={value}" for key, value in options.items()),
    }


def create_engine_from(config: DatabaseConfig) -> Engine:
    """The application's engine. No connection is opened."""
    return create_engine(
        parse_database_url(config.url, "database.url"),
        isolation_level="SERIALIZABLE",
        pool_size=config.pool_size,
        max_overflow=0,
        pool_timeout=config.pool_timeout_seconds,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args=_connect_args(config, "qeq", statement_timeout=config.statement_timeout_ms),
    )


def create_migration_engine(config: DatabaseConfig) -> Engine:
    """The engine that runs migrations: its own login, no pool, no statement timeout.

    The search path is fixed so that a setting of the login cannot redirect a name.
    """
    return create_engine(
        parse_database_url(config.migration_url, "database.migration_url"),
        poolclass=NullPool,
        hide_parameters=True,
        connect_args=_connect_args(
            config,
            "qeq-migrations",
            lock_timeout=_MIGRATION_LOCK_TIMEOUT_MS,
            search_path="public",
        ),
    )


def check_server(connection: Connection) -> ServerInfo:
    """Return the server's identity, or raise if QEQ does not support this database."""
    number = int(connection.execute(text("SHOW server_version_num")).scalar_one())
    version = str(connection.execute(text("SHOW server_version")).scalar_one())
    major = number // 10_000
    if major != SUPPORTED_MAJOR:
        raise ConfigurationError(
            f"PostgreSQL {SUPPORTED_MAJOR} is required, but the server is {version}",
            details={"required_major": SUPPORTED_MAJOR, "server_version": version},
        )
    encoding, provider, locale = connection.execute(
        text(
            "SELECT pg_encoding_to_char(encoding), datlocprovider::text, datlocale "
            "FROM pg_database WHERE datname = current_database()"
        )
    ).one()
    info = ServerInfo(version, major, encoding, provider, locale)
    if (encoding, provider, locale) != ("UTF8", "b", BUILTIN_LOCALE):
        raise ConfigurationError(
            f"the database must use encoding UTF8 and the built-in locale {BUILTIN_LOCALE}; "
            "create it as described in docs/onboarding/DATABASE.md",
            details={"encoding": encoding, "locale_provider": provider, "locale": locale},
        )
    return info
