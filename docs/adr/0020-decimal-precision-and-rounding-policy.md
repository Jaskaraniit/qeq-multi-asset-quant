# ADR-0020: Decimal precision and rounding policy for money

| Field | Value |
|---|---|
| Status | Proposed. Decision P1-D04 was **decided by the implementer under the owner's delegation** (2026-12-21); the owner has not reviewed it. This record stays Proposed until the owner decides P1-D11 (ADR status) and reviews the delegated decision |
| Date | 2026-12-21 |
| Deciders | Implementer, under the owner's delegation of 2026-12-21 |
| Related | ADR-0008 (refined by this record); `phase1/PHASE1_ARCHITECTURE_DECISIONS.md` sections 3.4 and 3.21; ADR-0019; `qeq/core/money.py` |

## Context

ADR-0008 says that money, quantities and prices use `Decimal` with "explicit rounding rules", but does not say what precision calculations use, when rounding happens or what happens when a result cannot be represented. Python's `decimal` module, left alone, makes four choices silently:
- it reads a mutable thread-local context, so precision and rounding depend on whatever code ran before;
- it rounds results to 28 digits without saying so;
- it mixes `Decimal` with `float` in comparisons;
- it keeps negative zero, so `-0.00` and `0.00` would hash differently (ADR-0019).

An accounting kernel must not depend on any of these. The owner asked for "a conservative, explicit and mathematically defensible policy", no binary floating point, no silent rounding, and a clear separation between calculation precision, final quantization and display.

## Decision

1. **Exact calculation.** Every operation passes an explicit `decimal.Context` as an argument. The thread-local context is never read or changed.
   - `qeq.core.money.decimal_context()` returns a new context with 34 significant digits (the IEEE 754 decimal128 coefficient), exponents from −999999 to 999999, and `ROUND_HALF_EVEN` as its declared mode.
   - It traps every signal that loses information or range: `Inexact`, `Rounded`, `InvalidOperation`, `DivisionByZero`, `Overflow`, `Underflow`, `Subnormal`, `Clamped` and `FloatOperation`.
   - Addition, subtraction, negation, absolute value and multiplication of money therefore give the **exact** result or raise `DomainValidationError` (reason `inexact` or `exponent_out_of_range`). Because `Inexact` and `Rounded` are trapped, the declared half-even mode is never applied silently.
2. **Rounding is one explicit step.**
   - Only four operations round: `Money.quantize`, `Money.scaled`, `FxRate.convert` and `FxRate.invert`.
   - Each takes a required `Rounding` (one of the eight `decimal` modes). There is no default mode, because brokers, exchanges and tax rules differ.
   - Each rounds exactly once:
     - a product of two values of at most 34 digits has at most 68 digits and is computed exactly in a 68-digit context;
     - that exact value is rounded straight to the requested number of places;
     - `invert` divides once, correctly rounded to 34 significant digits.

   So there is no double rounding.
   - A rounded result that would need more than 34 digits raises `too_many_digits`.
3. **Calculation precision, quantization and display are separate.**
   - **Calculation:** exact, up to 34 significant digits per stored value.
   - **Quantization:** an explicit call to a number of decimal places. It defaults to the currency's minor unit, but the rounding mode is never defaulted. A `Money` may carry more places than its minor unit while a calculation is in progress; `is_quantized()` says whether it does.
   - **Display:** `str()` of the stored digits, never rounded.
4. **Input.**
   - Accepted: `int`, `Decimal` and ASCII decimal text (`[+-]digits[.digits][e±digits]`).
   - Rejected: `float`, `bool`, NaN, infinities, other text (spaces, underscores, non-ASCII digits, `"NaN"`), more than 34 significant digits, and exponents out of range.
5. **Signed zero** is normalised to positive zero, keeping the exponent: `-0.00` becomes `0.00`. Other exponents are kept, so `1.10` and `1.1` are equal but encode differently (P1-D24).
6. **No coercion.** `Money` has no `__float__`, `__int__`, `__round__`, `__radd__` or division, and `bool(money)` raises.
   - `sum(items)` raises `TypeError`; `Money.total(items, currency=...)` is the explicit form.
   - Arithmetic and ordering across currencies raise `CurrencyMismatchError`; `==` across currencies is `False`.
   - Conversion goes only through `FxRate.convert`, base to quote; the opposite direction needs an explicit `invert`.

## Alternatives considered

- **Keep the recommendation as first written (PHASE1_ARCHITECTURE_DECISIONS section 3.4: traps on invalid operations only, half-even internal rounding).** Rejected. Additions of very different magnitudes, and long products, would then round silently to 34 digits. The owner's brief forbids silent rounding.
- **Python's default context (28 digits) or the thread-local context.** Rejected. It is mutable global state and rounds silently.
- **Integer minor units (cents as `int`).** Rejected for the kernel. It cannot carry the extra places that intermediate results and digital assets need, and it hides the unit in the type.
- **Unlimited precision (`MAX_PREC`) with no cap.** Rejected. Products would grow without bound, and the 34-digit coefficient keeps every stored value within one decimal128 coefficient.
- **A default rounding mode at the quantization boundary.** Rejected, as recommended in PHASE1_ARCHITECTURE_DECISIONS section 3.4.

## Consequences

- **Benefit.** Every accounting result is either mathematically exact or the result of one named rounding step, and so can be checked by hand. The tests compare against an independent oracle that uses `fractions.Fraction`.
- **Benefit.** Results do not depend on the thread or on earlier code, and are identical on Windows and Linux.
- **Cost.** Callers must say how to round. An exact product that needs more than 34 digits raises instead of rounding, and the caller uses `scaled` with a rounding mode.
- **Cost.** `sum()` cannot be used directly on money.
- **Not covered.** Quantities and prices (P1-I09) use the same contexts and round to decimal places only. Non-power-of-ten quanta, such as a 0.05 tick or a lot of 100, belong to the contract specification's tick and lot tables (P1-I10).
