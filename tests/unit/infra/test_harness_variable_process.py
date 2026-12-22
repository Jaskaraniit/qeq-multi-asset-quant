"""``QEQ_TEST_DATABASE_URL`` in real processes (owner clarification of P1-D20, 2026-12-22).

Windows treats environment variable names without regard to case, so ``qeq_test_database_url``
**is** ``QEQ_TEST_DATABASE_URL`` there, and it is permitted. On Linux it is another variable,
and it is rejected. A dictionary cannot show this, so these tests start ``qeq config show``
as a process of its own, directly and from a shell. They run on both systems in CI.
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

WINDOWS = os.name == "nt"
NAME = "QEQ_TEST_DATABASE_URL"
SPELLINGS = [NAME, "qeq_test_database_url", "Qeq_Test_Database_Url"]
PASSWORD = "p@ss/" + "value-for-test"
ENCODED = PASSWORD.replace("@", "%40").replace("/", "%2F")
VALUE = f"postgresql://postgres:{ENCODED}@127.0.0.1:5432/harness_test"
SHOW = ["-m", "qeq.bootstrap", "config", "show"]
APPLICATION = {
    "QEQ_DATABASE__URL": "postgresql://app@db.example.com/live",
    "QEQ_DATABASE__MIGRATION_URL": "postgresql://migrator@db.example.com/live",
}


def _run(command: list[str], **variables: str) -> tuple[int, str, str]:
    """Run a command in an environment whose only ``QEQ_*`` variables are the given ones."""
    clean = {k: v for k, v in os.environ.items() if not k.upper().startswith("QEQ_")}
    result = subprocess.run(  # noqa: S603 - fixed commands
        command,
        env={**clean, **variables, "PYTHONIOENCODING": "utf-8"},
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    for secret in (VALUE, PASSWORD, ENCODED):
        assert secret not in result.stdout + result.stderr
    return result.returncode, result.stdout, result.stderr


def _from_shell(name: str) -> list[str]:
    """The user's shell sets the variable, then starts QEQ."""
    if WINDOWS:
        script = (
            f"$env:{name} = '{VALUE}'; & '{sys.executable}' {' '.join(SHOW)}; exit $LASTEXITCODE"
        )
        return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script]
    return ["/bin/sh", "-c", f"export {name}='{VALUE}'; '{sys.executable}' {' '.join(SHOW)}"]


@pytest.mark.parametrize("name", SPELLINGS)
def test_what_a_process_sees(name: str) -> None:
    code = (
        f"import os; found = [n for n in os.environ if n.upper() == {NAME!r}]; "
        f"print(found, {NAME!r} in os.environ)"
    )
    seen = NAME if WINDOWS else name
    status, out, _ = _run([sys.executable, "-c", code], **{name: VALUE})
    assert (status, out.strip()) == (0, f"{[seen]} {seen == NAME}")


@pytest.mark.parametrize("name", SPELLINGS)
@pytest.mark.parametrize("shell", [False, True], ids=["process", "shell"])
def test_the_same_logical_variable_is_permitted(name: str, shell: bool) -> None:
    expected = _run([sys.executable, *SHOW])
    assert expected[0] == 0
    actual = _run(_from_shell(name)) if shell else _run([sys.executable, *SHOW], **{name: VALUE})
    if WINDOWS or name == NAME:
        assert actual == expected  # the same output, so the same values and hash
    else:
        assert actual[:2] == (2, "")
        assert f"unknown configuration environment variable {name}" in actual[2]


@pytest.mark.parametrize(
    "name",
    [
        "QEQ_TEST_DATABASE_URL_",
        "QEQ_TEST_DATABASE_URLS",
        "QEQ_TEST_DATABASE",
        "QEQ_TEST_DATABASE__URL",
        "QEQ_TEST__DATABASE_URL",
        "QEQ_TEST_REDIS_URL",
        "QEQ_DATABASE_URL",
        "qeq_test_database_urls",
        "qeq_unknown",
    ],
)
@pytest.mark.parametrize("shell", [False, True], ids=["process", "shell"])
def test_every_other_variable_is_rejected(name: str, shell: bool) -> None:
    if shell:
        status, out, error = _run(_from_shell(name))
    else:
        status, out, error = _run([sys.executable, *SHOW], **{name: VALUE})
    assert (status, out) == (2, "")
    seen = name.upper() if WINDOWS else name
    assert f"unknown configuration environment variable {seen}" in error


@pytest.mark.parametrize("application", [{}, APPLICATION], ids=["alone", "with application urls"])
def test_config_show_is_identical_with_and_without_it(application: dict[str, str]) -> None:
    without = _run([sys.executable, *SHOW], **application)
    assert without[0] == 0
    assert _run([sys.executable, *SHOW], **application, **{NAME: VALUE}) == without


def test_migrations_do_not_fall_back_to_it() -> None:
    command = [sys.executable, "-m", "alembic", "upgrade", "head"]
    status, out, error = _run(command, **{NAME: VALUE})
    assert status != 0
    assert "database.migration_url: is not set" in out + error
