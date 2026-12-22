"""The application's engine against a real server (P2-I01; P2-D07)."""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from db_support import (
    OVERLAP,
    SERIALIZATION_FAILURE,
    STATEMENT_TIMEOUT,
    config_for,
    connect,
    refused,
    rows,
    run,
)
from sqlalchemy import Engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import DBAPIError, OperationalError, TimeoutError

from qeq.infra.db.engine import check_server, create_engine_from


@contextmanager
def application(url: URL, **values: int) -> Iterator[Engine]:
    """The application's engine; its connections are closed even if the test fails."""
    engine = create_engine_from(config_for(url, **values))
    try:
        yield engine
    finally:
        engine.dispose()


def test_a_session_has_the_agreed_settings(app_url: URL) -> None:
    with (
        application(app_url, statement_timeout_ms=1234) as engine,
        engine.connect() as connection,
    ):
        assert check_server(connection).major == 17
        names = ("transaction_isolation", "TimeZone", "statement_timeout", "application_name")
        shown = [connection.execute(text(f"SHOW {name}")).scalar_one() for name in names]
        assert shown == ["serializable", "UTC", "1234ms", "qeq"]
        moment = dt.datetime(2026, 3, 29, 1, 30, tzinfo=dt.UTC)
        read = connection.execute(text("SELECT CAST(:t AS timestamptz)"), {"t": moment})
        value = read.scalar_one()
        assert (value, value.utcoffset()) == (moment, dt.timedelta(0))


def test_a_long_statement_is_stopped(app_url: URL) -> None:
    with (
        application(app_url, statement_timeout_ms=100) as engine,
        engine.connect() as connection,
    ):
        assert refused(connection, "SELECT pg_sleep(30)") == STATEMENT_TIMEOUT


def test_the_pool_is_bounded(app_url: URL) -> None:
    with (
        application(app_url, pool_size=1, pool_timeout_seconds=1) as engine,
        engine.connect(),
        pytest.raises(TimeoutError),
    ):
        engine.connect()


def test_conflicting_transactions_do_not_both_commit(database: URL) -> None:
    """Write skew: each transaction reads what the other writes. Only one may commit."""
    with connect(database) as admin:
        run(admin, "CREATE TABLE public.probe (id integer)")
        admin.commit()
    with (
        application(database) as engine,
        engine.connect() as one,
        engine.connect() as two,
    ):
        for connection, value in ((one, 1), (two, 2)):
            assert rows(connection, "SELECT count(*) FROM public.probe") == [(0,)]
            run(connection, f"INSERT INTO public.probe VALUES ({value})")
        one.commit()
        with pytest.raises(DBAPIError) as caught:
            two.commit()
    assert getattr(caught.value.orig, "sqlstate", None) == SERIALIZATION_FAILURE


def test_text_sorts_by_code_point_on_every_platform(app_url: URL) -> None:
    words = ["a", "B", "Z", "z", "É", "é", "_", "1", "क", "A"]
    listed = ", ".join(f"('{word}')" for word in words)
    with connect(app_url) as connection:
        found = [
            word for (word,) in rows(connection, f"SELECT w FROM (VALUES {listed}) v(w) ORDER BY w")
        ]
    assert found == sorted(words)


def test_the_database_can_refuse_overlapping_ranges(database: URL) -> None:
    """btree_gist and daterange give the constraint that P2-D07 needs (not probed before)."""
    with connect(database) as admin:
        run(
            admin,
            "CREATE TABLE ref.probe (code text NOT NULL, listing uuid NOT NULL, "
            "valid daterange NOT NULL CHECK (NOT isempty(valid)), "
            "EXCLUDE USING gist (code WITH =, valid WITH &&), "
            "EXCLUDE USING gist (listing WITH =, valid WITH &&))",
        )
        one, two = "00000000-0000-0000-0000-000000000001", "00000000-0000-0000-0000-000000000002"
        insert = "INSERT INTO ref.probe VALUES ('{}', '{}', '{}')"
        run(admin, insert.format("ABC", one, "[2020-01-01,2021-01-01)"))
        run(admin, insert.format("ABC", two, "[2021-01-01,)"))  # the code is used again
        run(admin, insert.format("XYZ", one, "[2021-01-01,)"))  # the listing is renamed
        assert refused(admin, insert.format("ABC", two, "[2020-12-31,2021-01-01)")) == OVERLAP
        assert refused(admin, insert.format("NEW", one, "[2030-01-01,)")) == OVERLAP


def test_errors_and_logs_show_neither_password_nor_values(
    app_url: URL, caplog: pytest.LogCaptureFixture
) -> None:
    password = str(app_url.password)
    wrong = password[::-1] + "x"
    value = "parameter-" + "value-for-test"
    with (
        caplog.at_level(logging.DEBUG),
        caplog.at_level(logging.DEBUG, logger="sqlalchemy.engine"),
        application(app_url) as engine,
        application(app_url.set(password=wrong)) as broken,
    ):
        with engine.connect() as connection, pytest.raises(DBAPIError) as failed:
            connection.execute(text("SELECT CAST(:v AS text) FROM missing"), {"v": value})
        with pytest.raises(OperationalError) as rejected:
            broken.connect()
    shown = "\n".join([caplog.text, repr(engine), str(failed.value), str(rejected.value)])
    assert "SELECT CAST" in caplog.text
    for hidden in (password, wrong, value):
        assert hidden not in shown
