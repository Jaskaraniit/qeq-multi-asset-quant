# QEQ — Contributor Guide

| Field | Value |
|---|---|
| Status | Living document, extended by each Phase 1 increment; complete for Phase 1 (P1-I16). Covers P1-I03 to P1-I16 |
| Version | 0.16.0 (2026-12-22) — §2: data error codes (P2-I02); 0.15.0 (2026-12-22): §4 database keys, configuration schema version 2 (P2-I01). 0.14.0 (2026-12-21): §16 reproducibility and the evidence pack (P1-I16). 0.13.0: §15 persistence ports and the contract suite (P1-I15); error codes NOT_FOUND and CONFLICT. 0.12.0: §14 schema registry, versions and drift (P1-I14). 0.11.0: §13 order, execution and position records (P1-I13). 0.10.0: §12 market-data and corporate-action records (P1-I12). 0.9.0: §11.5 equity and ETF modules with hand-computed examples (P1-I11). 0.8.0: §11 contract specifications and instruments (P1-I10). 0.7.0: §6 rule FLOAT-BOUNDARY; §10 quantities, prices and the float boundary (P1-I09). 0.6.0: §9 money, currencies, FX and the Decimal policy (P1-I08). 0.5.0: §6 rules RANDOMNESS and UUID-GEN, negative typing; §8 identifiers and randomness (P1-I07). 0.4.1: §7.2 registry validation (P1-I06 review). 0.4.0: §4.5 canonical configuration hash; §7 canonical serialization and golden cases (P1-I06). 0.3.1: §6 WALL-CLOCK exemption narrowed to `SystemClock`'s own methods (P1-I05 review). 0.3.0: §5 time, clocks and calendar references; §6 static checks (P1-I05). 0.2.2: §4.6 C10 scope. 0.2.1: §4.2 encoding rule. 0.2.0: configuration and the `qeq` command (§4, P1-I04). 0.1.1: review corrections: JSON conversion of nested values (§2.2), free-text key rule (§3). 0.1.0: errors and logging (P1-I03) |
| Related | Root `README.md` (quick start and quality gates), [REPOSITORY_STRUCTURE.md](REPOSITORY_STRUCTURE.md), [SECURITY_AND_RELIABILITY.md](SECURITY_AND_RELIABILITY.md) |

## 1. Errors (`qeq.core.errors`)

### 1.1 The hierarchy

Every error QEQ raises derives from `QeqError`. An error has:

- `code`: a stable string for programmatic handling. It never changes once released. A new meaning gets a new class and a new code.
- `message`: a human-readable explanation.
- `details`: optional structured data. It must be plain JSON data (`None`, `bool`, `int`, finite `float`, `str`, `list`, `dict` with `str` keys). Anything else is rejected, never converted.

`DomainValidationError` also carries `field_path`, a dotted path to the offending field such as `legs[0].quantity`.

| Code | Class | Raised when |
|---|---|---|
| `CONFIGURATION` | `ConfigurationError` | Configuration is missing, malformed or inconsistent |
| `CONFLICT` | `ConflictError` | A write would overwrite or contradict a stored record (P1-I15) |
| `CURRENCY_MISMATCH` | `CurrencyMismatchError` | An operation combines amounts in different currencies (no implicit conversion) |
| `DOMAIN_VALIDATION` | `DomainValidationError` | A value object rejects its input; `field_path` names the field |
| `LOOK_AHEAD` | `LookAheadError` | Data from after the decision time is requested (raised from P2/P5 onwards) |
| `NOT_FOUND` | `NotFoundError` | A required record does not exist; a repository's `get` raises it (P1-I15) |
| `DATA` | `DataError` | Base of the data errors below (P2-I02) |
| `DATA_PROVIDER` | `ProviderError` | A provider's file or response is not what its declaration says |
| `DATA_VALIDATION` | `DataValidationError` | Data broke a blocking validation rule |
| `DATA_INTEGRITY` | `DataIntegrityError` | Stored data are missing, altered or contradict the catalog |
| `DATA_QUARANTINE` | `QuarantineError` | A whole batch was set aside; nothing of it was stored |
| `DATA_STORAGE` | `StorageError` | A data file could not be written, or its path is not allowed (P2-I06) |
| `NOT_SUPPORTED` | `NotSupportedError` | A feature, asset class or option is declared unsupported |
| `QEQ_ERROR` | `QeqError` | Base class; raise a subclass instead |

A test (`tests/unit/core/test_errors.py`) checks that this table matches the code, and that every code is unique. A subclass must declare its own upper-snake-case `code`. A duplicate or missing code fails at import time.

### 1.2 Raising and handling

```python
from qeq.core.errors import CurrencyMismatchError, DomainValidationError, QeqError

raise DomainValidationError("legs[0].quantity", "must be positive", details={"value": -5})

try:
    ...
except CurrencyMismatchError as error:  # handle one kind
    ...
except QeqError as error:  # or any QEQ error
    if error.code == "NOT_SUPPORTED":  # branch on the stable code, never on the message
        ...
    payload = error.to_dict()  # {"code": ..., "message": ..., "details": ...}
```

- **Rendering:**
  - `str(error)` is `[CODE] message`, or `[CODE] field_path: message` for validation errors.
  - `error.to_json()` is deterministic: sorted keys, no extra whitespace, ASCII only.
- **Copies:** `error.details` returns a copy, so the error cannot be changed after construction.
- **Rules:**
  - Engines raise.
  - Application services translate errors into user-facing results (SECURITY_AND_RELIABILITY §7).
  - There is no bare `except`, and errors are never swallowed.

### 1.3 Errors never carry secrets

Messages and details are redacted **when the error is constructed**, with the rules in §3. A secret passed to an error by mistake is therefore never stored in it.

## 2. Structured logging (`qeq.infra.logging`)

### 2.1 Configuration

Importing `qeq.infra.logging` does nothing. A process entry point calls `configure_logging()` once:

```python
from qeq.infra.logging import configure_logging

configure_logging(
    clock=clock,  # returns timezone-aware datetimes (required)
    level="INFO",  # DEBUG, INFO, WARNING, ERROR or CRITICAL
    secret_keys=["broker_ref"],  # extra key names to redact (case-insensitive)
    secret_values=[api_secret],  # known secret strings (>= 4 chars) removed anywhere
)
```

- **`clock` is required.** QEQ code does not read the wall clock outside the designated clock component (PHASE1_TEST_STRATEGY §3). P1-I05 adds `SystemClock` for production; tests pass a fixed clock. A naive datetime raises `ConfigurationError`.
- **One JSON handler.** All records go to one handler on the root logger, written to `sys.stderr` by default. Records from the standard-library `logging` module (QEQ or third-party code) pass through the same chain, so they are JSON, correlated and redacted too.
- **Calling again** replaces QEQ's handler; it never duplicates it, and other handlers are left alone.

### 2.2 Logging

```python
from qeq.infra.logging import get_logger

log = get_logger(__name__)
log.info("order.submitted", order_id="ord-17", quantity=10)  # explicit event name + fields
try:
    ...
except QeqError:
    log.exception("order.rejected")  # adds "exception" (traceback) and "error" (to_dict())
```

**Record fields:**
- Every record has `timestamp` (UTC, ISO 8601 with microseconds and `Z`), `level`, `logger`, `correlation_id` and `event`.
- Other fields follow, with keys sorted. The output is strict JSON: no `NaN` or `Infinity`.
- Every value, at any depth, is converted to plain JSON data **before** redaction. Redaction therefore always sees text, and the JSON renderer never falls back to `repr()`:

| Value | Logged as |
|---|---|
| `Decimal("12.50")` | `"12.50"` (exact) |
| Timezone-aware `datetime` | UTC ISO 8601 with `Z`, e.g. `"2026-12-20T09:30:00.123456Z"` |
| Naive `datetime`, `date`, `time` | `isoformat()` |
| `bytes` | UTF-8 text (invalid bytes replaced) |
| `float("nan")`, `float("inf")` | `"NaN"`, `"Infinity"`, `"-Infinity"` |
| Tuple; set | List; list sorted by each item's JSON text (deterministic) |
| Non-string mapping key | Its text (`7` → `"7"`) |
| `QeqError` | Its `to_dict()` |
| Any other exception or object | `str(value)`, then redacted |
| A container that contains itself | `"<cycle>"` at the point of repetition |

### 2.3 Correlation IDs

```python
from qeq.infra.logging import correlation_scope, current_correlation_id

with correlation_scope("run-2026-12-20-001"):
    log.info("backtest.started")  # correlation_id = "run-2026-12-20-001"
    with correlation_scope("ord-17"):
        log.info("order.submitted")  # "ord-17"
    log.info("backtest.finished")  # back to "run-2026-12-20-001"
log.info("idle")  # correlation_id = null
```

- **Storage.** The ID lives in a context variable, so it follows the code into nested calls and asyncio tasks.
- **Async.** Concurrent tasks each keep their own ID. A task created inside a scope inherits it, and changes made inside the task do not leak back.
- **Exceptions.** Leaving a scope restores the enclosing ID, also when an exception escapes.
- **Format.** The caller supplies the ID (a job, run or order ID): 1–128 characters of `[A-Za-z0-9._:-]`, starting with a letter or digit. This module never generates IDs; generation belongs to `IdGenerator` (P1-I07).

## 3. Secret-redaction rules

Errors (§1.3) and every log record (§2) apply the same rules. Over-redaction is accepted; a missed secret is not.

| Rule | Example input | Output |
|---|---|---|
| **Secret-like key.** Contains `password`, `passwd`, `passphrase`, `secret`, `token`, `apikey`/`api_key`, `access_key`, `private_key`, `credential` or `authorization` anywhere. Or has `pwd`, `auth`, `cookie`, `session`, `signature`, `otp` or `pin` as a whole word. Any case, snake/kebab/camel case | `{"DB_PASSWORD": "x"}`, `{"apiKey": "x"}`, `{"auth": "x"}` | `"[REDACTED]"` |
| Configured key (`secret_keys`) | `{"broker_ref": "BR-55"}` | `"[REDACTED]"` |
| Configured value (`secret_values`), anywhere in any text | `"key kite-7788-zz used"` | `"key [REDACTED] used"` |
| `key=value` / `key: value` in text, where the key matches the secret-like-key rule above (the same function decides, so the whole-word words `auth`, `session`, `otp`, `pin` count too) | `"login password=hunter2 user=bob"`, `"otp: 123456"` | `"login password=[REDACTED] user=bob"`, `"otp: [REDACTED]"` |
| Bearer, Basic or Token credentials | `"Authorization: Bearer abcdefghijkl"` | `"Authorization: Bearer [REDACTED]"` |
| Password in a URL | `"postgres://qeq:s3cret@db/qeq"` | `"postgres://qeq:[REDACTED]@db/qeq"` |
| PEM private-key blocks (from the `BEGIN … PRIVATE KEY` line to the matching `END` line); AWS (`AKIA…`), GitHub (`ghp_…`), `sk-…`, Slack (`xox…`) keys; JWTs | a PEM private-key block | `"[REDACTED]"` |
| Nested structures: every mapping, list, tuple and set, at any depth | `{"s": {"l": [{"token": "t"}]}}` | `{"s": {"l": [{"token": "[REDACTED]"}]}}` |
| Exceptions: the traceback text and a `QeqError`'s structured form | `RuntimeError("token=tk-1…")` | text redacted |

**Account numbers** keep only their last four characters. Spaces and hyphens are removed first. Values of four characters or fewer are masked completely, because otherwise they would be shown in full.

| Source | Example | Output |
|---|---|---|
| Account key: `account_number`, `account_no`, `acct_no`, `bank_account`, `iban`, `card_number`, `pan` | `{"account_number": "1234567890"}` | `"****7890"` |
| Short value under an account key | `{"account_number": "123"}` | `"****"` |
| Labelled number in text (`account`, `acct`, `a/c` + `no`/`number`) | `"posting to account no. 9988776655"` | `"posting to account no. ****6655"` |
| IBAN in text | `"GB82 WEST 1234 5698 7654 32"` | `"****5432"` |

