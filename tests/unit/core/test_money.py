"""Tests for qeq.core.money (P1-I08; AC-P1-10; decision P1-D04).

Expected values are written by hand from the rounding-mode definitions (IEEE 754 and
the Python ``decimal`` documentation) or computed with GNU ``bc``, never with the
code under test. The golden cases in ``tests/golden/cases/money`` are checked here too.
"""

from __future__ import annotations

import copy
import decimal
import hashlib
import pickle
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from loader import GoldenCase, load_cases

from qeq.core.errors import CurrencyMismatchError, DomainValidationError
from qeq.core.money import (
    INR,
    MAX_DIGITS,
    QEQT,
    USD,
    Currency,
    CurrencyKind,
    FxRate,
    Money,
    Rounding,
    builtin_currency,
    decimal_context,
    register_money_types,
)
from qeq.core.serialization import SchemaRegistry, canonical_bytes, parse_canonical

JPY = Currency("JPY", CurrencyKind.ISO4217, 0)
AS_OF = datetime(2026, 12, 18, 10, 30, tzinfo=UTC)


def reason(info: pytest.ExceptionInfo[DomainValidationError]) -> object:
    return info.value.details["reason"]


def usd(text: str) -> Money:
    return Money(text, USD)


# --------------------------------------------------------------------------- context


def test_decimal_context_is_exact_and_traps_every_lossy_signal() -> None:
    ctx = decimal_context()
    assert ctx.prec == MAX_DIGITS == 34
    assert ctx.rounding == decimal.ROUND_HALF_EVEN
    for signal in (
        decimal.Inexact,
        decimal.Rounded,
        decimal.InvalidOperation,
        decimal.DivisionByZero,
        decimal.Overflow,
        decimal.Underflow,
        decimal.Subnormal,
        decimal.Clamped,
        decimal.FloatOperation,
    ):
        assert ctx.traps[signal], signal
    assert not any(ctx.flags.values())


def test_decimal_context_returns_a_new_context_each_time() -> None:
    first = decimal_context()
    first.prec = 5
    assert decimal_context().prec == 34


def test_money_never_reads_or_changes_the_thread_context() -> None:
    with decimal.localcontext() as ctx:
        # localcontext() copies the thread's flags, which earlier tests may have set.
        ctx.clear_flags()
        ctx.prec = 3
        ctx.rounding = decimal.ROUND_FLOOR
        ctx.traps[decimal.Inexact] = False
        total = usd("1234.56") + usd("0.01")
        assert total.amount == Decimal("1234.57")
        assert usd("2.345").quantize(rounding=Rounding.HALF_EVEN).amount == Decimal("2.34")
        assert str(usd("19.99").scaled("0.075", rounding=Rounding.HALF_EVEN).amount) == "1.50"
        assert str(Money.zero(QEQT).amount) == "0E-8"
        assert (
            str(rate().convert(usd("1234.56"), rounding=Rounding.HALF_EVEN).amount) == "102733.29"
        )
        assert str(rate().invert(rounding=Rounding.HALF_EVEN).rate) == (
            "0.01201713643655853246729836747201509"
        )
        assert ctx.prec == 3
        assert not ctx.flags[decimal.Inexact]


# --------------------------------------------------------------------------- currency


def test_builtin_currencies() -> None:
    assert (INR.code, INR.kind, INR.precision) == ("INR", CurrencyKind.ISO4217, 2)
    assert (USD.code, USD.kind, USD.precision) == ("USD", CurrencyKind.ISO4217, 2)
    assert (QEQT.code, QEQT.kind, QEQT.precision) == ("QEQT", CurrencyKind.DIGITAL, 8)
    assert builtin_currency("USD") is USD
    assert str(USD) == "USD"
    assert USD.minor_unit == Decimal("0.01")
    assert str(JPY.minor_unit) == "1"
    assert str(QEQT.minor_unit) == "1E-8"


@pytest.mark.parametrize("code", ["EUR", "usd", "", None, ["USD"]])
def test_unknown_builtin_currency(code: object) -> None:
    with pytest.raises(DomainValidationError) as info:
        builtin_currency(code)  # type: ignore[arg-type]
    assert reason(info) == "unknown_currency"


