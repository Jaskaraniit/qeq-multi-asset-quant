"""Tests for qeq.infra.config (P1-I04; hash migrated to the canonical scheme by P1-I06)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Annotated, Any, ClassVar, Literal

import pytest
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

from qeq.core.errors import ConfigurationError
from qeq.infra import config as cfg
from qeq.infra.config import (
    HASH_SCHEME,
    QeqSettings,
    public_values,
    resolved_config,
    secret_values,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULTS_FILE = REPO_ROOT / "configs" / "defaults" / "qeq.toml"
# Canonical hash (scheme qeq-canonical-json-v1, P1-D19/P1-D25) of the built-in defaults
# envelope, version 2 since P2-I01. It equals golden case S011, whose value was computed with
# coreutils sha256sum from hand-written bytes. Asserted on Windows and Linux CI, so it also
# proves the hash is identical on both platforms. (Interim P1-I04 value: 944b9a89491b...)
DEFAULT_HASH = "aee6790c1bc590f6f6d1ab741fff10bdbb0358ce62b83435a7bfa6f98bc0519a"
DEFAULT_ENVELOPE_BYTES = (
    b'{"data":{"database":{"connect_timeout_seconds":5,"pool_size":5,'
    b'"pool_timeout_seconds":10,"statement_timeout_ms":60000},'
    b'"execution":{"live":{"enabled":false}}},'
    b'"schema":"qeq.infra.config.QeqSettings","schema_version":2}'
)


# A settings model with more field types than Phase 1 needs, to exercise the loading
# rules (string, integer, list and secret fields) without adding production keys.
class _Demo(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid", frozen=True)
    name: str = "default"
    retries: int = 3
    tags: list[str] = Field(default_factory=list)
    mode: Literal["fast", "safe"] = "safe"
    api_secret: SecretStr | None = None
    token: Annotated[SecretStr, Field(min_length=4)] | None = None


class _Settings(QeqSettings):
    demo: _Demo = Field(default_factory=_Demo)


# Secret-shaped values are assembled at runtime so that secret scanners never see a literal.
ENV_SECRET = "env-" + "value-for-test"


def write(tmp_path: Path, text: str, name: str = "qeq.toml") -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def load(tmp_path: Path | None = None, toml: str | None = None, **env: str) -> cfg.ResolvedConfig:
    path = write(tmp_path, toml) if tmp_path is not None and toml is not None else None
    return resolved_config(path, environ=env, settings_cls=_Settings)


def settings_of(resolved: cfg.ResolvedConfig) -> _Settings:
    assert isinstance(resolved.settings, _Settings)
    return resolved.settings


# --------------------------------------------------------------------------- defaults


def test_built_in_defaults() -> None:
    resolved = resolved_config(environ={})
    assert resolved.settings.execution.live.enabled is False
    assert resolved.config_file is None
    assert resolved.hash_scheme == HASH_SCHEME == "qeq-canonical-json-v1"
    assert resolved.config_hash == DEFAULT_HASH


def test_live_trading_is_disabled_by_default_everywhere() -> None:
    assert QeqSettings().execution.live.enabled is False
    assert cfg.LiveExecutionConfig().enabled is False


def test_defaults_file_mirrors_the_model_defaults() -> None:
    from_file = resolved_config(DEFAULTS_FILE, environ={})
    assert public_values(from_file.settings) == public_values(QeqSettings())
    assert from_file.config_hash == DEFAULT_HASH
    # Every non-secret key is written out in the defaults file.
    import tomllib

    data = tomllib.loads(DEFAULTS_FILE.read_text(encoding="utf-8"))
    for leaf in cfg._leaves(QeqSettings):
        if leaf.is_secret:
            assert not cfg._get_path(data, leaf.path)[0]
            continue
        present, value = cfg._get_path(data, leaf.path)
        assert present, f"{leaf.dotted} missing from configs/defaults/qeq.toml"
        assert value == leaf.field.default


def test_settings_are_immutable() -> None:
    settings = resolved_config(environ={}).settings
    with pytest.raises(ValidationError, match="frozen"):
        settings.execution.live.enabled = True


def test_direct_construction_never_reads_the_process_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("QEQ_DEMO__NAME", "from-process-env")
    monkeypatch.setenv("QEQ_NOT_A_KEY", "x")
    assert _Settings().demo.name == "default"
    assert settings_of(resolved_config(environ={}, settings_cls=_Settings)).demo.name == "default"


# --------------------------------------------------------------------------- precedence


def test_precedence_defaults_then_file_then_environment(tmp_path: Path) -> None:
    toml = '[demo]\nname = "from-file"\nretries = 5\n'
    settings = settings_of(load(tmp_path, toml, QEQ_DEMO__NAME="from-env"))
    assert settings.demo.name == "from-env"  # environment beats file
    assert settings.demo.retries == 5  # file beats default
    assert settings.demo.tags == []  # default where nothing overrides


def test_environment_json_literals_for_non_text_fields(tmp_path: Path) -> None:
    settings = settings_of(load(None, None, QEQ_DEMO__RETRIES="7", QEQ_DEMO__TAGS='["a", "b"]'))
    assert settings.demo.retries == 7
    assert settings.demo.tags == ["a", "b"]


def test_text_fields_take_the_environment_value_verbatim() -> None:
    settings = settings_of(load(None, None, QEQ_DEMO__NAME="42"))
    assert settings.demo.name == "42"


def test_literal_text_fields_take_the_environment_value_verbatim() -> None:
    assert settings_of(load(None, None, QEQ_DEMO__MODE="fast")).demo.mode == "fast"
    with pytest.raises(ConfigurationError, match=r"demo\.mode"):
        load(None, None, QEQ_DEMO__MODE="turbo")


def test_environment_variable_names_are_case_insensitive() -> None:
    settings = settings_of(load(None, None, qeq_demo__name="lower"))
    assert settings.demo.name == "lower"


def test_config_file_from_environment_and_explicit_path_wins(tmp_path: Path) -> None:
    env_file = write(tmp_path, '[demo]\nname = "env-file"\n', "env.toml")
    arg_file = write(tmp_path, '[demo]\nname = "arg-file"\n', "arg.toml")
    by_env = resolved_config(environ={"QEQ_CONFIG_FILE": str(env_file)}, settings_cls=_Settings)
    assert settings_of(by_env).demo.name == "env-file"
    assert by_env.config_file == str(env_file)
    by_arg = resolved_config(
        arg_file, environ={"QEQ_CONFIG_FILE": str(env_file)}, settings_cls=_Settings
    )
    assert settings_of(by_arg).demo.name == "arg-file"


def test_empty_config_file_variable_means_no_file() -> None:
    assert resolved_config(environ={"QEQ_CONFIG_FILE": ""}).config_file is None


@pytest.mark.parametrize("name", ["plain.toml", "with space.toml", "dossier-é.toml"])
def test_file_paths_with_spaces_and_non_ascii_names(tmp_path: Path, name: str) -> None:
    nested = tmp_path / "sub dir"
    nested.mkdir()
    path = write(nested, '[demo]\nname = "ok"\n', name)
    assert (
        settings_of(resolved_config(str(path), environ={}, settings_cls=_Settings)).demo.name
        == "ok"
    )


def test_relative_file_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write(tmp_path, "[demo]\nretries = 9\n", "rel.toml")
    monkeypatch.chdir(tmp_path)
    assert (
        settings_of(resolved_config("rel.toml", environ={}, settings_cls=_Settings)).demo.retries
        == 9
    )


# --------------------------------------------------------------------------- unknown keys


@pytest.mark.parametrize(
    "toml",
    [
        "unknown = 1\n",
        '[demo]\nnmae = "typo"\n',
        "[execution.live]\nenable = true\n",
        "[demo.name]\nx = 1\n",
    ],
)
def test_unknown_or_misplaced_keys_in_the_file_are_rejected(tmp_path: Path, toml: str) -> None:
    with pytest.raises(ConfigurationError, match="invalid configuration"):
        load(tmp_path, toml)


@pytest.mark.parametrize(
    "variable",
    [
        "QEQ_UNKNOWN",
        "QEQ_DEMO__NMAE",
        "QEQ_DEMO",
        "QEQ_EXECUTION__LIVE__ENABLE",
        "QEQ_DEMO__NAME__X",
    ],
)
def test_unknown_environment_variables_are_rejected(variable: str) -> None:
    with pytest.raises(
        ConfigurationError, match="unknown configuration environment variable"
    ) as caught:
        load(None, None, **{variable: "x"})
    assert caught.value.details == {"variable": variable}


def test_documented_non_config_variables_are_allowed() -> None:
    env = {"QEQ_LIVE_TRADING": "enabled", "QEQ_DATA_ROOT": "D:\\qeq-data", "QEQ_CONFIG_FILE": ""}
    assert resolved_config(environ=env).config_hash == DEFAULT_HASH
    allowed = {
        "QEQ_CONFIG_FILE",
        "QEQ_LIVE_TRADING",
        "QEQ_DATA_ROOT",
        "QEQ_TEST_DATABASE_URL",  # P2-I01, P2-D08
    }
    assert allowed == cfg.NON_CONFIG_ENV_VARS


def test_other_environment_variables_are_ignored() -> None:
    assert resolved_config(environ={"PATH": "/bin", "QEQX_OTHER": "1"}).config_hash == DEFAULT_HASH


# --------------------------------------------------------------------------- strict types


@pytest.mark.parametrize(
    "toml",
    [
        '[demo]\nretries = "3"\n',  # string for int
        "[demo]\nretries = 3.0\n",  # float for int
        "[demo]\nname = 5\n",  # int for str
        '[demo]\ntags = "a"\n',  # str for list
        '[execution.live]\nenabled = "false"\n',  # string for bool
        "[execution.live]\nenabled = 0\n",  # int for bool
    ],
)
def test_wrong_types_in_the_file_are_rejected_not_coerced(tmp_path: Path, toml: str) -> None:
    with pytest.raises(ConfigurationError, match="invalid configuration"):
        load(tmp_path, toml)


@pytest.mark.parametrize(
    ("variable", "value", "fragment"),
    [
        ("QEQ_DEMO__RETRIES", "three", "JSON literal"),
        ("QEQ_DEMO__RETRIES", '"3"', "invalid configuration"),
        ("QEQ_DEMO__RETRIES", "3.5", "invalid configuration"),
        ("QEQ_DEMO__TAGS", "a,b", "JSON literal"),
        ("QEQ_DEMO__TAGS", '"a"', "invalid configuration"),
    ],
)
def test_wrong_types_from_the_environment_are_rejected(
    variable: str, value: str, fragment: str
) -> None:
    with pytest.raises(ConfigurationError, match=fragment):
        load(None, None, **{variable: value})


def test_validation_errors_name_keys_but_never_values(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError) as caught:
        load(tmp_path, '[demo]\nretries = "p4ssw0rd-like-value"\n')
    error = caught.value
    assert error.details == {"problems": [{"key": "demo.retries", "problem": "int_type"}]}
    assert "p4ssw0rd-like-value" not in error.to_json() + str(error) + repr(error)


# --------------------------------------------------------------------------- live flag (G1)


def test_live_flag_can_be_enabled_by_a_configuration_file(tmp_path: Path) -> None:
    resolved = resolved_config(write(tmp_path, "[execution.live]\nenabled = true\n"), environ={})
    assert resolved.settings.execution.live.enabled is True
    assert resolved.config_hash != DEFAULT_HASH


@pytest.mark.parametrize("value", ["true", "false"])
def test_live_flag_cannot_be_set_from_the_environment(value: str) -> None:
    with pytest.raises(ConfigurationError, match="only in a configuration file") as caught:
        resolved_config(environ={"QEQ_EXECUTION__LIVE__ENABLED": value})
    assert caught.value.details == {
        "key": "execution.live.enabled",
        "variable": "QEQ_EXECUTION__LIVE__ENABLED",
    }


# --------------------------------------------------------------------------- secrets


def test_secret_from_the_environment_is_loaded_but_never_shown_or_hashed() -> None:
    with_secret = load(None, None, QEQ_DEMO__API_SECRET=ENV_SECRET)
    without = load(None, None)
    settings = settings_of(with_secret)
    assert settings.demo.api_secret is not None
    assert settings.demo.api_secret.get_secret_value() == ENV_SECRET
    assert "api_secret" not in public_values(settings)["demo"]  # type: ignore[operator]
    assert ENV_SECRET not in str(public_values(settings))
    assert with_secret.config_hash == without.config_hash
    assert secret_values(settings) == [ENV_SECRET]
    assert ENV_SECRET not in repr(settings)


@pytest.mark.parametrize("value", ['"in-file-secret"', '""'])
def test_secret_in_a_file_is_refused(tmp_path: Path, value: str) -> None:
    path = write(tmp_path, f"[demo]\napi_secret = {value}\n")
    with pytest.raises(
        ConfigurationError, match="secret and cannot be set in a configuration file"
    ) as caught:
        resolved_config(path, environ={}, settings_cls=_Settings)
    assert "in-file-secret" not in caught.value.to_json()
    assert caught.value.details["key"] == "demo.api_secret"


def test_unset_or_empty_secrets_are_not_listed() -> None:
    assert secret_values(settings_of(load(None, None))) == []
    assert secret_values(settings_of(load(None, None, QEQ_DEMO__API_SECRET=""))) == []


# --------------------------------------------------------------------------- hash


def test_hash_is_stable_and_order_independent(tmp_path: Path) -> None:
    a = write(tmp_path, '[demo]\nname = "x"\nretries = 4\n', "a.toml")
    b = write(tmp_path, '[demo]\nretries = 4\nname = "x"\n', "b.toml")
    hash_a = resolved_config(a, environ={}, settings_cls=_Settings).config_hash
    hash_b = resolved_config(b, environ={}, settings_cls=_Settings).config_hash
    assert hash_a == hash_b
    assert hash_a == resolved_config(a, environ={}, settings_cls=_Settings).config_hash
    assert hash_a != resolved_config(environ={}, settings_cls=_Settings).config_hash


def test_hash_is_identical_in_a_fresh_interpreter() -> None:
    code = (
        "from qeq.infra.config import resolved_config\n"
        "print(resolved_config(environ={}).config_hash)\n"
    )
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("QEQ_")}
    env["PYTHONHASHSEED"] = "12345"  # a different hash seed must not matter
    result = subprocess.run(  # noqa: S603 - fixed interpreter and code
        [sys.executable, "-c", code], capture_output=True, encoding="utf-8", env=env, check=False
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == DEFAULT_HASH


def test_hash_is_sha256_of_the_canonical_configuration_envelope() -> None:
    import hashlib

    from qeq.core.serialization import Envelope

    data = public_values(QeqSettings())
    assert data == {
        "database": {
            "connect_timeout_seconds": 5,
            "pool_size": 5,
            "pool_timeout_seconds": 10,
            "statement_timeout_ms": 60_000,
        },
        "execution": {"live": {"enabled": False}},
    }
    envelope = Envelope(cfg.CONFIG_SCHEMA, cfg.CONFIG_SCHEMA_VERSION, data)
    assert (cfg.CONFIG_SCHEMA, cfg.CONFIG_SCHEMA_VERSION) == ("qeq.infra.config.QeqSettings", 2)
    assert envelope.to_bytes() == DEFAULT_ENVELOPE_BYTES
    assert hashlib.sha256(DEFAULT_ENVELOPE_BYTES).hexdigest() == DEFAULT_HASH


def _check_canonical_hash() -> None:
    """The P1-D19 transition check: the config hash is the P1-I06 canonical hash.

    The canonical hash covers the configuration envelope (owner decision P1-D25). A hash
    that differs, or a scheme still called ``qeq-config-json-v0``, raises
    ``AssertionError``: an ordinary test failure.
    """
    from qeq.core.serialization import content_hash

    envelope = {
        "data": public_values(QeqSettings()),
        "schema": "qeq.infra.config.QeqSettings",
        "schema_version": 2,
    }
    expected = content_hash(envelope)
    assert resolved_config(environ={}).config_hash == expected, "config hash is not canonical"
    scheme: str = HASH_SCHEME  # a plain str, so the old literal can be compared
    assert scheme != "qeq-config-json-v0", "hash scheme not switched to canonical"


def test_config_hash_uses_the_p1_i06_canonical_encoding() -> None:
    _check_canonical_hash()


def test_config_hash_equals_the_golden_case() -> None:
    from loader import load_case

    case = load_case(REPO_ROOT / "tests/golden/cases/serialization/S011-config-defaults-v2.json")
    assert case.expected["sha256"] == DEFAULT_HASH
    assert case.expected["canonical_utf8"] == DEFAULT_ENVELOPE_BYTES.decode("ascii")


def _fake_content_hash(monkeypatch: pytest.MonkeyPatch, result: str) -> None:
    import qeq.core.serialization as serialization

    monkeypatch.setattr(serialization, "content_hash", lambda _: result)


def test_transition_a_hash_mismatch_is_a_real_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_content_hash(monkeypatch, "0" * 64)
    with pytest.raises(AssertionError, match="config hash is not canonical"):
        _check_canonical_hash()


def test_transition_the_old_scheme_name_is_a_real_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys.modules[__name__], "HASH_SCHEME", "qeq-config-json-v0")
    with pytest.raises(AssertionError, match="hash scheme not switched"):
        _check_canonical_hash()


def test_the_interim_hash_is_gone() -> None:
    interim = "944b9a89491bc53f28ed599adbd6cbc7f2163f34fbc89c1cd90e3da4bde2274a"
    assert resolved_config(environ={}).config_hash != interim


# --------------------------------------------------------------------------- file errors


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="not found") as caught:
        resolved_config(tmp_path / "absent.toml", environ={})
    assert caught.value.details["file"] == str(tmp_path / "absent.toml")


def test_invalid_toml(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="not valid TOML"):
        resolved_config(write(tmp_path, "[execution.live\nenabled = false\n"), environ={})


def test_unreadable_path(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="cannot be read"):
        resolved_config(tmp_path, environ={})  # a directory, not a file


def test_invalid_utf8_file_is_a_configuration_error_without_content(tmp_path: Path) -> None:
    path = tmp_path / "bad.toml"
    secret_like = "sec-" + "ret-1234"
    path.write_bytes(
        b'[execution.live]\nenabled = false\n# note \xff\xfe api_key = "'
        + secret_like.encode()
        + b'"\n'
    )
    with pytest.raises(ConfigurationError, match="not valid UTF-8") as caught:
        resolved_config(path, environ={})
    error = caught.value
    assert error.details == {"file": str(path), "byte_offset": 40}
    rendered = error.to_json() + str(error) + repr(error)
    assert secret_like not in rendered
    assert "api_key" not in rendered
    assert "\\xff" not in rendered
    assert "0xff" not in rendered


def test_toml_is_read_as_utf8_bytes_on_every_platform(tmp_path: Path) -> None:
    path = tmp_path / "utf8.toml"
    path.write_bytes('[demo]\nname = "café ✓"\n'.encode())
    assert (
        settings_of(resolved_config(path, environ={}, settings_cls=_Settings)).demo.name == "café ✓"
    )


def _leaf_names() -> list[str]:
    return [leaf.dotted for leaf in cfg._leaves(_Settings)]


def test_leaf_introspection() -> None:
    assert _leaf_names() == [
        "database.url",
        "database.migration_url",
        "database.pool_size",
        "database.pool_timeout_seconds",
        "database.connect_timeout_seconds",
        "database.statement_timeout_ms",
        "execution.live.enabled",
        "demo.name",
        "demo.retries",
        "demo.tags",
        "demo.mode",
        "demo.api_secret",
        "demo.token",
    ]
    flags: dict[str, Any] = {
        leaf.dotted: (leaf.is_secret, leaf.is_file_only, leaf.is_text)
        for leaf in cfg._leaves(_Settings)
    }
    assert flags["execution.live.enabled"] == (False, True, False)
    assert flags["demo.api_secret"] == (True, False, True)
    assert flags["demo.name"] == (False, False, True)
    assert flags["demo.tags"] == (False, False, False)
    assert flags["demo.mode"] == (False, False, True)
    # A secret wrapped in Annotated inside an Optional is still recognised as a secret.
    assert flags["demo.token"] == (True, False, True)


def test_annotated_secret_is_refused_in_files_and_hidden(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match=r"demo\.token is a secret"):
        load(tmp_path, '[demo]\ntoken = "tok-in-file"\n')
    settings = settings_of(load(None, None, QEQ_DEMO__TOKEN="tok-from-env"))  # noqa: S106
    assert "token" not in public_values(settings)["demo"]  # type: ignore[operator]
    assert secret_values(settings) == ["tok-from-env"]
