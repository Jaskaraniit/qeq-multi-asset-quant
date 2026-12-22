"""qeq.core.errors: the QEQ error hierarchy and the secret-redaction rules it shares with logging.

Every error QEQ raises derives from :class:`QeqError`. Each class has a stable, unique
``code`` for programmatic handling, a human-readable message and optional structured
``details``. Codes never change once released; a new meaning needs a new class and code.

Errors must never carry secrets. Messages and details are redacted when the error is
constructed, with the same rules that ``qeq.infra.logging`` applies to every log record:

* a value under a secret-like key (``password``, ``api_key``, ``token``, ...) becomes
  ``"[REDACTED]"``;
* a value under an account-number key (``account_number``, ``iban``, ...) keeps only its
  last four characters (``"****6789"``); values of four characters or fewer are fully
  masked;
* secret-like patterns inside any text (``password=...``, bearer tokens, private-key
  blocks, common access-key formats, credentials in URLs, labelled account numbers) are
  replaced.

Standard library only (REPOSITORY_STRUCTURE §5). Phase 1, increment P1-I03.
"""

from __future__ import annotations

import copy
import json
import math
import re
from collections.abc import Mapping
from typing import ClassVar, Final, cast

__all__ = [
    "REDACTED",
    "ConfigurationError",
    "CurrencyMismatchError",
    "DataError",
    "DataIntegrityError",
    "DataValidationError",
    "DomainValidationError",
    "JsonValue",
    "LookAheadError",
    "NotSupportedError",
    "ProviderError",
    "QeqError",
    "QuarantineError",
    "StorageError",
    "error_codes",
    "is_account_key",
    "is_secret_key",
    "mask_account_number",
    "redact_structure",
    "redact_text",
]

type JsonValue = bool | int | float | str | list[JsonValue] | dict[str, JsonValue] | None

REDACTED: Final = "[REDACTED]"
_MASK: Final = "****"

# ----------------------------------------------------------------------------- redaction rules

# Unambiguous secret words match anywhere in a key ("dbpassword", "UpstreamToken").
# Over-redaction ("secretary", "tokenizer") is accepted: a missed secret is worse.
_STRONG_WORDS: Final = (
    "password|passwd|passphrase|secret|token|apikey|api_key|accesskey|access_key|"
    "privatekey|private_key|credential|authorization"
)
# Short or ambiguous words match only as a whole word of the key ("auth", not "author").
_WEAK_WORDS: Final = "pwd|auth|cookie|session|signature|otp|pin"
_SECRET_KEY: Final = re.compile(rf"(?:{_STRONG_WORDS})|(?:^|_)(?:{_WEAK_WORDS})(?:$|_)")
_ACCOUNT_KEY: Final = re.compile(
    r"(?:^|_)(?:account_number|account_no|account_num|acct_number|acct_no|acct_num|"
    r"bank_account|iban|card_number|pan)(?:$|_)"
)
_CAMEL: Final = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def _normalise_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", _CAMEL.sub("_", key).lower()).strip("_")


def is_secret_key(key: str) -> bool:
    """True if a mapping key names a secret (``apiKey``, ``DB_PASSWORD``, ``x-auth-token``)."""
    return bool(_SECRET_KEY.search(_normalise_key(key)))


def is_account_key(key: str) -> bool:
    """True if a mapping key names an account number (``account_number``, ``IBAN``)."""
    return bool(_ACCOUNT_KEY.search(_normalise_key(key)))


def mask_account_number(value: str) -> str:
    """Keep only the last four characters; mask values of four characters or fewer entirely."""
    compact = re.sub(r"[\s-]", "", value)
    if len(compact) <= 4:
        return _MASK
    return _MASK + compact[-4:]


# Patterns applied to free text. Each replacement keeps the label, not the secret.
_TEXT_RULES: Final[tuple[tuple[re.Pattern[str], str], ...]] = (
    (
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)",
            re.S,
        ),
        REDACTED,
    ),
    (re.compile(r"(?i)\b(bearer|basic|token)(\s+)[A-Za-z0-9._~+/=-]{8,}"), rf"\1\2{REDACTED}"),
    (
        re.compile(r"(?i)([a-z][a-z0-9+.-]*://[^\s:/@]+:)(?!\[REDACTED\]@)[^\s@/]+(@)"),
        rf"\1{REDACTED}\2",
    ),
    (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), REDACTED),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"), REDACTED),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{30,}\b"), REDACTED),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"), REDACTED),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"), REDACTED),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\b"), REDACTED),
)
# "key=value" / "key: value" in text. The key is judged by is_secret_key(), so free text
# follows exactly the same policy as mapping keys (strong words anywhere, weak words such
# as auth/session/otp/pin as whole words). An already redacted value and the scheme word
# of "Authorization: Bearer ..." are left alone.
_KEY_SEPARATOR: Final = re.compile(r"(?<![\w.-])([A-Za-z][A-Za-z0-9_.-]*)(\"?'?\s*[:=]\s*)")
_VALUE: Final = re.compile(
    r"(?!\[REDACTED\])(?!(?i:bearer|basic|token)\s)(\"[^\"]*\"|'[^']*'|[^\s,;&\"'}\]]+)"
)


