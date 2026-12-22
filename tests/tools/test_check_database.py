"""tools/check_database.py without a server (P2-I01).

A stand-in connection gives answers that a CI server cannot, such as an address on another
machine. The same tool runs against the real server in tests/integration/.
"""

from __future__ import annotations

import json
import traceback
from types import SimpleNamespace
from typing import Any
from urllib.parse import quote

import check_database
import pytest
from sqlalchemy.exc import OperationalError

PASSWORD = "p@s:s/w%rd+' &<" + "value-for-test"
ENCODED = quote(PASSWORD, safe="")
URL = f"postgresql://postgres:{ENCODED}@127.0.0.1/qeq_test"
HIDDEN = (URL, PASSWORD, ENCODED, "value-for-test")


def _shows_secret(text: str) -> bool:
    return any(secret in text for secret in HIDDEN)


def _chain(error: BaseException | None) -> list[BaseException]:
    """The error and everything it keeps, also what a normal traceback leaves out."""
    found: list[BaseException] = []
    queue = [error]
    while queue:
        if (item := queue.pop()) is not None and item not in found:
            found.append(item)
            queue += [item.__cause__, item.__context__]
    return found


class _Connection:
    def __init__(self, answers: dict[str, Any], address: str) -> None:
        driver = SimpleNamespace(info=SimpleNamespace(hostaddr=address))
        self.connection = SimpleNamespace(driver_connection=driver)
        self.answers = answers

    def __enter__(self) -> _Connection:
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def execute(self, statement: object) -> Any:
        answer = next(v for k, v in self.answers.items() if k in str(statement))
        return SimpleNamespace(scalar_one=lambda: answer, one=lambda: answer)


def _serve(monkeypatch: pytest.MonkeyPatch, address: str = "127.0.0.1", **changes: Any) -> None:
    answers = {
        "server_version_num": "170012",
        "server_version": "17.12",
        "pg_database": ("UTF8", "b", "C.UTF-8"),
        "is_superuser": "on",
        **changes,
    }
    engine = SimpleNamespace(connect=lambda: _Connection(answers, address))
    monkeypatch.setattr(check_database, "create_engine", lambda *_, **__: engine)


def test_a_good_server_is_described_without_the_password(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _serve(monkeypatch)
    assert check_database.main({check_database.VARIABLE: URL}) == 0
    captured = capsys.readouterr()
    assert captured.out.startswith("PostgreSQL 17.12 (major 17), encoding UTF8, ")
    assert not _shows_secret(captured.out + captured.err)


@pytest.mark.parametrize(
    ("address", "changes", "problem"),
    [
        ("192.0.2.1", {}, "did not go to this machine"),
        ("127.0.0.1", {"is_superuser": "off"}, "must be a superuser"),
        ("127.0.0.1", {"server_version_num": "160015"}, "PostgreSQL 17 is required"),
        ("127.0.0.1", {"pg_database": ("UTF8", "c", None)}, "built-in locale"),
    ],
)
def test_an_unsuitable_server_is_an_error(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    address: str,
    changes: dict[str, Any],
    problem: str,
) -> None:
    _serve(monkeypatch, address, **changes)
    assert check_database.main({check_database.VARIABLE: URL}) == 1
    captured = capsys.readouterr()
    assert problem in captured.err
    assert "docs/onboarding/DATABASE.md" in captured.err
    assert (captured.out, _shows_secret(captured.err)) == ("", False)


def test_no_server_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail() -> None:
        raise OperationalError("connect", {}, Exception("connection refused"))

    engine = SimpleNamespace(connect=fail)
    monkeypatch.setattr(check_database, "create_engine", lambda *_, **__: engine)
    with pytest.raises(check_database.UnusableDatabaseError, match="cannot connect"):
        check_database.inspect(check_database.usable_url({check_database.VARIABLE: URL}))


@pytest.mark.parametrize(
    ("environ", "problem"),
    [
        ({}, "is not set"),
        ({check_database.VARIABLE: URL.replace("127.0.0.1", "db.example.com")}, "this machine"),
        ({check_database.VARIABLE: URL.removesuffix("_test")}, "must end in _test"),
        ({check_database.VARIABLE: URL + "?hostaddr=192.0.2.1"}, "remove the parameters"),
    ],
)
def test_an_unsuitable_url_is_an_error(
    environ: dict[str, str], problem: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert check_database.main(environ) == 1
    error = capsys.readouterr().err
    assert problem in error
    assert not _shows_secret(error)


# ------------------------------------------------------------------ no failure keeps a secret

BROKEN_URLS = {
    "no host, the password is read as a port": f"postgresql://postgres:{ENCODED}",
    "bad port": f"postgresql://postgres:x@127.0.0.1:{ENCODED}/qeq_test",
    "password not encoded": f"postgresql://postgres:{PASSWORD}@127.0.0.1/qeq_test",
    "not a URL": PASSWORD,
    "other database system": URL.replace("postgresql", "mysql"),
    "other host": URL.replace("127.0.0.1", "db.example.com"),
    "other name": URL + "_old",
    "parameters": URL + "?options=x",
}


@pytest.mark.parametrize("url", BROKEN_URLS.values(), ids=BROKEN_URLS.keys())
def test_a_broken_url_leaves_nothing_in_the_whole_exception_chain(url: str) -> None:
    with pytest.raises(check_database.UnusableDatabaseError) as caught:
        check_database.usable_url({check_database.VARIABLE: url})
    chain = _chain(caught.value)
    assert not _shows_secret("".join(f"{e!s} {e!r} {e.args!r}" for e in chain))
    assert not _shows_secret("".join(traceback.format_exception(caught.value)))
    assert chain == [caught.value]


def test_a_driver_error_that_quotes_the_password_is_redacted_and_not_kept(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail() -> None:
        raise OperationalError("connect", {}, Exception(f"bad: {URL} password={PASSWORD!r}"))

    engine = SimpleNamespace(connect=fail)
    monkeypatch.setattr(check_database, "create_engine", lambda *_, **__: engine)
    with pytest.raises(check_database.UnusableDatabaseError, match="cannot connect") as caught:
        check_database.inspect(check_database.usable_url({check_database.VARIABLE: URL}))
    assert _chain(caught.value) == [caught.value]
    assert not _shows_secret(str(caught.value))
    assert "[REDACTED]" in str(caught.value)


@pytest.mark.parametrize(
    "text",
    [
        URL,
        PASSWORD,
        ENCODED,
        repr({"password": PASSWORD}),
        json.dumps({"url": URL}),
        "password='" + PASSWORD.replace("'", "\\'") + "'",  # as in a libpq connection string
        repr(PASSWORD)[:14] + "..." + repr(PASSWORD)[-9:],  # as pytest shortens a value
    ],
)
def test_redaction_covers_every_form_of_the_password(text: str) -> None:
    clean = check_database.redact(f"before {text} after", URL)
    assert clean.startswith("before ")
    assert clean.endswith(" after")
    pieces = {PASSWORD[i : i + 6] for i in range(len(PASSWORD) - 5)}
    assert not _shows_secret(clean)
    assert not any(piece in clean for piece in pieces)


def test_redaction_leaves_other_text_alone() -> None:
    text = "PostgreSQL 17 is required, but the server is 16.15"
    assert check_database.redact(text, URL) == text
    assert check_database.redact(text, "") == text
