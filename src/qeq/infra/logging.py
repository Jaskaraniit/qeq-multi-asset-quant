"""qeq.infra.logging: structured JSON logging with correlation IDs and secret redaction.

Nothing happens on import. Logging is set up only by an explicit call to
:func:`configure_logging`, normally once by a process entry point.

Every record, whether it comes from :func:`get_logger` (structlog) or from the
standard-library ``logging`` module (QEQ or third-party code), passes through the same
processor chain and is written as one JSON object per line::

    {"correlation_id": "run-42", "event": "backtest.started", "level": "info",
     "logger": "qeq.backtest", "timestamp": "2026-12-20T09:30:00.000000Z", ...}

Fields always present: ``timestamp`` (UTC, ISO 8601, microseconds, ``Z``), ``level``,
``logger``, ``correlation_id`` (``null`` outside a :func:`correlation_scope`) and
``event`` (the event name passed by the caller). Other key-value pairs follow, sorted.
Every value, at any depth, is first converted to plain JSON data (:func:`json_data`), so
objects become text before redaction and the output is strict JSON (no NaN/Infinity).

Redaction runs last, on the complete record: secret-like keys, configured secret keys
and configured secret values, secret-like patterns in any text (including the event,
formatted standard-library messages and exception tracebacks), nested structures, and
account numbers (last four characters kept). The rules are those of
``qeq.core.errors``, so errors and logs agree. Phase 1, increment P1-I03.
"""

from __future__ import annotations

import contextvars
import json
import logging
import math
import re
import sys
import traceback
from collections.abc import Callable, Iterable, Iterator, Mapping, MutableMapping
from contextlib import contextmanager
from datetime import UTC, date, datetime, time
from decimal import Decimal
from typing import IO, Any, Final

import structlog

from qeq.core.errors import (
    REDACTED,
    ConfigurationError,
    QeqError,
    is_account_key,
    is_secret_key,
    mask_account_number,
    redact_text,
)

__all__ = [
    "Clock",
    "configure_logging",
    "correlation_scope",
    "current_correlation_id",
    "get_logger",
    "json_data",
]

type Clock = Callable[[], datetime]
type EventDict = MutableMapping[str, Any]

_CORRELATION_ID: Final[contextvars.ContextVar[str | None]] = contextvars.ContextVar(
    "qeq_correlation_id", default=None
)
_CORRELATION_FORMAT: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
_LEVELS: Final = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
_HANDLER_MARK: Final = "_qeq_json_handler"
_RESERVED: Final = frozenset({"timestamp", "level", "logger", "correlation_id", "event"})

# ----------------------------------------------------------------------------- correlation


def current_correlation_id() -> str | None:
    """The correlation ID of the current context, or ``None`` outside any scope."""
    return _CORRELATION_ID.get()


@contextmanager
def correlation_scope(correlation_id: str) -> Iterator[str]:
    """Attach ``correlation_id`` to every record logged inside the ``with`` block.

    The ID is held in a context variable, so it follows the code into nested calls and
    into asyncio tasks created inside the scope, while concurrent tasks each keep their
    own. Scopes nest: leaving one restores the enclosing ID, also when an exception
    propagates. The caller supplies the ID (job, run or order ID); this module never
    generates one, because identifier generation belongs to ``IdGenerator`` (P1-I07).

    Raises ``ConfigurationError`` if the ID is not 1-128 characters of
    ``[A-Za-z0-9._:-]`` starting with a letter or digit.
    """
    candidate: object = correlation_id  # untyped callers can pass anything
    if not isinstance(candidate, str) or not _CORRELATION_FORMAT.fullmatch(candidate):
        raise ConfigurationError(
            "correlation ID must be 1-128 characters of [A-Za-z0-9._:-], "
            "starting with a letter or digit",
            details={"type": type(correlation_id).__name__},
        )
    token = _CORRELATION_ID.set(correlation_id)
    try:
        yield correlation_id
    finally:
        _CORRELATION_ID.reset(token)


# ----------------------------------------------------------------------------- processors


def _add_correlation_id(_: Any, __: str, event_dict: EventDict) -> EventDict:
    event_dict["correlation_id"] = _CORRELATION_ID.get()
    return event_dict


