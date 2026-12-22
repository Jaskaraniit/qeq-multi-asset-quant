"""Fixtures of the integration and migration tests (P2-I01).

They need a real PostgreSQL 17 server, named by ``QEQ_TEST_DATABASE_URL``. Without a usable
one every test here **fails** with instructions; none is skipped (P2-D08). Each test works
in databases of its own and never changes the one that the URL names.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator

import check_database
import pytest
from alembic import command
from db_support import TestServer, alembic_config, secret
from secret_reports import pytest_runtest_makereport  # noqa: F401 - a pytest hook
from sqlalchemy.engine import URL

Upgrade = Callable[[URL], None]


@pytest.fixture(scope="session")
def server() -> TestServer:
    try:
        url = check_database.usable_url(os.environ)
        check_database.inspect(url)
    except check_database.UnusableDatabaseError as error:
        value = os.environ.get(check_database.VARIABLE, "")
        pytest.fail(check_database.redact(str(error), value), pytrace=False)
    return TestServer(url)


def _upgrade(url: URL) -> None:
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("QEQ_DATABASE__MIGRATION_URL", secret(url).get_secret_value())
        command.upgrade(alembic_config(), "head")


@pytest.fixture
def empty_database(server: TestServer) -> Iterator[URL]:
    with server.database() as url:
        yield url


@pytest.fixture(scope="session")
def _migrated(server: TestServer) -> Iterator[URL]:
    with server.database() as url:
        _upgrade(url)
        yield url


@pytest.fixture
def database(server: TestServer, _migrated: URL) -> Iterator[URL]:
    """A database of its own for this test, with every migration applied."""
    with server.database(f'TEMPLATE "{_migrated.database}"') as url:
        yield url


@pytest.fixture
def app_url(server: TestServer, database: URL) -> Iterator[URL]:
    """The same database, seen by a login of the application role."""
    with server.login("qeq_app") as (name, password):
        yield database.set(username=name, password=password)