Internal identifiers such as `account_id` are not account numbers and are not masked.

In text, a redacted value runs to the next space, comma, semicolon, `&`, quote or closing bracket, so trailing punctuation such as `)` can be redacted with it. This is over-redaction, never a partial secret. Ordinary words that merely contain a weak word (`author`, `authority`, `pinned`, `sessions`, `spin`, `option`) are not treated as secret keys.

**Limitation.** Pattern rules cannot recognise every secret. A secret with no recognisable key, label or format, and not configured in `secret_values`, is not detected. Pass loaded secrets to `configure_logging(secret_values=...)`: `qeq.infra.config.secret_values(settings)` returns them (§4.4). The process entry point does this once it configures logging, which needs the P1-I05 clock. Never put secrets in event names.

### 3.1 Sample log line

This call, with a clock fixed at 2026-12-20 09:30 UTC:

```python
with correlation_scope("run-2026-12-20-001"):
    log.info(
        "order.submitted",
        order_id="ord-17",
        account_number="12345678",
        api_key="demo-value-1",
        note="retry with password=hunter2",
    )
```

writes exactly this line (checked by `tests/unit/infra/test_logging.py`):

```json
{"account_number": "****5678", "api_key": "[REDACTED]", "correlation_id": "run-2026-12-20-001", "event": "order.submitted", "level": "info", "logger": "qeq.execution", "note": "retry with password=[REDACTED]", "order_id": "ord-17", "timestamp": "2026-12-20T09:30:00.000000Z"}
```

## 4. Configuration (`qeq.infra.config`)

### 4.1 Layers and precedence

```python
import os
from qeq.infra.config import resolved_config

resolved = resolved_config(environ=os.environ)  # file from QEQ_CONFIG_FILE, if set
resolved = resolved_config("deploy/qeq.toml", environ=os.environ)
resolved.settings.execution.live.enabled  # typed, immutable settings
resolved.config_hash, resolved.hash_scheme  # store them with CONFIG_SCHEMA_VERSION (§4.5)
```

Later layers override earlier ones, key by key:

1. Built-in defaults: the field defaults of `QeqSettings`, mirrored in `configs/defaults/qeq.toml`. A test keeps the two identical.
2. The TOML file, given as an argument or through `QEQ_CONFIG_FILE`. An argument wins over the variable; an empty variable means no file.
3. The environment: `QEQ_` + the dotted key in upper case, with `__` between levels. Names are case-insensitive.

`environ` is always passed explicitly. Only the process entry point (`qeq.bootstrap`) passes `os.environ`, so library code and tests never read the process environment by accident. Constructing `QeqSettings()` directly gives the defaults only.

### 4.2 Strictness

- **No coercion.** File values must have the right TOML type: `"true"` or `1` for a boolean is rejected. An environment value is text. A text field takes it verbatim; any other field reads it as a JSON literal (`true`, `42`, `["a"]`) and then validates it strictly, so `yes`, `"3"` (a string) or `3.5` for an integer are rejected.
- **Unknown keys are rejected**, in the file and in the environment. Any `QEQ_*` variable that is not a configuration key is an error, so a mistyped key cannot be silently ignored. Exceptions: `QEQ_CONFIG_FILE`, `QEQ_LIVE_TRADING` (EXEC §10 gate G2) and `QEQ_DATA_ROOT` (owner decision P1-D20). The owner's clarification of 2026-12-22 also permits the exact name `QEQ_TEST_DATABASE_URL`, for the test harness only. The loader steps over it without reading its value, so it cannot change a setting or the hash. Windows ignores case in variable names, so `$env:qeq_test_database_url` is the same variable there and is permitted. On Linux another spelling is another variable, and is rejected.
- **Errors.** Every problem raises `ConfigurationError`. Its details name the key, the variable or the file, and the kind of problem, never the value.
- **Encoding.** A configuration file must be UTF-8, as TOML requires, on every platform. Invalid bytes raise `ConfigurationError` reporting only the byte offset of the first invalid byte, never the file's content.

### 4.3 Keys

| Key | Type | Default | Sources | Notes |
|---|---|---|---|---|
| `execution.live.enabled` | bool | `false` | **File only** | EXEC §10 gate G1. Setting it from the environment is an error (owner decision P1-D18), so G1 (committed configuration) and G2 (`QEQ_LIVE_TRADING`) stay independent. Nothing reads it yet; live trading is P10 |
| `database.url` | secret | not set | Environment only | Login of the running application (P2-I01) |
| `database.migration_url` | secret | not set | Environment only | Login that runs migrations |
| `database.pool_size` | int, 1 to 50 | `5` | File, environment | Largest number of open connections; there is no overflow |
| `database.pool_timeout_seconds` | int, 1 to 600 | `10` | File, environment | Wait for a free connection, then an error |
| `database.connect_timeout_seconds` | int, 1 to 600 | `5` | File, environment | |
| `database.statement_timeout_ms` | int, 1 to 86400000 | `60000` | File, environment | Application sessions only; migrations have no statement timeout |

Later increments add keys. Every key follows §4.2.

### 4.4 Secrets

A field typed `SecretStr` is a secret:
- **Sources.** It can come only from the environment (from P9 also from the secret store). In a file it is refused, even when empty.
- **Exclusion.** It is left out of `public_values()`, the hash and `qeq config show`. Its `repr()` shows `**********`.
- **Logging.** `secret_values(settings)` returns the secrets that are set, for `configure_logging(secret_values=...)`.

The two database URLs are the first secret keys (P2-I01). The tests also exercise the rules with a test-only model.

### 4.5 Hash

`config_hash` is the canonical content hash (§7) of the configuration envelope `{"schema": "qeq.infra.config.QeqSettings", "schema_version": 2, "data": <non-secret values>}`. The scheme is `qeq-canonical-json-v1` (owner decisions P1-D19 and P1-D25). It replaced the interim P1-I04 scheme `qeq-config-json-v0` in P1-I06; `test_config_hash_uses_the_p1_i06_canonical_encoding` now passes without a marker.

