"""Fixtures of the tests that need PostgreSQL 17 (P2-I01, P2-I03).

They need a real server, named by ``QEQ_TEST_DATABASE_URL``. Without a usable one every such
test **fails** with instructions; none is skipped (P2-D08). Each test works in databases of
its own and never changes the one that the URL names.

A test gets the marker ``database`` when it uses one of these fixtures or a store factory
called "postgresql". The marker only selects tests: the ``integration`` session runs exactly
the marked ones, the others run all the rest.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from db_support import TestServer
from pg_stores import DATABASES
from sqlalchemy.engine import URL

INTEGRATION = Path(__file__).parent
FIXTURES = frozenset({"server", "empty_database", "database", "app_url", "pg_store"})


@pytest.hookimpl(tryfirst=True)  # before pytest selects by marker
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        parameters = getattr(getattr(item, "callspec", None), "params", {})
        if (
            INTEGRATION in item.path.parents
            or FIXTURES & set(getattr(item, "fixturenames", ()))
            or "postgresql" in [value for value in parameters.values() if isinstance(value, str)]
        ):
            item.add_marker(pytest.mark.database)


@pytest.fixture(scope="session", autouse=True)
def _close_databases() -> Iterator[None]:
    yield
    DATABASES.close_session()


@pytest.fixture(autouse=True)
def _close_test_databases() -> Iterator[None]:
    yield
    DATABASES.close_test()


@pytest.fixture(scope="session")
def server() -> TestServer:
    return DATABASES.server()


@pytest.fixture
def empty_database(server: TestServer) -> Iterator[URL]:
    with server.database() as url:
        yield url


@pytest.fixture
def database(server: TestServer) -> Iterator[URL]:
    """A database of its own for this test, with every migration applied."""
    with server.database(f'TEMPLATE "{DATABASES.template().database}"') as url:
        yield url


@pytest.fixture
def app_url(server: TestServer, database: URL) -> Iterator[URL]:
    """The same database, seen by a login of the application role."""
    with server.login("qeq_app") as (name, password):
        yield database.set(username=name, password=password)
