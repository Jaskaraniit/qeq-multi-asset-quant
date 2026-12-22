"""Check the PostgreSQL server for the integration and migration tests (P2-I01; P2-D08).

``QEQ_TEST_DATABASE_URL`` must name a database that the tests may use:

* the host is this machine, and the database name ends in ``_test``;
* the server is PostgreSQL 17 with encoding UTF8 and the built-in locale C.UTF-8;
* the login is a superuser, because the tests create and drop databases and logins.

A missing or unsuitable database is an error, never a skipped test. The URL holds a
password, so no message repeats it.

Usage: ``python tools/check_database.py``. It prints the server's identity.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from itertools import groupby
from operator import itemgetter
from typing import Final
from urllib.parse import quote, unquote

from pydantic import SecretStr
from sqlalchemy import NullPool, create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import DBAPIError

from qeq.core.errors import REDACTED, ConfigurationError
from qeq.infra.config import TEST_HARNESS_ENV_VAR
from qeq.infra.db.engine import ServerInfo, check_server, parse_database_url

VARIABLE: Final = TEST_HARNESS_ENV_VAR
LOOPBACK: Final = frozenset({"127.0.0.1", "::1", "localhost"})
#: Length of the password pieces that :func:`redact` removes.
FRAGMENT: Final = 6
HELP: Final = "Set-up instructions: docs/onboarding/DATABASE.md"


class UnusableDatabaseError(Exception):
    """The integration tests cannot run; the message says why and how to fix it."""


def _password_forms(value: str) -> set[str]:
    """The password of a URL in each form that a message can hold. Works for a broken URL too."""
    user_info = value.partition("://")[2]
    if "@" in user_info:
        user_info = user_info.rpartition("@")[0]
    raw = user_info.partition(":")[2]
    plain = unquote(raw)
    escaped = plain.replace("\\", "\\\\").replace("'", "\\'")  # libpq connection string
    forms = {raw, plain, quote(plain, safe=""), quote(plain, safe=" +"), escaped}
    return (forms | {repr(form)[1:-1] for form in forms}) - {""}


def redact(message: str, value: str) -> str:
    """Remove the variable's value, and the password in it, from a diagnostic text.

    pytest shortens long values, so every piece of the password of ``FRAGMENT`` characters
    is removed as well. A shorter password is removed only where it appears whole.
    """
    if not value:
        return message
    secrets = {value}
    for form in _password_forms(value):
        size = min(len(form), FRAGMENT)
        secrets |= {form[i : i + size] for i in range(len(form) - size + 1)}
    hidden = bytearray(len(message))
    for secret in secrets:
        start = message.find(secret)
        while start >= 0:
            hidden[start : start + len(secret)] = b"\x01" * len(secret)
            start = message.find(secret, start + 1)
    return "".join(
        REDACTED if secret else "".join(character for character, _ in part)
        for secret, part in groupby(zip(message, hidden, strict=True), key=itemgetter(1))
    )


def usable_url(environ: Mapping[str, str]) -> URL:
    """The URL from ``environ``, if the tests may use it. Opens no connection."""
    url: URL | None = None
    problem = ""
    try:
        url = parse_database_url(SecretStr(environ.get(VARIABLE, "")), VARIABLE)
    except ConfigurationError as error:
        problem = error.message
    if url is None:
        raise UnusableDatabaseError(f"{problem}. {HELP}")
    if url.host not in LOOPBACK:
        raise UnusableDatabaseError(
            f"{VARIABLE}: the host must be this machine (127.0.0.1). {HELP}"
        )
    if not (url.database or "").endswith("_test"):
        raise UnusableDatabaseError(f"{VARIABLE}: the database name must end in _test. {HELP}")
    if url.query:
        raise UnusableDatabaseError(f"{VARIABLE}: remove the parameters after '?'. {HELP}")
    return url


def inspect(url: URL) -> ServerInfo:
    """Connect once and check the server that really answered.

    An error is raised outside the ``except`` blocks, so that it keeps no reference to the
    driver's own error, and its text is redacted here, whoever prints it.
    """
    engine = create_engine(
        url,
        poolclass=NullPool,
        hide_parameters=True,
        connect_args={"client_encoding": "utf8", "connect_timeout": 5},
    )
    problem = ""
    try:
        with engine.connect() as connection:
            driver = connection.connection.driver_connection
            # libpq variables such as PGHOSTADDR can redirect a connection.
            if driver is None or driver.info.hostaddr not in {"127.0.0.1", "::1"}:
                raise UnusableDatabaseError(f"the connection did not go to this machine. {HELP}")
            info = check_server(connection)
            if connection.execute(text("SHOW is_superuser")).scalar_one() != "on":
                raise UnusableDatabaseError(f"{VARIABLE}: the login must be a superuser. {HELP}")
            return info
    except DBAPIError as error:
        problem = f"cannot connect: {error.orig}"
    except ConfigurationError as error:
        problem = error.message
    value = url.render_as_string(hide_password=False)
    raise UnusableDatabaseError(redact(f"{problem}. {HELP}", value))


def main(environ: Mapping[str, str]) -> int:
    try:
        info = inspect(usable_url(environ))
    except UnusableDatabaseError as error:
        print(redact(f"ERROR: {error}", environ.get(VARIABLE, "")), file=sys.stderr)
        return 1
    print(
        f"PostgreSQL {info.version} (major {info.major}), encoding {info.encoding}, "
        f"built-in locale {info.locale}, on {sys.platform}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(os.environ))