The hash of the defaults is `aee6790c1bc590f6f6d1ab741fff10bdbb0358ce62b83435a7bfa6f98bc0519a` on every platform. This is golden case S011, computed from hand-written bytes with coreutils `sha256sum`. **S011 is `proposed`:** its meaning has not been reviewed or approved. P2-I01 added the `database` section, which changes the encoded form, so the schema version went from 1 to 2 (P1-D32). The version 1 value `a71206a3df7bcc557fe4116f0364383ca0767d1d8e2cdafdebd6b8a909358f96` stays as golden case S009. Hashes of the two versions cannot be compared.

**Storing a hash (owner requirement, 2026-12-22).** Anything that stores a configuration hash must also store the configuration schema version (`CONFIG_SCHEMA_VERSION`) next to it, together with the hash scheme. The hash alone does not show its version. Nothing stores configuration hashes yet, and `qeq config show` prints the hash and the scheme but not the version; neither has been changed.

**Compatibility of version 2.** Every version 1 file loads unchanged and gives the same `execution` values, with the default `database` values. Its hash becomes the version 2 hash. A version 1 hash can be computed again from the version 1 envelope (`qeq.core.serialization.envelope` with `schema_version` 1 and the version 1 data); `tests/unit/infra/test_config_versions.py` does so for both possible version 1 configurations, and also runs the original version 1 code, which stays in the history of `main` at commit `24f567c`. **There is no conversion:** neither a version 2 hash nor version 2 settings can be turned into a version 1 hash. QEQ of version 1 rejects a file or a variable with `database` keys. A hash recorded under the interim scheme cannot be compared with a canonical one.

### 4.6 The `qeq` command

`qeq` is installed with the package (console script, entry point `qeq.bootstrap:main`). `qeq.bootstrap` is the composition root: the only module that wires `qeq.infra` into `qeq.cli` (owner decision P1-D17). Contract C10 forbids the root package `qeq` and every package from importing it.

```powershell
uv run qeq --version                                   # qeq 0.0.1
uv run qeq config show                                 # defaults (+ $env:QEQ_CONFIG_FILE, + QEQ_* overrides)
uv run qeq config show --config configs\defaults\qeq.toml
```

`qeq config show` prints JSON with `config_file`, `config_hash`, `hash_scheme` and `values`; secrets are never included. Exit status is 0 on success and 2 on a usage or configuration error. A configuration error is printed on stderr as `error: [CODE] message`.

## 5. Time, clocks and calendar references (`qeq.core.time`, `qeq.core.calendar`)

### 5.1 Instants

Every instant in QEQ is a UTC `datetime`. Pass any timezone-aware `datetime` through `utc_instant`:

```python
from datetime import datetime
from zoneinfo import ZoneInfo
from qeq.core.time import utc_instant

utc_instant(datetime(2026, 12, 18, 9, 15, tzinfo=ZoneInfo("Asia/Kolkata")))
# datetime(2026, 12, 18, 3, 45, tzinfo=datetime.UTC)
```

- The instant never changes, only its representation (P1-D16). The result is a plain `datetime` whose `tzinfo` is `UTC`.
- A naive `datetime` raises `DomainValidationError`. So does any input finer than a microsecond, such as a `datetime` subclass with a non-zero `nanosecond`; nothing is rounded.
- A wall time inside a DST gap or overlap is accepted. Its instant follows PEP 495: `fold=0` is the first occurrence, `fold=1` the second (P1-D23). If the local time is uncertain, pass a UTC value instead.
- Time zones come from the pinned `tzdata` package (P1-D05). The DST tests load zones from that package, so Windows and Linux test the same database.

### 5.2 Session dates

`SessionDate` is an exchange-local trading date. Build it from a plain `date` (`SessionDate(date(2026, 12, 18))`) or an ISO string (`SessionDate.from_iso("2026-12-18")`). A `datetime` is rejected, so a session date can never be taken from a timestamp or a UTC date. Which session an instant belongs to is a calendar question, answered in P2. A `SessionDate` is not a `date`: it never equals one, and comparing the two raises `TypeError`.

### 5.3 Clocks

Code that needs the current time takes a `qeq.core.ports.Clock` and calls `clock.now()`. It never reads the wall clock itself, and nothing reads the time when a module is imported.

| Clock | Use |
|---|---|
| `SystemClock()` | Production. The only component allowed to read the wall clock (AC-P1-07) |
| `FixedClock(instant)` | Tests: always returns `instant` |
| `SteppingClock(start, step)` | Tests: returns `start`, `start + step`, … one step per call; `step` must be positive |

### 5.4 Exchange and calendar references

- `ExchangeRef("XNSE")`: an ISO 10383 MIC, exactly four uppercase ASCII letters or digits.
- `CalendarRef("xnse", 1)`: a calendar ID (a lowercase ASCII slug of 1–64 characters) and a version (an integer of at least 1) (P1-D22).
- `Calendar` is a port only (P1-D21): `ref`, `is_session`, `sessions`, `session_open` and `session_close`. Calendar data, schedules and providers arrive in P2.

## 6. Static checks (`tools/check_static.py`)

The `static` nox session is a mandatory gate on Windows and Linux from P1-I05 onwards.

- **Rules RANDOMNESS and UUID-GEN (P1-I07).** See §8.3 and §8.2.
- **Rule FLOAT-BOUNDARY (P1-I09).** See §10.3.
- **Rule WALL-CLOCK.** In `src/qeq`, only `qeq.core.time.SystemClock` may use `datetime.now`, `datetime.utcnow`, `datetime.today`, `date.today`, `time.time` or `time.time_ns`. The exemption covers only the bodies of methods defined directly in that top-level class. It does not cover the class body itself, a nested class, a nested function or lambda, or a method's decorators, default values or annotations, which run at import.
- **What the rule sees.** It reads the syntax tree, so it follows import aliases. It reports references as well as calls, for example `default_factory=time.time`. It also reports `getattr(datetime, "now")` with a literal name and `from time import *`.
- **What it cannot see.** An import made through `importlib`.
- **If the rule fails.** Inject a `Clock` instead of reading the time.
- **Tests.** `tests/static/test_wall_clock.py` checks that the real tree passes. It also adds a forbidden read to a copy of the tree, in ten different places and forms, and eight more in scopes nested inside `SystemClock`, and checks that each one is reported at its file and line.

