"""Tests for qeq.core.quantity (P1-I09; SYSTEM_ARCHITECTURE §8.1; P1-D04).

Expected values are written by hand from the definitions; the golden-style encodings
were written by hand and hashed with coreutils ``sha256sum``.
"""

from __future__ import annotations

import copy
import hashlib
import pickle
from decimal import Decimal

import pytest

from qeq.core.errors import CurrencyMismatchError, DomainValidationError
from qeq.core.money import INR, USD, Currency, CurrencyKind, Money, Rounding
from qeq.core.quantity import (
    Price,
    PriceConvention,
    Quantity,
    QuantityUnit,
    register_quantity_types,
)
from qeq.core.serialization import SchemaRegistry

SH = QuantityUnit.SHARES
CT = QuantityUnit.CONTRACTS
PU = PriceConvention.PER_UNIT
PTS = PriceConvention.INDEX_POINTS


def reason(info: pytest.ExceptionInfo[DomainValidationError]) -> object:
    return info.value.details["reason"]


def test_units_and_conventions_match_the_architecture() -> None:
    assert [u.value for u in QuantityUnit] == [
        "shares",
        "units",
        "contracts",
        "base_currency",
        "face_amount",
        "asset_units",
    ]
    assert [c.value for c in PriceConvention] == [
        "per_unit",
        "index_points",
        "percent_of_par",
        "quote_per_base",
        "premium_per_underlying_unit",
    ]


# --------------------------------------------------------------------------- quantity


def test_quantity_construction_and_display() -> None:
    q = Quantity("100", SH)
    assert (q.value, q.unit) == (Decimal(100), SH)
    assert str(Quantity("0.00012345", QuantityUnit.ASSET_UNITS).value) == "0.00012345"
    assert str(Quantity(Decimal("-0.0"), CT).value) == "0.0"
    assert repr(Quantity("-3", CT)) == "Quantity('-3', contracts)"
    assert str(Quantity("2.5", QuantityUnit.FACE_AMOUNT)) == "2.5 face_amount"
    match q:
        case Quantity(value, unit):
            assert (value, unit) == (Decimal(100), SH)


@pytest.mark.parametrize(
    ("value", "unit", "path", "why"),
    [
        (1.5, SH, "quantity.value", "float_rejected"),
        (True, SH, "quantity.value", "bool_rejected"),
        ("NaN", SH, "quantity.value", "invalid_decimal_text"),
        (Decimal("Infinity"), SH, "quantity.value", "non_finite"),
        ("1" * 35, SH, "quantity.value", "too_many_digits"),
        (None, SH, "quantity.value", "not_decimal"),
        (1, "shares", "quantity.unit", "invalid_unit"),
        (1, None, "quantity.unit", "invalid_unit"),
    ],
)
def test_invalid_quantity(value: object, unit: object, path: str, why: str) -> None:
    with pytest.raises(DomainValidationError) as info:
        Quantity(value, unit)  # type: ignore[arg-type]
    assert info.value.field_path == path
    assert reason(info) == why


def test_quantity_arithmetic_is_exact() -> None:
    a, b = Quantity("10.5", SH), Quantity("0.25", SH)
    assert str((a + b).value) == "10.75"
    assert str((a - b).value) == "10.25"
    assert str((b - a).value) == "-10.25"
    assert str((-a).value) == "-10.5"
    assert str(abs(Quantity("-2", SH)).value) == "2"
    assert +a is a
    assert str((a * 3).value) == "31.5"
    assert str((Decimal("0.1") * a).value) == "1.05"
    assert (a - a).is_zero()
    assert str((Quantity("0.0", SH) * -1).value) == "0.0"
    with pytest.raises(DomainValidationError) as info:
        Quantity("1" + "0" * 33, SH) * 10
    assert reason(info) == "inexact"


def test_quantity_units_never_mix() -> None:
    a, b = Quantity(1, SH), Quantity(1, CT)
    assert a != b
    for operation in (
        lambda: a + b,
        lambda: a - b,
        lambda: a < b,
        lambda: a <= b,
        lambda: a > b,
        lambda: a >= b,
    ):
        with pytest.raises(DomainValidationError) as info:
            operation()
        assert reason(info) == "unit_mismatch"
        assert info.value.details["left"] == "shares"
        assert info.value.details["right"] == "contracts"


def test_quantity_ordering_and_hashing() -> None:
    assert Quantity("1.0", SH) == Quantity("1", SH)
    assert hash(Quantity("1.0", SH)) == hash(Quantity("1", SH))
    assert Quantity(1, SH) < Quantity(2, SH) <= Quantity("2.0", SH)
    assert Quantity(3, SH) > Quantity(-3, SH) >= Quantity(-3, SH)
    assert Quantity(1, SH) != 1
    assert len({Quantity(1, SH), Quantity("1.00", SH), Quantity(1, CT)}) == 2


