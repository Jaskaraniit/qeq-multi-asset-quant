"""Canonical encoding, envelopes, a schema registry and content hashing (P1-I06).

The rules are owner decisions P1-D08 (canonical JSON, SHA-256; ADR-0019) and P1-D24
(the clarifications listed below). The same value always gives the same bytes, on
every platform and in every run; anything that cannot be encoded exactly is
rejected with :class:`~qeq.core.errors.DomainValidationError`, never converted.

Canonical bytes (:func:`canonical_bytes`):

* UTF-8 JSON without insignificant whitespace. Object keys are ASCII identifiers
  (``[A-Za-z_][A-Za-z0-9_]*``) sorted by code point.
* Strings are written raw (no ``\\u`` escaping of non-ASCII). Only ``"``, ``\\`` and
  U+0000 to U+001F are escaped: ``\\b \\t \\n \\f \\r``, otherwise ``\\u00xx`` in
  lowercase (as RFC 8785). Lone surrogates are rejected. Nothing is Unicode-normalised.
* ``None`` is ``null``; ``bool`` is ``true``/``false``; ``int`` (never ``bool``) is a
  JSON integer, up to Python's 4300-digit integer-to-text limit.
* ``Decimal`` is a JSON string ``str(value)``: exponent and sign of zero are kept, so
  ``"1.10"``, ``"1.1"``, ``"-0"`` and ``"0"`` all differ. NaN and infinities are rejected.
* A timezone-aware ``datetime`` is normalised by :func:`qeq.core.time.utc_instant`
  (P1-D16) and written ``YYYY-MM-DDTHH:MM:SS.ffffffZ``; a plain ``date`` is
  ``YYYY-MM-DD``. Naive datetimes are rejected.
* An ``Enum`` member whose value is a ``str`` is written as that value.
* ``list`` and ``tuple`` are arrays; a ``Mapping`` is an object. Every other type,
  including ``float``, ``set`` and ``bytes``, is rejected.

Floats exist only on the explicit analytics path (:func:`analytics_bytes`): finite
floats written with ``repr`` (shortest round trip). Analytics bytes are never hashed.

:func:`content_hash` is the lowercase hex SHA-256 of the canonical bytes. Persisted
objects are wrapped in an :class:`Envelope` (``schema``, ``schema_version``, ``data``)
and the envelope is hashed (scheme :data:`HASH_SCHEME`).

Decoding (:func:`parse_canonical`) accepts only bytes that are already canonical, and
values are read back through a :class:`Reader` with the type the caller expects; no
type is ever guessed. A :class:`SchemaRegistry` maps ``(schema, version)`` to an
encoder and a decoder. There is no global registry and nothing registers at import.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Final

from qeq.core.errors import DomainValidationError
from qeq.core.time import utc_instant

__all__ = [
    "HASH_SCHEME",
    "Envelope",
    "JsonData",
    "Reader",
    "SchemaRegistry",
    "analytics_bytes",
    "canonical_bytes",
    "content_hash",
    "envelope",
    "parse_canonical",
]

#: Identifier of the canonical encoding and hash (owner decision P1-D25).
HASH_SCHEME: Final = "qeq-canonical-json-v1"

#: Parsed canonical JSON: what :func:`parse_canonical` returns.
type JsonData = bool | int | str | list[JsonData] | dict[str, JsonData] | None

_KEY: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]*", re.ASCII)
_SCHEMA: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+", re.ASCII)
_INSTANT: Final = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})\.([0-9]{6})Z", re.ASCII
)
_DATE: Final = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
#: Text that needs no escape and has no lone surrogate.
_NO_ESCAPE: Final = re.compile(r'[^"\\\x00-\x1f\ud800-\udfff]*')
_SHORT_ESCAPES: Final = {
    '"': '\\"',
    "\\": "\\\\",
    "\b": "\\b",
    "\t": "\\t",
    "\n": "\\n",
    "\f": "\\f",
    "\r": "\\r",
}


def _fail(path: str, message: str, reason: str) -> DomainValidationError:
    return DomainValidationError(path, message, details={"reason": reason})


# --------------------------------------------------------------------------- encoding


def _string(text: str, path: str) -> str:
    if _NO_ESCAPE.fullmatch(text):  # nearly every string; a fact is read back through here
        return f'"{text}"'
    parts = ['"']
    for char in text:
        code = ord(char)
        escape = _SHORT_ESCAPES.get(char)
        if escape is not None:
            parts.append(escape)
        elif code < 0x20:
            parts.append(f"\\u{code:04x}")
        elif 0xD800 <= code <= 0xDFFF:
            raise _fail(path, "a string contains a lone surrogate", "lone_surrogate")
        else:
            parts.append(char)
    parts.append('"')
    return "".join(parts)


def _instant_text(value: datetime, path: str) -> str:
    v = utc_instant(value, field_path=path)
    return (
        f"{v.year:04d}-{v.month:02d}-{v.day:02d}T"
        f"{v.hour:02d}:{v.minute:02d}:{v.second:02d}.{v.microsecond:06d}Z"
    )


def _key(key: object, path: str) -> str:
    if type(key) is not str or not _KEY.fullmatch(key):
        raise _fail(
            path,
            f"object keys are ASCII identifiers; {key!r} is not",
            "invalid_key",
        )
    return key


def _encode(value: object, path: str, parts: list[str], *, floats: bool) -> None:
    if value is None:
        parts.append("null")
    elif value is True:
        parts.append("true")
    elif value is False:
        parts.append("false")
    elif isinstance(value, Enum):
        if type(value.value) is not str:
            raise _fail(path, "only enums with str values can be encoded", "enum_not_str")
        parts.append(_string(value.value, path))
    elif type(value) is int:
        try:
            parts.append(str(value))
        except ValueError:
            raise _fail(
                path, "the integer exceeds Python's integer-to-text limit", "int_too_large"
            ) from None
    elif type(value) is float:
        if not floats:
            raise _fail(
                path,
                "floats are not canonical; use Decimal, or analytics_bytes for analytics",
                "float",
            )
        if not math.isfinite(value):
            raise _fail(path, "NaN and infinities cannot be encoded", "non_finite")
        parts.append(repr(value))
    elif isinstance(value, Decimal):
        if not value.is_finite():
            raise _fail(path, "NaN and infinite decimals cannot be encoded", "non_finite")
        parts.append(_string(str(value), path))
    elif isinstance(value, datetime):
        parts.append(_string(_instant_text(value, path), path))
    elif type(value) is date:
        parts.append(_string(value.isoformat(), path))
    elif type(value) is str:
        parts.append(_string(value, path))
    elif isinstance(value, Mapping):
        items = [(_key(key, path), item) for key, item in value.items()]
        items.sort(key=lambda pair: pair[0])
        parts.append("{")
        for index, (key, item) in enumerate(items):
            if index:
                parts.append(",")
            parts.append(_string(key, path))
            parts.append(":")
            _encode(item, f"{path}.{key}", parts, floats=floats)
        parts.append("}")
    elif type(value) is list or type(value) is tuple:
        parts.append("[")
        for index, item in enumerate(value):
            if index:
                parts.append(",")
            _encode(item, f"{path}[{index}]", parts, floats=floats)
        parts.append("]")
    else:
        raise _fail(
            path, f"{type(value).__name__} cannot be canonically encoded", "unsupported_type"
        )


def _bytes(value: object, field_path: str, *, floats: bool) -> bytes:
    parts: list[str] = []
    try:
        _encode(value, field_path, parts, floats=floats)
    except RecursionError:
        raise _fail(field_path, "the value is nested too deeply to encode", "too_deep") from None
    return "".join(parts).encode("utf-8")


def canonical_bytes(value: object, *, field_path: str = "value") -> bytes:
    """The canonical UTF-8 JSON bytes of ``value`` (P1-D08, P1-D24). Floats are rejected."""
    return _bytes(value, field_path, floats=False)


def analytics_bytes(value: object, *, field_path: str = "value") -> bytes:
    """Canonical bytes that also accept finite floats, written with ``repr``.

    The explicit analytics path of P1-D08. These bytes are never hashed in Phase 1.
    """
    return _bytes(value, field_path, floats=True)


def content_hash(value: object) -> str:
    """Lowercase hex SHA-256 of :func:`canonical_bytes` of ``value``.

    Persisted objects are hashed as their :class:`Envelope` (P1-D08).
    """
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


# --------------------------------------------------------------------------- envelope


def _check_schema(schema: object, version: object) -> None:
    if type(schema) is not str or not _SCHEMA.fullmatch(schema):
        raise _fail(
            "schema",
            "a schema is a dotted ASCII qualified name with at least two parts",
            "invalid_schema",
        )
    if type(version) is not int or version < 1:
        raise _fail("schema_version", "a schema version is an int of at least 1", "invalid_version")


@dataclass(frozen=True, slots=True)
class Envelope:
    """``{"schema": <qualified name>, "schema_version": <int >= 1>, "data": {...}}``."""

    schema: str
    schema_version: int
    data: Mapping[str, object]

    def __post_init__(self) -> None:
        _check_schema(self.schema, self.schema_version)
        if not isinstance(self.data, Mapping):
            raise _fail("data", "envelope data is a mapping", "data_not_mapping")

    def to_bytes(self) -> bytes:
        """The canonical bytes of the whole envelope."""
        return canonical_bytes(
            {"data": self.data, "schema": self.schema, "schema_version": self.schema_version},
            field_path="envelope",
        )

    def content_hash(self) -> str:
        """Lowercase hex SHA-256 of :meth:`to_bytes`."""
        return hashlib.sha256(self.to_bytes()).hexdigest()


def envelope(schema: str, schema_version: int, data: Mapping[str, object]) -> Envelope:
    """Build an :class:`Envelope`; shorthand for the constructor."""
    return Envelope(schema, schema_version, data)


# --------------------------------------------------------------------------- decoding


def _reject_constant(name: str) -> object:
    raise ValueError(f"{name} is not canonical")


def _reject_float(text: str) -> object:
    raise ValueError(f"the number {text} is not canonical (floats are not allowed)")


def _no_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key!r}")
        result[key] = value
    return result


def parse_canonical(data: bytes, *, field_path: str = "value") -> Reader:
    """Parse bytes that must already be canonical, and return a :class:`Reader` on them.

    Rejected: non-``bytes`` input, invalid UTF-8, invalid JSON, duplicate keys, floats,
    ``NaN``/``Infinity``, and any JSON that is valid but not byte-for-byte canonical
    (whitespace, key order, escaping, number form).
    """
    if type(data) is not bytes:
        raise _fail(field_path, "canonical data is bytes", "not_bytes")
    try:
        text = data.decode("utf-8")
        parsed: object = json.loads(
            text,
            object_pairs_hook=_no_duplicates,
            parse_float=_reject_float,
            parse_constant=_reject_constant,
        )
    except UnicodeDecodeError as exc:
        raise _fail(
            field_path,
            f"canonical data is UTF-8 (invalid byte at offset {exc.start})",
            "invalid_utf8",
        ) from None
    except (ValueError, RecursionError) as exc:
        raise _fail(field_path, f"invalid canonical JSON: {exc}", "invalid_json") from None
    try:
        again = canonical_bytes(parsed, field_path=field_path)
    except DomainValidationError:
        again = b""
    if again != data:
        raise _fail(field_path, "the data is valid JSON but not canonical", "not_canonical")
    return Reader(_as_json_data(parsed), field_path)


def _as_json_data(value: object) -> JsonData:
    # parse_canonical has already proved the value is canonical JSON data.
    return value  # type: ignore[return-value]


class Reader:
    """Typed, read-only access to parsed canonical JSON. Nothing is guessed: each
    accessor states the type it expects and rejects anything else at its field path."""

    __slots__ = ("_path", "_value")

    def __init__(self, value: JsonData, path: str) -> None:
        self._value = value
        self._path = path

    @property
    def path(self) -> str:
        return self._path

    def _wrong(self, expected: str) -> DomainValidationError:
        return _fail(
            self._path, f"expected {expected}, found {_json_type(self._value)}", "wrong_type"
        )

    # -- scalars
    def is_null(self) -> bool:
        return self._value is None

    def as_null(self) -> None:
        if self._value is not None:
            raise self._wrong("null")

    def as_bool(self) -> bool:
        if type(self._value) is not bool:
            raise self._wrong("a boolean")
        return self._value

    def as_int(self) -> int:
        if type(self._value) is not int:
            raise self._wrong("an integer")
        return self._value

    def as_str(self) -> str:
        if type(self._value) is not str:
            raise self._wrong("a string")
        return self._value

    def as_decimal(self) -> Decimal:
        """A ``Decimal`` written as its exact ``str`` form (exponent kept)."""
        text = self.as_str()
        try:
            value = Decimal(text)
        except InvalidOperation:
            raise _fail(self._path, f"{text!r} is not a decimal", "invalid_decimal") from None
        if not value.is_finite() or str(value) != text:
            raise _fail(
                self._path, f"{text!r} is not a canonical finite decimal", "invalid_decimal"
            )
        return value

    def as_instant(self) -> datetime:
        """A UTC instant written ``YYYY-MM-DDTHH:MM:SS.ffffffZ``."""
        text = self.as_str()
        match = _INSTANT.fullmatch(text)
        if match is None:
            raise _fail(self._path, f"{text!r} is not a canonical instant", "invalid_instant")
        year, month, day, hour, minute, second, micro = (int(part) for part in match.groups())
        try:
            return datetime(year, month, day, hour, minute, second, micro, tzinfo=UTC)
        except ValueError:
            raise _fail(self._path, f"{text!r} is not a valid instant", "invalid_instant") from None

    def as_date(self) -> date:
        """A date written ``YYYY-MM-DD``."""
        text = self.as_str()
        if not _DATE.fullmatch(text):
            raise _fail(self._path, f"{text!r} is not a canonical date", "invalid_date")
        try:
            return date.fromisoformat(text)
        except ValueError:
            raise _fail(self._path, f"{text!r} is not a valid date", "invalid_date") from None

    def as_enum[E: Enum](self, enum_type: type[E]) -> E:
        """The member of ``enum_type`` whose ``str`` value is stored."""
        text = self.as_str()
        for member in enum_type:
            if type(member.value) is str and member.value == text:
                return member
        raise _fail(self._path, f"{text!r} is not a value of {enum_type.__name__}", "invalid_enum")

    # -- containers
    def as_list(self) -> list[Reader]:
        if type(self._value) is not list:
            raise self._wrong("an array")
        return [Reader(item, f"{self._path}[{index}]") for index, item in enumerate(self._value)]

    def as_mapping(self) -> dict[str, Reader]:
        """Every key of an object, each with its reader."""
        if type(self._value) is not dict:
            raise self._wrong("an object")
        return {key: Reader(item, f"{self._path}.{key}") for key, item in self._value.items()}

    def fields(self, *names: str) -> dict[str, Reader]:
        """An object with exactly the keys ``names``: missing or extra keys are rejected."""
        items = self.as_mapping()
        missing = sorted(set(names) - items.keys())
        extra = sorted(items.keys() - set(names))
        if missing or extra:
            raise _fail(
                self._path,
                f"object keys differ from those expected (missing {missing}, unexpected {extra})",
                "wrong_keys",
            )
        return items


def _json_type(value: JsonData) -> str:
    if value is None:
        return "null"
    if type(value) is bool:
        return "a boolean"
    if type(value) is int:
        return "an integer"
    if type(value) is str:
        return "a string"
    if type(value) is list:
        return "an array"
    return "an object"


# --------------------------------------------------------------------------- registry


@dataclass(frozen=True, slots=True)
class _Codec:
    encode: Callable[[object], Mapping[str, object]]
    decode: Callable[[Reader], object]


class SchemaRegistry:
    """Maps ``(schema, version)`` to an encoder and a decoder.

    Create one where it is needed and register explicitly; QEQ has no global registry
    and nothing registers at import. Registering a ``(schema, version)`` twice is
    rejected. Every operation validates the schema name and version first, so a
    ``bool`` version never matches version ``1``.
    """

    __slots__ = ("_codecs",)

    def __init__(self) -> None:
        self._codecs: dict[tuple[str, int], _Codec] = {}

    def register(
        self,
        schema: str,
        version: int,
        encode: Callable[[object], Mapping[str, object]],
        decode: Callable[[Reader], object],
    ) -> None:
        _check_schema(schema, version)
        if (schema, version) in self._codecs:
            raise _fail(
                "schema", f"{schema} version {version} is already registered", "duplicate_schema"
            )
        self._codecs[(schema, version)] = _Codec(encode, decode)

    def is_registered(self, schema: str, version: int) -> bool:
        """Whether ``(schema, version)`` is registered. An invalid schema name or
        version (including a ``bool``, which would otherwise equal ``1``) is rejected."""
        _check_schema(schema, version)
        return (schema, version) in self._codecs

    def registered(self) -> tuple[tuple[str, int], ...]:
        """Every registered ``(schema, version)``, sorted."""
        return tuple(sorted(self._codecs))

    def _codec(self, schema: str, version: int) -> _Codec:
        _check_schema(schema, version)
        codec = self._codecs.get((schema, version))
        if codec is None:
            raise _fail("schema", f"{schema} version {version} is not registered", "unknown_schema")
        return codec

    def encode(self, schema: str, version: int, obj: object) -> Envelope:
        """Wrap ``obj``, encoded by the registered encoder, in an :class:`Envelope`."""
        return Envelope(schema, version, self._codec(schema, version).encode(obj))

    def decode(self, data: bytes) -> object:
        """Parse canonical envelope bytes and decode ``data`` with the registered decoder."""
        fields = parse_canonical(data, field_path="envelope").fields(
            "data", "schema", "schema_version"
        )
        schema = fields["schema"].as_str()
        version = fields["schema_version"].as_int()
        _check_schema(schema, version)
        payload = fields["data"]
        payload.as_mapping()  # data must be an object
        return self._codec(schema, version).decode(payload)
