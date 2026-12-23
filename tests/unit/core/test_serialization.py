"""Tests for qeq.core.serialization (P1-I06; owner decisions P1-D08, P1-D24, P1-D25).

Expected bytes are written by hand in this file or come from the golden cases in
``tests/golden/cases/serialization``, whose hashes were computed with coreutils
``sha256sum`` from hand-written bytes, never from this code.
"""

from __future__ import annotations

import copy
import hashlib
import sys
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone, tzinfo
from decimal import Decimal
from enum import Enum, IntEnum, StrEnum
from types import MappingProxyType

import pytest
from hypothesis import given
from hypothesis import strategies as st
from loader import GoldenCase, load_cases

from qeq.core.errors import DomainValidationError
from qeq.core.serialization import (
    HASH_SCHEME,
    Envelope,
    Reader,
    SchemaRegistry,
    analytics_bytes,
    canonical_bytes,
    content_hash,
    envelope,
    parse_canonical,
)


class Side(StrEnum):
    BUY = "buy"
    SELL = "sell"


class _Weekday(IntEnum):
    MONDAY = 1


class _Mixed(Enum):
    TEXT = "text"
    NUMBER = 2


def reason(exc: pytest.ExceptionInfo[DomainValidationError]) -> object:
    return exc.value.to_dict()["details"]


# --------------------------------------------------------------------------- golden cases

CASES = load_cases("serialization")


_NOTATION: dict[str, Callable[[str], object]] = {
    "$decimal": Decimal,
    "$instant": datetime.fromisoformat,
    "$date": date.fromisoformat,
    "$enum": Side,
    "$float": float,
}


def _build(node: object) -> object:
    """Turn the golden notation ({"$decimal": ...} etc.) into Python values."""
    if isinstance(node, dict):
        if len(node) == 1:
            ((key, text),) = node.items()
            if key.startswith("$"):
                assert isinstance(text, str)
                return _NOTATION[key](text)
        return {key: _build(value) for key, value in node.items()}
    if isinstance(node, list):
        return [_build(item) for item in node]
    return node


def _produce(case: GoldenCase) -> bytes:
    inputs = case.inputs
    function = inputs["function"]
    if function == "envelope":
        schema, version, data = inputs["schema"], inputs["schema_version"], _build(inputs["data"])
        assert isinstance(schema, str)
        assert isinstance(version, int)
        assert isinstance(data, dict)
        return Envelope(schema, version, data).to_bytes()
    value = _build(inputs["value"])
    if function == "canonical_bytes":
        return canonical_bytes(value)
    assert function == "analytics_bytes"
    return analytics_bytes(value)


def check_case(case: GoldenCase) -> None:
    """Compare the produced bytes and hash with the case. Raises AssertionError."""
    produced = _produce(case)
    expected_text = case.expected["canonical_utf8"]
    assert isinstance(expected_text, str)
    assert produced == expected_text.encode("utf-8"), f"{case.id}: bytes differ"
    expected_hash = case.expected.get("sha256")
    if expected_hash is None:
        assert case.inputs["function"] == "analytics_bytes", f"{case.id}: no hash"
        return
    assert hashlib.sha256(produced).hexdigest() == expected_hash, f"{case.id}: hash differs"
    if case.inputs["function"] == "canonical_bytes":
        assert content_hash(_build(case.inputs["value"])) == expected_hash
    else:
        assert parse_canonical(produced).fields("data", "schema", "schema_version")
    if case.inputs["function"] != "analytics_bytes":
        assert parse_canonical(produced).path == "value", "canonical bytes parse back"


@pytest.mark.parametrize("case", CASES, ids=[case.id for case in CASES])
def test_golden_case(case: GoldenCase) -> None:
    check_case(case)


def test_the_golden_cases_cover_the_required_behaviour() -> None:
    ids = {case.id for case in CASES}
    assert {
        "S001-envelope-mixed",
        "S002-decimal-1-10",
        "S003-decimal-1-1",
        "S004-key-order",
        "S006-decimal-signed-zero",
        "S009-config-defaults",
        "S011-config-defaults-v2",
    } <= ids
    by_id = {case.id: case for case in CASES}
    assert (
        by_id["S002-decimal-1-10"].expected["sha256"]
        != by_id["S003-decimal-1-1"].expected["sha256"]
    )