@pytest.mark.parametrize(
    ("code", "kind", "precision", "why"),
    [
        ("US", CurrencyKind.ISO4217, 2, "invalid_currency_code"),
        ("usd", CurrencyKind.ISO4217, 2, "invalid_currency_code"),
        ("USDT", CurrencyKind.ISO4217, 2, "invalid_currency_code"),
        (1, CurrencyKind.ISO4217, 2, "invalid_currency_code"),
        ("1BTC", CurrencyKind.DIGITAL, 8, "invalid_currency_code"),
        ("B", CurrencyKind.DIGITAL, 8, "invalid_currency_code"),
        ("ABCDEFGHIJK", CurrencyKind.DIGITAL, 8, "invalid_currency_code"),
        ("USD", "iso4217", 2, "invalid_currency_kind"),
        ("USD", CurrencyKind.ISO4217, -1, "invalid_places"),
        ("USD", CurrencyKind.ISO4217, 19, "invalid_places"),
        ("USD", CurrencyKind.ISO4217, True, "invalid_places"),
        ("USD", CurrencyKind.ISO4217, 2.0, "invalid_places"),
    ],
)
def test_invalid_currency(code: object, kind: object, precision: object, why: str) -> None:
    with pytest.raises(DomainValidationError) as info:
        Currency(code, kind, precision)  # type: ignore[arg-type]
    assert reason(info) == why


def test_currency_identity_includes_precision() -> None:
    assert Currency("USD", CurrencyKind.ISO4217, 2) == USD
    assert Currency("USD", CurrencyKind.ISO4217, 3) != USD
    assert Currency("A1", CurrencyKind.DIGITAL, 0).code == "A1"
    assert Currency("ABCDEFGHIJ", CurrencyKind.DIGITAL, 18).precision == 18


# --------------------------------------------------------------------------- construction


@pytest.mark.parametrize(
    ("given", "stored"),
    [
        (5, "5"),
        (-5, "-5"),
        (0, "0"),
        (Decimal("1.10"), "1.10"),
        (Decimal("1.1"), "1.1"),
        ("12.50", "12.50"),
        ("+3", "3"),
        ("-0.25", "-0.25"),
        ("1e3", "1E+3"),
        ("1.5E-3", "0.0015"),
        ("007", "7"),
        ("9" * 34, "9" * 34),
        (Decimal("-0"), "0"),
        (Decimal("-0.00"), "0.00"),
        ("-0.000", "0.000"),
        (Decimal("1E+999999"), "1E+999999"),
    ],
)
def test_accepted_amounts(given: Decimal | int | str, stored: str) -> None:
    money = Money(given, USD)
    assert str(money.amount) == stored
    assert money.currency is USD


@pytest.mark.parametrize(
    ("given", "why"),
    [
        (1.5, "float_rejected"),
        (0.0, "float_rejected"),
        (float("nan"), "float_rejected"),
        (float("inf"), "float_rejected"),
        (True, "bool_rejected"),
        (False, "bool_rejected"),
        (Decimal("NaN"), "non_finite"),
        (Decimal("sNaN"), "non_finite"),
        (Decimal("Infinity"), "non_finite"),
        (Decimal("-Infinity"), "non_finite"),
        ("NaN", "invalid_decimal_text"),
        ("Infinity", "invalid_decimal_text"),
        ("", "invalid_decimal_text"),
        (" 1", "invalid_decimal_text"),
        ("1 ", "invalid_decimal_text"),
        ("1_000", "invalid_decimal_text"),
        ("1,000", "invalid_decimal_text"),
        (".5", "invalid_decimal_text"),
        ("5.", "invalid_decimal_text"),
        ("0x10", "invalid_decimal_text"),
        ("\u0661", "invalid_decimal_text"),
        ("\uff11", "invalid_decimal_text"),
        ("1" + "0" * 34, "too_many_digits"),
        (10**34, "too_many_digits"),
        (Decimal("1." + "0" * 34), "too_many_digits"),
        (Decimal("1E+1000000"), "exponent_out_of_range"),
        (Decimal("1E-1000000"), "exponent_out_of_range"),
        (None, "not_decimal"),
        (b"1", "not_decimal"),
        ([1], "not_decimal"),
    ],
)
def test_rejected_amounts(given: object, why: str) -> None:
    with pytest.raises(DomainValidationError) as info:
        Money(given, USD)  # type: ignore[arg-type]
    assert reason(info) == why
    assert info.value.field_path == "money.amount"


