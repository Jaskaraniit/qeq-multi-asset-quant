"""Engines, database settings and the server check without a server (P2-I01).

The same code runs against a real PostgreSQL 17 in tests/integration/. Here a stand-in
connection gives the answers of servers that CI does not have, such as another major version.
"""

from __future__ import annotations

import os
import subprocess
import sys
from typing import Any, cast

import pytest
from pydantic import SecretStr
from sqlalchemy import Connection, NullPool

from qeq.core.errors import ConfigurationError
from qeq.infra.config import DatabaseConfig, public_values, resolved_config, secret_values
from qeq.infra.db.engine import (
    ServerInfo,
    check_server,
    create_engine_from,
    create_migration_engine,
    parse_database_url,
)

PASSWORD = "pass-" + "value-for-test"
URL = f"postgresql://someone:{PASSWORD}@127.0.0.1:5432/qeq_test"


class _Result:
    def __init__(self, value: Any) -> None:
        self.value = value

    def scalar_one(self) -> Any:
        return self.value

    def one(self) -> Any:
        return self.value


def _server(number: int, version: str, database: tuple[str, str, str | None]) -> Connection:
    class Fake:
        def execute(self, statement: object) -> _Result:
            sql = str(statement)
            if "server_version_num" in sql:
                return _Result(str(number))
            return _Result(version if "server_version" in sql else database)

    return cast("Connection", Fake())


GOOD = ("UTF8", "b", "C.UTF-8")


def test_postgresql_17_is_accepted() -> None:
    info = check_server(_server(170012, "17.12", GOOD))
    assert info == ServerInfo("17.12", 17, "UTF8", "b", "C.UTF-8")


@pytest.mark.parametrize(
    ("number", "version"), [(160015, "16.15"), (180007, "18.7"), (90624, "9.6.24")]
)
def test_another_major_version_is_refused(number: int, version: str) -> None:
    with pytest.raises(ConfigurationError, match="PostgreSQL 17 is required") as caught:
        check_server(_server(number, version, GOOD))
    assert version in caught.value.message


@pytest.mark.parametrize(
    "database",
    [
        ("SQL_ASCII", "b", "C.UTF-8"),
        ("UTF8", "c", None),
        ("UTF8", "i", "en-US"),
        ("UTF8", "b", "C"),
    ],
)
def test_another_encoding_or_locale_is_refused(database: tuple[str, str, str | None]) -> None:
    with pytest.raises(ConfigurationError, match="built-in locale"):
        check_server(_server(170012, "17.12", database))


@pytest.mark.parametrize(
    ("url", "problem"),
    [
        (None, "is not set"),
        ("", "is not set"),
        (f"{PASSWORD}", "is not a valid database URL"),
        (f"postgresql://u:{PASSWORD}@h:port/d", "is not a valid database URL"),
        (f"mysql://u:{PASSWORD}@h/d", "must start with postgresql://"),
        (f"postgresql+asyncpg://u:{PASSWORD}@h/d", "must start with postgresql://"),
        (f"postgresql://u:{PASSWORD}@h", "must name a user, a host and a database"),
        (f"postgresql://u:{PASSWORD}@/d", "must name a user, a host and a database"),
        ("postgresql://h/d", "must name a user, a host and a database"),
        (f"postgresql://u:{PASSWORD}@h/d?options=-cx=y", "must not set options"),
        (f"postgresql://u:{PASSWORD}@h/d?connect_timeout=1", "must not set connect_timeout"),
    ],
)
def test_a_bad_url_is_refused_without_repeating_it(url: str | None, problem: str) -> None:
    value = None if url is None else SecretStr(url)
    with pytest.raises(ConfigurationError) as caught:
        parse_database_url(value, "database.url")
    assert caught.value.details["key"] == "database.url"
    assert problem in caught.value.message
    chain = [caught.value, caught.value.__cause__]
    assert PASSWORD not in caught.value.to_json() + repr(chain)
    assert caught.value.__suppress_context__ or caught.value.__context__ is None


def test_the_application_engine() -> None:
    config = DatabaseConfig(url=SecretStr(URL), pool_size=3, statement_timeout_ms=1000)
    engine = create_engine_from(config)
    assert engine.url.drivername == "postgresql+psycopg"
    assert engine.pool.size() == 3  # type: ignore[attr-defined]
    assert engine.hide_parameters
    assert PASSWORD not in repr(engine) + repr(config)


def test_the_migration_engine_has_its_own_login() -> None:
    config = DatabaseConfig(url=SecretStr(URL))
    with pytest.raises(ConfigurationError, match=r"database\.migration_url: is not set"):
        create_migration_engine(config)
    other = DatabaseConfig(migration_url=SecretStr(URL.replace("someone", "migrator")))
    engine = create_migration_engine(other)
    assert engine.url.username == "migrator"
    assert isinstance(engine.pool, NullPool)
    with pytest.raises(ConfigurationError, match=r"database\.url: is not set"):
        create_engine_from(other)


def test_the_urls_are_secrets_from_the_environment() -> None:
    resolved = resolved_config(environ={"QEQ_DATABASE__URL": URL, "QEQ_DATABASE__POOL_SIZE": "9"})
    settings = resolved.settings
    assert settings.database.pool_size == 9
    assert secret_values(settings) == [URL]
    assert "url" not in str(public_values(settings))
    only_size = resolved_config(environ={"QEQ_DATABASE__POOL_SIZE": "9"})
    assert resolved.config_hash == only_size.config_hash


def test_the_test_server_variable_is_not_a_configuration_key() -> None:
    assert resolved_config(environ={"QEQ_TEST_DATABASE_URL": URL}) == resolved_config(environ={})


@pytest.mark.parametrize(
    "values",
    [
        {"pool_size": 0},
        {"pool_size": 51},
        {"pool_size": "5"},
        {"statement_timeout_ms": 0},
        {"connect_timeout_seconds": 0},
        {"pool_timeout_seconds": 0},
        {"max_overflow": 1},
    ],
)
def test_settings_outside_their_range_are_refused(values: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="validation error"):
        DatabaseConfig(**values)


def test_importing_the_package_reads_and_opens_nothing() -> None:
    """In a fresh interpreter: no socket, no environment access, no driver connection."""
    code = (
        "import socket, sys\n"
        "def no(*a, **k): raise SystemExit('connection at import time')\n"
        "socket.socket.connect = no\n"
        "import psycopg; psycopg.connect = no; psycopg.Connection.connect = no\n"
        "import qeq.infra.db.engine, qeq.infra.db.schema\n"
        "print(len(qeq.infra.db.schema.METADATA.tables))\n"
    )
    env = {**os.environ, "QEQ_DATABASE__URL": "not a url"}
    result = subprocess.run(  # noqa: S603 - fixed interpreter and code
        [sys.executable, "-c", code], capture_output=True, encoding="utf-8", env=env, check=False
    )
    assert (result.returncode, result.stdout.strip()) == (0, "0"), result.stderr


def test_constraint_names_are_fixed_by_the_metadata() -> None:
    from sqlalchemy import Column, ForeignKeyConstraint, Integer, MetaData, Table
    from sqlalchemy.schema import CreateTable

    from qeq.infra.db.schema import METADATA, SCHEMAS

    assert SCHEMAS == ("ref", "catalog")
    metadata = MetaData(naming_convention=METADATA.naming_convention)
    Table("a", metadata, Column("id", Integer, primary_key=True))
    child = Table("b", metadata, Column("a_id", Integer), ForeignKeyConstraint(["a_id"], ["a.id"]))
    assert "CONSTRAINT fk_b_a_id_a FOREIGN KEY" in str(CreateTable(child))
