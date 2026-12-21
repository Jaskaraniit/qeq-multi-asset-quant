"""Currencies, exact money and FX rates (P1-I08; ADR-0008, decision P1-D04).

Decimal policy (P1-D04, decided under the owner's delegation; ADR-0020):

* **No binary floating point.** Amounts are :class:`~decimal.Decimal`. ``float``,
  ``bool``, NaN, infinities and non-numeric text are rejected, never converted.
* **Calculation is exact or it fails.** Every operation runs with an explicit
  :class:`~decimal.Context` passed as an argument (the global and thread-local
  contexts are never read or changed). :func:`decimal_context` has 34 significant
  digits (the coefficient size of IEEE 754 decimal128) and traps *every* signal that
  would lose information: ``Inexact``, ``Rounded``, ``InvalidOperation``,
  ``DivisionByZero``, ``Overflow``, ``Underflow``, ``Subnormal``, ``Clamped`` and
  ``FloatOperation``. Addition, subtraction, negation and multiplication of money
  therefore either give the exact mathematical result or raise
  :class:`~qeq.core.errors.DomainValidationError`; nothing is rounded silently.
  ``ROUND_HALF_EVEN`` is the context's declared mode, but with ``Inexact`` and
  ``Rounded`` trapped it is never applied.
* **Rounding is one explicit step.** Only :meth:`Money.quantize`,
  :meth:`Money.scaled`, :meth:`FxRate.convert` and :meth:`FxRate.invert` round, and
  each takes a required :class:`Rounding` with no default. Each rounds exactly once:
  the exact intermediate (a product of two values of at most 34 digits has at most 68,
  computed exactly) is rounded directly to the result, so there is no double rounding.
* **Calculation precision, quantization and display are separate.** A ``Money`` may
  carry more decimal places than its currency's minor unit while a calculation is in
  progress (:meth:`Money.is_quantized` says whether it does). Quantizing to the minor
  unit is the explicit final step. Display is ``str()``: the stored digits, exponent
  kept, never rounded.
* **Signed zero** is normalised to positive zero, so ``-0.00`` and ``0.00`` encode and
  hash alike. Other exponents are kept: ``1.10`` and ``1.1`` are equal values with
  different canonical encodings (P1-D24).

Money of different currencies never mixes: arithmetic and ordering raise
:class:`~qeq.core.errors.CurrencyMismatchError`; ``==`` returns ``False``. The only
conversion path is :meth:`FxRate.convert`.
"""

from __future__ import annotations

import decimal
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Context, Decimal
from enum import StrEnum
from typing import Final, Self, cast

from qeq.core.errors import CurrencyMismatchError, DomainValidationError
from qeq.core.serialization import Reader, SchemaRegistry
from qeq.core.time import utc_instant

__all__ = [
    "INR",
    "MAX_DIGITS",
    "MAX_PLACES",
    "QEQT",
    "USD",
    "Currency",
    "CurrencyKind",
    "FxRate",
    "Money",
    "Rounding",
    "builtin_currency",
    "decimal_context",
    "register_money_types",
]

MAX_DIGITS: Final = 34
"""Most significant digits of any stored amount or rate (IEEE 754 decimal128)."""

MAX_PLACES: Final = 18
"""Most decimal places of a currency's minor unit or of an explicit quantization."""

_EMAX: Final = 999_999
_TEXT: Final = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?", re.ASCII)
_ISO_CODE: Final = re.compile(r"[A-Z]{3}", re.ASCII)
_DIGITAL_CODE: Final = re.compile(r"[A-Z][A-Z0-9]{1,9}", re.ASCII)
_TRAPS: Final = (
    decimal.Inexact,
    decimal.Rounded,
    decimal.InvalidOperation,
    decimal.DivisionByZero,
    decimal.Overflow,
    decimal.Underflow,
    decimal.Subnormal,
    decimal.Clamped,
    decimal.FloatOperation,
)


def _fail(path: str, message: str, reason: str) -> DomainValidationError:
    return DomainValidationError(path, message, details={"reason": reason})