def _timestamper(clock: Clock) -> Callable[[Any, str, EventDict], EventDict]:
    def add_timestamp(_: Any, __: str, event_dict: EventDict) -> EventDict:
        now = clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise ConfigurationError("logging clock returned a naive datetime")
        event_dict["timestamp"] = _utc_text(now)
        return event_dict

    return add_timestamp


def _render_exception(_: Any, __: str, event_dict: EventDict) -> EventDict:
    """Turn ``exc_info`` into text; a QeqError also gives its structured form."""
    exc_info = event_dict.pop("exc_info", None)
    if not exc_info:
        return event_dict
    if exc_info is True:
        exc_info = sys.exc_info()
    elif isinstance(exc_info, BaseException):
        exc_info = (type(exc_info), exc_info, exc_info.__traceback__)
    if not isinstance(exc_info, tuple) or exc_info[1] is None:
        return event_dict
    error = exc_info[1]
    event_dict["exception"] = "".join(traceback.format_exception(*exc_info))
    if isinstance(error, QeqError):
        event_dict["error"] = error.to_dict()
    return event_dict


_CYCLE: Final = "<cycle>"


def _utc_text(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def json_data(value: Any, _active: frozenset[int] = frozenset()) -> Any:
    """Convert any value, at any depth, to plain JSON data.

    Runs before redaction, so every object is text by the time the redactor sees it and
    the JSON renderer never falls back to ``repr()``:

    * ``None``, ``bool``, ``int`` and ``str`` are kept; finite floats are kept and
      non-finite ones become ``"NaN"``, ``"Infinity"`` or ``"-Infinity"`` (standard JSON
      has no such numbers);
    * ``Decimal`` becomes its exact string (``"12.50"``); aware datetimes become UTC
      ISO 8601 with ``Z``; naive datetimes, dates and times use ``isoformat()``;
      bytes are decoded as UTF-8 (invalid bytes replaced);
    * a ``QeqError`` becomes its ``to_dict()``; any other exception or object becomes
      ``str(value)``;
    * mappings keep their order with keys converted to text; lists and tuples become
      lists; sets become lists sorted by their JSON text, so output is deterministic;
    * a container that contains itself is written as ``"<cycle>"``.
    """
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if math.isfinite(value):
            return value
        return "NaN" if math.isnan(value) else ("Infinity" if value > 0 else "-Infinity")
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat() if value.utcoffset() is None else _utc_text(value)
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value).decode("utf-8", errors="replace")
    if isinstance(value, QeqError):
        value = value.to_dict()
    elif isinstance(value, BaseException):
        return str(value)
    if isinstance(value, (Mapping, list, tuple, set, frozenset)):
        if id(value) in _active:
            return _CYCLE
        active = _active | {id(value)}
        if isinstance(value, Mapping):
            return {
                (k if isinstance(k, str) else str(json_data(k, active))): json_data(v, active)
                for k, v in value.items()
            }
        items = [json_data(v, active) for v in value]
        if isinstance(value, (set, frozenset)):
            items.sort(key=lambda item: json.dumps(item, sort_keys=True))
        return items
    return str(value)


def _normalise_event(_: Any, __: str, event_dict: EventDict) -> EventDict:
    """Make structlog and stdlib records alike and turn every value into JSON data."""
    event = event_dict.get("event")
    event_dict["event"] = event if isinstance(event, str) else str(json_data(event))
    event_dict.pop("_record", None)
    event_dict.pop("_from_structlog", None)
    for key in list(event_dict):
        if key not in _RESERVED:
            event_dict[key] = json_data(event_dict[key])
    return event_dict


