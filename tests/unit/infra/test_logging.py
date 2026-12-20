"""Tests for qeq.infra.logging (P1-I03). Every check reads the JSON lines actually emitted."""

from __future__ import annotations

import asyncio
import io
import json
import logging
import subprocess
import sys
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta, timezone
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest
import structlog
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from qeq.core.errors import REDACTED, ConfigurationError, DomainValidationError
from qeq.infra import logging as qlog

# Secret-shaped test data is assembled at runtime, so that secret scanners (gitleaks,
# detect-private-key) never see a literal secret in the repository.
FAKE_AWS_KEY = "AKIA" + "ABCDEFGHIJKLMNOP"
FAKE_TOKEN = "tk-" + "abcdef123456"
PEM_BEGIN = "-----BEGIN RSA " + "PRIVATE KEY-----"
PEM_END = "-----END RSA " + "PRIVATE KEY-----"

FIXED = datetime(2026, 12, 20, 15, 0, 0, 123456, tzinfo=timezone(timedelta(hours=5, minutes=30)))
FIXED_UTC = "2026-12-20T09:30:00.123456Z"
REQUIRED = {"timestamp", "level", "logger", "correlation_id", "event"}


def fixed_clock() -> datetime:
    return FIXED


class Capture:
    """Configures QEQ logging into a buffer and returns the parsed records."""

    def __init__(self) -> None:
        self.stream = io.StringIO()

    def configure(self, **kwargs: Any) -> Capture:
        qlog.configure_logging(clock=kwargs.pop("clock", fixed_clock), stream=self.stream, **kwargs)
        return self

    @property
    def text(self) -> str:
        return self.stream.getvalue()

    def records(self) -> list[dict[str, Any]]:
        return [json.loads(line) for line in self.text.splitlines()]


@pytest.fixture(autouse=True)
def _isolated_logging() -> Iterator[None]:
    """Leave the process's logging exactly as each test found it."""
    root = logging.getLogger()
    saved_handlers, saved_level = list(root.handlers), root.level
    yield
    for handler in list(root.handlers):
        if handler not in saved_handlers:
            root.removeHandler(handler)
            handler.close()
    root.setLevel(saved_level)
    structlog.reset_defaults()


@pytest.fixture
def cap() -> Capture:
    return Capture().configure()


# ------------------------------------------------------------------ import and configuration


def test_import_has_no_logging_side_effects() -> None:
    code = (
        "import logging, structlog\n"
        "before = (list(logging.getLogger().handlers), logging.getLogger().level,"
        " structlog.is_configured())\n"
        "import qeq.infra.logging\n"
        "after = (list(logging.getLogger().handlers), logging.getLogger().level,"
        " structlog.is_configured())\n"
        "assert before == after, (before, after)\n"
        "assert after[2] is False\n"
    )
    result = subprocess.run(  # noqa: S603 - fixed interpreter and code
        [sys.executable, "-c", code], capture_output=True, encoding="utf-8", check=False
    )
    assert result.returncode == 0, result.stderr


def test_configure_is_idempotent_and_keeps_other_handlers() -> None:
    other = logging.NullHandler()
    logging.getLogger().addHandler(other)
    first, second = Capture().configure(), Capture().configure()
    ours = [h for h in logging.getLogger().handlers if isinstance(h, qlog._JsonHandler)]
    assert len(ours) == 1
    assert other in logging.getLogger().handlers
    qlog.get_logger("qeq.test").info("once")
    assert first.text == ""
    assert len(second.records()) == 1


@pytest.mark.parametrize("level", ["verbose", "", 10, None])
def test_invalid_level_is_rejected(level: Any) -> None:
    with pytest.raises(ConfigurationError, match="logging level"):
        qlog.configure_logging(clock=fixed_clock, level=level)


def test_naive_clock_is_rejected() -> None:
    with pytest.raises(ConfigurationError, match="timezone-aware"):
        qlog.configure_logging(clock=lambda: datetime(2026, 1, 1))  # noqa: DTZ001


def test_clock_must_be_callable() -> None:
    with pytest.raises(ConfigurationError, match="callable"):
        qlog.configure_logging(clock="now")  # type: ignore[arg-type]


def test_clock_turning_naive_later_raises_at_log_time() -> None:
    answers = iter([FIXED, datetime(2026, 1, 1)])  # noqa: DTZ001
    cap = Capture().configure(clock=lambda: next(answers))
    with pytest.raises(ConfigurationError, match="naive"):
        qlog.get_logger("qeq.test").info("x")
    assert cap.text == ""