@pytest.mark.parametrize("currency", ["USD", None, CurrencyKind.ISO4217])
def test_money_needs_a_currency(currency: object) -> None:
    with pytest.raises(DomainValidationError) as info:
        Money(1, currency)  # type: ignore[arg-type]
    assert reason(info) == "not_currency"


def test_money_is_immutable_and_picklable() -> None:
    money = usd("1.10")
    with pytest.raises(AttributeError):
        money.amount = Decimal(2)  # type: ignore[misc]
    with pytest.raises(AttributeError):
        money._amount = Decimal(2)
    with pytest.raises(AttributeError):
        del money._currency
    assert pickle.loads(pickle.dumps(money)) == money  # noqa: S301 - own data
    assert str(copy.deepcopy(money).amount) == "1.10"
    assert repr(money) == "Money('1.10', USD)"
    assert str(money) == "1.10 USD"
    match money:
        case Money(amount, currency):
            assert (amount, currency) == (Decimal("1.10"), USD)


def test_zero() -> None:
    assert str(Money.zero(USD).amount) == "0.00"
    assert str(Money.zero(JPY).amount) == "0"
    assert str(Money.zero(QEQT).amount) == "0E-8"
    assert Money.zero(USD).is_zero()
    assert not usd("0.01").is_zero()


# --------------------------------------------------------------------------- no silent coercion


def test_float_int_round_and_bool_are_refused() -> None:
    money = usd("1.10")
    with pytest.raises(TypeError):
        float(money)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        int(money)  # type: ignore[call-overload]
    with pytest.raises(TypeError):
        round(money)  # type: ignore[call-overload]
    with pytest.raises(TypeError, match="no truth value"):
        bool(money)
    with pytest.raises(TypeError):
        money / 2  # type: ignore[operator]
    with pytest.raises(TypeError):
        money // 2  # type: ignore[operator]
    assert not hasattr(money, "__float__")
    assert not hasattr(money, "__index__")


def test_sum_from_zero_is_refused_and_total_is_explicit() -> None:
    items = [usd("1.10"), usd("2.20")]
    with pytest.raises(TypeError):
        sum(items)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        0 + items[0]  # type: ignore[operator]
    with pytest.raises(TypeError):
        items[0] + 1  # type: ignore[operator]
    with pytest.raises(TypeError):
        items[0] + Decimal(1)  # type: ignore[operator]
    with pytest.raises(TypeError):
        items[0] - 1  # type: ignore[operator]
    assert str(Money.total(items, currency=USD).amount) == "3.30"
    assert str(Money.total([], currency=USD).amount) == "0.00"
    assert str(Money.total(iter(items), currency=USD).amount) == "3.30"
    assert sum(items, Money.zero(USD)) == usd("3.30")
    with pytest.raises(CurrencyMismatchError):
        Money.total([usd("1"), Money(1, INR)], currency=USD)
    with pytest.raises(CurrencyMismatchError):
        Money.total([Money(1, INR)], currency=USD)
    with pytest.raises(DomainValidationError) as info:
        Money.total([usd("1"), 2], currency=USD)  # type: ignore[list-item]
    assert reason(info) == "not_money"
    assert info.value.field_path == "items[1]"


@pytest.mark.parametrize("factor", [1.5, 2.0, float("nan"), "2", None, True, False])
def test_multiplication_refuses_non_exact_factors(factor: object) -> None:
    with pytest.raises(TypeError):
        usd("1.10") * factor  # type: ignore[operator]
    with pytest.raises(TypeError):
        factor * usd("1.10")  # type: ignore[operator]


def test_money_times_money_is_refused() -> None:
    with pytest.raises(TypeError):
        usd("1") * usd("2")  # type: ignore[operator]


# --------------------------------------------------------------------------- arithmetic


