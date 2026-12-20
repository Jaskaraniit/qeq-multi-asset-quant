# ADR-0018: Kernel domain types as frozen, slotted dataclasses

| Field | Value |
|---|---|
| Status | Proposed. The decision itself, P1-D02, was approved by the owner on 2026-12-20. Like ADR-0001 to ADR-0017, this record stays Proposed until the owner decides P1-D11 (ADR status) |
| Date | 2026-12-20 |
| Deciders | Owner (Jaskaran Singh) |
| Related | `phase1/PHASE1_ARCHITECTURE_DECISIONS.md` §3.2 (P1-D02); `OPEN_DECISIONS.md` §2.1; REPOSITORY_STRUCTURE §5; ADR-0002 |

## Context

Phase 1 defines the domain kernel's value types: instants and session dates, exchange and calendar references, identifiers, money, quantities and instruments. They need one construction technique. The kernel must stay free of dependencies beyond the standard library and NumPy typing (REPOSITORY_STRUCTURE §5), and QEQ never substitutes a value silently.

## Decision

- Kernel value types are standard-library dataclasses declared `frozen=True, slots=True`.
- Each validates its fields explicitly when it is built (`__post_init__`, or a named constructor such as `SessionDate.from_iso`).
- Invalid input raises `qeq.core.errors.DomainValidationError`, which carries a field path and the stable code `DOMAIN_VALIDATION`. There are no result types and no partially built objects.
- No input is coerced. For example, a `bool` is not an `int`, a `datetime` is not a `date`, and the string `"1"` is not the number 1.
- Pydantic is used only at boundaries: configuration (P1-I04) and, from P8, API schemas.

P1-I05 is the first increment that applies this decision, in `SessionDate`, `ExchangeRef`, `CalendarRef`, `FixedClock` and `SystemClock`.

## Alternatives considered

- Pydantic models throughout. Rejected: coercion conflicts with the no-silent-substitution rule unless strict mode is configured everywhere, and the kernel would depend on a third-party package.
- attrs. Rejected: it adds a dependency without a capability the kernel needs.

## Consequences

+ Kernel types are immutable, hashable, small in memory, and depend on nothing.
+ Validation rules are plain code, easy to read and to test case by case.
− Each type writes its own validation. Shared helpers can be added to `qeq.core` when two types need the same rule.