class Rounding(StrEnum):
    """The eight rounding modes of the :mod:`decimal` module. There is no default."""

    HALF_EVEN = decimal.ROUND_HALF_EVEN
    HALF_UP = decimal.ROUND_HALF_UP
    HALF_DOWN = decimal.ROUND_HALF_DOWN
    UP = decimal.ROUND_UP
    DOWN = decimal.ROUND_DOWN
    CEILING = decimal.ROUND_CEILING
    FLOOR = decimal.ROUND_FLOOR
    ZERO_FIVE_UP = decimal.ROUND_05UP


def _context(
    precision: int, rounding: str, traps: tuple[type[decimal.DecimalException], ...]
) -> Context:
    return Context(
        prec=precision,
        rounding=rounding,
        Emin=-_EMAX,
        Emax=_EMAX,
        capitals=1,
        clamp=0,
        flags=[],
        traps=list(traps),
    )


def decimal_context() -> Context:
    """A new exact calculation context: 34 digits, every lossy signal trapped (P1-D04)."""
    return _context(MAX_DIGITS, decimal.ROUND_HALF_EVEN, _TRAPS)


def _wide_context() -> Context:
    # A product of two coefficients of at most 34 digits has at most 68 digits, so
    # this context computes such products exactly; the traps make sure of it.
    return _context(2 * MAX_DIGITS, decimal.ROUND_HALF_EVEN, _TRAPS)


def _rounding_context(precision: int, rounding: Rounding) -> Context:
    lossless = tuple(t for t in _TRAPS if t not in (decimal.Inexact, decimal.Rounded))
    return _context(precision, str(rounding), lossless)


def _reason(error: decimal.DecimalException) -> tuple[str, str]:
    if isinstance(
        error, decimal.Overflow | decimal.Underflow | decimal.Subnormal | decimal.Clamped
    ):
        return "exponent_out_of_range", f"the exponent is outside -{_EMAX}..{_EMAX}"
    if isinstance(error, decimal.Inexact | decimal.Rounded):
        return (
            "inexact",
            f"the exact result needs more than {MAX_DIGITS} significant digits; "
            "round explicitly (quantize, scaled or convert with a rounding mode)",
        )
    # With finite operands, InvalidOperation arises only when a quantized result
    # would need more coefficient digits than the context allows.
    return "too_many_digits", f"the result needs more than {MAX_DIGITS} significant digits"


def _guard(path: str, operation: Callable[..., Decimal], *args: object) -> Decimal:
    """Call a :class:`Context` or ``Decimal`` method; turn decimal signals into errors."""
    try:
        return operation(*args)
    except decimal.DecimalException as error:
        reason, message = _reason(error)
        raise _fail(path, message, reason) from None


def _check_rounding(rounding: object, path: str) -> Rounding:
    if not isinstance(rounding, Rounding):
        raise _fail(path, "a rounding mode is a qeq.core.money.Rounding member", "invalid_rounding")
    return rounding


def _check_places(places: object, path: str) -> int:
    if type(places) is not int or not 0 <= places <= MAX_PLACES:
        raise _fail(path, f"places is an int from 0 to {MAX_PLACES}", "invalid_places")
    return places


def _to_decimal(value: object, path: str) -> Decimal:
    """Parse an amount or factor: ``int``, ``Decimal`` or decimal text, exactly."""
    if isinstance(value, bool):
        raise _fail(path, "a bool is not a number here", "bool_rejected")
    if isinstance(value, float):
        raise _fail(
            path, "floats are not accepted; use Decimal or a decimal string", "float_rejected"
        )
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, int):
        number = Decimal(value)
    elif isinstance(value, str):
        if not _TEXT.fullmatch(value):
            raise _fail(
                path, f"{value!r} is not decimal text such as '12.50'", "invalid_decimal_text"
            )
        number = Decimal(value)
    else:
        raise _fail(
            path, f"expected int, Decimal or str, not {type(value).__name__}", "not_decimal"
        )
    if not number.is_finite():
        raise _fail(path, "NaN and infinities are not amounts", "non_finite")
    if len(number.as_tuple().digits) > MAX_DIGITS:
        raise _fail(
            path, f"more than {MAX_DIGITS} significant digits are not stored", "too_many_digits"
        )
    return _normalise(number, path)