def _redact_key_values(text: str) -> str:
    """Redact the value after every secret key. A non-secret key's value is not
    consumed, so keys inside it ("failed: password=x") are still examined."""
    out: list[str] = []
    pos = 0
    while (m := _KEY_SEPARATOR.search(text, pos)) is not None:
        out.append(text[pos : m.end()])
        pos = m.end()
        if is_secret_key(m.group(1)) and (v := _VALUE.match(text, pos)) is not None:
            out.append(REDACTED)
            pos = v.end()
    out.append(text[pos:])
    return "".join(out)


_ACCOUNT_TEXT: Final = re.compile(
    r"(?i)\b((?:account|acct|a/c)[ _-]?(?:number|no|num|#)?\.?\s*[:=#]?\s*)"
    r"(\d(?:[ -]?\d){3,33})"
)
_IBAN: Final = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?\b")


def _mask_labelled_account(m: re.Match[str]) -> str:
    return m.group(1) + mask_account_number(m.group(2))


def redact_text(text: str) -> str:
    """Replace secret-like patterns and account numbers inside free text."""
    for pattern, replacement in _TEXT_RULES:
        text = pattern.sub(replacement, text)
    text = _redact_key_values(text)
    text = _IBAN.sub(lambda m: mask_account_number(m.group(0)), text)
    return _ACCOUNT_TEXT.sub(_mask_labelled_account, text)