def test_addition_and_subtraction_are_exact() -> None:
    assert str((usd("0.1") + usd("0.2")).amount) == "0.3"
    assert str((usd("1.10") + usd("2.2")).amount) == "3.30"
    assert str((usd("1.10") - usd("1.1")).amount) == "0.00"
    assert str((usd("5") - usd("7.25")).amount) == "-2.25"
    big = "9" * 33
    assert str((usd(big) + usd("0")).amount) == big


def test_results_never_carry_a_negative_zero() -> None:
    assert str((-usd("0.00")).amount) == "0.00"
    assert str((usd("1.10") - usd("1.10")).amount) == "0.00"
    assert str(abs(usd("-0.50")).amount) == "0.50"
    assert str((usd("0.00") * -3).amount) == "0.00"
    assert str((usd("-0.004")).quantize(rounding=Rounding.HALF_EVEN).amount) == "0.00"
    assert str((usd("-0.004")).quantize(rounding=Rounding.FLOOR).amount) == "-0.01"
    assert str((usd("-0.004")).quantize(rounding=Rounding.CEILING).amount) == "0.00"


def test_unary_operations() -> None:
    money = usd("-1.25")
    assert +money is money
    assert str((-money).amount) == "1.25"
    assert str(abs(money).amount) == "1.25"


def test_multiplication_is_exact() -> None:
    assert str((usd("1.10") * 3).amount) == "3.30"
    assert str((3 * usd("1.10")).amount) == "3.30"
    assert str((usd("19.99") * Decimal("0.075")).amount) == "1.49925"
    assert str((Decimal("-2") * usd("0.5")).amount) == "-1.0"


def test_inexact_results_raise_instead_of_rounding() -> None:
    near = usd("1" + "0" * 32 + "1")  # 34 digits
    with pytest.raises(DomainValidationError) as info:
        near * 10  # 35 significant digits: needs rounding
    assert reason(info) == "inexact"
    with pytest.raises(DomainValidationError) as info:
        usd("1E+40") + usd("0.01")  # would need 43 digits
    assert reason(info) == "inexact"
    with pytest.raises(DomainValidationError) as info:
        usd("1E+40") - usd("0.01")
    assert reason(info) == "inexact"
    with pytest.raises(DomainValidationError) as info:
        usd("1E+999999") * 10
    assert reason(info) == "exponent_out_of_range"
    with pytest.raises(DomainValidationError) as info:
        usd("1") * (10**34)
    assert reason(info) == "too_many_digits"
    assert info.value.field_path == "factor"


def test_cross_currency_arithmetic_raises() -> None:
    a, b = usd("1"), Money("1", INR)
    for operation in (
        lambda: a + b,
        lambda: a - b,
        lambda: a < b,
        lambda: a <= b,
        lambda: a > b,
        lambda: a >= b,
    ):
        with pytest.raises(CurrencyMismatchError) as info:
            operation()
        assert info.value.details == {"left": "USD", "right": "INR"}


def test_currencies_with_the_same_code_but_another_precision_do_not_mix() -> None:
    other = Currency("USD", CurrencyKind.ISO4217, 4)
    with pytest.raises(CurrencyMismatchError):
        usd("1") + Money("1", other)
    assert usd("1") != Money("1", other)


def test_equality_and_ordering() -> None:
    assert usd("1.10") == usd("1.1")  # equal values; their encodings differ
    assert hash(usd("1.10")) == hash(usd("1.1"))
    assert canonical_bytes(usd("1.10").amount) != canonical_bytes(usd("1.1").amount)
    assert usd("1") != Money("1", INR)  # never raises across currencies
    assert usd("1") != 1
    assert usd("1") != Decimal(1)
    assert usd("1") < usd("1.01") <= usd("1.010") < usd("2")
    assert usd("3") > usd("-3") >= usd("-3.0")
    assert len({usd("1.10"), usd("1.1"), Money("1.1", INR)}) == 2
    with pytest.raises(TypeError):
        _ = usd("1") < 2  # type: ignore[operator]
    with pytest.raises(TypeError):
        _ = usd("1") <= 2  # type: ignore[operator]
    with pytest.raises(TypeError):
        _ = usd("1") > 2  # type: ignore[operator]
    with pytest.raises(TypeError):
        _ = usd("1") >= 2  # type: ignore[operator]