def _altered(case: GoldenCase, field: str) -> GoldenCase:
    changed = copy.deepcopy(case)
    expected = dict(changed.expected)
    text = expected[field]
    assert isinstance(text, str)
    # Change one character: the last one, to something else of the same kind.
    last = text[-1]
    expected[field] = text[:-1] + ("0" if last != "0" else "1")
    object.__setattr__(changed, "expected", expected)
    return changed


@pytest.mark.parametrize("case", CASES, ids=[case.id for case in CASES])
def test_altered_expected_bytes_fail(case: GoldenCase) -> None:
    with pytest.raises(AssertionError, match="bytes differ"):
        check_case(_altered(case, "canonical_utf8"))


@pytest.mark.parametrize(
    "case", [c for c in CASES if "sha256" in c.expected], ids=lambda c: str(c.id)
)
def test_altered_expected_hash_fails(case: GoldenCase) -> None:
    with pytest.raises(AssertionError, match="hash differs"):
        check_case(_altered(case, "sha256"))


# --------------------------------------------------------------------------- encoding, by hand


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, b"null"),
        (True, b"true"),
        (False, b"false"),
        (0, b"0"),
        (-42, b"-42"),
        (2**64, b"18446744073709551616"),
        ("", b'""'),
        ("plain", b'"plain"'),
        ("\x7f", b'"\x7f"'),  # DEL is not a control character in JSON
        ("\u2028\u2029", '"\u2028\u2029"'.encode()),  # raw, as RFC 8785
        ("\x00", b'"\\u0000"'),
        ("\x1b", b'"\\u001b"'),
        ("\u00e9", b'"\xc3\xa9"'),  # NFC e-acute
        ("e\u0301", b'"e\xcc\x81"'),  # NFD: not normalised, so different bytes
        (Decimal("1.10"), b'"1.10"'),
        (Decimal("1.1"), b'"1.1"'),
        (Decimal("-0"), b'"-0"'),
        (Decimal("1E+3"), b'"1E+3"'),
        (Decimal("0.0000001"), b'"1E-7"'),
        (datetime(2026, 12, 18, 9, 15, tzinfo=UTC), b'"2026-12-18T09:15:00.000000Z"'),
        (
            datetime(2026, 12, 18, 9, 15, 0, 7, tzinfo=timezone(timedelta(hours=-3, minutes=-30))),
            b'"2026-12-18T12:45:00.000007Z"',
        ),
        (datetime(1, 1, 1, tzinfo=UTC), b'"0001-01-01T00:00:00.000000Z"'),
        (date(2026, 12, 18), b'"2026-12-18"'),
        (date(9, 2, 3), b'"0009-02-03"'),
        (Side.BUY, b'"buy"'),
        ([], b"[]"),
        ((), b"[]"),
        ((1, "a"), b'[1,"a"]'),
        ({}, b"{}"),
        ({"b": 1, "a": [True, None]}, b'{"a":[true,null],"b":1}'),
        (MappingProxyType({"z": 1, "y": 2}), b'{"y":2,"z":1}'),
        (OrderedDict([("b", 1), ("a", 2)]), b'{"a":2,"b":1}'),
    ],
)
def test_canonical_bytes_written_by_hand(value: object, expected: bytes) -> None:
    assert canonical_bytes(value) == expected


def test_decimal_exponent_and_sign_of_zero_change_the_hash() -> None:
    hashes = {content_hash(Decimal(text)) for text in ("1.10", "1.1", "0", "-0", "0.0")}
    assert len(hashes) == 5


def test_key_order_is_by_code_point_not_insertion() -> None:
    first = canonical_bytes({"b": 1, "B": 2, "_": 3, "a": 4})
    second = canonical_bytes({"a": 4, "_": 3, "B": 2, "b": 1})
    assert first == second == b'{"B":2,"_":3,"a":4,"b":1}'


def test_bool_is_never_an_integer() -> None:
    assert canonical_bytes([1, True, 0, False]) == b"[1,true,0,false]"
    assert content_hash(1) != content_hash(True)


def test_content_hash_is_lowercase_hex_sha256_of_canonical_bytes() -> None:
    value = {"a": Decimal("1.10")}
    digest = content_hash(value)
    assert digest == hashlib.sha256(b'{"a":"1.10"}').hexdigest()
    assert len(digest) == 64
    assert digest == digest.lower()


