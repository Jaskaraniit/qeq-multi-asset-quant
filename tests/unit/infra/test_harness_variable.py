"""The restrictions on ``QEQ_TEST_DATABASE_URL`` (owner clarification of P1-D20, 2026-12-22).

These tests call the loader with a dictionary. ``test_harness_variable_process.py`` starts
real processes, where the operating system decides about upper and lower case.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import check_database
import pytest

from qeq import bootstrap
from qeq.core.errors import ConfigurationError
from qeq.core.serialization import Envelope
from qeq.infra.config import (
    CONFIG_SCHEMA,
    CONFIG_SCHEMA_VERSION,
    NON_CONFIG_ENV_VARS,
    TEST_HARNESS_ENV_VAR,
    public_values,
    resolved_config,
    secret_values,
)
from qeq.infra.db.engine import create_engine_from, create_migration_engine

REPO_ROOT = Path(__file__).resolve().parents[3]
PASSWORD = "p@ss/" + "value-for-test"
ENCODED = PASSWORD.replace("@", "%40").replace("/", "%2F")
VALUE = f"postgresql://postgres:{ENCODED}@127.0.0.1:5432/harness_test"
APPLICATION = {
    "QEQ_DATABASE__URL": "postgresql://app@db.example.com/live",
    "QEQ_DATABASE__MIGRATION_URL": "postgresql://migrator@db.example.com/live",
}


def test_only_the_exact_name_is_permitted() -> None:
    assert TEST_HARNESS_ENV_VAR == "QEQ_TEST_DATABASE_URL"
    assert TEST_HARNESS_ENV_VAR not in NON_CONFIG_ENV_VARS
    resolved_config(environ={"QEQ_TEST_DATABASE_URL": VALUE})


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
    ],
)
def test_another_name_is_rejected_without_showing_its_value(name: str) -> None:
    with pytest.raises(ConfigurationError, match="unknown configuration") as caught:
        resolved_config(environ={name: VALUE})
    assert caught.value.details == {"variable": name}
    assert "value-for-test" not in caught.value.to_json()


def test_the_loader_knows_one_spelling_of_the_key() -> None:
    """This matters on Linux only. On Windows names have no case: Python gives every name in
    upper case, so the loader never sees another spelling there."""
    with pytest.raises(ConfigurationError, match="unknown configuration"):
        resolved_config(environ={"qeq_test_database_url": VALUE})


@pytest.mark.parametrize("environ", [{}, APPLICATION], ids=["no application url", "with urls"])
def test_it_changes_no_setting_hash_or_secret(environ: dict[str, str]) -> None:
    without = resolved_config(environ=environ)
    with_it = resolved_config(environ={**environ, TEST_HARNESS_ENV_VAR: VALUE})
    assert with_it == without
    assert with_it.config_hash == without.config_hash
    assert public_values(with_it.settings) == public_values(without.settings)
    assert secret_values(with_it.settings) == sorted(environ.values())
    assert (with_it.settings.database.url is None) == (not environ)
    envelopes = [
        Envelope(CONFIG_SCHEMA, CONFIG_SCHEMA_VERSION, public_values(resolved.settings)).to_bytes()
        for resolved in (with_it, without)
    ]
    assert envelopes[0] == envelopes[1]


def test_the_engines_use_the_application_urls() -> None:
    environ = {**APPLICATION, TEST_HARNESS_ENV_VAR: VALUE}
    database = resolved_config(environ=environ).settings.database
    for engine, user in ((create_engine_from, "app"), (create_migration_engine, "migrator")):
        url = engine(database).url
        assert (url.username, url.host, url.database) == (user, "db.example.com", "live")
    alone = resolved_config(environ={TEST_HARNESS_ENV_VAR: VALUE}).settings.database
    for engine in (create_engine_from, create_migration_engine):
        with pytest.raises(ConfigurationError, match="is not set"):
            engine(alone)


def test_the_command_line_prints_nothing_of_it(capsys: pytest.CaptureFixture[str]) -> None:
    assert bootstrap.main(["config", "show"], environ={}) == 0
    expected = capsys.readouterr()
    assert bootstrap.main(["config", "show"], environ={TEST_HARNESS_ENV_VAR: VALUE}) == 0
    assert capsys.readouterr() == expected
    assert "harness_test" not in json.dumps(expected)


def test_no_product_file_uses_it() -> None:
    found = {
        path.relative_to(REPO_ROOT).as_posix()
        for folder in ("src", "migrations", "configs", "deploy")
        for path in (REPO_ROOT / folder).rglob("*")
        if path.is_file()
        and "__pycache__" not in path.parts
        and any(
            name in path.read_text(encoding="utf-8")
            for name in ("QEQ_TEST_DATABASE_URL", "TEST_HARNESS_ENV_VAR")
        )
    }
    assert found == {"src/qeq/infra/config.py"}


def test_diagnostics_lose_the_value_and_the_password_in_every_form() -> None:
    message = f"a {VALUE} b {PASSWORD} c {ENCODED} d"
    assert check_database.redact(message, VALUE) == "a [REDACTED] b [REDACTED] c [REDACTED] d"
    assert check_database.redact("nothing to hide", "") == "nothing to hide"


def test_the_report_of_a_failing_test_does_not_show_it(tmp_path: Path) -> None:
    """Without the hook pytest prints all three values; the second run proves that."""
    (tmp_path / "test_leak.py").write_text(
        "import os\n"
        "from urllib.parse import unquote\n"
        "def test_leak():\n"
        "    value = os.environ['QEQ_TEST_DATABASE_URL']\n"
        "    password = value.split(':')[2].split('@')[0]\n"
        "    print('printed', value)\n"
        "    assert (value, password, unquote(password)) == ()\n",
        encoding="utf-8",
    )
    folders = [REPO_ROOT / "tests" / "integration", REPO_ROOT / "tools"]
    env = {
        **os.environ,
        TEST_HARNESS_ENV_VAR: VALUE,
        "PYTHONPATH": os.pathsep.join(map(str, folders)),
        "PYTHONIOENCODING": "utf-8",
    }

    def report(*plugin: str) -> str:
        junit = tmp_path / "junit.xml"
        result = subprocess.run(  # noqa: S603 - fixed interpreter and arguments
            [
                sys.executable,
                "-m",
                "pytest",
                "-vv",
                "-p",
                "no:cacheprovider",
                *plugin,
                f"--rootdir={tmp_path}",
                f"--junitxml={junit}",
                str(tmp_path / "test_leak.py"),
            ],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
        assert result.returncode == 1, result.stdout + result.stderr
        return result.stdout + result.stderr + junit.read_text(encoding="utf-8")

    hidden = report("-p", "secret_reports")
    shown = report()
    for secret in (VALUE, PASSWORD, ENCODED):
        assert secret in shown
        assert secret not in hidden
    assert "[REDACTED]" in hidden
