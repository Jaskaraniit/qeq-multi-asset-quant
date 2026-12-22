# ADR-0019: Canonical JSON encoding and SHA-256 content hashing

| Field | Value |
|---|---|
| Status | Proposed. The decisions themselves were approved by the owner on 2026-12-20: P1-D08, with clarifications P1-D24 and P1-D25. Like ADR-0001 to ADR-0018, this record stays Proposed until the owner decides P1-D11 (ADR status) |
| Date | 2026-12-20 |
| Deciders | Owner (Jaskaran Singh) |
| Related | `phase1/PHASE1_ARCHITECTURE_DECISIONS.md` §3.8, §3.10, §3.19; `OPEN_DECISIONS.md` §2.1; ADR-0008; ADR-0018 |

## Context

Snapshot IDs, plan hashes (RV §6.1), audit chains, run manifests and the resolved-configuration hash all depend on the exact bytes a value encodes to. If those bytes depended on the platform, the Python version, dictionary order or float formatting, the same value could hash differently. And because each of these hashes depends on the bytes, changing the encoding later would change every one of them.

## Decision

`qeq.core.serialization` encodes values as canonical JSON:

- **Format.** UTF-8, with no insignificant whitespace.
- **Object keys.** ASCII identifiers (`[A-Za-z_][A-Za-z0-9_]*`), sorted by code point. Any other key is rejected.
- **Strings.** Written raw. Only `"`, `\` and U+0000–U+001F are escaped: `\b \t \n \f \r`, otherwise `\u00xx` in lowercase, as RFC 8785 does. Lone surrogates are rejected, and values are never Unicode-normalised.
- **Literals and integers.** `null`, `true` and `false`. An `int` is a JSON integer and a `bool` is never treated as an integer. Integers beyond Python's integer-to-text limit (4300 digits) are rejected.
- **Decimals.** A JSON string `str(value)`, keeping the exponent and the sign of zero: `"1.10"`, `"1.1"`, `"-0"` and `"0"` all differ. NaN and infinities are rejected.
- **Instants and dates.** An aware `datetime` is normalised to UTC (P1-D16) and written `YYYY-MM-DDTHH:MM:SS.ffffffZ`. A plain `date` is written `YYYY-MM-DD`. Both have four-digit years, formatted without `strftime`. Naive datetimes are rejected.
- **Enums.** Only enums with `str` values, written as that value.
- **Containers.** `list` and `tuple` become arrays and a `Mapping` becomes an object. Everything else is rejected, including `float`, `set` and `bytes`.
- **Floats.** Allowed only on the explicit analytics path, `analytics_bytes`: finite floats written with `repr`. Analytics bytes are never hashed in Phase 1.
- **Envelopes.** Persisted objects are wrapped in `{"schema": <dotted qualified name>, "schema_version": <int ≥ 1>, "data": {...}}`.
- **Hash.** `content_hash` is the lowercase hex SHA-256 of the canonical bytes. The scheme identifier is `qeq-canonical-json-v1`.
- **Decoding.** Decoding accepts only bytes that are already canonical. Values are read through typed accessors chosen by the caller, so no type is guessed.
- **Registry.** `SchemaRegistry` maps `(schema, version)` to an encoder and a decoder. There is no global registry and nothing registers at import.
- **Configuration hash.** The resolved-configuration hash is the content hash of the envelope `qeq.infra.config.QeqSettings`, version 1, with the non-secret values as `data` (P1-D19, P1-D25). P2-I01 changes it to version 2 (pull request #18, not yet approved). Anything that stores a configuration hash must also store the configuration schema version (`CONFIG_SCHEMA_VERSION`) next to it.

## Alternatives considered

- **Python's `json.dumps(sort_keys=True)`.** Rejected. It would accept floats and NaN, and would serialise `Decimal` only through a lossy conversion. It also leaves type handling implicit.
- **RFC 8785 (JCS) in full.** Not adopted as written, because its number rules (ECMAScript doubles) cannot represent exact decimals. Its string rules are adopted.
- **A binary format (CBOR, MessagePack).** Rejected. It would need a dependency, and the encoded form is harder to inspect and to hand-verify.

## Consequences

- **Benefit.** One value has one byte string and one hash on every platform. Golden hashes S001 and S009 are checked on Windows and Linux.
- **Benefit.** Exact decimals and UTC instants are preserved; nothing is converted silently.
- **Cost.** Changing any rule changes every hash. A change needs a new scheme identifier and a migration, as P1-D19 did for the interim configuration hash.
- **Cost.** Floats need the separate analytics path.