def test_hash_scheme_identifier() -> None:
    assert HASH_SCHEME == "qeq-canonical-json-v1"


def test_output_is_deterministic_across_repeated_runs() -> None:
    value = {"t": datetime(2026, 1, 1, tzinfo=UTC), "d": Decimal("2.50"), "l": [3, "x"]}
    assert len({canonical_bytes(value) for _ in range(50)}) == 1


class _BadOffset(tzinfo):
    def utcoffset(self, dt: datetime | None) -> timedelta | None:
        return timedelta(hours=25)

    def dst(self, dt: datetime | None) -> timedelta | None:
        return None

    def tzname(self, dt: datetime | None) -> str | None:
        return "bad"


class _StrSubclass(str):
    __slots__ = ()


class _IntSubclass(int):
    pass


@pytest.mark.parametrize(
    ("value", "path", "why"),
    [
        (1.5, "value", "float"),
        ([0.0], "value[0]", "float"),
        (float("nan"), "value", "float"),
        (Decimal("NaN"), "value", "non_finite"),
        (Decimal("sNaN"), "value", "non_finite"),
        (Decimal("Infinity"), "value", "non_finite"),
        (Decimal("-Infinity"), "value", "non_finite"),
        (datetime(2026, 1, 1), "value", "naive_datetime"),  # noqa: DTZ001
        (datetime(2026, 1, 1, tzinfo=_BadOffset()), "value", "invalid_offset"),
        ({"a": {"b": [datetime(2026, 1, 1)]}}, "value.a.b[0]", "naive_datetime"),  # noqa: DTZ001
        ("\ud800", "value", "lone_surrogate"),
        ({"k": "ok\udfff"}, "value.k", "lone_surrogate"),
        (_Weekday.MONDAY, "value", "enum_not_str"),
        (_Mixed.NUMBER, "value", "enum_not_str"),
        ({1, 2}, "value", "unsupported_type"),
        (frozenset(), "value", "unsupported_type"),
        (b"bytes", "value", "unsupported_type"),
        (bytearray(b"x"), "value", "unsupported_type"),
        (object(), "value", "unsupported_type"),
        (_StrSubclass("x"), "value", "unsupported_type"),
        (_IntSubclass(1), "value", "unsupported_type"),
        (complex(1, 2), "value", "unsupported_type"),
        ({1: "a"}, "value", "invalid_key"),
        ({"a-b": 1}, "value", "invalid_key"),
        ({"1a": 1}, "value", "invalid_key"),
        ({"": 1}, "value", "invalid_key"),
        ({"\u00e9": 1}, "value", "invalid_key"),
        ({"ok": {"x y": 1}}, "value.ok", "invalid_key"),
    ],
)
def test_unsupported_and_ambiguous_values_are_rejected(value: object, path: str, why: str) -> None:
    with pytest.raises(DomainValidationError) as exc:
        canonical_bytes(value)
    assert exc.value.field_path == path
    assert reason(exc) == {"reason": why}


def test_mixed_enum_with_str_value_is_allowed() -> None:
    assert canonical_bytes(_Mixed.TEXT) == b'"text"'


def test_an_integer_beyond_the_text_limit_is_rejected() -> None:
    limit = sys.get_int_max_str_digits()
    assert canonical_bytes(10 ** (limit - 1)) == b"1" + b"0" * (limit - 1)
    with pytest.raises(DomainValidationError) as exc:
        canonical_bytes(10**limit)
    assert reason(exc) == {"reason": "int_too_large"}


def test_nesting_too_deep_is_rejected() -> None:
    value: object = []
    for _ in range(sys.getrecursionlimit() + 10):
        value = [value]
    with pytest.raises(DomainValidationError) as exc:
        canonical_bytes(value)
    assert reason(exc) == {"reason": "too_deep"}


def test_field_path_prefix_is_used() -> None:
    with pytest.raises(DomainValidationError) as exc:
        canonical_bytes({"x": 1.0}, field_path="order")
    assert exc.value.field_path == "order.x"