def _normalise(number: Decimal, path: str) -> Decimal:
    # Context.plus applies the exact context: more than 34 digits raises, and under
    # ROUND_HALF_EVEN a negative zero becomes a positive zero with the same exponent.
    return _guard(path, decimal_context().plus, number)


def _power_of_ten(exponent: int) -> Decimal:
    # Built from its digit tuple, so no arithmetic context is read.
    return Decimal((0, (1,), exponent))


def _round(number: Decimal, places: int, rounding: Rounding, path: str) -> Decimal:
    quantum = _power_of_ten(-places)
    rounded = _guard(
        path, number.quantize, quantum, str(rounding), _rounding_context(MAX_DIGITS, rounding)
    )
    return _normalise(rounded, path)


# --------------------------------------------------------------------------- currency


class CurrencyKind(StrEnum):
    """``iso4217`` (a three-letter ISO 4217 code) or ``digital`` (a digital asset)."""

    ISO4217 = "iso4217"
    DIGITAL = "digital"


@dataclass(frozen=True, slots=True)
class Currency:
    """A unit of account: its code, kind and minor-unit precision (decimal places).

    Two currencies are the same only if code, kind and precision all match.
    """

    code: str
    kind: CurrencyKind
    precision: int

    def __post_init__(self) -> None:
        if not isinstance(self.kind, CurrencyKind):
            raise _fail("currency.kind", "kind is a CurrencyKind member", "invalid_currency_kind")
        pattern = _ISO_CODE if self.kind is CurrencyKind.ISO4217 else _DIGITAL_CODE
        code: object = self.code
        if not isinstance(code, str) or not pattern.fullmatch(code):
            rule = (
                "three letters A-Z"
                if self.kind is CurrencyKind.ISO4217
                else "2-10 of A-Z, 0-9, starting with a letter"
            )
            raise _fail(
                "currency.code", f"a {self.kind.value} code is {rule}", "invalid_currency_code"
            )
        _check_places(self.precision, "currency.precision")

    @property
    def minor_unit(self) -> Decimal:
        """The smallest unit, ``10 ** -precision`` (``0.01`` for USD)."""
        return _power_of_ten(-self.precision)

    def __str__(self) -> str:
        return self.code


INR: Final = Currency("INR", CurrencyKind.ISO4217, 2)
USD: Final = Currency("USD", CurrencyKind.ISO4217, 2)
QEQT: Final = Currency("QEQT", CurrencyKind.DIGITAL, 8)
"""A synthetic digital asset for tests (eight decimal places); not a real asset."""

_BUILTIN: Final = {c.code: c for c in (INR, USD, QEQT)}


def builtin_currency(code: str) -> Currency:
    """The built-in currency with ``code``. Reference data extends the set in Phase 2."""
    try:
        return _BUILTIN[code]
    except (KeyError, TypeError):
        raise _fail(
            "currency.code", f"{code!r} is not a built-in currency", "unknown_currency"
        ) from None


# --------------------------------------------------------------------------- money


def _mismatch(operation: str, left: Currency, right: Currency) -> CurrencyMismatchError:
    return CurrencyMismatchError(
        f"cannot {operation} {left.code} and {right.code}; convert with an FxRate first",
        details={"left": left.code, "right": right.code},
    )


def _is_money(value: object) -> bool:
    # The operators are typed for Money so that mypy rejects mixing statically; this
    # run-time check covers untyped callers.
    return isinstance(value, Money)


