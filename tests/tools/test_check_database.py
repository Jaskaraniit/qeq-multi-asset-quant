"""tools/check_database.py without a server (P2-I01).

A stand-in connection gives answers that a CI server cannot, such as an address on another
machine. The same tool runs against the real server in tests/integration/.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import check_database
import pytest
from sqlalchemy.exc import OperationalError

PASSWORD = "pass-" + "value-for-test"
URL = f"postgresql://postgres:{PASSWORD}@127.0.0.1/qeq_test"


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
    assert PASSWORD not in captured.out + captured.err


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
    assert (captured.out, PASSWORD in captured.err) == ("", False)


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
    assert PASSWORD not in error