def test_quantity_refuses_coercion() -> None:
    q = Quantity(2, SH)
    for operation in (
        lambda: float(q),  # type: ignore[arg-type]
        lambda: int(q),  # type: ignore[call-overload]
        lambda: bool(q),
        lambda: q / 2,  # type: ignore[operator]
        lambda: q * 1.5,  # type: ignore[operator]
        lambda: q * True,
        lambda: q + 1,  # type: ignore[operator]
        lambda: q - 1,  # type: ignore[operator]
        lambda: 0 + q,  # type: ignore[operator]
        lambda: sum([q]),  # type: ignore[list-item]
        lambda: q < 1,  # type: ignore[operator]
        lambda: q <= 1,  # type: ignore[operator]
        lambda: q > 1,  # type: ignore[operator]
        lambda: q >= 1,  # type: ignore[operator]
    ):
        with pytest.raises(TypeError):
            operation()


def test_quantity_total() -> None:
    items = [Quantity("1.5", SH), Quantity("2", SH)]
    assert Quantity.total(items, unit=SH) == Quantity("3.5", SH)
    assert Quantity.total([], unit=CT) == Quantity(0, CT)
    with pytest.raises(DomainValidationError) as info:
        Quantity.total([Quantity(1, CT)], unit=SH)
    assert reason(info) == "unit_mismatch"
    with pytest.raises(DomainValidationError) as info:
        Quantity.total([Quantity(1, SH), Decimal(1)], unit=SH)  # type: ignore[list-item]
    assert reason(info) == "not_quantity"


def test_quantity_quantize() -> None:
    q = Quantity("0.123456785", QuantityUnit.ASSET_UNITS)
    assert str(q.quantize(places=8, rounding=Rounding.HALF_EVEN).value) == "0.12345678"
    assert str(q.quantize(places=8, rounding=Rounding.HALF_UP).value) == "0.12345679"
    assert str(Quantity("10.5", SH).quantize(places=0, rounding=Rounding.HALF_EVEN).value) == "10"
    assert str(Quantity("11.5", SH).quantize(places=0, rounding=Rounding.HALF_EVEN).value) == "12"
    assert str(Quantity("-0.4", SH).quantize(places=0, rounding=Rounding.HALF_EVEN).value) == "0"
    with pytest.raises(DomainValidationError) as info:
        q.quantize(places=8, rounding="ROUND_DOWN")  # type: ignore[arg-type]
    assert reason(info) == "invalid_rounding"
    with pytest.raises(DomainValidationError) as info:
        q.quantize(places=-1, rounding=Rounding.DOWN)
    assert reason(info) == "invalid_places"


def test_quantity_is_immutable_and_picklable() -> None:
    q = Quantity("7.5", CT)
    with pytest.raises(AttributeError):
        q._value = Decimal(1)
    with pytest.raises(AttributeError):
        del q._unit
    assert pickle.loads(pickle.dumps(q)) == q  # noqa: S301 - own data
    assert copy.deepcopy(q) == q


# --------------------------------------------------------------------------- price


def test_price_construction_and_display() -> None:
    p = Price("101.25", USD, PU)
    assert (p.value, p.currency, p.convention) == (Decimal("101.25"), USD, PU)
    assert str(Price("-37.63", USD, PU).value) == "-37.63"  # a negative futures price is valid
    assert repr(p) == "Price('101.25', USD, per_unit)"
    assert str(Price("98.5", INR, PriceConvention.PERCENT_OF_PAR)) == "98.5 INR (percent_of_par)"
    match p:
        case Price(value, currency, convention):
            assert (value, currency, convention) == (Decimal("101.25"), USD, PU)


@pytest.mark.parametrize(
    ("value", "currency", "convention", "path", "why"),
    [
        (101.25, USD, PU, "price.value", "float_rejected"),
        (Decimal("NaN"), USD, PU, "price.value", "non_finite"),
        (False, USD, PU, "price.value", "bool_rejected"),
        ("1", "USD", PU, "price.currency", "not_currency"),
        ("1", USD, "per_unit", "price.convention", "invalid_convention"),
    ],
)
def test_invalid_price(
    value: object, currency: object, convention: object, path: str, why: str
) -> None:
    with pytest.raises(DomainValidationError) as info:
        Price(value, currency, convention)  # type: ignore[arg-type]
    assert info.value.field_path == path
    assert reason(info) == why


def test_price_arithmetic() -> None:
    bid, ask = Price("101.20", USD, PU), Price("101.25", USD, PU)
    assert str((ask - bid).value) == "0.05"
    assert str((ask + bid).value) == "202.45"
    assert str((-bid).value) == "-101.20"
    assert str(abs(Price("-1.5", USD, PU)).value) == "1.5"
    assert +bid is bid
    assert str((ask * 2).value) == "202.50"
    assert str((Decimal("0.5") * ask).value) == "50.625"
    assert bid < ask <= Price("101.250", USD, PU)
    assert ask > bid >= bid
    assert (ask - ask).is_zero()
    assert (
        str(Price("101.255", USD, PU).quantize(places=2, rounding=Rounding.HALF_EVEN).value)
        == "101.26"
    )
    assert (
        str(Price("101.245", USD, PU).quantize(places=2, rounding=Rounding.HALF_EVEN).value)
        == "101.24"
    )
    with pytest.raises(DomainValidationError):
        bid.quantize(places=2, rounding=None)  # type: ignore[arg-type]


