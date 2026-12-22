"""qeq.infra.config: typed, layered configuration with a resolved-configuration hash.

Load order (later layers override earlier ones, key by key):

1. **Built-in defaults**: the field defaults of :class:`QeqSettings`. The file
   ``configs/defaults/qeq.toml`` mirrors them for reference and deployment; a test keeps
   the two identical.
2. **Configuration file** (optional): a TOML file given by path, or by the environment
   variable ``QEQ_CONFIG_FILE``.
3. **Environment**: variables named ``QEQ_`` + the dotted key in upper case, with ``__``
   between levels. For example ``QEQ_RISK__MAX_GROSS`` would set ``risk.max_gross``.

Phase 1 defines one key, ``execution.live.enabled``. P2-I01 adds the ``database`` section.
Later increments add the keys they need; the loading rules below apply to every key.

Rules:

* **Strict types, no coercion.** TOML values must already have the right type. An
  environment variable is text, so a non-string field reads it as a JSON literal
  (``true``, ``42``, ``"x"``) and then validates it strictly: ``"yes"`` or ``1`` for a
  boolean is rejected.
* **Unknown keys are rejected**, in the file and in the environment. Any ``QEQ_*``
  environment variable that is not a configuration key is an error, except the variables
  in :data:`NON_CONFIG_ENV_VARS`, which the specifications define for other purposes, and
  the single variable :data:`TEST_HARNESS_ENV_VAR`, which only the test harness reads.
* **Secrets** are fields typed ``SecretStr``. They can come only from the environment
  (from P9 also from the secret store), never from a file, and they are left out of the
  hash and of :func:`public_values`.
* **File-only keys.** ``execution.live.enabled`` (EXEC §10, gate G1) can be set only in
  a committed configuration file, never from the environment, so that G1 and the separate
  environment gate G2 (``QEQ_LIVE_TRADING``) stay two independent sources (owner decision
  P1-D18).

Every problem raises :class:`qeq.core.errors.ConfigurationError`. Error details name keys
and types, never values. Phase 1, increment P1-I04; ``database`` added by P2-I01.
"""

from __future__ import annotations

import contextvars
import json
import tomllib
import types
import typing
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, ClassVar, Final, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError
from pydantic.fields import FieldInfo
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

from qeq.core import serialization
from qeq.core.errors import ConfigurationError, JsonValue

__all__ = [
    "CONFIG_FILE_ENV_VAR",
    "CONFIG_SCHEMA",
    "CONFIG_SCHEMA_VERSION",
    "ENV_PREFIX",
    "FILE_ONLY",
    "HASH_SCHEME",
    "NON_CONFIG_ENV_VARS",
    "TEST_HARNESS_ENV_VAR",
    "DatabaseConfig",
    "ExecutionConfig",
    "LiveExecutionConfig",
    "QeqSettings",
    "ResolvedConfig",
    "public_values",
    "resolved_config",
    "secret_values",
]

ENV_PREFIX: Final = "QEQ_"
CONFIG_FILE_ENV_VAR: Final = "QEQ_CONFIG_FILE"
# QEQ_* variables that the specifications define outside the configuration model
# (owner decision P1-D20): the file path (this module), the live-trading environment gate
# (EXEC §10 G2) and the runtime data root (REPOSITORY_STRUCTURE §2).
NON_CONFIG_ENV_VARS: Final = frozenset({CONFIG_FILE_ENV_VAR, "QEQ_LIVE_TRADING", "QEQ_DATA_ROOT"})
#: The database server of the test harness (owner clarification of P1-D20, 2026-12-22). Only
#: this variable is tolerated. Windows ignores case in variable names, and Python gives them
#: in upper case there; on Linux another spelling is another variable and is rejected. The
#: loader steps over it without reading its value, which is a secret: it never reaches the
#: settings, the hash, an error or a log.
TEST_HARNESS_ENV_VAR: Final = "QEQ_TEST_DATABASE_URL"
#: The configuration hash is the canonical content hash of an envelope (P1-D19, P1-D25).
HASH_SCHEME: Final = serialization.HASH_SCHEME
CONFIG_SCHEMA: Final = "qeq.infra.config.QeqSettings"
#: Version 2 (P2-I01) adds the ``database`` section. The encoded form changed, so the version
#: did too (P1-D32); every configuration hash differs from its version 1 value.
CONFIG_SCHEMA_VERSION: Final = 2


class _FileOnly:
    """Field marker: the key can be set in a configuration file, never from the environment."""


FILE_ONLY: Final = _FileOnly()

_STRICT: Final = ConfigDict(strict=True, extra="forbid", frozen=True)


class LiveExecutionConfig(BaseModel):
    """Live trading switch (EXEC §10 gate G1). Off unless a committed file turns it on."""

    model_config: ClassVar[ConfigDict] = _STRICT
    enabled: Annotated[bool, FILE_ONLY] = False


class ExecutionConfig(BaseModel):
    model_config: ClassVar[ConfigDict] = _STRICT
    live: LiveExecutionConfig = Field(default_factory=LiveExecutionConfig)