def redact_structure(value: object, key: str | None = None) -> object:
    """Redact a nested structure of mappings, sequences and scalars.

    Mappings and lists keep their shape; tuples and sets become lists (as they would in
    JSON). Values under secret-like keys become ``REDACTED``; values under account keys
    are masked to their last four characters; all text is passed through
    :func:`redact_text`. Numbers, booleans and ``None`` are returned unchanged unless
    their key is secret-like or names an account.
    """
    if key is not None and is_secret_key(key):
        return REDACTED
    if key is not None and is_account_key(key) and isinstance(value, (str, int)):
        return mask_account_number(str(value))
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, Mapping):
        return {str(k): redact_structure(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        items = sorted(value, key=repr) if isinstance(value, (set, frozenset)) else value
        return [redact_structure(v) for v in items]
    return value


# ----------------------------------------------------------------------------- errors

_CODE: Final = re.compile(r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*")
_FIELD_PATH: Final = re.compile(
    r"[A-Za-z_][A-Za-z0-9_]*(?:\[\d+\])*(?:\.[A-Za-z_][A-Za-z0-9_]*(?:\[\d+\])*)*"
)
_REGISTRY: dict[str, type[QeqError]] = {}


def error_codes() -> dict[str, type[QeqError]]:
    """All registered error codes and their classes, sorted by code."""
    return dict(sorted(_REGISTRY.items()))


def _check_details(value: object, path: str) -> None:
    """Reject anything that is not plain JSON data; never coerce."""
    if value is None or isinstance(value, (bool, int, str)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"details{path}: non-finite float {value!r} is not JSON data")
        return
    if isinstance(value, list):
        for i, item in enumerate(value):
            _check_details(item, f"{path}[{i}]")
        return
    if isinstance(value, dict):
        for k, item in value.items():
            if not isinstance(k, str):
                raise TypeError(f"details{path}: key {k!r} is not a str")
            _check_details(item, f"{path}.{k}")
        return
    raise TypeError(
        f"details{path}: {type(value).__name__} is not JSON data "
        "(use None, bool, int, float, str, list or dict)"
    )


class QeqError(Exception):
    """Base class of every QEQ error.

    Subclasses must declare their own unique ``code`` (upper snake case). The code,
    the message and the details are fixed at construction; ``details`` returns a copy.
    """

    code: ClassVar[str] = "QEQ_ERROR"

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        _register(cls)

    def __init__(self, message: str, *, details: Mapping[str, JsonValue] | None = None) -> None:
        if not isinstance(message, str):
            raise TypeError(f"message must be a str, not {type(message).__name__}")
        if not message.strip():
            raise ValueError("message must not be empty")
        if details is None:
            details = {}
        if not isinstance(details, Mapping):
            raise TypeError(f"details must be a mapping, not {type(details).__name__}")
        plain = dict(details)
        _check_details(plain, "")
        self._message = redact_text(message)
        # redact_structure keeps the shape of JSON data: a dict stays a dict of JSON values.
        self._details: dict[str, JsonValue] = cast("dict[str, JsonValue]", redact_structure(plain))
        super().__init__(self._message)

    @property
    def message(self) -> str:
        return self._message

    @property
    def details(self) -> dict[str, JsonValue]:
        return copy.deepcopy(self._details)

    def to_dict(self) -> dict[str, JsonValue]:
        """Structured form: ``code``, ``message``, ``details`` (and subclass fields)."""
        return {"code": self.code, "message": self._message, "details": self.details}

    def to_json(self) -> str:
        """Deterministic JSON: sorted keys, no extra whitespace, ASCII only."""
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))

    def __str__(self) -> str:
        return f"[{self.code}] {self._message}"

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(code={self.code!r}, message={self._message!r}, "
            f"details={self._details!r})"
        )

    def __reduce__(self) -> tuple[object, ...]:
        # Keep errors picklable (multiprocessing, pytest-xdist) without re-running checks.
        return (_rebuild, (type(self), self.__dict__.copy()))


def _rebuild(cls: type[QeqError], state: dict[str, object]) -> QeqError:
    error = cls.__new__(cls)
    error.__dict__.update(state)
    Exception.__init__(error, state["_message"])
    return error


def _register(cls: type[QeqError]) -> None:
    if "code" not in cls.__dict__:
        raise TypeError(f"{cls.__qualname__} must declare its own 'code'")
    code: object = cls.__dict__["code"]  # may be anything at runtime; check it
    if not isinstance(code, str) or not _CODE.fullmatch(code):
        raise TypeError(f"{cls.__qualname__}.code {code!r} is not UPPER_SNAKE_CASE")
    if code in _REGISTRY:
        raise TypeError(
            f"{cls.__qualname__}.code {code!r} is already used by {_REGISTRY[code].__qualname__}"
        )
    _REGISTRY[code] = cls


_REGISTRY[QeqError.code] = QeqError


class DomainValidationError(QeqError):
    """A value object rejected its input. ``field_path`` names the offending field."""

    code: ClassVar[str] = "DOMAIN_VALIDATION"

    def __init__(
        self,
        field_path: str,
        message: str,
        *,
        details: Mapping[str, JsonValue] | None = None,
    ) -> None:
        if not isinstance(field_path, str):
            raise TypeError(f"field_path must be a str, not {type(field_path).__name__}")
        if not _FIELD_PATH.fullmatch(field_path):
            raise ValueError(
                f"field_path {field_path!r} is not a dotted path such as 'legs[0].quantity'"
            )
        self._field_path = field_path
        super().__init__(message, details=details)

    @property
    def field_path(self) -> str:
        return self._field_path

    def to_dict(self) -> dict[str, JsonValue]:
        return {**super().to_dict(), "field_path": self._field_path}

    def __str__(self) -> str:
        return f"[{self.code}] {self._field_path}: {self.message}"

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(code={self.code!r}, field_path={self._field_path!r}, "
            f"message={self.message!r}, details={self._details!r})"
        )


class CurrencyMismatchError(QeqError):
    """An operation combined amounts in different currencies (no implicit conversion)."""

    code: ClassVar[str] = "CURRENCY_MISMATCH"


class ConfigurationError(QeqError):
    """Configuration is missing, malformed or inconsistent."""

    code: ClassVar[str] = "CONFIGURATION"


class LookAheadError(QeqError):
    """Data from after the decision time was requested. Raised by later phases (P2, P5)."""

    code: ClassVar[str] = "LOOK_AHEAD"


class NotSupportedError(QeqError):
    """A requested feature, asset class or option is declared unsupported."""

    code: ClassVar[str] = "NOT_SUPPORTED"


class NotFoundError(QeqError):
    """A required record does not exist (``get`` of a repository; P1-I15)."""

    code: ClassVar[str] = "NOT_FOUND"


class ConflictError(QeqError):
    """A write would overwrite or contradict a stored record (P1-I15; DATA D1)."""

    code: ClassVar[str] = "CONFLICT"


class DataError(QeqError):
    """Base of the errors about data that QEQ received or stored (P2-I02)."""

    code: ClassVar[str] = "DATA"


class ProviderError(DataError):
    """A provider's file or response is not what its declaration says."""

    code: ClassVar[str] = "DATA_PROVIDER"


class DataValidationError(DataError):
    """Data broke a blocking validation rule."""

    code: ClassVar[str] = "DATA_VALIDATION"


class DataIntegrityError(DataError):
    """Stored data are missing, altered or contradict the catalog. Never repaired or skipped."""

    code: ClassVar[str] = "DATA_INTEGRITY"


class StorageError(DataError):
    """A data file could not be written or its path is not allowed. Nothing was stored."""

    code: ClassVar[str] = "DATA_STORAGE"


class QuarantineError(DataError):
    """A whole batch was set aside; nothing of it was stored."""

    code: ClassVar[str] = "DATA_QUARANTINE"