## 7. Canonical serialization (`qeq.core.serialization`)

### 7.1 Encoding

`canonical_bytes(value)` returns the one canonical byte string of `value`, and `content_hash(value)` its lowercase hex SHA-256 (ADR-0019; owner decisions P1-D08 and P1-D24).

| Python value | Canonical JSON |
|---|---|
| `None`, `True`, `False` | `null`, `true`, `false` |
| `int` (never `bool`) | integer, e.g. `-42` |
| `str` | raw UTF-8 string; only `"`, `\` and U+0000–U+001F are escaped |
| `Decimal("1.10")` | `"1.10"`: exponent and sign of zero kept, so `"1.1"`, `"-0"` and `"0"` all differ |
| aware `datetime` | `"2026-12-18T09:15:00.000000Z"`: normalised to UTC |
| `date` | `"2026-12-18"` |
| `str`-valued `Enum` member | its value |
| `list`, `tuple` | array, order kept |
| `Mapping` with ASCII-identifier keys | object, keys sorted by code point |

Everything else raises `DomainValidationError` with the field path, for example `value.legs[0].price`. That includes `float`, NaN or infinite decimals, naive datetimes, `set`, `bytes`, keys such as `"a-b"`, and lone surrogates. Nothing is converted silently.

Floats belong to the analytics path only. `analytics_bytes(value)` also accepts finite floats, written with `repr`. Analytics bytes are never hashed. In domain data, use `Decimal`.

### 7.2 Envelopes and the registry

Persisted objects are wrapped in an envelope, and the envelope is what gets hashed:

```python
from qeq.core.serialization import Envelope, SchemaRegistry

Envelope("qeq.example.Trade", 1, {"price": Decimal("101.50")}).content_hash()

registry = SchemaRegistry()  # explicit; there is no global registry
registry.register("qeq.example.Trade", 1, encode_trade, decode_trade)
data = registry.encode("qeq.example.Trade", 1, trade).to_bytes()
trade_again = registry.decode(data)
```

A schema name is a dotted ASCII qualified name, and its version is an `int` of at least 1. Every registry operation (`register`, `is_registered`, `encode`, `decode`) rejects any other schema or version, including a `bool` version, which would otherwise equal `1`. Registering a `(schema, version)` twice is an error.

### 7.3 Decoding

`parse_canonical(data)` accepts only bytes that are already canonical. Whitespace, key order, number form or escapes that differ are rejected, and so are duplicate keys and floats. Values are read through a `Reader`, which never guesses a type:
- `as_str`, `as_int`, `as_bool`, `as_decimal`, `as_instant`, `as_date`, `as_enum(Type)`, `as_list`, `as_mapping`;
- `fields(*names)`, which requires exactly those keys.

### 7.4 Golden cases

Golden cases are JSON files under `tests/golden/cases/<area>/` (P1-D10). `tests/golden/README.md` describes the fields and `tests/golden/loader.py` validates them.

- **Expected values:** written by hand, never taken from the code under test, and hashes are computed with an independent tool.
- **Status:** a new case is `proposed`. It becomes `verified`, with `verified_by` and `verified_on`, only after someone other than its implementer, or an independent method, has confirmed it.

## 8. Identifiers and randomness (`qeq.core.ids`)

### 8.1 Typed identifiers

There are ten identifier types: `InstrumentId`, `ListingId`, `AccountId`, `PortfolioId`, `OrderId`, `ClientOrderId`, `ExecutionId`, `CorporateActionId`, `RunId` and `ExperimentId`. Each wraps exactly one RFC 9562 UUIDv7. They never mix:
- an `OrderId` is never equal to an `InstrumentId` holding the same UUID;
- `mypy --strict` rejects passing one where the other is required (`tests/typing/`);
- a constructor given another ID type, a string or a UUID of another version raises `DomainValidationError`.

```python
order_id = OrderId.new(id_generator)  # a new ID from the injected IdGenerator
same = OrderId.from_str(str(order_id))  # only the lowercase hyphenated UUIDv7 text
content = ContentId.of(value)  # SHA-256 of the canonical bytes (§7)
```

### 8.2 Generating IDs

Code that creates IDs takes a `qeq.core.ports.IdGenerator`, never `uuid.uuid4()` or another `uuid` function (static rule UUID-GEN). In production that is `Uuid7Generator(clock, SystemRandomSource())`:
- values are strictly increasing within a process, and thread-safe;
- when the clock goes backwards, the generator keeps its last timestamp and logs a warning (owner-delegated decision P1-D03).

Tests use `DeterministicIdGenerator(seed)`: the same seed gives the same sequence on every platform.

### 8.3 Randomness

Code that needs randomness takes a `qeq.core.ports.RandomSource` (`getrandbits(k)`). Only `SystemRandomSource` reads the operating system's CSPRNG. Rule RANDOMNESS forbids the `random` module, `numpy.random`, `secrets` and `os.urandom` everywhere else in `src/`. Tests use `SeededRandomSource(seed)`: SHA-256 in counter mode, deterministic and never for secrets.

### 8.4 Negative typing tests (`tests/typing/`)

A file in `tests/typing/` holds code that must not type-check, with `# expect[<mypy error code>]` on each line that must fail. `nox -s typing_negative` fails if an expected error disappears or an unmarked one appears. Use it whenever a type is meant to prevent a mix-up.

## 9. Money, currencies and FX (`qeq.core.money`)

The Decimal policy is decision P1-D04 (ADR-0020), decided under the owner's delegation.

### 9.1 Rules