# --------------------------------------------------------------------------- analytics path


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.1, b"0.1"),
        (-0.0, b"-0.0"),
        (1e16, b"1e+16"),
        (1e-7, b"1e-07"),
        (100.0, b"100.0"),
        ({"x": [1.5, Decimal("2")]}, b'{"x":[1.5,"2"]}'),
    ],
)
def test_analytics_bytes_write_floats_by_repr(value: object, expected: bytes) -> None:
    assert analytics_bytes(value) == expected


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf"), [float("nan")]])
def test_analytics_bytes_reject_non_finite_floats(value: object) -> None:
    with pytest.raises(DomainValidationError) as exc:
        analytics_bytes(value)
    assert reason(exc) == {"reason": "non_finite"}


def test_floats_never_reach_a_hash() -> None:
    with pytest.raises(DomainValidationError):
        content_hash({"x": 0.5})
    with pytest.raises(DomainValidationError):
        Envelope("qeq.test.X", 1, {"x": 0.5}).content_hash()


# --------------------------------------------------------------------------- envelope


def test_envelope_bytes_and_hash() -> None:
    env = envelope("qeq.test.Example", 2, {"b": 1, "a": Decimal("1.10")})
    expected = b'{"data":{"a":"1.10","b":1},"schema":"qeq.test.Example","schema_version":2}'
    assert env.to_bytes() == expected
    assert env.content_hash() == hashlib.sha256(expected).hexdigest()
    assert env == Envelope("qeq.test.Example", 2, {"b": 1, "a": Decimal("1.10")})


@pytest.mark.parametrize(
    ("schema", "version", "data", "path", "why"),
    [
        ("Example", 1, {}, "schema", "invalid_schema"),
        ("qeq..Example", 1, {}, "schema", "invalid_schema"),
        ("qeq.Ex-ample", 1, {}, "schema", "invalid_schema"),
        ("qeq.\u00e9", 1, {}, "schema", "invalid_schema"),
        (7, 1, {}, "schema", "invalid_schema"),
        ("qeq.Example", 0, {}, "schema_version", "invalid_version"),
        ("qeq.Example", True, {}, "schema_version", "invalid_version"),
        ("qeq.Example", "1", {}, "schema_version", "invalid_version"),
        ("qeq.Example", 1, [], "data", "data_not_mapping"),
    ],
)
def test_invalid_envelopes_are_rejected(
    schema: object, version: object, data: object, path: str, why: str
) -> None:
    with pytest.raises(DomainValidationError) as exc:
        Envelope(schema, version, data)  # type: ignore[arg-type]
    assert exc.value.field_path == path
    assert reason(exc) == {"reason": why}


def test_envelope_data_errors_carry_the_data_path() -> None:
    with pytest.raises(DomainValidationError) as exc:
        Envelope("qeq.test.X", 1, {"price": 1.0}).to_bytes()
    assert exc.value.field_path == "envelope.data.price"


# --------------------------------------------------------------------------- decoding


@pytest.mark.parametrize(
    ("data", "why"),
    [
        ("{}", "not_bytes"),
        (bytearray(b"{}"), "not_bytes"),
        (b"\xff", "invalid_utf8"),
        (b"{", "invalid_json"),
        (b"", "invalid_json"),
        (b'{"a":1,"a":1}', "invalid_json"),  # duplicate key
        (b"1.5", "invalid_json"),  # float
        (b"1e2", "invalid_json"),  # exponent integer is a float in JSON
        (b"NaN", "invalid_json"),
        (b"Infinity", "invalid_json"),
        (b"-Infinity", "invalid_json"),
        (b"01", "invalid_json"),
        (b'{"a": 1}', "not_canonical"),  # whitespace
        (b'{"b":1,"a":2}', "not_canonical"),  # key order
        (b' {"a":1}', "not_canonical"),
        (b'{"a":1}\n', "not_canonical"),
        (b'"\\u00e9"', "not_canonical"),  # escaped non-ASCII
        (b'"\\/"', "not_canonical"),  # escaped solidus
        (b'"\\u001B"', "not_canonical"),  # uppercase hex escape
        (b'"\\u0041"', "not_canonical"),  # escaped printable ASCII
        (b"-0", "not_canonical"),
        (b'{"a-b":1}', "not_canonical"),  # key not an identifier
        (b'"\\ud800"', "not_canonical"),  # lone surrogate
        (b"[" * 100_000 + b"]" * 100_000, "invalid_json"),  # too deep
    ],
)
def test_non_canonical_input_is_rejected(data: object, why: str) -> None:
    with pytest.raises(DomainValidationError) as exc:
        parse_canonical(data)  # type: ignore[arg-type]
    assert reason(exc) == {"reason": why}