class Money:
    """An exact amount in one currency. Immutable and hashable.

    ``Money(amount, currency)`` takes an ``int``, a ``Decimal`` or decimal text such as
    ``"12.50"``. Supported: ``+`` and ``-`` with money of the same currency, unary
    ``-``, ``abs()``, ``*`` by an ``int`` or ``Decimal`` factor (exact, or an error),
    and ordering within one currency. Not supported, by design: ``float()``, ``int()``,
    ``round()``, ``bool()``, division, ``sum()`` from ``0`` (use :meth:`total`), and any
    implicit currency conversion. There is deliberately no ``__radd__``: ``sum(items)``
    starts at the ``int`` 0, which would hide an empty list and a missing currency, so
    it raises ``TypeError`` (and mypy rejects it).
    """

    __slots__ = ("_amount", "_currency")
    __match_args__ = ("amount", "currency")

    _amount: Decimal
    _currency: Currency

    def __init__(self, amount: Decimal | int | str, currency: Currency) -> None:
        if not isinstance(currency, Currency):
            raise _fail("money.currency", "currency is a Currency", "not_currency")
        object.__setattr__(self, "_amount", _to_decimal(amount, "money.amount"))
        object.__setattr__(self, "_currency", currency)

    @classmethod
    def _exact(cls, amount: Decimal, currency: Currency) -> Self:
        money = object.__new__(cls)
        object.__setattr__(money, "_amount", _normalise(amount, "money.amount"))
        object.__setattr__(money, "_currency", currency)
        return money

    @classmethod
    def zero(cls, currency: Currency) -> Money:
        """Zero in ``currency``, at its minor unit (``0.00`` for USD)."""
        return cls(Decimal((0, (0,), -currency.precision)), currency)

    @classmethod
    def total(cls, items: Iterable[Money], *, currency: Currency) -> Money:
        """The exact sum of ``items``, all in ``currency``, starting from :meth:`zero`.

        No items give ``zero(currency)``. An item in another currency raises
        :class:`~qeq.core.errors.CurrencyMismatchError`.
        """
        result = cls.zero(currency)
        for index, item in enumerate(items):
            if not isinstance(item, Money):
                raise _fail(f"items[{index}]", "every item is Money", "not_money")
            result = result + item
        return result

    @property
    def amount(self) -> Decimal:
        return self._amount

    @property
    def currency(self) -> Currency:
        return self._currency

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError(f"Money is immutable; cannot set {name!r}")

    def __delattr__(self, name: str) -> None:
        raise AttributeError(f"Money is immutable; cannot delete {name!r}")

    def __reduce__(self) -> tuple[object, tuple[Decimal, Currency]]:
        return (Money, (self._amount, self._currency))

    # ------------------------------------------------------------------ comparison

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Money):
            return NotImplemented
        # Different currencies are simply not equal (documented; never raises).
        return self._currency == other._currency and self._amount == other._amount

    def __hash__(self) -> int:
        return hash((self._currency, self._amount))

    def _same(self, other: Money, operation: str) -> None:
        if self._currency != other._currency:
            raise _mismatch(operation, self._currency, other._currency)

    def __lt__(self, other: Money) -> bool:
        if not _is_money(other):
            return NotImplemented
        self._same(other, "compare")
        return self._amount < other._amount

    def __le__(self, other: Money) -> bool:
        if not _is_money(other):
            return NotImplemented
        self._same(other, "compare")
        return self._amount <= other._amount

    def __gt__(self, other: Money) -> bool:
        if not _is_money(other):
            return NotImplemented
        self._same(other, "compare")
        return self._amount > other._amount

    def __ge__(self, other: Money) -> bool:
        if not _is_money(other):
            return NotImplemented
        self._same(other, "compare")
        return self._amount >= other._amount

    # ------------------------------------------------------------------ arithmetic

    def __add__(self, other: Money) -> Money:
        if not _is_money(other):
            return NotImplemented
        self._same(other, "add")
        return Money._exact(
            _guard("money.amount", decimal_context().add, self._amount, other._amount),
            self._currency,
        )

    def __sub__(self, other: Money) -> Money:
        if not _is_money(other):
            return NotImplemented
        self._same(other, "subtract")
        return Money._exact(
            _guard("money.amount", decimal_context().subtract, self._amount, other._amount),
            self._currency,
        )

    def __neg__(self) -> Money:
        return Money._exact(
            _guard("money.amount", decimal_context().minus, self._amount), self._currency
        )

    def __pos__(self) -> Money:
        return self

    def __abs__(self) -> Money:
        return Money._exact(
            _guard("money.amount", decimal_context().abs, self._amount), self._currency
        )

    def __mul__(self, factor: int | Decimal) -> Money:
        candidate: object = factor
        if isinstance(candidate, bool) or not isinstance(candidate, int | Decimal):
            return NotImplemented
        number = _to_decimal(factor, "factor")
        return Money._exact(
            _guard("money.amount", decimal_context().multiply, self._amount, number), self._currency
        )

    def __rmul__(self, factor: int | Decimal) -> Money:
        return self.__mul__(factor)

    def __bool__(self) -> bool:
        raise TypeError("Money has no truth value; use is_zero()")

    # ------------------------------------------------------------------ rounding

    def is_zero(self) -> bool:
        return self._amount.is_zero()

    def is_quantized(self) -> bool:
        """``True`` when the amount has no more places than the currency's minor unit."""
        # The amount is finite by construction, so the exponent is an int.
        exponent = cast(int, self._amount.as_tuple().exponent)
        return -exponent <= self._currency.precision

    def quantize(self, *, rounding: Rounding, places: int | None = None) -> Money:
        """Round once to ``places`` decimals (default: the currency's minor unit).

        The rounding mode is required; there is no default (P1-D04).
        """
        mode = _check_rounding(rounding, "rounding")
        digits = self._currency.precision if places is None else _check_places(places, "places")
        return Money._exact(_round(self._amount, digits, mode, "money.amount"), self._currency)

    def scaled(
        self, factor: Decimal | int | str, *, rounding: Rounding, places: int | None = None
    ) -> Money:
        """``self * factor`` computed exactly, then rounded once to ``places``.

        Use this when the exact product needs more than 34 digits (for example a share
        of a fee); ``*`` raises in that case rather than round.
        """
        mode = _check_rounding(rounding, "rounding")
        digits = self._currency.precision if places is None else _check_places(places, "places")
        number = _to_decimal(factor, "factor")
        product = _guard("money.amount", _wide_context().multiply, self._amount, number)
        return Money._exact(_round(product, digits, mode, "money.amount"), self._currency)

    # ------------------------------------------------------------------ display

    def __repr__(self) -> str:
        return f"Money('{self._amount}', {self._currency.code})"

    def __str__(self) -> str:
        return f"{self._amount} {self._currency.code}"