- **Never use `float` for money.** Build `Money` from an `int`, a `Decimal` or decimal text: `Money("12.50", USD)`. Floats, `bool`, NaN and infinities are rejected.
- **Arithmetic is exact or it fails.** `+`, `-`, unary `-`, `abs()` and `*` by an `int` or `Decimal` never round. If the exact result needs more than 34 significant digits, they raise `DomainValidationError` (reason `inexact`).
- **Round explicitly, once.** Use `quantize(rounding=Rounding.HALF_EVEN)`, `scaled(factor, rounding=...)` or `FxRate.convert(money, rounding=...)`. The rounding mode has no default; choose the one your broker, exchange or tax rule uses. `places` defaults to the currency's minor unit.
- **Never touch the global decimal context.** Pass contexts explicitly; use `decimal_context()` if you need the exact calculation context.
- **One currency at a time.** Mixing currencies in arithmetic or ordering raises `CurrencyMismatchError`. Convert with `FxRate.convert` (base → quote), and use `FxRate.invert(rounding=...)` for the other direction.
- **Use `Money.total(items, currency=USD)` instead of `sum(items)`.** `sum` starts at the `int` 0 and is rejected at run time and by mypy.

### 9.2 Example

```python
from datetime import UTC, datetime
from decimal import Decimal

from qeq.core.money import INR, USD, FxRate, Money, Rounding

as_of = datetime(2026, 12, 18, 10, 30, tzinfo=UTC)

price = Money("19.99", USD)
tax = price.scaled(Decimal("0.075"), rounding=Rounding.HALF_EVEN)  # 1.49925 -> 1.50
total = price + tax  # 21.49 USD, exact
fx = FxRate(USD, INR, Decimal("83.2145"), "feed", as_of)
in_inr = fx.convert(total, rounding=Rounding.HALF_EVEN)  # rounded once to 0.01 INR
```

### 9.3 Serialization

`register_money_types(registry)` registers `qeq.core.currency`, `qeq.core.money` and `qeq.core.fx_rate`, all at version 1. Amounts keep their exponent, so `1.10` and `1.1` compare equal but encode differently. Golden cases are in `tests/golden/cases/money/`.

## 10. Quantities, prices and the float boundary (`qeq.core.quantity`, `qeq.core.analytics`)

### 10.1 Quantities

`Quantity(value, unit)` is a signed, exact amount of one `QuantityUnit`: `shares`, `units`, `contracts`, `base_currency`, `face_amount` or `asset_units`. It follows the money rules of §9.1:
- no floats; exact arithmetic or an error;
- `quantize(places=..., rounding=...)` with both arguments required;
- `Quantity.total(items, unit=...)` instead of `sum()`.

Quantities of different units raise `DomainValidationError` (reason `unit_mismatch`) when added, subtracted or compared, and `==` across units is `False`.

### 10.2 Prices

`Price(value, currency, convention)` is an exact price in a quote currency under a `PriceConvention`: `per_unit`, `index_points`, `percent_of_par`, `quote_per_base` or `premium_per_underlying_unit`. Prices may be negative.
- **Arithmetic.** Price differences and sums are prices, and `*` by an `int` or `Decimal` is allowed.
- **Mismatches.** A different currency raises `CurrencyMismatchError`. A different convention raises `DomainValidationError` (reason `convention_mismatch`).
- **Valuation.** `Price * Quantity` raises `TypeError` and mypy rejects it. Turning a price and a quantity into money needs the contract specification (multiplier, convention), which P1-I11 adds. Never multiply the raw values yourself.

### 10.3 The float boundary

Accounting values are `Decimal`; analytics use `float64` (ADR-0008). The only conversion is:
- `to_analytics_float(value, *, purpose)`, for one `Decimal`, which gives the nearest double (ties to even);
- `to_analytics_array(values, *, purpose)`, which gives a new 1-D `Float64Array`.

Conversion raises for NaN and infinities, for values beyond the double range, and for non-zero values that would become `0.0`. Values with more than about 15–17 significant digits lose precision; that is the documented cost of analytics. `require_finite(array, name)` checks that an analytics array is `float64` and finite.

Static rule FLOAT-BOUNDARY rejects every other `float(...)` call, `float` passed as a converter (`map(float, ...)`), NumPy float-type call, float `dtype=` or `.astype(...)`, and `.__float__()` call in `src/qeq`. Annotations and `isinstance(x, float)` are allowed.

## 11. Contract specifications and instruments (`qeq.assets`)

### 11.1 Rules

- **Put class-specific behaviour in data.** A `ContractSpec` states the quantity unit and increment, lot size, fractional flag, multiplier, price convention, tick table, quote currency, settlement (type, T+n cycle and currency), exposure basis and validity, plus optional margin-model ID, expiry and option attributes. Nothing defaults to "shares" or to a currency.
- **Never branch on an asset class in kernel code.** `tests/static/test_no_asset_class_names.py` fails if `qeq.core` (except `enums.py`) or `qeq.assets.base` and `qeq.assets.instrument` mention an `AssetClass` member or its value (AC-P1-12). Asset-class behaviour goes in an asset-class module that implements the protocols below.
- **Use `spec.quantity(...)` and `spec.price(...)`** to build values in a contract's unit, currency and convention. `spec.tick_for(price)` gives the tick at a price.

### 11.2 Protocols (P1-D12)

Phase 1 defines three protocols in `qeq.assets.base`:
- `ExposureModel`: `exposure`, `quantity_for_exposure` and `order_notional`;
- `ContractValidation`: `check_quantity` and `check_price`;
- `ShortSaleRule`: `may_short`, where unknown borrow availability means "no".

`MarginModel`, `LedgerPosting`, `LifecycleEvents` and `RiskFactorModel` arrive with the phases that need them.

### 11.3 Instruments

`Instrument` (internal `InstrumentId`, `AssetClass`, name), `Listing` (venue, symbol, contract spec, validity) and `InstrumentIdentifier` (scheme, value, validity) are value types (ADR-0014). Validity runs from `valid_from` (inclusive) to `valid_to` (exclusive, or `None`). Resolving a symbol as of a date is reference-data logic (P2).