# --------------------------------------------------------------------------- rounding

# Hand-derived table: value, then the result for each mode in the order
# HALF_EVEN, HALF_UP, HALF_DOWN, UP, DOWN, CEILING, FLOOR, ZERO_FIVE_UP, at 2 places.
MODES = (
    Rounding.HALF_EVEN,
    Rounding.HALF_UP,
    Rounding.HALF_DOWN,
    Rounding.UP,
    Rounding.DOWN,
    Rounding.CEILING,
    Rounding.FLOOR,
    Rounding.ZERO_FIVE_UP,
)
ROUNDING_TABLE = [
    ("2.345", "2.34", "2.35", "2.34", "2.35", "2.34", "2.35", "2.34", "2.34"),
    ("2.355", "2.36", "2.36", "2.35", "2.36", "2.35", "2.36", "2.35", "2.36"),
    ("-2.345", "-2.34", "-2.35", "-2.34", "-2.35", "-2.34", "-2.34", "-2.35", "-2.34"),
    ("2.3451", "2.35", "2.35", "2.35", "2.35", "2.34", "2.35", "2.34", "2.34"),
    ("2.3449", "2.34", "2.34", "2.34", "2.35", "2.34", "2.35", "2.34", "2.34"),
    ("2.301", "2.30", "2.30", "2.30", "2.31", "2.30", "2.31", "2.30", "2.31"),
    ("2.351", "2.35", "2.35", "2.35", "2.36", "2.35", "2.36", "2.35", "2.36"),
    ("2.34", "2.34", "2.34", "2.34", "2.34", "2.34", "2.34", "2.34", "2.34"),
    ("2.3", "2.30", "2.30", "2.30", "2.30", "2.30", "2.30", "2.30", "2.30"),
    ("0.005", "0.00", "0.01", "0.00", "0.01", "0.00", "0.01", "0.00", "0.01"),
    ("-0.005", "0.00", "-0.01", "0.00", "-0.01", "0.00", "0.00", "-0.01", "-0.01"),
    ("999.995", "1000.00", "1000.00", "999.99", "1000.00", "999.99", "1000.00", "999.99", "999.99"),
]


@pytest.mark.parametrize("row", ROUNDING_TABLE, ids=[row[0] for row in ROUNDING_TABLE])
def test_quantize_each_mode_by_hand(row: tuple[str, ...]) -> None:
    value, *expected = row
    for mode, want in zip(MODES, expected, strict=True):
        got = usd(value).quantize(rounding=mode)
        assert str(got.amount) == want, (value, mode)
        assert got.currency is USD
        assert got.is_quantized()


def test_quantize_places_and_currency_precision() -> None:
    assert str(Money("1234.5", JPY).quantize(rounding=Rounding.HALF_EVEN).amount) == "1234"
    assert str(Money("1235.5", JPY).quantize(rounding=Rounding.HALF_EVEN).amount) == "1236"
    assert (
        str(Money("0.123456785", QEQT).quantize(rounding=Rounding.HALF_EVEN).amount) == "0.12345678"
    )
    assert str(usd("1.23456").quantize(rounding=Rounding.DOWN, places=4).amount) == "1.2345"
    assert str(usd("7").quantize(rounding=Rounding.DOWN, places=0).amount) == "7"
    assert str(usd("7").quantize(rounding=Rounding.DOWN).amount) == "7.00"
    assert str(usd("1E+3").quantize(rounding=Rounding.DOWN).amount) == "1000.00"


def test_quantize_is_idempotent_and_detects_extra_places() -> None:
    once = usd("2.345").quantize(rounding=Rounding.HALF_UP)
    assert once.quantize(rounding=Rounding.HALF_UP) == once
    assert not usd("2.345").is_quantized()
    assert usd("2.3").is_quantized()
    assert usd("2E+5").is_quantized()