# --------------------------------------------------------------------------- FX


@dataclass(frozen=True, slots=True)
class FxRate:
    """``1 base = rate quote``, observed from ``source`` at ``as_of`` (UTC).

    :meth:`convert` is the only way to turn money in one currency into another;
    the opposite direction needs an explicit :meth:`invert`.
    """

    base: Currency
    quote: Currency
    rate: Decimal
    """Accepted as Decimal, int or decimal text; stored as an exact Decimal."""
    source: str
    as_of: datetime

    def __post_init__(self) -> None:
        base: object = self.base
        quote: object = self.quote
        if not isinstance(base, Currency) or not isinstance(quote, Currency):
            raise _fail("fx_rate.base", "base and quote are Currency values", "not_currency")
        if self.base.code == self.quote.code:
            raise _fail("fx_rate.quote", "base and quote differ", "same_currency")
        # Decimal, int and decimal text are accepted; floats and everything else are not.
        rate = _to_decimal(self.rate, "fx_rate.rate")
        if rate <= 0:
            raise _fail("fx_rate.rate", "a rate is greater than zero", "non_positive_rate")
        object.__setattr__(self, "rate", rate)
        source: object = self.source
        if (
            not isinstance(source, str)
            or not 1 <= len(source) <= 128
            or source != source.strip()
            or not source.isprintable()
        ):
            raise _fail(
                "fx_rate.source",
                "a source is 1-128 printable characters without surrounding spaces",
                "invalid_source",
            )
        if not isinstance(self.as_of, datetime):
            raise _fail("fx_rate.as_of", "as_of is a timezone-aware datetime", "invalid_as_of")
        object.__setattr__(self, "as_of", utc_instant(self.as_of, field_path="fx_rate.as_of"))

    def convert(self, money: Money, *, rounding: Rounding, places: int | None = None) -> Money:
        """``money`` (in ``base``) times ``rate``, rounded once to ``places`` of ``quote``.

        ``places`` defaults to the quote currency's minor unit. The product is exact
        before the single rounding.
        """
        if not isinstance(money, Money):
            raise _fail("money", "convert takes Money", "not_money")
        if money.currency != self.base:
            raise _mismatch("convert", money.currency, self.base)
        mode = _check_rounding(rounding, "rounding")
        digits = self.quote.precision if places is None else _check_places(places, "places")
        product = _guard("money.amount", _wide_context().multiply, money.amount, self.rate)
        return Money._exact(_round(product, digits, mode, "money.amount"), self.quote)

    def invert(self, *, rounding: Rounding) -> FxRate:
        """The rate quote→base: ``1 / rate`` rounded once to 34 significant digits."""
        mode = _check_rounding(rounding, "rounding")
        inverse = _guard(
            "fx_rate.rate", _rounding_context(MAX_DIGITS, mode).divide, Decimal(1), self.rate
        )
        return FxRate(self.quote, self.base, inverse, self.source, self.as_of)