def _reader(value: object) -> Reader:
    return parse_canonical(canonical_bytes(value))


def test_typed_accessors_read_back_each_type() -> None:
    fields = _reader(
        {
            "b": True,
            "d": Decimal("-0.00"),
            "day": date(2026, 12, 18),
            "e": Side.SELL,
            "i": -7,
            "l": [1, "x"],
            "m": {"k": None},
            "n": None,
            "s": "\u00e9\n",
            "t": datetime(
                2026, 12, 18, 14, 45, 0, 250, tzinfo=timezone(timedelta(hours=5, minutes=30))
            ),
        }
    ).fields("b", "d", "day", "e", "i", "l", "m", "n", "s", "t")
    assert fields["b"].as_bool() is True
    assert str(fields["d"].as_decimal()) == "-0.00"
    assert fields["day"].as_date() == date(2026, 12, 18)
    assert fields["e"].as_enum(Side) is Side.SELL
    assert fields["i"].as_int() == -7
    assert [item.path for item in fields["l"].as_list()] == ["value.l[0]", "value.l[1]"]
    assert fields["l"].as_list()[1].as_str() == "x"
    assert fields["m"].as_mapping()["k"].is_null()
    fields["n"].as_null()
    assert fields["n"].is_null()
    assert fields["s"].as_str() == "\u00e9\n"
    assert fields["t"].as_instant() == datetime(2026, 12, 18, 9, 15, 0, 250, tzinfo=UTC)
    assert fields["t"].as_instant().tzinfo is UTC


@pytest.mark.parametrize(
    ("value", "read", "why"),
    [
        (1, Reader.as_str, "wrong_type"),
        ("1", Reader.as_int, "wrong_type"),
        (True, Reader.as_int, "wrong_type"),  # a bool is not an int
        (1, Reader.as_bool, "wrong_type"),
        (None, Reader.as_list, "wrong_type"),
        ([], Reader.as_mapping, "wrong_type"),
        (0, Reader.as_null, "wrong_type"),
        ({}, Reader.as_str, "wrong_type"),
        ("01.10", Reader.as_decimal, "invalid_decimal"),  # not str(Decimal(text))
        ("1.0e1", Reader.as_decimal, "invalid_decimal"),
        ("NaN", Reader.as_decimal, "invalid_decimal"),
        ("Infinity", Reader.as_decimal, "invalid_decimal"),
        ("abc", Reader.as_decimal, "invalid_decimal"),
        ("2026-12-18T09:15:00Z", Reader.as_instant, "invalid_instant"),  # no microseconds
        ("2026-12-18T09:15:00.000000+00:00", Reader.as_instant, "invalid_instant"),
        ("2026-02-30T09:15:00.000000Z", Reader.as_instant, "invalid_instant"),
        ("2026-12-18", Reader.as_instant, "invalid_instant"),
        ("2026-1-1", Reader.as_date, "invalid_date"),
        ("2026-02-30", Reader.as_date, "invalid_date"),
        ("20261218", Reader.as_date, "invalid_date"),
    ],
)
def test_accessors_reject_other_types(value: object, read: object, why: str) -> None:
    reader = _reader(value)
    with pytest.raises(DomainValidationError) as exc:
        read(reader)  # type: ignore[operator]
    assert exc.value.field_path == "value"
    assert reason(exc) == {"reason": why}


def test_enum_accessor_rejects_unknown_values() -> None:
    with pytest.raises(DomainValidationError) as exc:
        _reader("hold").as_enum(Side)
    assert reason(exc) == {"reason": "invalid_enum"}
    with pytest.raises(DomainValidationError):
        _reader("2").as_enum(_Mixed)  # only str-valued members match


@pytest.mark.parametrize(
    ("names", "message"),
    [
        (("a",), r"unexpected \['b'\]"),
        (("a", "b", "c"), r"missing \['c'\]"),
    ],
)
def test_fields_requires_exactly_the_expected_keys(names: tuple[str, ...], message: str) -> None:
    with pytest.raises(DomainValidationError, match=message) as exc:
        _reader({"a": 1, "b": 2}).fields(*names)
    assert reason(exc) == {"reason": "wrong_keys"}


