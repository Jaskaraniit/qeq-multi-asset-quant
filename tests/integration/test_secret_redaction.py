"""Every failure that involves ``QEQ_TEST_DATABASE_URL``, against a real server (P1-D20).

The password holds characters that a URL must encode. Each case starts the real tool and a
real pytest session, in its noisiest form: with local variables, captured output and a JUnit
file. Neither the URL nor the password, in any form, may appear.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote

import check_database
import pytest
from db_support import REPO_ROOT, TestServer
from sqlalchemy.engine import URL

PASSWORD = "p@s:s/w%rd+' &<" + "value-for-test"
WRONG = "wr@ng:/%+' &<" + "other-for-test"
PLANTED = """
import logging, os, sys, warnings
import check_database, pytest
from db_support import TestServer, config_for, connect, rows, secret
from qeq.infra.db.engine import create_engine_from

URL = check_database.usable_url(os.environ)
VALUE = os.environ["QEQ_TEST_DATABASE_URL"]

@pytest.fixture
def broken():
    password = URL.password
    raise RuntimeError(f"fixture {VALUE} {password}")

def test_fixture(broken): pass

def test_assertion():
    print("out", VALUE); print("err", URL.password, file=sys.stderr)
    logging.getLogger("x").error("log %s", VALUE)
    assert {"url": VALUE, "password": URL.password} == {}

def test_chain():
    try:
        with connect(URL) as connection:
            rows(connection, "SELECT * FROM missing")
    except Exception as error:
        raise RuntimeError(f"wrapped {VALUE!r}") from error

def test_engine():
    engine = create_engine_from(config_for(URL.set(password=URL.password + "x")))
    engine.connect()

def test_warning(): warnings.warn(f"warning {VALUE}")