@pytest.mark.parametrize("mode", [None, "ROUND_HALF_EVEN", decimal.ROUND_HALF_UP, 0])
def test_quantize_requires_a_rounding_member(mode: object) -> None:
    with pytest.raises(DomainValidationError) as info:
        usd("1.234").quantize(rounding=mode)  # type: ignore[arg-type]
    assert reason(info) == "invalid_rounding"
    with pytest.raises(TypeError):
        usd("1.234").quantize()  # type: ignore[call-arg]


@pytest.mark.parametrize("places", [-1, 19, True, 2.0, "2"])
def test_quantize_rejects_bad_places(places: object) -> None:
    with pytest.raises(DomainValidationError) as info:
        usd("1.234").quantize(rounding=Rounding.HALF_EVEN, places=places)  # type: ignore[arg-type]
    assert reason(info) == "invalid_places"


def test_quantize_that_would_exceed_34_digits_raises() -> None:
    with pytest.raises(DomainValidationError) as info:
        usd("1E+33").quantize(rounding=Rounding.HALF_EVEN)  # 36 digits at 2 places
    assert reason(info) == "too_many_digits"
    with pytest.raises(DomainValidationError) as info:
        rate().convert(usd("1E+30"), rounding=Rounding.HALF_EVEN, places=18)
    assert reason(info) == "too_many_digits"


def test_scaled_rounds_the_exact_product_once() -> None:
    # 1/3 of 100.00 at 2 places.
    third = Decimal("0.3333333333333333333333333333333333")
    assert str(usd("100.00").scaled(third, rounding=Rounding.HALF_EVEN).amount) == "33.33"
    # Exact product 1.49925 → 1.50 (half-even and half-up agree; down gives 1.49).
    assert str(usd("19.99").scaled("0.075", rounding=Rounding.HALF_EVEN).amount) == "1.50"
    assert str(usd("19.99").scaled("0.075", rounding=Rounding.DOWN).amount) == "1.49"
    # Double rounding would give 0.13 (0.1249996 → 0.125 → 0.13); a single rounding gives 0.12.
    assert str(usd("0.1249996").scaled(1, rounding=Rounding.HALF_UP).amount) == "0.12"
    # 10^30 x 0.333...3 (34 threes) = 333...3.3333 (64 digits), exact before rounding.
    big = "1" + "0" * 30
    assert str(usd(big).scaled(third, rounding=Rounding.HALF_EVEN, places=0).amount) == (
        "333333333333333333333333333333"
    )
    with pytest.raises(DomainValidationError) as info:
        usd("1").scaled(1.5, rounding=Rounding.HALF_EVEN)  # type: ignore[arg-type]
    assert reason(info) == "float_rejected"
    with pytest.raises(DomainValidationError):
        usd("1").scaled(2, rounding="HALF_EVEN")  # type: ignore[arg-type]
    with pytest.raises(DomainValidationError):
        usd("1").scaled(2, rounding=Rounding.HALF_EVEN, places=-1)


# --------------------------------------------------------------------------- FX


def rate(value: Decimal | int | str = "83.2145", **kwargs: object) -> FxRate:
    fields: dict[str, object] = {
        "base": USD,
        "quote": INR,
        "rate": value,
        "source": "test-feed",
        "as_of": AS_OF,
    }
    fields.update(kwargs)
    return FxRate(**fields)  # type: ignore[arg-type]


def test_fx_rate_construction() -> None:
    fx = rate()
    assert fx.rate == Decimal("83.2145")
    assert isinstance(fx.rate, Decimal)
    assert rate(83).rate == Decimal(83)
    assert rate(Decimal("0.012")).rate == Decimal("0.012")
    ist = timezone(timedelta(hours=5, minutes=30))
    assert rate(as_of=datetime(2026, 12, 18, 16, 0, tzinfo=ist)).as_of == AS_OF
    with pytest.raises(AttributeError):
        fx.rate = Decimal(1)  # type: ignore[misc]