### 11.4 Synthetic specifications

`tests/fixtures/specs/synthetic_specs.py` holds an equity, an index future, a spot FX pair, a European option and a fractional digital asset. They are invented and stand for no real instrument. The readiness suite checks each against a golden case (`tests/golden/cases/assets/`).

### 11.5 Equity and ETF modules (P1-I11)

`EquityModule` (`qeq.assets.equity`) and `EtfModule` (`qeq.assets.etf`, the same rules in Phase 1) implement the three protocols:
- **Exposure and order notional.** These are `quantity × price × multiplier` in the quote currency, computed exactly. When the base currency differs, they are converted with the given `FxRate` (quote → base) and the caller's rounding mode.
  - A missing rate raises `missing_fx`.
  - A rate in the wrong direction raises `CurrencyMismatchError`.
  - A rate given when no conversion is needed raises `unexpected_fx`.
- **Sizing.** `quantity_for_exposure` divides the target by the exposure of one unit in exact rational arithmetic, rounds to whole lots with `rounding` (default `Rounding.DOWN`, toward zero) and returns a `Sizing`. The `Sizing` records the quantity, the mode, and the exact exposure in the quote currency. Toward zero never overshoots: `|exposure| ≤ |target|`.
- **Validation.**
  - `check_quantity` requires a positive quantity in whole lots and the contract's unit.
  - `check_price` requires a positive price, the contract's currency and convention, and a multiple of the tick at that price.
- **Short sales.** `may_short(spec, borrow_available=...)` is `True` only for `True`; unknown (`None`) means not shortable.

**Worked examples (hand-computed, checked with GNU `bc`; golden cases A006–A011):**

| Case | Inputs | Result |
|---|---|---|
| A006 | target 1,000,000 INR, price 2,345.65 INR, lot 1, toward zero | 1,000,000 / 2,345.65 = 426.32… → **426 shares**; exposure 426 × 2,345.65 = 999,246.90 INR |
| A007 | target −1,000,000 INR, same price | **−426 shares** (toward zero); exposure −999,246.90 INR |
| A008 | as A006 with `ROUND_UP` | **427 shares**; exposure 1,001,592.55 INR |
| A009 | target 100,000 INR, price 412.30, lots of 5 | 242.54 shares = 48.5 lots → 48 lots = **240 shares**; exposure 98,952.00 INR |
| A010 | target 1,000,000 INR, price 150.25 USD, USD/INR 83.2145 | 1,000,000 / (150.25 × 83.2145) = 79.98… → **79 shares**; exposure 11,869.75 USD |
| A011 | exposure of 79 shares at 150.25 USD in INR, half-even | 11,869.75 × 83.2145 = 987,735.311375 → **987,735.31 INR** |

## 12. Market-data and corporate-action records (`qeq.data.model`)

- **What records check.** `BarObservation`, `QuoteObservation` and `CorporateAction` check only their own invariants. Cross-record rules (duplicates, gaps, jumps) are P2 validation.
- **Bar invariants (DATA §7).**
  - V02 (OHLC consistency) and V03 (positivity) are checked when a bar is built.
  - The four prices, and the VWAP if present, share one currency and convention.
  - Volume, turnover and open interest are not negative.
  - An instrument whose prices may be zero or negative needs `allows_non_positive_prices=True`, given explicitly.
- **Availability is data.**
  - `available_at` is required unless `availability_class` is `UNKNOWN`, and absent for `UNKNOWN` (DATA §5.2.1).
  - Nothing in `qeq.data.model` compares `available_at` with anything; `tests/static/test_no_pit_logic.py` enforces this. Deciding what a view may see belongs to the views (P2, P5).
- **Field availability.** `FieldAvailability(name, kind, reference, offset)` declares the BT §4.1 rule for a field (for example, `high` is an ex-post range available at the session close). It is metadata only.
- **Corporate actions (DATA §4.8).** A corporate action is validated by type, and never applied:
  - ratio types need positive integer ratios (a split increases the share count, a reverse split decreases it);
  - cash types need positive cash;
  - spin-offs and stock mergers name a new instrument;
  - withholding needs cash and lies between 0 and 1.
- **Enums.** `AvailabilityClass`, `RevisionBasis` and `CorporateActionType` are in `qeq.core.enums`.

## 13. Order, execution and position records (`qeq.execution.orders`, `qeq.accounting.positions`)

- **Records only.**
  - Orders: `OrderIntent`, `ExecutionReportRecord` and `Fill` are immutable records.
  - Accounting: `Position`, `CashBalance`, `AccountRef` and `PortfolioRef` carry no cost basis, valuation or P&L (Phase 5).
  - There is no order status: it is a projection of the journal (EXEC §5.3), built in P9. `tests/static/test_execution_has_no_state_logic.py` fails on any status, state or transition name, and on any `dataclasses.replace` or `object.__setattr__` outside `__post_init__`, in `qeq.execution`.
- **No default mode.** `OrderIntent.mode` (`paper` or `live`) and `AccountRef.mode` (`backtest`, `paper` or `live`) have no defaults; leaving one out is a `TypeError`.
- **Order invariants.** An order carries the `ContractSpec` it was checked against. Its quantity is positive, in the contract's unit and on its increment, and its prices use the contract's currency and convention. A limit or stop-limit order has a limit price, a stop or stop-limit order has a stop price, and other prices are absent.
- **Journal records (EXEC §5.2).**
  - A fill or trade bust has a broker execution ID, a positive last quantity and a last price; other report types have none of these.
  - The payload hash is 64 lowercase hex characters.
  - Fees are a tuple of `Money` and may be negative (rebates).
- **Shared layouts.** `qeq.core.codecs` writes `Price`, `Quantity`, `Money` and `Currency` the same way in every record schema.

## 14. Schemas: registration, versions and drift (P1-I14)