def test_prices_of_other_currencies_or_conventions_never_mix() -> None:
    usd, inr, pts = Price(1, USD, PU), Price(1, INR, PU), Price(1, USD, PTS)
    assert usd != inr
    assert usd != pts
    for operation in (
        lambda: usd + inr,
        lambda: usd - inr,
        lambda: usd < inr,
        lambda: usd <= inr,
        lambda: usd > inr,
        lambda: usd >= inr,
    ):
        with pytest.raises(CurrencyMismatchError):
            operation()
    for operation in (lambda: usd + pts, lambda: usd - pts, lambda: usd < pts, lambda: usd >= pts):
        with pytest.raises(DomainValidationError) as info:
            operation()
        assert reason(info) == "convention_mismatch"
    other_usd = Currency("USD", CurrencyKind.ISO4217, 4)
    with pytest.raises(CurrencyMismatchError):
        usd + Price(1, other_usd, PU)


def test_price_times_quantity_is_refused() -> None:
    p, q, m = Price("101.25", USD, PU), Quantity(100, SH), Money("1", USD)
    for operation in (
        lambda: p * q,  # type: ignore[operator]
        lambda: q * p,  # type: ignore[operator]
        lambda: p * m,  # type: ignore[operator]
        lambda: m * p,  # type: ignore[operator]
        lambda: q * m,  # type: ignore[operator]
        lambda: m * q,  # type: ignore[operator]
        lambda: p * p,  # type: ignore[operator]
        lambda: p + q,  # type: ignore[operator]
        lambda: p + m,  # type: ignore[operator]
        lambda: p - 1,  # type: ignore[operator]
        lambda: p < 1,  # type: ignore[operator]
        lambda: p <= 1,  # type: ignore[operator]
        lambda: p > 1,  # type: ignore[operator]
        lambda: p >= 1,  # type: ignore[operator]
        lambda: p * 1.5,  # type: ignore[operator]
        lambda: float(p),  # type: ignore[arg-type]
        lambda: bool(p),
    ):
        with pytest.raises(TypeError):
            operation()


def test_price_is_immutable_and_picklable() -> None:
    p = Price("1.5", USD, PTS)
    with pytest.raises(AttributeError):
        p._currency = INR
    assert pickle.loads(pickle.dumps(p)) == p  # noqa: S301 - own data
    assert hash(p) == hash(Price("1.50", USD, PTS))
    assert p != Decimal("1.5")
    assert p != Quantity("1.5", SH)


# --------------------------------------------------------------------------- serialization


def registry() -> SchemaRegistry:
    reg = SchemaRegistry()
    register_quantity_types(reg)
    return reg


# Hand-written expected bytes; hashes from GNU coreutils sha256sum.
ENCODINGS = [
    (
        "qeq.core.quantity",
        Quantity("100.50", SH),
        '{"data":{"unit":"shares","value":"100.50"},"schema":"qeq.core.quantity","schema_version":1}',
    ),
    (
        "qeq.core.price",
        Price("-37.63", USD, PU),
        '{"data":{"convention":"per_unit","currency":{"code":"USD","kind":"iso4217","precision":2},'
        '"value":"-37.63"},"schema":"qeq.core.price","schema_version":1}',
    ),
]
HASHES = {
    "qeq.core.quantity": "72f9d7b6bd3b3959db1b2dc927904a763db70384c7e10814c3fad64540951247",
    "qeq.core.price": "4fd6407b6a582cdc211fd533c241612a573bc4e8b58dfb361872b46c69487773",
}


@pytest.mark.parametrize(("schema", "value", "text"), ENCODINGS, ids=[e[0] for e in ENCODINGS])
def test_hand_written_encodings(schema: str, value: object, text: str) -> None:
    produced = registry().encode(schema, 1, value).to_bytes()
    assert produced == text.encode("utf-8")
    assert hashlib.sha256(produced).hexdigest() == HASHES[schema]
    assert registry().decode(produced) == value


def test_encoders_reject_other_types() -> None:
    for schema in ("qeq.core.quantity", "qeq.core.price"):
        with pytest.raises(DomainValidationError) as info:
            registry().encode(schema, 1, Money(1, USD))
        assert reason(info) == "wrong_type"


@pytest.mark.parametrize(
    "data",
    [
        b'{"data":{"unit":"lots","value":"1"},"schema":"qeq.core.quantity","schema_version":1}',
        b'{"data":{"unit":"shares","value":"1.5e"},"schema":"qeq.core.quantity","schema_version":1}',
        b'{"data":{"unit":"shares"},"schema":"qeq.core.quantity","schema_version":1}',
        b'{"data":{"convention":"per_share","currency":{"code":"USD","kind":"iso4217","precision":2},"value":"1"},"schema":"qeq.core.price","schema_version":1}',
    ],
)
def test_decoding_rejects_invalid_data(data: bytes) -> None:
    with pytest.raises(DomainValidationError):
        registry().decode(data)
