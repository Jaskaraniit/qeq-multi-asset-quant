# Golden test cases

Golden cases are hand-verified expected values that the tests compare against byte for byte. The format is owner decision P1-D10 (JSON), with the field rules of P1-D24 (clarification 13). `loader.py` reads and validates the files. `test_loader.py` tests the loader.

## Layout

```text
tests/golden/
├── README.md
├── loader.py                  # load_case(), load_cases(area)
├── test_loader.py
└── cases/
    ├── serialization/         # P1-I06: canonical encoding and hashes (S001-S010); S011 since P2-I01
    ├── money/                 # P1-I08: currencies, money, FX rates, conversion (M001-M008)
    ├── assets/                # P1-I10: synthetic contract specs (A001-A005); P1-I11: sizing and exposure (A006-A011)
    ├── calendar/              # P2-I04: sessions and their UTC times (C001-C002)
    └── hashes/                # P1-I14: canonical instance of every P1 schema (H001-H020); H021 onwards for Phase 2
```

One case is one UTF-8 JSON file, `cases/<area>/<id>.json`. The `id` must equal the file name and look like `S001-short-name`.

## Fields

| Field | Content |
|---|---|
| `id` | The file name without `.json` |
| `description` | What the case checks |
| `inputs` | An object; each area defines its content |
| `expected` | An object; each area defines its content |
| `tolerance_tier` | `exact`, the only tier in Phase 1 |
| `provenance` | Where the expected value came from. Never the output of the code under test |
| `status` | `proposed`, or `verified` |
| `verified_by`, `verified_on` | Required when `status` is `verified` (`verified_on` is `YYYY-MM-DD`); not allowed otherwise |

The loader rejects every other case: a missing or unknown field, empty provenance, duplicate JSON keys, a tolerance tier other than `exact`, an unknown status, an id that does not match the file name, invalid UTF-8, or an area with no cases.

## Status

A case is `proposed` until someone other than its implementer, or an independent method, confirms the expected value. It then becomes `verified`, with the verifier and the date (PHASE1_TEST_STRATEGY §5). Phase 1 acceptance (P1-I16) requires every Phase 1 case to be `verified`. Changing an expected value needs a reason in the commit and a reviewer's sign-off. Baselines are never updated silently.

## Area `serialization` (P1-I06)

`inputs.function` names the operation:
- `canonical_bytes` and `analytics_bytes` take `inputs.value`;
- `envelope` takes `inputs.schema`, `inputs.schema_version` and `inputs.data`.

Values are plain JSON, except for single-key objects that stand for types JSON cannot hold:

| Notation | Python value |
|---|---|
| `{"$decimal": "1.10"}` | `Decimal("1.10")` |
| `{"$instant": "2026-12-18T14:45:00+05:30"}` | `datetime.fromisoformat(...)`, which must be aware |
| `{"$date": "2026-12-18"}` | `date.fromisoformat(...)` |
| `{"$enum": "buy"}` | the member of the test enum with that value |
| `{"$float": "0.1"}` | `float("0.1")`, for the analytics path only |

`expected.canonical_utf8` holds the expected canonical text. Its UTF-8 bytes must equal the output exactly. `expected.sha256` holds the lowercase hex SHA-256 of those bytes; it is absent for analytics bytes, which are never hashed.

Every expected text was written by hand from the rules in ADR-0019. Every hash was computed from that hand-written text with GNU coreutils `sha256sum`, never with QEQ code. The tests run on Windows and Linux, so S001, S009 and S011 prove that the hashes are identical on both. S009 is the configuration envelope of version 1, kept as a record; S011 is version 2, which QEQ uses since P2-I01.

## Area `money` (P1-I08)

`inputs.type` names what is built:

| `type` | Inputs | Built value and schema |
|---|---|---|
| `currency` | `code` (built-in) | the built-in `Currency`; `qeq.core.currency` v1 |
| `money` | `amount` (text), `currency` (built-in code) | `Money(amount, currency)`; `qeq.core.money` v1 |
| `fx_rate` | `base`, `quote`, `rate` (text), `source`, `as_of` (ISO 8601 with offset) | `FxRate(...)`; `qeq.core.fx_rate` v1 |
| `convert` | the `fx_rate` inputs plus `amount` and `rounding` (a `decimal` rounding-mode name such as `ROUND_HALF_EVEN`) | `fx_rate.convert(Money(amount, base), rounding=...)`; `qeq.core.money` v1 |

`expected.canonical_utf8` and `expected.sha256` are as in the `serialization` area: the expected envelope text written by hand, and its SHA-256 from GNU coreutils `sha256sum`. The products in M007 and M008 were computed with GNU `bc`, never with QEQ code. The test also checks that each value decodes back to an equal value.

## Area `assets` (P1-I10)

`inputs.fixture` names a synthetic specification in `tests/fixtures/specs/synthetic_specs.py`: `equity`, `index_future`, `fx_pair`, `european_option` or `fractional_digital_asset`. `expected.canonical_utf8` is its `qeq.assets.contract_spec` v1 envelope.

The field values were typed in by hand. The bytes were produced from them by Python's standard `json` module (`sort_keys=True`, compact separators), an encoder independent of QEQ, and checked against the ADR-0019 rules. The SHA-256 comes from `hashlib` over those bytes. The readiness suite (`tests/unit/assets/test_multi_asset_readiness.py`) checks each case.

Cases A006–A011 (P1-I11) have `inputs.function` set to `quantity_for_exposure` or `exposure`, and take the synthetic equity specification with optional `overrides` (`lot_size`, `quote_currency`). `expected` holds the quantity and the exposure, with its currency, as text. They are the hand-computed worked examples of CONTRIBUTOR_GUIDE section 11.5, checked with GNU `bc`.

## Area `hashes` (P1-I14)

`inputs.schema` and `inputs.schema_version` name a schema. `expected.canonical_utf8` is the envelope of that schema's canonical instance (`qeq/schema_catalog.py`), and `expected.sha256` is its hash. The field values were typed in by hand. The bytes were produced by Python's standard `json` module, independent of QEQ, and the hashes by `hashlib`. The tests run on Windows and Linux, so equal results on both are the cross-platform hash check (AC-P1-08).