def test_short_secret_values_are_rejected() -> None:
    with pytest.raises(ConfigurationError, match="at least 4"):
        qlog.configure_logging(clock=fixed_clock, secret_values=["abc"])


# --------------------------------------------------------------------------- record format


def test_record_is_one_json_object_per_line_with_required_fields(cap: Capture) -> None:
    log = qlog.get_logger("qeq.backtest")
    log.info("backtest.started", run="r1", bars=3)
    log.warning("backtest.slow", seconds=1.5)
    lines = cap.text.splitlines()
    assert len(lines) == 2
    first, second = (json.loads(line) for line in lines)
    assert set(first) >= REQUIRED
    assert first == {
        "timestamp": FIXED_UTC,
        "level": "info",
        "logger": "qeq.backtest",
        "correlation_id": None,
        "event": "backtest.started",
        "run": "r1",
        "bars": 3,
    }
    assert (second["level"], second["event"], second["seconds"]) == (
        "warning",
        "backtest.slow",
        1.5,
    )
    assert lines[0] == json.dumps(first, sort_keys=True)  # keys sorted, deterministic


def test_timestamp_is_utc_iso8601(cap: Capture) -> None:
    qlog.get_logger("qeq.t").info("x")
    stamp = cap.records()[0]["timestamp"]
    assert stamp.endswith("Z")
    parsed = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=UTC)
    assert parsed == FIXED


@pytest.mark.parametrize(
    ("method", "level"),
    [
        ("debug", "debug"),
        ("info", "info"),
        ("warning", "warning"),
        ("error", "error"),
        ("critical", "critical"),
    ],
)
def test_levels(method: str, level: str) -> None:
    cap = Capture().configure(level="DEBUG")
    getattr(qlog.get_logger("qeq.t"), method)("evt")
    assert cap.records()[0]["level"] == level


def test_records_below_the_level_are_dropped() -> None:
    cap = Capture().configure(level="WARNING")
    log = qlog.get_logger("qeq.t")
    log.info("hidden")
    logging.getLogger("lib").info("hidden too")
    log.warning("shown")
    assert [r["event"] for r in cap.records()] == ["shown"]


def test_stdlib_records_use_the_same_format(cap: Capture) -> None:
    logging.getLogger("thirdparty.lib").warning("disk %s at %d%%", "/data", 91)
    record = cap.records()[0]
    assert set(record) >= REQUIRED
    assert (record["logger"], record["level"], record["event"]) == (
        "thirdparty.lib",
        "warning",
        "disk /data at 91%",
    )


def test_unusual_values_are_rendered_as_text(cap: Capture) -> None:
    class Thing:
        def __str__(self) -> str:
            return "thing password=hunter2"

    qlog.get_logger("qeq.t").info("evt", thing=Thing(), when=FIXED)
    record = cap.records()[0]
    assert record["thing"] == f"thing password={REDACTED}"
    assert record["when"] == str(FIXED)


# --------------------------------------------------------------------------- correlation


def test_correlation_id_inside_and_outside_scope(cap: Capture) -> None:
    log = qlog.get_logger("qeq.t")
    log.info("before")
    with qlog.correlation_scope("job-7") as cid:
        assert cid == "job-7"
        assert qlog.current_correlation_id() == "job-7"
        log.info("inside")
        logging.getLogger("lib").info("inside stdlib")
    log.info("after")
    assert [r["correlation_id"] for r in cap.records()] == [None, "job-7", "job-7", None]
    assert qlog.current_correlation_id() is None


def test_nested_scopes_restore_the_parent(cap: Capture) -> None:
    log = qlog.get_logger("qeq.t")
    with qlog.correlation_scope("outer"):
        log.info("a")
        with qlog.correlation_scope("inner"):
            log.info("b")
        log.info("c")
    assert [r["correlation_id"] for r in cap.records()] == ["outer", "inner", "outer"]


def test_scope_is_restored_when_an_exception_escapes() -> None:
    with qlog.correlation_scope("outer"):
        with pytest.raises(RuntimeError), qlog.correlation_scope("inner"):
            raise RuntimeError("boom")
        assert qlog.current_correlation_id() == "outer"
    assert qlog.current_correlation_id() is None