# --------------------------------------------------------------------------- registry


@dataclass(frozen=True, slots=True)
class _Trade:
    price: Decimal
    at: datetime


def _encode_trade(obj: object) -> dict[str, object]:
    assert isinstance(obj, _Trade)
    return {"price": obj.price, "at": obj.at}


def _decode_trade(reader: Reader) -> object:
    fields = reader.fields("at", "price")
    return _Trade(fields["price"].as_decimal(), fields["at"].as_instant())


def _registry() -> SchemaRegistry:
    registry = SchemaRegistry()
    registry.register("qeq.test.Trade", 1, _encode_trade, _decode_trade)
    return registry


def test_registry_round_trip() -> None:
    registry = _registry()
    trade = _Trade(Decimal("101.50"), datetime(2026, 12, 18, 9, 15, tzinfo=UTC))
    env = registry.encode("qeq.test.Trade", 1, trade)
    assert env.to_bytes() == (
        b'{"data":{"at":"2026-12-18T09:15:00.000000Z","price":"101.50"},'
        b'"schema":"qeq.test.Trade","schema_version":1}'
    )
    decoded = registry.decode(env.to_bytes())
    assert decoded == trade
    assert isinstance(decoded, _Trade)
    assert str(decoded.price) == "101.50"


def test_registry_rejects_duplicates_and_unknown_schemas() -> None:
    registry = _registry()
    assert registry.is_registered("qeq.test.Trade", 1)
    assert not registry.is_registered("qeq.test.Trade", 2)
    with pytest.raises(DomainValidationError) as exc:
        registry.register("qeq.test.Trade", 1, _encode_trade, _decode_trade)
    assert reason(exc) == {"reason": "duplicate_schema"}
    with pytest.raises(DomainValidationError) as exc:
        registry.encode("qeq.test.Trade", 2, object())
    assert reason(exc) == {"reason": "unknown_schema"}
    with pytest.raises(DomainValidationError) as exc:
        registry.decode(Envelope("qeq.test.Other", 1, {}).to_bytes())
    assert reason(exc) == {"reason": "unknown_schema"}
    with pytest.raises(DomainValidationError) as exc:
        registry.register("bad", 1, _encode_trade, _decode_trade)
    assert reason(exc) == {"reason": "invalid_schema"}


@pytest.mark.parametrize(
    ("schema", "version", "why"),
    [
        ("qeq.test.Trade", True, "invalid_version"),  # True == 1 must not match version 1
        ("qeq.test.Trade", False, "invalid_version"),
        ("qeq.test.Trade", "1", "invalid_version"),
        ("qeq.test.Trade", 0, "invalid_version"),
        ("Trade", 1, "invalid_schema"),
        (7, 1, "invalid_schema"),
    ],
)
def test_registry_lookups_validate_schema_and_version(
    schema: object, version: object, why: str
) -> None:
    calls: list[object] = []

    def encoder(obj: object) -> dict[str, object]:
        calls.append(obj)
        return {}

    registry = SchemaRegistry()
    registry.register("qeq.test.Trade", 1, encoder, _decode_trade)
    with pytest.raises(DomainValidationError) as exc:
        registry.is_registered(schema, version)  # type: ignore[arg-type]
    assert reason(exc) == {"reason": why}
    with pytest.raises(DomainValidationError) as exc:
        registry.encode(schema, version, object())  # type: ignore[arg-type]
    assert reason(exc) == {"reason": why}
    assert calls == [], "the encoder must not run for an invalid schema or version"
    assert registry.is_registered("qeq.test.Trade", 1)


def test_two_registries_are_independent() -> None:
    first, second = _registry(), SchemaRegistry()
    assert first.is_registered("qeq.test.Trade", 1)
    assert not second.is_registered("qeq.test.Trade", 1)