- **Register every persisted type.** Each module registers its types (`register_money_types`, `register_order_types` and so on). `qeq.schema_catalog.build_schema_registry()` registers all of them, and `P1_SCHEMAS` lists them. `tests/unit/test_schema_catalog.py` fails if a `*_SCHEMA` constant in `src/qeq` is not registered. The resolved-configuration envelope is the one exception, because it is hashed but never stored.
- **Give it a canonical instance.** `canonical_instances()` holds one fixed instance per schema, and `rich_instances()` holds one with every optional field present. The golden hash of the canonical instance is in `tests/golden/cases/hashes/`, written from hand-typed field values. `tests/property/test_roundtrip_all.py` needs a strategy for the type, built from its constructor.
- **The schema-version rule.**
  - Any change to a type's encoded form (a field added, removed, renamed or retyped, or a value written differently) bumps its schema version.
  - The decoder of every earlier version stays registered, so stored data can still be read.
  - Golden hashes and committed schemas are never updated silently; the change needs a reason and a reviewer.
- **Drift gate.**
  - `uv run python tools/export_schemas.py` regenerates `schemas/`.
  - `nox -s schema_drift`, a CI gate, fails when the committed files differ from the export. If it fails, decide the version first, then regenerate.

## 15. Persistence ports and the contract suite (P1-I15)

- **Program against the ports.** Use `qeq.core.ports.UnitOfWork` and the repositories of `qeq.data.ports`, never an adapter class. The semantics (`get` raises `NotFoundError`; `find` returns `None`; writes append; conflicts raise `ConflictError`; dates are explicit) are in `docs/phase1/PERSISTENCE_CONTRACT.md`.
- **Use a unit of work.**

  ```python
  with store.unit_of_work() as unit:  # commits at the end, rolls back on an exception
      revision = unit.instruments.put(instrument)
      spec = unit.specs.get(listing_id, on=session_date)
  ```
- **A new adapter must pass `tests/contracts/persistence/`.** Add its factory to `FACTORIES`.
- **A new repository needs contract tests in the same suite** before its first adapter is written.

## 16. Reproducibility and the evidence pack (P1-I16)

- **`nox -s repro`.** It writes `tools/hash_report.py`'s report twice, in separate processes, and runs the golden suites each time. The two reports must be byte-identical and equal to `tests/golden/hash_report.json`. CI runs it on Windows and Linux against that one file and uploads each platform's report.
- **`nox -s evidence`.** It writes `evidence/<UTC date>-<commit>/` with a summary, the JUnit XML, the coverage JSON and one log per step. Since P2-I01 it also runs the database tests and records the server version and the newest migration. It fails when the tree is not clean, when any step fails, or when a step cannot run (for example, gitleaks missing).
- **Owner-local evidence.** An evidence pack the owner produces on Windows is the owner-local evidence for an increment (IG-3, AC-P1-17). CI's pack is CI evidence; the two are never confused.
- **Starting out.** New contributors start with `docs/onboarding/QUICKSTART.md`, `CONTRIBUTING.md` and `ARCHITECTURE_MAP.md`.

## Change log

| Version | Change |
|---|---|
| 0.16.0 (2026-12-22) | §2: data error codes (P2-I02) |
| 0.15.0 (2026-12-22) | §4: database keys, configuration schema version 2 and its hash; §16: database steps (P2-I01) |
| 0.14.0 (2026-12-21) | §16 added by P1-I16: reproducibility gate, evidence pack, onboarding pointers |
| 0.13.0 (2026-12-21) | §15 added by P1-I15: persistence ports and the contract suite; error codes `NOT_FOUND` and `CONFLICT` |
| 0.12.0 (2026-12-21) | §14 added by P1-I14: schema registration, the schema-version rule, golden hashes and the drift gate |
| 0.11.0 (2026-12-21) | §13 added by P1-I13: order, execution and position records |
| 0.10.0 (2026-12-21) | §12 added by P1-I12: market-data and corporate-action records |
| 0.9.0 (2026-12-21) | §11.5 added by P1-I11: equity and ETF modules, with hand-computed worked examples |
| 0.8.0 (2026-12-21) | §11 added by P1-I10: contract specifications, protocols, instruments, synthetic specifications |
| 0.7.0 (2026-12-21) | §6: rule FLOAT-BOUNDARY. §10 added by P1-I09: quantities, prices and the float boundary |
| 0.6.0 (2026-12-21) | §9 added by P1-I08: money, currencies, FX and the Decimal policy (P1-D04) |
| 0.5.0 (2026-12-21) | §6: rules RANDOMNESS and UUID-GEN. §8 added by P1-I07: typed identifiers, ID generation, randomness, negative typing tests |
| 0.4.1 (2026-12-21) | §7.2: every registry operation validates the schema and version (P1-I06 review finding 2) |
| 0.4.0 (2026-12-20) | §4.5: configuration hash switched to the canonical scheme `qeq-canonical-json-v1` (P1-D19, P1-D25). §7 added by P1-I06: canonical encoding, envelopes, registry, decoding, golden cases |
| 0.3.1 (2026-12-20) | §6: the WALL-CLOCK exemption covers only methods defined directly in `SystemClock`; nested classes, functions, lambdas, the class body, decorators and defaults are checked (P1-I05 independent review) |
| 0.3.0 (2026-12-20) | §5 and §6 added by P1-I05: instants, session dates, clocks, exchange and calendar references; static check WALL-CLOCK |
| 0.2.2 (2026-12-20) | §4.6: C10 covers the root package `qeq` as well as every package |
| 0.2.1 (2026-12-20) | §4.2: configuration files must be UTF-8; invalid bytes raise `ConfigurationError` with the byte offset only (P1-I04 review) |
| 0.2.0 (2026-12-20) | §4 added by P1-I04: configuration layers, strictness, keys, secrets, hash, the `qeq` command. §3 note on registering secrets with logging corrected |
| 0.1.1 (2026-12-20) | Independent-review corrections: every value is converted to JSON data recursively before redaction (§2.2); free-text `key=value` redaction uses the same secret-key rule as mapping keys (§3) |
| 0.1.0 (2026-12-20) | Created by P1-I03: errors, logging, correlation IDs and redaction rules |