@pytest.mark.parametrize("bad", ["", " ", "has space", "-lead", "x" * 129, "naïve", None, 42])
def test_invalid_correlation_ids_are_rejected(bad: Any) -> None:
    with pytest.raises(ConfigurationError, match="correlation ID"), qlog.correlation_scope(bad):
        pass
    assert qlog.current_correlation_id() is None


# asyncio's event loop wakes itself through a local socket pair (on Windows a loopback
# TCP pair). Sockets stay blocked for everything else; these tests may use loopback only.
_ASYNC_SOCKETS = [pytest.mark.enable_socket, pytest.mark.allow_hosts(["127.0.0.1"])]


@_ASYNC_SOCKETS[0]
@_ASYNC_SOCKETS[1]
def test_concurrent_async_tasks_keep_their_own_ids(cap: Capture) -> None:
    log = qlog.get_logger("qeq.async")

    async def worker(name: str, steps: int) -> list[str | None]:
        seen: list[str | None] = []
        with qlog.correlation_scope(name):
            for step in range(steps):
                await asyncio.sleep(0)  # force interleaving with the other tasks
                seen.append(qlog.current_correlation_id())
                log.info("step", worker=name, step=step)
        return seen

    async def main() -> list[list[str | None]]:
        return await asyncio.gather(*(worker(f"task-{i}", 5) for i in range(4)))

    results = asyncio.run(main())
    for i, seen in enumerate(results):
        assert seen == [f"task-{i}"] * 5
    records = cap.records()
    assert len(records) == 20
    assert all(r["correlation_id"] == r["worker"] for r in records)
    # The tasks really interleaved: consecutive records come from different workers.
    assert any(a["worker"] != b["worker"] for a, b in pairwise(records))
    assert qlog.current_correlation_id() is None


@_ASYNC_SOCKETS[0]
@_ASYNC_SOCKETS[1]
def test_task_started_inside_a_scope_inherits_it_without_leaking_back() -> None:
    async def child() -> str | None:
        with qlog.correlation_scope("child"):
            await asyncio.sleep(0)
        return qlog.current_correlation_id()

    async def main() -> tuple[str | None, str | None]:
        with qlog.correlation_scope("parent"):
            after_child = await asyncio.create_task(child())
            return after_child, qlog.current_correlation_id()

    assert asyncio.run(main()) == ("parent", "parent")


# --------------------------------------------------------------------------- redaction


def test_secret_like_keys_are_redacted_at_any_depth(cap: Capture) -> None:
    qlog.get_logger("qeq.t").info(
        "broker.connect",
        api_key="AK-1",
        password="hunter2",  # noqa: S106 - test data that must be redacted
        settings={"clientSecret": "cs-1", "endpoints": [{"auth_token": "tok-1"}, "ok"]},
        pair=("x", {"Session-Cookie": "ck-1"}),
        host="broker.example",
    )
    record = cap.records()[0]
    assert record["api_key"] == REDACTED
    assert record["password"] == REDACTED
    assert record["settings"] == {
        "clientSecret": REDACTED,
        "endpoints": [{"auth_token": REDACTED}, "ok"],
    }
    assert record["pair"] == ["x", {"Session-Cookie": REDACTED}]
    assert record["host"] == "broker.example"
    for secret in ("AK-1", "hunter2", "cs-1", "tok-1", "ck-1"):
        assert secret not in cap.text


def test_configured_secret_keys_and_values_are_redacted() -> None:
    cap = Capture().configure(secret_keys=["Broker_Ref"], secret_values=["kite-7788-zz"])
    qlog.get_logger("qeq.t").info(
        "evt", broker_ref="BR-55", note="key kite-7788-zz used", nested={"x": ["kite-7788-zz"]}
    )
    record = cap.records()[0]
    assert record["broker_ref"] == REDACTED
    assert record["note"] == f"key {REDACTED} used"
    assert record["nested"] == {"x": [REDACTED]}
    assert "BR-55" not in cap.text
    assert "kite-7788-zz" not in cap.text