@pytest.mark.parametrize(
    ("data", "why"),
    [
        (b'{"data":{},"schema":"qeq.test.Trade"}', "wrong_keys"),
        (b'{"data":{},"extra":1,"schema":"qeq.test.Trade","schema_version":1}', "wrong_keys"),
        (b'{"data":[],"schema":"qeq.test.Trade","schema_version":1}', "wrong_type"),
        (b'{"data":{},"schema":"qeq.test.Trade","schema_version":"1"}', "wrong_type"),
        (b'{"data":{},"schema":"qeq.test.Trade","schema_version":0}', "invalid_version"),
        (b'{"data":{},"schema":"Trade","schema_version":1}', "invalid_schema"),
        (
            b'{"data":{"at":"x","price":"1"},"schema":"qeq.test.Trade","schema_version":1}',
            "invalid_instant",
        ),
    ],
)
def test_registry_decode_rejects_malformed_envelopes(data: bytes, why: str) -> None:
    with pytest.raises(DomainValidationError) as exc:
        _registry().decode(data)
    assert reason(exc) == {"reason": why}


# --------------------------------------------------------------------------- properties

_TEXT = st.text(st.characters(exclude_categories=["Cs"]), max_size=20)
_KEYS = st.from_regex(r"[A-Za-z_][A-Za-z0-9_]{0,8}", fullmatch=True)
_DECIMALS = st.decimals(allow_nan=False, allow_infinity=False)
_INSTANTS = st.datetimes(
    min_value=datetime(1, 1, 2),  # noqa: DTZ001
    max_value=datetime(9999, 12, 30),  # noqa: DTZ001
    timezones=st.just(UTC)
    | st.builds(lambda m: timezone(timedelta(minutes=m)), st.integers(-1439, 1439)),
)
_SCALARS = (
    st.none()
    | st.booleans()
    | st.integers()
    | _TEXT
    | _DECIMALS
    | _INSTANTS
    | st.dates()
    | st.sampled_from(Side)
)
_VALUES = st.recursive(
    _SCALARS,
    lambda children: st.lists(children, max_size=4) | st.dictionaries(_KEYS, children, max_size=4),
    max_leaves=20,
)


@given(_VALUES)
def test_property_canonical_bytes_parse_back_and_are_stable(value: object) -> None:
    data = canonical_bytes(value)
    assert canonical_bytes(value) == data
    reader = parse_canonical(data)
    assert reader.path == "value"
    assert content_hash(value) == hashlib.sha256(data).hexdigest()


@given(st.dictionaries(_KEYS, st.integers(), max_size=8), st.randoms(use_true_random=False))
def test_property_insertion_order_never_matters(mapping: dict[str, int], rnd: object) -> None:
    items = list(mapping.items())
    rnd.shuffle(items)  # type: ignore[attr-defined]
    assert canonical_bytes(dict(items)) == canonical_bytes(mapping)


@given(_DECIMALS)
def test_property_decimal_round_trip_keeps_the_exact_text(value: Decimal) -> None:
    back = _reader(value).as_decimal()
    assert str(back) == str(value)


@given(_INSTANTS)
def test_property_instant_round_trip_keeps_the_instant(value: datetime) -> None:
    back = _reader(value).as_instant()
    assert back == value
    assert back.tzinfo is UTC


@given(st.dates())
def test_property_date_round_trip(value: date) -> None:
    assert _reader(value).as_date() == value


@given(_TEXT)
def test_property_text_round_trip(value: str) -> None:
    assert _reader(value).as_str() == value


@given(st.integers())
def test_property_integer_round_trip(value: int) -> None:
    assert _reader(value).as_int() == value


@given(st.floats(allow_nan=False, allow_infinity=False))
def test_property_analytics_floats_round_trip_through_repr(value: float) -> None:
    assert float(analytics_bytes(value)) == value


@given(st.text(st.characters(exclude_categories=()) | st.sampled_from('"\\\b\t\n\f\r\x00\x1f\x7f')))
def test_the_short_cut_for_plain_text_changes_no_byte(text: str) -> None:
    """Text without a special character is written in one step. The rule, character by
    character (ADR-0019), must give the same."""
    short = {'"': '\\"', "\\": "\\\\", "\b": "\\b", "\t": "\\t", "\n": "\\n"}
    short |= {"\f": "\\f", "\r": "\\r"}
    if any(0xD800 <= ord(c) <= 0xDFFF for c in text):
        with pytest.raises(DomainValidationError):
            canonical_bytes(text)
        return
    expected = "".join(short.get(c) or (f"\\u{ord(c):04x}" if c < " " else c) for c in text)
    assert canonical_bytes(text) == f'"{expected}"'.encode()