class Redactor:
    """structlog processor that removes secrets from a complete event dict."""

    def __init__(self, secret_keys: Iterable[str] = (), secret_values: Iterable[str] = ()) -> None:
        self._keys = frozenset(k.lower() for k in secret_keys)
        values = sorted({v for v in secret_values if v}, key=len, reverse=True)
        for value in values:
            if len(value) < 4:
                raise ConfigurationError(
                    "configured secret values must be at least 4 characters long",
                    details={"length": len(value)},
                )
        self._values = re.compile("|".join(re.escape(v) for v in values)) if values else None

    def _text(self, text: str) -> str:
        if self._values is not None:
            text = self._values.sub(REDACTED, text)
        return redact_text(text)

    def _walk(self, value: Any, key: str | None) -> Any:
        # Values are already plain JSON data (json_data runs first in the chain).
        if key is not None and (key.lower() in self._keys or is_secret_key(key)):
            return REDACTED
        if key is not None and is_account_key(key) and isinstance(value, (str, int)):
            return mask_account_number(str(value))
        if isinstance(value, str):
            return self._text(value)
        if isinstance(value, Mapping):
            return {str(k): self._walk(v, str(k)) for k, v in value.items()}
        if isinstance(value, list):
            return [self._walk(v, None) for v in value]
        return value

    def __call__(self, _: Any, __: str, event_dict: EventDict) -> EventDict:
        for key in list(event_dict):
            if key in ("timestamp", "level", "logger", "correlation_id"):
                continue
            event_dict[key] = self._walk(event_dict[key], None if key == "event" else key)
        return event_dict


# ----------------------------------------------------------------------------- configuration


class _JsonHandler(logging.StreamHandler):  # type: ignore[type-arg]
    """Marker type so that :func:`configure_logging` can replace its own handler."""


def configure_logging(
    *,
    clock: Clock,
    level: str = "INFO",
    stream: IO[str] | None = None,
    secret_keys: Iterable[str] = (),
    secret_values: Iterable[str] = (),
) -> None:
    """Route all logging through QEQ's JSON, correlation and redaction chain.

    Contract:

    * Explicit: call it once from a process entry point; importing this module does
      nothing. Calling it again replaces the previous QEQ configuration (one handler on
      the root logger, never duplicates) and leaves other handlers alone.
    * ``clock`` supplies timestamps and must return timezone-aware datetimes. QEQ code
      does not read the wall clock outside the designated clock (P1-I05 ``SystemClock``),
      so the entry point passes one in. A naive datetime raises ``ConfigurationError``.
    * ``level`` is one of DEBUG, INFO, WARNING, ERROR, CRITICAL and applies to the root
      logger. ``stream`` defaults to ``sys.stderr``.
    * ``secret_keys`` adds exact key names (case-insensitive) to the built-in secret-like
      key rules; ``secret_values`` (each at least 4 characters) are removed wherever
      they occur in any text.
    """
    raw_level: object = level  # untyped callers can pass anything
    level_name = raw_level.upper() if isinstance(raw_level, str) else ""
    if level_name not in _LEVELS:
        raise ConfigurationError(
            "logging level must be one of " + ", ".join(_LEVELS), details={"level": str(level)}
        )
    if not callable(clock):
        raise ConfigurationError("clock must be callable and return an aware datetime")
    sample: object = clock()
    if not isinstance(sample, datetime) or sample.tzinfo is None or sample.utcoffset() is None:
        raise ConfigurationError("clock must return a timezone-aware datetime")

    redactor = Redactor(secret_keys, secret_values)
    shared: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        _add_correlation_id,
        _timestamper(clock),
        _render_exception,
    ]
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            *shared,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            _normalise_event,
            redactor,
            # allow_nan=False: json_data has removed NaN/Infinity, so output is strict JSON.
            structlog.processors.JSONRenderer(sort_keys=True, allow_nan=False),
        ],
    )
    handler = _JsonHandler(stream if stream is not None else sys.stderr)
    handler.setFormatter(formatter)
    setattr(handler, _HANDLER_MARK, True)

    root = logging.getLogger()
    for existing in list(root.handlers):
        if getattr(existing, _HANDLER_MARK, False):
            root.removeHandler(existing)
            existing.close()
    root.addHandler(handler)
    root.setLevel(level_name)


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """A structlog logger for ``name`` (use the module name, e.g. ``"qeq.backtest"``).

    Log with an explicit event name and key-value fields::

        log.info("order.submitted", order_id="ord-1", quantity=10)
    """
    logger: structlog.stdlib.BoundLogger = structlog.stdlib.get_logger(name)
    return logger