@pytest.mark.parametrize(
    ("kwargs", "path", "why"),
    [
        ({"value": 83.2145}, "fx_rate.rate", "float_rejected"),
        ({"value": "0"}, "fx_rate.rate", "non_positive_rate"),
        ({"value": "-1"}, "fx_rate.rate", "non_positive_rate"),
        ({"value": Decimal("NaN")}, "fx_rate.rate", "non_finite"),
        ({"value": True}, "fx_rate.rate", "bool_rejected"),
        ({"quote": USD}, "fx_rate.quote", "same_currency"),
        ({"quote": Currency("USD", CurrencyKind.ISO4217, 4)}, "fx_rate.quote", "same_currency"),
        ({"base": "USD"}, "fx_rate.base", "not_currency"),
        ({"quote": None}, "fx_rate.base", "not_currency"),
        ({"source": ""}, "fx_rate.source", "invalid_source"),
        ({"source": " feed"}, "fx_rate.source", "invalid_source"),
        ({"source": "a\nb"}, "fx_rate.source", "invalid_source"),
        ({"source": "x" * 129}, "fx_rate.source", "invalid_source"),
        ({"source": 3}, "fx_rate.source", "invalid_source"),
        ({"as_of": datetime(2026, 12, 18)}, "fx_rate.as_of", None),  # noqa: DTZ001 - naive on purpose
        ({"as_of": "2026-12-18"}, "fx_rate.as_of", "invalid_as_of"),
    ],
)
def test_invalid_fx_rate(kwargs: dict[str, object], path: str, why: str | None) -> None:
    value = kwargs.pop("value", "83.2145")
    with pytest.raises(DomainValidationError) as info:
        rate(value, **kwargs)  # type: ignore[arg-type]
    assert info.value.field_path == path
    if why is not None:
        assert reason(info) == why


def test_convert_by_hand() -> None:
    fx = rate()
    # bc: 1234.56 * 83.2145 = 102733.293120 → 102733.29 (2 places).
    converted = fx.convert(usd("1234.56"), rounding=Rounding.HALF_EVEN)
    assert str(converted.amount) == "102733.29"
    assert converted.currency is INR
    assert str(fx.convert(usd("1234.56"), rounding=Rounding.UP).amount) == "102733.30"
    assert (
        str(fx.convert(usd("1234.56"), rounding=Rounding.HALF_EVEN, places=6).amount)
        == "102733.293120"
    )
    # bc: 0.01 * 83.2145 = 0.832145
    assert str(fx.convert(usd("0.01"), rounding=Rounding.HALF_EVEN, places=5).amount) == "0.83214"
    assert str(fx.convert(usd("0.01"), rounding=Rounding.HALF_UP, places=5).amount) == "0.83215"


def test_convert_only_from_the_base_currency() -> None:
    fx = rate()
    with pytest.raises(CurrencyMismatchError):
        fx.convert(Money("1", INR), rounding=Rounding.HALF_EVEN)
    with pytest.raises(DomainValidationError) as info:
        fx.convert(Decimal(1), rounding=Rounding.HALF_EVEN)  # type: ignore[arg-type]
    assert reason(info) == "not_money"
    with pytest.raises(DomainValidationError) as info:
        fx.convert(usd("1"), rounding=None)  # type: ignore[arg-type]
    assert reason(info) == "invalid_rounding"
    with pytest.raises(DomainValidationError) as info:
        fx.convert(usd("1"), rounding=Rounding.HALF_EVEN, places=40)
    assert reason(info) == "invalid_places"


def test_invert_by_hand() -> None:
    # bc (scale 40): 1 / 83.2145 = 0.0120171364365585324672983674720150935233...
    inverse = rate().invert(rounding=Rounding.HALF_EVEN)
    assert (inverse.base, inverse.quote) == (INR, USD)
    assert str(inverse.rate) == "0.01201713643655853246729836747201509"
    assert str(rate().invert(rounding=Rounding.UP).rate) == "0.01201713643655853246729836747201510"
    assert (inverse.source, inverse.as_of) == ("test-feed", AS_OF)
    assert str(rate("0.5").invert(rounding=Rounding.HALF_EVEN).rate) == "2"
    with pytest.raises(DomainValidationError) as info:
        rate().invert(rounding="HALF_EVEN")  # type: ignore[arg-type]
    assert reason(info) == "invalid_rounding"


