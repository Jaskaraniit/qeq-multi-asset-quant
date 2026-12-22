"""Databases for tests that need a real PostgreSQL 17 (P2-I03).

One migrated template is made for the whole session; each test copies it. Stores connect as
a login of the application role, so every test also proves that its rights suffice.
"""

from __future__ import annotations

import os
from contextlib import AbstractContextManager
from typing import Any

import check_database
import pytest
from alembic import command
from db_support import TestServer, alembic_config, config_for, secret
from sqlalchemy import Engine
from sqlalchemy.engine import URL

from qeq.core.ports import Clock
from qeq.core.time import SystemClock
from qeq.infra.db.engine import create_engine_from
from qeq.infra.db.facts import PostgresStore
from qeq.schema_catalog import build_schema_registry


class _Databases:
    def __init__(self) -> None:
        self.session: list[AbstractContextManager[Any]] = []
        self.test: list[AbstractContextManager[Any]] = []
        self.engines: list[Engine] = []
        self._server: TestServer | None = None
        self._template: URL | None = None

    def server(self) -> TestServer:
        if self._server is None:
            try:
                url = check_database.usable_url(os.environ)
                check_database.inspect(url)
            except check_database.UnusableDatabaseError as error:
                pytest.fail(str(error), pytrace=False)
            self._server = TestServer(url)
        return self._server

    def template(self) -> URL:
        if self._template is None:
            context = self.server().database()
            url = context.__enter__()
            self.session.append(context)
            with pytest.MonkeyPatch.context() as patch:
                patch.setenv("QEQ_DATABASE__MIGRATION_URL", secret(url).get_secret_value())
                command.upgrade(alembic_config(), "head")
            self._template = url
        return self._template

    def fresh_url(self) -> URL:
        """A new, migrated database for this test, seen by the application role."""
        server = self.server()
        database = server.database(f'TEMPLATE "{self.template().database}"')
        url = database.__enter__()
        self.test.append(database)
        login = server.login("qeq_app")
        name, password = login.__enter__()
        self.test.append(login)
        return url.set(username=name, password=password)

    def engine(self, url: URL) -> Engine:
        engine = create_engine_from(config_for(url))
        self.engines.append(engine)
        return engine

    def login(self, store: PostgresStore) -> str:
        """The connection text of a store made here, for another process."""
        return store.engine.url.render_as_string(hide_password=False)

    def close_test(self) -> None:
        while self.engines:
            self.engines.pop().dispose()
        # The database goes first: the login still has rights in it.
        for context in self.test:
            context.__exit__(None, None, None)
        self.test.clear()

    def close_session(self) -> None:
        self.close_test()
        while self.session:
            self.session.pop().__exit__(None, None, None)


DATABASES = _Databases()


def fresh_store(clock: Clock | None = None) -> PostgresStore:
    """An empty PostgreSQL store in a database of its own."""
    engine = DATABASES.engine(DATABASES.fresh_url())
    return PostgresStore(engine, build_schema_registry(), clock or SystemClock())
