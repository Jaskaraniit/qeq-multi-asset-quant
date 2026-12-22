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
import re
import sys
from collections.abc import Mapping
from typing import Final
from urllib.parse import quote, unquote

from pydantic import SecretStr
from sqlalchemy import NullPool, create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import OperationalError

from qeq.core.errors import REDACTED, ConfigurationError
from qeq.infra.config import TEST_HARNESS_ENV_VAR
from qeq.infra.db.engine import ServerInfo, check_server, parse_database_url

VARIABLE: Final = TEST_HARNESS_ENV_VAR
LOOPBACK: Final = frozenset({"127.0.0.1", "::1", "localhost"})
HELP: Final = "Set-up instructions: docs/onboarding/DATABASE.md"


class UnusableDatabaseError(Exception):
    """The integration tests cannot run; the message says why and how to fix it."""


def redact(message: str, value: str) -> str:
    """Remove the variable's value, and the password in it, from a diagnostic text."""
    hidden = {value}
    if (match := re.match(r"[^:/]+://[^:/@]*:(.*)@", value)) is not None:
        password = match.group(1)
        hidden |= {password, unquote(password), quote(unquote(password), safe="")}
    for secret in sorted(hidden - {""}, key=len, reverse=True):
        message = message.replace(secret, REDACTED)
    return message


def usable_url(environ: Mapping[str, str]) -> URL:
    """The URL from ``environ``, if the tests may use it. Opens no connection."""
    try:
        url = parse_database_url(SecretStr(environ.get(VARIABLE, "")), VARIABLE)
    except ConfigurationError as error:
        raise UnusableDatabaseError(f"{error.message}. {HELP}") from None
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
    """Connect once and check the server that really answered."""
    engine = create_engine(
        url,
        poolclass=NullPool,
        hide_parameters=True,
        connect_args={"client_encoding": "utf8", "connect_timeout": 5},
    )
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
    except OperationalError as error:
        raise UnusableDatabaseError(f"cannot connect: {error.orig}. {HELP}") from None
    except ConfigurationError as error:
        raise UnusableDatabaseError(f"{error.message}. {HELP}") from None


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