class DatabaseConfig(BaseModel):
    """PostgreSQL access (P2-I01, P2-D07).

    ``url`` is the login of the running application and ``migration_url`` the login that
    runs migrations; they are separate so that the application cannot change the schema.
    Both are secrets: they come only from the environment (``QEQ_DATABASE__URL`` and
    ``QEQ_DATABASE__MIGRATION_URL``) and are never in the configuration hash or a log.
    """

    model_config: ClassVar[ConfigDict] = _STRICT
    url: SecretStr | None = None
    migration_url: SecretStr | None = None
    pool_size: Annotated[int, Field(ge=1, le=50)] = 5
    pool_timeout_seconds: Annotated[int, Field(ge=1, le=600)] = 10
    connect_timeout_seconds: Annotated[int, Field(ge=1, le=600)] = 5
    statement_timeout_ms: Annotated[int, Field(ge=1, le=86_400_000)] = 60_000


class QeqSettings(BaseSettings):
    """The QEQ configuration model. Load it with :func:`resolved_config`.

    Constructing it directly gives the built-in defaults only: no file and no environment
    is read outside :func:`resolved_config`.
    """

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        strict=True, extra="forbid", frozen=True
    )
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    execution: ExecutionConfig = Field(default_factory=ExecutionConfig)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # Earlier sources win. No .env files and no secrets directory (SEC §4).
        return (init_settings, _EnvironmentSource(settings_cls), _FileSource(settings_cls))


# ----------------------------------------------------------------------------- model walking


@dataclass(frozen=True)
class _Leaf:
    path: tuple[str, ...]
    field: FieldInfo

    @property
    def dotted(self) -> str:
        return ".".join(self.path)

    @property
    def is_secret(self) -> bool:
        return SecretStr in _types_in(self.field.annotation)

    @property
    def is_file_only(self) -> bool:
        return any(isinstance(m, _FileOnly) for m in self.field.metadata)

    @property
    def is_text(self) -> bool:
        return bool({str, SecretStr} & _types_in(self.field.annotation))


def _types_in(annotation: object) -> set[object]:
    origin = typing.get_origin(annotation)
    if origin in (typing.Union, types.UnionType):
        return {t for arg in typing.get_args(annotation) for t in _types_in(arg)}
    if origin is Literal:
        return {type(arg) for arg in typing.get_args(annotation)}
    if origin is Annotated:
        return _types_in(typing.get_args(annotation)[0])
    return {annotation}


def _submodel(annotation: object) -> type[BaseModel] | None:
    return (
        annotation if isinstance(annotation, type) and issubclass(annotation, BaseModel) else None
    )


def _leaves(model: type[BaseModel], prefix: tuple[str, ...] = ()) -> Iterator[_Leaf]:
    for name, field in model.model_fields.items():
        sub = _submodel(field.annotation)
        if sub is not None:
            yield from _leaves(sub, (*prefix, name))
        else:
            yield _Leaf((*prefix, name), field)


def _set_path(target: dict[str, Any], path: tuple[str, ...], value: Any) -> None:
    for key in path[:-1]:
        node = target.setdefault(key, {})
        target = node
    target[path[-1]] = value


def _get_path(data: Mapping[str, Any], path: tuple[str, ...]) -> tuple[bool, Any]:
    node: Any = data
    for key in path:
        if not isinstance(node, Mapping) or key not in node:
            return False, None
        node = node[key]
    return True, node


# ----------------------------------------------------------------------------- sources


@dataclass(frozen=True)
class _LoadRequest:
    environ: Mapping[str, str]
    config_file: Path | None


_REQUEST: Final[contextvars.ContextVar[_LoadRequest | None]] = contextvars.ContextVar(
    "qeq_config_request", default=None
)


class _EnvironmentSource(PydanticBaseSettingsSource):
    """``QEQ_*`` variables; unknown names, file-only keys and bad literals are errors."""

    def get_field_value(self, field: FieldInfo, field_name: str) -> tuple[Any, str, bool]:
        return None, field_name, False  # whole-model loading is done in __call__

    def __call__(self) -> dict[str, Any]:
        request = _REQUEST.get()
        if request is None:
            return {}
        leaves = {leaf.path: leaf for leaf in _leaves(self.settings_cls)}
        data: dict[str, Any] = {}
        for raw_name in sorted(request.environ):
            if raw_name == TEST_HARNESS_ENV_VAR:
                continue
            name = raw_name.upper()
            if not name.startswith(ENV_PREFIX) or name in NON_CONFIG_ENV_VARS:
                continue
            path = tuple(part.lower() for part in name[len(ENV_PREFIX) :].split("__"))
            leaf = leaves.get(path)
            if leaf is None:
                raise ConfigurationError(
                    f"unknown configuration environment variable {raw_name}",
                    details={"variable": raw_name},
                )
            if leaf.is_file_only:
                raise ConfigurationError(
                    f"{leaf.dotted} can be set only in a configuration file, "
                    f"not from the environment ({name})",
                    details={"key": leaf.dotted, "variable": name},
                )
            raw = request.environ[raw_name]
            if leaf.is_text:
                value: Any = raw
            else:
                try:
                    value = json.loads(raw)
                except ValueError:
                    raise ConfigurationError(
                        f"{name} must be a JSON literal for {leaf.dotted} "
                        '(for example true, false, 42 or "text")',
                        details={"key": leaf.dotted, "variable": name},
                    ) from None
            _set_path(data, path, value)
        return data