def test_secret_like_values_are_redacted_in_events_and_fields(cap: Capture) -> None:
    log = qlog.get_logger("qeq.t")
    log.info("request Authorization: Bearer abcdefghijklmnop sent")
    log.info("evt", url="postgres://qeq:s3cr3t-pw@db:5432/qeq", text=f"aws {FAKE_AWS_KEY}")
    logging.getLogger("lib").error("login password=%s user=%s", "pa55word!", "bob")
    for secret in ("abcdefghijklmnop", "s3cr3t-pw", FAKE_AWS_KEY, "pa55word!"):
        assert secret not in cap.text, secret
    records = cap.records()
    assert records[1]["url"] == f"postgres://qeq:{REDACTED}@db:5432/qeq"
    assert records[2]["event"] == f"login password={REDACTED} user=bob"


def test_private_key_blocks_are_redacted(cap: Capture) -> None:
    pem = f"{PEM_BEGIN}\nMIIEow-very-secret-body\n{PEM_END}"
    qlog.get_logger("qeq.t").info("evt", blob=f"key:\n{pem}\nend")
    assert "very-secret-body" not in cap.text
    assert cap.records()[0]["blob"] == f"key:\n{REDACTED}\nend"


def test_account_numbers_keep_only_last_four_characters(cap: Capture) -> None:
    log = qlog.get_logger("qeq.t")
    log.info(
        "account.loaded",
        account_number="1234567890",
        accounts=[{"iban": "GB82WEST12345698765432"}, {"acct_no": 55667788}],
        short_account_number="123",
        account_id="acc-main",
    )
    logging.getLogger("lib").info("posting to account no. 9988776655 done")
    first, second = cap.records()
    assert first["account_number"] == "****7890"
    assert first["accounts"] == [{"iban": "****5432"}, {"acct_no": "****7788"}]
    assert first["short_account_number"] == "****"
    assert first["account_id"] == "acc-main"  # internal identifiers are not account numbers
    assert second["event"] == "posting to account no. ****6655 done"
    for full in ("1234567890", "12345698765432", "55667788", "9988776655"):
        assert full not in cap.text


def test_exceptions_are_logged_without_secrets(cap: Capture) -> None:
    log = qlog.get_logger("qeq.t")
    try:
        raise RuntimeError(
            f"connect failed: token={FAKE_TOKEN} for account number 4444333322221111"
        )
    except RuntimeError:
        log.exception("broker.error")
    try:
        raise DomainValidationError("order.account", "bad", details={"api_key": "AK-9", "qty": 3})
    except DomainValidationError:
        logging.getLogger("lib").exception("validation failed")
    for secret in (FAKE_TOKEN, "4444333322221111", "AK-9"):
        assert secret not in cap.text
    first, second = cap.records()
    assert "RuntimeError" in first["exception"]
    assert "****1111" in first["exception"]
    assert second["error"] == {
        "code": "DOMAIN_VALIDATION",
        "field_path": "order.account",
        "message": "bad",
        "details": {"api_key": REDACTED, "qty": 3},
    }
    assert "Traceback" in second["exception"]


def test_exception_passed_as_object_and_error_as_field(cap: Capture) -> None:
    log = qlog.get_logger("qeq.t")
    error = ConfigurationError("bad", details={"secret": "x-1"})
    log.error("as.exc_info", exc_info=error)
    log.info("as.field", err=error)
    log.info("no.exc", exc_info=False)
    first, second, third = cap.records()
    assert "ConfigurationError" in first["exception"]
    assert first["error"]["code"] == "CONFIGURATION"
    assert second["err"] == {
        "code": "CONFIGURATION",
        "message": "bad",
        "details": {"secret": REDACTED},
    }
    assert "exception" not in third


def test_exc_info_without_an_active_exception_is_ignored(cap: Capture) -> None:
    qlog.get_logger("qeq.t").error("no.active.exception", exc_info=True)
    record = cap.records()[0]
    assert record["event"] == "no.active.exception"
    assert "exception" not in record
    assert "error" not in record


def test_bound_and_context_values_are_redacted(cap: Capture) -> None:
    # Test data that must be redacted (S106 flags the secret-like argument names).
    log = qlog.get_logger("qeq.t").bind(session_token="st-998877", account_number="11112222")  # noqa: S106
    structlog.contextvars.bind_contextvars(client_secret="cs-445566", venue="NSE")  # noqa: S106
    try:
        log.info("bound")
        with qlog.correlation_scope("c-1"):
            logging.getLogger("lib").info("stdlib inside")
    finally:
        structlog.contextvars.clear_contextvars()
    first, second = cap.records()
    assert first["session_token"] == REDACTED
    assert first["account_number"] == "****2222"
    assert first["client_secret"] == REDACTED
    assert first["venue"] == "NSE"
    assert second["client_secret"] == REDACTED
    for secret in ("st-998877", "11112222", "cs-445566"):
        assert secret not in cap.text


