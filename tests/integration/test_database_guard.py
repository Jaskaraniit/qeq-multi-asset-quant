"""The guard of the integration tests (P2-I01; AC-P2-01, P2-D08).

No server, a server that is not PostgreSQL 17, another host or another database must end the
session with an error and without a skipped test.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import check_database
import pytest
from db_support import REPO_ROOT, TestServer, connect, secret
from sqlalchemy.engine import URL

from qeq.core.errors import ConfigurationError
from qeq.infra.db.engine import SUPPORTED_MAJOR, check_server

HOST = "127.0.0.1"
BAD_URLS = [
    (None, "is not set"),
    ("", "is not set"),
    ("not a url", "is not a valid database URL"),
    ("sqlite:///x_test", "must start with postgresql://"),
    ("postgresql://u@db.example.com/qeq_test", "the host must be this machine"),
    (f"postgresql://u@{HOST}/qeq", "must end in _test"),
    (f"postgresql://u@{HOST}/qeq_test_old", "must end in _test"),
    (f"postgresql://u@{HOST}/qeq_test?host=db.example.com", "remove the parameters"),
    (f"postgresql://u@{HOST}/qeq_test?hostaddr=192.0.2.1", "remove the parameters"),
]


@pytest.mark.parametrize(("value", "problem"), BAD_URLS)
def test_an_unsuitable_url_is_refused(value: str | None, problem: str) -> None:
    environ = {} if value is None else {check_database.VARIABLE: value}
    with pytest.raises(check_database.UnusableDatabaseError) as caught:
        check_database.usable_url(environ)
    assert problem in str(caught.value)
    assert "docs/onboarding/DATABASE.md" in str(caught.value)


def _integration_session(tmp_path: Path, url: str | None) -> tuple[int, str]:
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("QEQ_")}
    if url is not None:
        env[check_database.VARIABLE] = url
    result = subprocess.run(  # noqa: S603 - fixed interpreter and arguments
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "no:cacheprovider",
            f"--junitxml={tmp_path / 'junit.xml'}",
            "tests/integration/test_append_only.py",
            "tests/integration/migrations",
        ],
        cwd=REPO_ROOT,
        env={**env, "PYTHONIOENCODING": "utf-8"},
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    return result.returncode, result.stdout + result.stderr


# Port 9 (discard) has no PostgreSQL server; the other two never open a connection.
@pytest.mark.parametrize(
    ("url", "problem"),
    [
        (None, "is not set"),
        ("postgresql://u@db.example.com/qeq_test", "the host must be this machine"),
        (f"postgresql://u@{HOST}/production", "must end in _test"),
        (f"postgresql://u@{HOST}:9/qeq_test", "cannot connect"),
    ],
)
def test_the_session_fails_without_a_usable_server_and_skips_nothing(
    tmp_path: Path, url: str | None, problem: str
) -> None:
    code, output = _integration_session(tmp_path, url)
    assert code == 1, output
    assert problem in output
    summary = (tmp_path / "junit.xml").read_text(encoding="utf-8")
    assert 'skipped="0"' in summary


def test_the_server_is_postgresql_17(server: TestServer) -> None:
    info = check_database.inspect(server.url)
    assert info.major == SUPPORTED_MAJOR == 17
    assert info.version.startswith("17.")


def test_the_check_prints_the_server_and_no_password(
    server: TestServer, capsys: pytest.CaptureFixture[str]
) -> None:
    environ = {check_database.VARIABLE: secret(server.url).get_secret_value()}
    assert check_database.main(environ) == 0
    out = capsys.readouterr().out
    assert out.startswith("PostgreSQL 17.")
    assert server.url.password
    assert server.url.password not in out


@pytest.mark.parametrize(
    "options",
    [
        "TEMPLATE template0 ENCODING 'SQL_ASCII' LOCALE_PROVIDER libc LOCALE 'C'",
        "TEMPLATE template0 ENCODING 'UTF8' LOCALE_PROVIDER libc LOCALE 'C'",
    ],
)
def test_a_database_with_another_encoding_or_collation_is_refused(
    server: TestServer, options: str
) -> None:
    with (
        server.database(options) as url,
        connect(url) as connection,
        pytest.raises(ConfigurationError, match="built-in locale"),
    ):
        check_server(connection)


def test_a_login_that_is_not_a_superuser_is_refused(server: TestServer, app_url: URL) -> None:
    with pytest.raises(check_database.UnusableDatabaseError, match="superuser"):
        check_database.inspect(app_url)


def test_a_wrong_password_is_reported_without_showing_it(server: TestServer, app_url: URL) -> None:
    wrong = "wrong-" + "value-for-test"
    with pytest.raises(check_database.UnusableDatabaseError) as caught:
        check_database.inspect(app_url.set(password=wrong))
    assert "cannot connect" in str(caught.value)
    assert wrong not in str(caught.value)