# --------------------------------------------------------------------------- serialization

CURRENCY_SCHEMA: Final = "qeq.core.currency"
MONEY_SCHEMA: Final = "qeq.core.money"
FX_RATE_SCHEMA: Final = "qeq.core.fx_rate"


def _currency_data(currency: Currency) -> dict[str, object]:
    return {"code": currency.code, "kind": currency.kind, "precision": currency.precision}


def _currency_from(reader: Reader) -> Currency:
    fields = reader.fields("code", "kind", "precision")
    return Currency(
        fields["code"].as_str(), fields["kind"].as_enum(CurrencyKind), fields["precision"].as_int()
    )


def _encode_currency(obj: object) -> dict[str, object]:
    if not isinstance(obj, Currency):
        raise _fail("value", "expected a Currency", "wrong_type")
    return _currency_data(obj)


def _encode_money(obj: object) -> dict[str, object]:
    if not isinstance(obj, Money):
        raise _fail("value", "expected Money", "wrong_type")
    return {"amount": obj.amount, "currency": _currency_data(obj.currency)}


def _decode_money(reader: Reader) -> Money:
    fields = reader.fields("amount", "currency")
    return Money(fields["amount"].as_decimal(), _currency_from(fields["currency"]))


def _encode_fx_rate(obj: object) -> dict[str, object]:
    if not isinstance(obj, FxRate):
        raise _fail("value", "expected an FxRate", "wrong_type")
    return {
        "as_of": obj.as_of,
        "base": _currency_data(obj.base),
        "quote": _currency_data(obj.quote),
        "rate": obj.rate,
        "source": obj.source,
    }


def _decode_fx_rate(reader: Reader) -> FxRate:
    fields = reader.fields("as_of", "base", "quote", "rate", "source")
    return FxRate(
        _currency_from(fields["base"]),
        _currency_from(fields["quote"]),
        fields["rate"].as_decimal(),
        fields["source"].as_str(),
        fields["as_of"].as_instant(),
    )


def register_money_types(registry: SchemaRegistry) -> None:
    """Register ``qeq.core.currency``, ``qeq.core.money`` and ``qeq.core.fx_rate`` (v1)."""
    registry.register(CURRENCY_SCHEMA, 1, _encode_currency, _currency_from)
    registry.register(MONEY_SCHEMA, 1, _encode_money, _decode_money)
    registry.register(FX_RATE_SCHEMA, 1, _encode_fx_rate, _decode_fx_rate)