def test_exception_tuple_and_chained_causes_are_redacted(cap: Capture) -> None:
    try:
        try:
            raise ValueError("inner password=inner-pw-123")
        except ValueError as inner:
            raise RuntimeError("outer") from inner
    except RuntimeError as outer:
        qlog.get_logger("qeq.t").error("chain", exc_info=(type(outer), outer, outer.__traceback__))
    record = cap.records()[0]
    assert "inner-pw-123" not in cap.text
    assert "ValueError" in record["exception"]
    assert "RuntimeError" in record["exception"]


SECRET_WORDS = [
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apiKey",
    "access_key",
    "private_key",
    "credentials",
    "passphrase",
    "authorization",
]
SECRET_TEXT = st.text(
    alphabet=st.characters(min_codepoint=48, max_codepoint=122, categories=["Lu", "Ll", "Nd"]),
    min_size=10,
    max_size=40,
)


@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    word=st.sampled_from(SECRET_WORDS),
    prefix=st.sampled_from(["", "db_", "broker-", "x_", "Upstream"]),
    suffix=st.sampled_from(["", "_value", "-v2", "Hash"]),
    upper=st.booleans(),
    value=SECRET_TEXT,
)
def test_generated_secret_keys_never_reach_the_log(
    word: str, prefix: str, suffix: str, upper: bool, value: str
) -> None:
    key = f"{prefix}{word}{suffix}"
    key = key.upper() if upper else key

    def emit(secret: str) -> Capture:
        cap = Capture().configure()
        log = qlog.get_logger("qeq.prop")
        log.info("evt", **{key: secret})
        log.info("evt", nested={"inner": [{key: secret}]})
        logging.getLogger("lib").info("%s=%s", key, secret)
        return cap

    assume(value not in emit("-").text)  # value must not occur in the record anyway
    cap = emit(value)
    assert value not in cap.text
    assert len(cap.records()) == 3


_TOKEN_SHAPES: list[Callable[[str], str]] = [
    lambda v: f"Bearer {v}",
    lambda v: f"password={v}",
    lambda v: f"api-key: {v}",
    lambda v: f"https://user:{v}@host/path",
    lambda v: f"ghp_{v}{'A' * 30}",
    lambda v: f"sk-{v}{'b' * 20}",
]


@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    shape=st.sampled_from(_TOKEN_SHAPES),
    value=SECRET_TEXT,
    field=st.sampled_from(["note", "event"]),
)
def test_generated_secret_like_values_never_reach_the_log(
    shape: Callable[[str], str], value: str, field: str
) -> None:
    def emit(secret: str) -> Capture:
        cap = Capture().configure()
        text = f"context {shape(secret)} end"
        if field == "event":
            qlog.get_logger("qeq.prop").info(text)
        else:
            qlog.get_logger("qeq.prop").info("evt", note=text, deep=[{"x": text}])
        return cap

    assume(value not in emit("-" * 10).text)
    assert value not in emit(value).text


@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(digits=st.from_regex(r"[0-9]{8,18}", fullmatch=True))
def test_generated_account_numbers_keep_only_last_four(digits: str) -> None:
    cap = Capture().configure()
    qlog.get_logger("qeq.prop").info("evt", account_number=digits, memo=f"account no {digits}")
    record = cap.records()[0]
    assert record["account_number"] == "****" + digits[-4:]
    assert record["memo"] == "account no ****" + digits[-4:]
    assert digits not in cap.text


def test_contributor_guide_sample_line_is_what_the_code_emits() -> None:
    guide = Path(__file__).resolve().parents[3] / "docs" / "CONTRIBUTOR_GUIDE.md"
    text = guide.read_text(encoding="utf-8")
    documented = text.split("```json\n", 1)[1].split("\n```", 1)[0]
    cap = Capture().configure(clock=lambda: datetime(2026, 12, 20, 9, 30, tzinfo=UTC))
    log = qlog.get_logger("qeq.execution")
    with qlog.correlation_scope("run-2026-12-20-001"):
        log.info(
            "order.submitted",
            order_id="ord-17",
            account_number="12345678",
            api_key="demo-value-1",
            note="retry with password=hunter2",
        )
    assert cap.text.strip() == documented