def test_conversion_round_trip_with_explicit_rounding() -> None:
    fx = rate()
    back = fx.invert(rounding=Rounding.HALF_EVEN)
    for text in ("0.01", "1.00", "1234.56", "999999999.99"):
        inr = fx.convert(usd(text), rounding=Rounding.HALF_EVEN, places=18)
        assert back.convert(inr, rounding=Rounding.HALF_EVEN) == usd(text), text


# --------------------------------------------------------------------------- serialization


def registry() -> SchemaRegistry:
    reg = SchemaRegistry()
    register_money_types(reg)
    return reg


def test_serialization_round_trip() -> None:
    reg = registry()
    for schema, value in (
        ("qeq.core.money", usd("1.10")),
        ("qeq.core.money", Money("-0.00000001", QEQT)),
        ("qeq.core.currency", QEQT),
        ("qeq.core.fx_rate", rate()),
    ):
        data = reg.encode(schema, 1, value).to_bytes()
        decoded = reg.decode(data)
        assert decoded == value
        assert reg.encode(schema, 1, decoded).to_bytes() == data
    exact = reg.decode(reg.encode("qeq.core.money", 1, usd("1.10")).to_bytes())
    assert isinstance(exact, Money)
    assert str(exact.amount) == "1.10"


def test_encoders_reject_other_types() -> None:
    reg = registry()
    for schema in ("qeq.core.money", "qeq.core.currency", "qeq.core.fx_rate"):
        with pytest.raises(DomainValidationError) as info:
            reg.encode(schema, 1, object())
        assert reason(info) == "wrong_type"


@pytest.mark.parametrize(
    "data",
    [
        b'{"data":{"amount":"1.10"},"schema":"qeq.core.money","schema_version":1}',
        b'{"data":{"amount":"NaN","currency":{"code":"USD","kind":"iso4217","precision":2}},"schema":"qeq.core.money","schema_version":1}',
        b'{"data":{"amount":"1.10","currency":{"code":"USD","kind":"fiat","precision":2}},"schema":"qeq.core.money","schema_version":1}',
        b'{"data":{"amount":"1.10","currency":{"code":"usd","kind":"iso4217","precision":2}},"schema":"qeq.core.money","schema_version":1}',
        b'{"data":{"amount":1,"currency":{"code":"USD","kind":"iso4217","precision":2}},"schema":"qeq.core.money","schema_version":1}',
    ],
)
def test_decoding_rejects_invalid_data(data: bytes) -> None:
    with pytest.raises(DomainValidationError):
        registry().decode(data)


# --------------------------------------------------------------------------- golden cases

CASES = load_cases("money")


def _build(inputs: dict[str, object]) -> tuple[str, object]:
    kind = inputs["type"]
    if kind == "currency":
        return "qeq.core.currency", builtin_currency(str(inputs["code"]))
    if kind == "money":
        return "qeq.core.money", Money(
            str(inputs["amount"]), builtin_currency(str(inputs["currency"]))
        )
    fx = FxRate(
        builtin_currency(str(inputs["base"])),
        builtin_currency(str(inputs["quote"])),
        Decimal(str(inputs["rate"])),
        str(inputs["source"]),
        datetime.fromisoformat(str(inputs["as_of"])),
    )
    if kind == "fx_rate":
        return "qeq.core.fx_rate", fx
    assert kind == "convert", kind
    money = Money(str(inputs["amount"]), fx.base)
    return "qeq.core.money", fx.convert(money, rounding=Rounding(str(inputs["rounding"])))


@pytest.mark.parametrize("case", CASES, ids=[case.id for case in CASES])
def test_golden_case(case: GoldenCase) -> None:
    schema, value = _build(dict(case.inputs))
    produced = registry().encode(schema, 1, value).to_bytes()
    expected = case.expected["canonical_utf8"]
    assert isinstance(expected, str)
    assert produced == expected.encode("utf-8")
    assert hashlib.sha256(produced).hexdigest() == case.expected["sha256"]
    assert registry().decode(produced) == value
    assert parse_canonical(produced).path == "value"


def test_golden_cases_cover_the_money_types() -> None:
    kinds = {case.inputs["type"] for case in CASES}
    assert kinds == {"currency", "money", "fx_rate", "convert"}
