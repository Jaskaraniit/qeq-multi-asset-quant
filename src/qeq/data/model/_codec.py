"""Canonical codecs derived from frozen dataclasses (P2-I04).

Phase 1 wrote each record's codec by hand. Phase 2 adds many plain records, so
:func:`register_record` derives the codec from the field annotations instead. The bytes
follow the same rules (ADR-0019): every field is present, ``None`` is ``null``, and decoding
builds the record again, so its own checks run on every read. A field type that is not
listed in :func:`_decoder` is an error when the type is registered, not when it is read.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from types import NoneType, UnionType
from typing import Any, cast, get_args, get_origin, get_type_hints

from qeq.core.codecs import currency_data, currency_from
from qeq.core.ids import CorporateActionId, InstrumentId, ListingId
from qeq.core.money import Currency
from qeq.core.serialization import Reader, SchemaRegistry
from qeq.core.time import SessionDate
from qeq.data.model._common import fail

__all__ = ["register_record"]

type _Decode = Callable[[Reader], Any]

_IDS = (CorporateActionId, InstrumentId, ListingId)
_PLAIN: dict[Any, _Decode] = {
    str: Reader.as_str,
    int: Reader.as_int,
    bool: Reader.as_bool,
    date: Reader.as_date,
    datetime: Reader.as_instant,
    Decimal: Reader.as_decimal,
    Currency: currency_from,
    SessionDate: lambda reader: SessionDate(reader.as_date()),
}


def _data(value: object) -> object:
    if isinstance(value, _IDS):
        return str(value)
    if isinstance(value, SessionDate):
        return value.value
    if isinstance(value, Currency):
        return currency_data(value)
    if isinstance(value, tuple):
        return [_data(item) for item in value]
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: _data(getattr(value, f.name)) for f in dataclasses.fields(value)}
    return value


def _decoder(kind: Any) -> _Decode:
    if kind in _PLAIN:
        return _PLAIN[kind]
    if isinstance(kind, type) and issubclass(kind, _IDS):
        return lambda reader: kind.from_str(reader.as_str())
    if isinstance(kind, type) and issubclass(kind, Enum):
        return lambda reader: reader.as_enum(kind)
    if isinstance(kind, UnionType):
        (inner,) = (arg for arg in get_args(kind) if arg is not NoneType)
        decode = _decoder(inner)
        return lambda reader: None if reader.is_null() else decode(reader)
    if get_origin(kind) is tuple:
        item, _ = get_args(kind)  # tuple[X, ...]
        decode_item = _decoder(item)
        return lambda reader: tuple(decode_item(r) for r in reader.as_list())
    if dataclasses.is_dataclass(kind) and isinstance(kind, type):
        hints = get_type_hints(kind)
        names = [f.name for f in dataclasses.fields(cast(Any, kind))]
        decoders = {name: _decoder(hints[name]) for name in names}

        def build(reader: Reader) -> Any:
            fields = reader.fields(*decoders)
            return kind(**{name: decode(fields[name]) for name, decode in decoders.items()})

        return build
    raise TypeError(f"no canonical form for a field of type {kind!r}")


def register_record(registry: SchemaRegistry, schema: str, version: int, kind: type[Any]) -> None:
    """Register the derived codec of the dataclass ``kind``."""
    names = [f.name for f in dataclasses.fields(cast(Any, kind))]

    def encode(obj: object) -> dict[str, object]:
        if type(obj) is not kind:
            raise fail("value", f"expected a {kind.__name__}", "wrong_type")
        return {name: _data(getattr(obj, name)) for name in names}

    registry.register(schema, version, encode, _decoder(kind))