class _FileSource(PydanticBaseSettingsSource):
    """The optional TOML file. Secret fields are refused here."""

    def get_field_value(self, field: FieldInfo, field_name: str) -> tuple[Any, str, bool]:
        return None, field_name, False

    def __call__(self) -> dict[str, Any]:
        request = _REQUEST.get()
        if request is None or request.config_file is None:
            return {}
        path = request.config_file
        try:
            with path.open("rb") as handle:
                data = tomllib.load(handle)
        except FileNotFoundError:
            raise ConfigurationError(
                "configuration file not found", details={"file": str(path)}
            ) from None
        except UnicodeDecodeError as exc:
            # Only the byte offset is reported: the message and details never quote content.
            raise ConfigurationError(
                f"configuration file is not valid UTF-8 (first invalid byte at offset {exc.start})",
                details={"file": str(path), "byte_offset": exc.start},
            ) from None
        except tomllib.TOMLDecodeError as exc:
            raise ConfigurationError(
                f"configuration file is not valid TOML: {exc}", details={"file": str(path)}
            ) from None
        except OSError as exc:
            raise ConfigurationError(
                f"configuration file cannot be read: {exc.strerror}", details={"file": str(path)}
            ) from None
        for leaf in _leaves(self.settings_cls):
            present, _ = _get_path(data, leaf.path)
            if present and leaf.is_secret:
                raise ConfigurationError(
                    f"{leaf.dotted} is a secret and cannot be set in a configuration file; "
                    "use the environment",
                    details={"key": leaf.dotted, "file": str(path)},
                )
        return data


# ----------------------------------------------------------------------------- results


@dataclass(frozen=True)
class ResolvedConfig:
    """The validated settings, their hash, and where the file layer came from."""

    settings: QeqSettings
    config_hash: str
    hash_scheme: str
    config_file: str | None


def public_values(settings: QeqSettings) -> dict[str, JsonValue]:
    """All non-secret values as nested JSON data. Secret fields are omitted entirely."""
    exclude: dict[str, Any] = {}
    for leaf in _leaves(type(settings)):
        if leaf.is_secret:
            _set_path(exclude, leaf.path, True)
    return cast("dict[str, JsonValue]", settings.model_dump(mode="json", exclude=exclude))


def secret_values(settings: QeqSettings) -> list[str]:
    """The secret strings that are set, sorted.

    Pass them to ``configure_logging(secret_values=...)`` so that logs redact them anywhere.
    """
    found: list[str] = []
    for leaf in _leaves(type(settings)):
        if leaf.is_secret:
            node: Any = settings
            for key in leaf.path:
                node = getattr(node, key)
            if isinstance(node, SecretStr) and node.get_secret_value():
                found.append(node.get_secret_value())
    return sorted(found)


def config_hash(settings: QeqSettings) -> str:
    """Canonical content hash (scheme :data:`HASH_SCHEME`) of the configuration envelope.

    The envelope is ``{"schema": CONFIG_SCHEMA, "schema_version": CONFIG_SCHEMA_VERSION,
    "data": public_values(settings)}`` (owner decisions P1-D19 and P1-D25); secrets are never in it.
    """
    return serialization.Envelope(
        CONFIG_SCHEMA, CONFIG_SCHEMA_VERSION, public_values(settings)
    ).content_hash()


def _validation_problem(error: ValidationError) -> ConfigurationError:
    problems: list[JsonValue] = [
        {"key": ".".join(str(part) for part in item["loc"]), "problem": item["type"]}
        for item in error.errors(include_input=False, include_url=False)
    ]
    keys = ", ".join(str(p["key"]) for p in problems if isinstance(p, dict))
    return ConfigurationError(f"invalid configuration: {keys}", details={"problems": problems})


def resolved_config(
    config_file: str | Path | None = None,
    *,
    environ: Mapping[str, str],
    settings_cls: type[QeqSettings] = QeqSettings,
) -> ResolvedConfig:
    """Load defaults, then the file, then the environment; validate; hash.

    ``environ`` is passed explicitly (the process entry point passes ``os.environ``), so
    tests and library code never read the process environment by accident. The file is
    ``config_file`` if given, else ``environ["QEQ_CONFIG_FILE"]`` if set, else none.
    """
    if config_file is None:
        named = next((v for k, v in environ.items() if k.upper() == CONFIG_FILE_ENV_VAR), None)
        config_file = named or None
    path = Path(config_file) if config_file is not None else None
    token = _REQUEST.set(_LoadRequest(environ=dict(environ), config_file=path))
    try:
        settings = settings_cls()
    except ValidationError as exc:
        raise _validation_problem(exc) from None
    finally:
        _REQUEST.reset(token)
    return ResolvedConfig(
        settings=settings,
        config_hash=config_hash(settings),
        hash_scheme=HASH_SCHEME,
        config_file=str(path) if path is not None else None,
    )
