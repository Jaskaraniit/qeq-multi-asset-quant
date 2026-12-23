# Negative typing tests

This folder holds code that must **not** type-check. Each file marks the lines where `mypy --strict` must report an error with `# expect[<error-code>]` (several codes: `# expect[arg-type, assignment]`).

`tools/check_negative_typing.py` runs mypy, with the project configuration, on each `*.py` file here. The check fails when:
- an expected error is missing, which means a confusion the types should prevent has become legal;
- mypy reports an error that is not marked, which means a mistake in the file itself;
- a file has no expectation at all.

It runs in the `typing_negative` nox session, on Windows and Linux CI, and is a mandatory gate from P1-I07 (PHASE1_ACCEPTANCE_CRITERIA §2.1). The main `types` session excludes this folder (`[tool.mypy] exclude`).

| File | Checks |
|---|---|
| `quantity_misuse.py` | `Price * Quantity` and other products with money, mixing quantities with money or floats, `sum()`, `float()`, quantizing without places, and calling `to_analytics_float` with a float or without a purpose (P1-I09) |
| `money_misuse.py` | `Money` cannot be built from a float, mixed with plain numbers, summed with `sum()`, multiplied by a float or by money, compared with a number, turned into a float, or quantized or converted without a rounding mode (AC-P1-10) |
| `adjusted_as_raw.py` | An adjusted panel cannot be passed as a raw one, and an adjustment without a method, or with its name as text, does not type-check (P2-I13) |
| `ids_type_confusion.py` | The ten identifier types of `qeq.core.ids`, a plain `UUID` and `ContentId` cannot be used for one another (AC-P1-09) |