def test_server_password(): pytest.fail(secret(URL).get_secret_value())
"""


@pytest.fixture(scope="module")
def superuser(server: TestServer) -> Iterator[URL]:
    with server.login(options="SUPERUSER", password=PASSWORD) as (name, password):
        yield server.url.set(username=name, password=password)


def _value(url: URL) -> str:
    """The URL as a user writes it, with every special character encoded."""
    password = quote(str(url.password), safe="")
    return f"postgresql://{url.username}:{password}@{url.host}:{url.port or 5432}/{url.database}"


def _run(value: str, *command: str, **variables: str) -> tuple[int, str]:
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("QEQ_")}
    folders = [REPO_ROOT / "tests" / "integration", REPO_ROOT / "tools"]
    result = subprocess.run(  # noqa: S603 - fixed interpreter and arguments
        [sys.executable, *command],
        cwd=REPO_ROOT,
        env={
            **env,
            check_database.VARIABLE: value,
            "PYTHONPATH": os.pathsep.join(map(str, folders)),
            "PYTHONIOENCODING": "utf-8",
            **variables,
        },
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    return result.returncode, result.stdout + result.stderr


def _assert_clean(output: str, value: str, password: str) -> None:
    pieces = {password[i : i + 6] for i in range(len(password) - 5)}
    encoded = quote(password, safe="")
    leaks = [secret for secret in {value, password, encoded, *pieces} if secret in output]
    # The message must not repeat what it found.
    assert len(leaks) == 0, f"{len(leaks)} secret texts in the output"


def _cases(url: URL) -> dict[str, tuple[URL, str]]:
    return {
        "wrong password": (url.set(password=WRONG), "cannot connect"),
        "missing database": (url.set(database="qeq_missing_test"), "cannot connect"),
        "closed port": (url.set(port=9), "cannot connect"),
        "other host": (url.set(host="db.example.com"), "the host must be this machine"),
        "other name": (url.set(database="production"), "must end in _test"),
    }


CASES = ["wrong password", "missing database", "closed port", "other host", "other name"]


@pytest.mark.parametrize("case", CASES)
def test_a_failed_check_shows_no_secret(superuser: URL, case: str) -> None:
    url, problem = _cases(superuser)[case]
    status, output = _run(_value(url), "tools/check_database.py")
    assert status == 1
    assert problem in output
    _assert_clean(output, _value(url), str(url.password))


def test_a_rejected_server_shows_no_secret(server: TestServer, superuser: URL) -> None:
    """The checks that follow a successful connection: locale, encoding and superuser."""
    libc = "TEMPLATE template0 ENCODING 'UTF8' LOCALE_PROVIDER libc LOCALE 'C'"
    with server.database(libc) as other, server.login(password=PASSWORD) as (name, _):
        for url, problem in (
            (superuser.set(database=other.database), "built-in locale"),
            (superuser.set(username=name), "must be a superuser"),
        ):
            status, output = _run(_value(url), "tools/check_database.py")
            assert status == 1
            assert problem in output
            _assert_clean(output, _value(url), PASSWORD)


def test_the_encoded_password_works(superuser: URL) -> None:
    status, output = _run(_value(superuser), "tools/check_database.py")
    assert (status, output.startswith("PostgreSQL 17.")) == (0, True)
    _assert_clean(output, _value(superuser), PASSWORD)


@pytest.mark.parametrize("case", CASES)
def test_a_failing_session_shows_no_secret(superuser: URL, case: str, tmp_path: Path) -> None:
    url, problem = _cases(superuser)[case]
    junit = tmp_path / "junit.xml"
    options = ["-vv", "--showlocals", "--full-trace", "-p", "no:cacheprovider"]
    target = "tests/integration/test_append_only.py"
    status, output = _run(
        _value(url), "-m", "pytest", *options, f"--junitxml={junit}", target, "-k", "every_table"
    )
    assert status == 1
    assert problem in output
    written = junit.read_text(encoding="utf-8")
    _assert_clean(output + written, _value(url), str(url.password))


@pytest.mark.parametrize("trace", ["long", "short", "native", "line"])
def test_failing_tests_show_no_secret(superuser: URL, tmp_path: Path, trace: str) -> None:
    (tmp_path / "test_planted.py").write_text(PLANTED, encoding="utf-8")
    junit = tmp_path / "junit.xml"
    status, output = _run(
        _value(superuser),
        *("-m", "pytest", "-vv", "--showlocals", f"--tb={trace}", "-p", "no:cacheprovider"),
        *("-p", "secret_reports", f"--rootdir={tmp_path}", f"--junitxml={junit}"),
        *("-W", "error", str(tmp_path / "test_planted.py")),
    )
    assert status == 1, output[-500:]
    assert "5 failed, 1 error" in output
    assert "[REDACTED]" in output
    _assert_clean(output + junit.read_text(encoding="utf-8"), _value(superuser), PASSWORD)


def test_a_failing_import_shows_no_secret(superuser: URL, tmp_path: Path) -> None:
    source = "import os\nraise RuntimeError(os.environ['QEQ_TEST_DATABASE_URL'])\n"
    (tmp_path / "test_planted.py").write_text(source, encoding="utf-8")
    status, output = _run(
        _value(superuser),
        *("-m", "pytest", "-p", "no:cacheprovider", "-p", "secret_reports"),
        *(f"--rootdir={tmp_path}", str(tmp_path / "test_planted.py")),
    )
    assert status == 2
    assert "[REDACTED]" in output
    _assert_clean(output, _value(superuser), PASSWORD)


def test_a_failed_migration_login_shows_no_secret(superuser: URL) -> None:
    """The harness passes the URL on to Alembic, which prints a full traceback."""
    wrong = _value(superuser.set(password=WRONG))
    command = ("-m", "alembic", "upgrade", "head")
    status, output = _run(wrong, *command, QEQ_DATABASE__MIGRATION_URL=wrong)
    assert status != 0
    assert "password authentication failed" in output
    _assert_clean(output, wrong, WRONG)
