"""Tests for qeq.core.errors (P1-I03)."""

from __future__ import annotations

import json
import pickle
import re
from pathlib import Path
from typing import Any

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from qeq.core import errors
from qeq.core.errors import (
    REDACTED,
    ConfigurationError,
    ConflictError,
    CurrencyMismatchError,
    DataError,
    DataIntegrityError,
    DataValidationError,
    DomainValidationError,
    LookAheadError,
    NotFoundError,
    NotSupportedError,
    ProviderError,
    QeqError,
    QuarantineError,
    StorageError,
)

EXPECTED_CODES: dict[str, type[QeqError]] = {
    "QEQ_ERROR": QeqError,
    "DOMAIN_VALIDATION": DomainValidationError,
    "CURRENCY_MISMATCH": CurrencyMismatchError,
    "CONFIGURATION": ConfigurationError,
    "LOOK_AHEAD": LookAheadError,
    "NOT_SUPPORTED": NotSupportedError,
    "NOT_FOUND": NotFoundError,
    "CONFLICT": ConflictError,
    "DATA": DataError,
    "DATA_PROVIDER": ProviderError,
    "DATA_VALIDATION": DataValidationError,
    "DATA_INTEGRITY": DataIntegrityError,
    "DATA_QUARANTINE": QuarantineError,
    "DATA_STORAGE": StorageError,
}

FAKE_AWS_KEY = "AKIA" + "ABCDEFGHIJKLMNOP"  # assembled so secret scanners see no literal

SIMPLE = [CurrencyMismatchError, ConfigurationError, LookAheadError, NotSupportedError]


def _all_subclasses(cls: type[QeqError]) -> list[type[QeqError]]:
    out: list[type[QeqError]] = [cls]
    for sub in cls.__subclasses__():
        out.extend(_all_subclasses(sub))
    return out


# --------------------------------------------------------------------------- codes


def test_codes_are_unique_across_the_whole_hierarchy() -> None:
    classes = [c for c in _all_subclasses(QeqError) if c.__module__ == errors.__name__]
    codes = [c.code for c in classes]
    assert len(codes) == len(set(codes))
    assert {c.code: c for c in classes} == EXPECTED_CODES


def test_registry_lists_every_code_sorted() -> None:
    registry = errors.error_codes()
    assert list(registry) == sorted(registry)
    for code, cls in EXPECTED_CODES.items():
        assert registry[code] is cls


def test_codes_are_stable_upper_snake_case_strings() -> None:
    # These values are a public contract: changing one is a breaking change.
    assert {c.code for c in EXPECTED_CODES.values()} == set(EXPECTED_CODES)
    for code in EXPECTED_CODES:
        assert code == code.upper()
        assert " " not in code


def test_subclass_with_duplicate_code_is_rejected() -> None:
    with pytest.raises(TypeError, match="already used by ConfigurationError"):

        class DuplicateError(QeqError):
            code = "CONFIGURATION"

    assert errors.error_codes()["CONFIGURATION"] is ConfigurationError


def test_subclass_must_declare_its_own_code() -> None:
    with pytest.raises(TypeError, match="must declare its own 'code'"):

        class InheritsError(ConfigurationError):
            pass


@pytest.mark.parametrize("bad", ["lower", "Has Space", "", "1LEADING_DIGIT", "TRAILING_", 7])
def test_malformed_code_is_rejected(bad: Any) -> None:
    with pytest.raises(TypeError, match="UPPER_SNAKE_CASE"):
        type("Bad", (QeqError,), {"code": bad})


# --------------------------------------------------------------------------- behaviour


@pytest.mark.parametrize("cls", SIMPLE)
def test_subclasses_are_qeq_errors_and_exceptions(cls: type[QeqError]) -> None:
    error = cls("went wrong")
    assert isinstance(error, QeqError)
    assert isinstance(error, Exception)
    with pytest.raises(QeqError) as caught:
        raise error
    assert caught.value.code == cls.code


def test_str_and_repr_are_stable() -> None:
    error = CurrencyMismatchError("cannot add USD to EUR", details={"left": "USD", "right": "EUR"})
    assert str(error) == "[CURRENCY_MISMATCH] cannot add USD to EUR"
    assert repr(error) == (
        "CurrencyMismatchError(code='CURRENCY_MISMATCH', message='cannot add USD to EUR', "
        "details={'left': 'USD', 'right': 'EUR'})"
    )
    assert error.args == ("cannot add USD to EUR",)


def test_serialisation_is_deterministic_and_exact() -> None:
    error = NotSupportedError("asset class not supported", details={"b": [1, 2.5], "a": None})
    expected = (
        '{"code":"NOT_SUPPORTED","details":{"a":null,"b":[1,2.5]},'
        '"message":"asset class not supported"}'
    )
    assert error.to_json() == expected
    assert (
        NotSupportedError("asset class not supported", details={"a": None, "b": [1, 2.5]}).to_json()
        == expected
    )
    assert error.to_dict() == json.loads(expected)


def test_domain_validation_error_carries_its_field_path() -> None:
    error = DomainValidationError("legs[0].quantity", "must be positive", details={"value": -1})
    assert error.field_path == "legs[0].quantity"
    assert str(error) == "[DOMAIN_VALIDATION] legs[0].quantity: must be positive"
    assert error.to_dict() == {
        "code": "DOMAIN_VALIDATION",
        "field_path": "legs[0].quantity",
        "message": "must be positive",
        "details": {"value": -1},
    }
    assert repr(error) == (
        "DomainValidationError(code='DOMAIN_VALIDATION', field_path='legs[0].quantity', "
        "message='must be positive', details={'value': -1})"
    )


@pytest.mark.parametrize("path", ["price", "price.amount", "legs[0]", "legs[0].qty", "a_1.b[2][3]"])
def test_valid_field_paths(path: str) -> None:
    assert DomainValidationError(path, "bad").field_path == path


@pytest.mark.parametrize("path", ["", ".a", "a.", "a..b", "a[x]", "a b", "1a", "a[-1]"])
def test_invalid_field_paths_are_rejected(path: str) -> None:
    with pytest.raises(ValueError, match="field_path"):
        DomainValidationError(path, "bad")


def test_field_path_must_be_a_string() -> None:
    with pytest.raises(TypeError, match="field_path"):
        DomainValidationError(3, "bad")  # type: ignore[arg-type]


def test_details_are_preserved_without_coercion() -> None:
    details: dict[str, Any] = {
        "flag": True,
        "count": 1,
        "ratio": 0.5,
        "name": "x",
        "none": None,
        "items": [1, "two", [3.0]],
        "nested": {"k": {"deep": False}},
    }
    error = ConfigurationError("bad config", details=details)
    got: Any = error.details
    assert got == details
    assert type(got["flag"]) is bool
    assert type(got["count"]) is int
    assert type(got["items"][2]) is list


def test_details_are_copied_in_and_out() -> None:
    details: dict[str, Any] = {"items": [1, 2]}
    error = ConfigurationError("bad", details=details)
    details["items"].append(3)
    assert error.details == {"items": [1, 2]}
    copy_out: Any = error.details
    copy_out["items"].append(4)
    assert error.details == {"items": [1, 2]}


@pytest.mark.parametrize(
    ("details", "exc", "fragment"),
    [
        ({"t": (1, 2)}, TypeError, "tuple"),
        ({"s": {1}}, TypeError, "set"),
        ({"o": object()}, TypeError, "object"),
        ({"d": {1: "x"}}, TypeError, "key 1"),
        ({"f": float("nan")}, ValueError, "non-finite"),
        ({"f": float("inf")}, ValueError, "non-finite"),
        ({"n": [{"deep": b"bytes"}]}, TypeError, "details.n[0].deep"),
    ],
)
def test_non_json_details_are_rejected(details: Any, exc: type[Exception], fragment: str) -> None:
    with pytest.raises(exc, match=fragment.replace("[", r"\[").replace("]", r"\]")):
        ConfigurationError("bad", details=details)


@pytest.mark.parametrize("details", [["a"], "text", 3])
def test_details_must_be_a_mapping(details: Any) -> None:
    with pytest.raises(TypeError, match="details must be a mapping"):
        ConfigurationError("bad", details=details)


@pytest.mark.parametrize(
    ("message", "exc"), [("", ValueError), ("   ", ValueError), (None, TypeError), (5, TypeError)]
)
def test_invalid_messages_are_rejected(message: Any, exc: type[Exception]) -> None:
    with pytest.raises(exc, match="message"):
        QeqError(message)


def test_errors_survive_pickling() -> None:
    error = DomainValidationError("a.b", "bad", details={"x": 1})
    clone = pickle.loads(pickle.dumps(error))  # noqa: S301 - round-trips our own object
    assert type(clone) is DomainValidationError
    assert clone.to_json() == error.to_json()
    assert str(clone) == str(error)
    assert clone.args == error.args


# --------------------------------------------------------------------------- secrets


def test_secret_keys_in_details_are_redacted() -> None:
    error = ConfigurationError(
        "bad broker settings",
        details={
            "api_key": "AK-123456",
            "DB_PASSWORD": "hunter2",
            "nested": {"clientSecret": "cs-1", "list": [{"x-auth-token": "tok"}]},
            "host": "broker.example",
        },
    )
    text = error.to_json() + str(error) + repr(error)
    for secret in ("AK-123456", "hunter2", "cs-1", 'tok"'):
        assert secret not in text
    assert error.details["host"] == "broker.example"
    assert error.details["api_key"] == REDACTED
    assert error.details["nested"] == {
        "clientSecret": REDACTED,
        "list": [{"x-auth-token": REDACTED}],
    }


def test_secret_patterns_in_message_and_detail_values_are_redacted() -> None:
    error = ConfigurationError(
        "login failed: password=hunter2 for postgres://qeq:s3cret@db/qeq",
        details={"header": "Authorization: Bearer abcdefghijklmnop", "aws": FAKE_AWS_KEY},
    )
    text = error.to_json() + str(error) + repr(error) + "".join(map(str, error.args))
    for secret in ("hunter2", "s3cret", "abcdefghijklmnop", FAKE_AWS_KEY):
        assert secret not in text, secret


def test_account_numbers_keep_only_last_four_characters() -> None:
    error = DomainValidationError(
        "account",
        "unknown account number: 9876543210",
        details={
            "account_number": "1234567890",
            "iban": "GB82 WEST 1234 5698 7654 32",
            "short": "x",
        },
    )
    assert error.details["account_number"] == "****7890"
    assert error.details["iban"] == "****5432"
    assert error.message == "unknown account number: ****3210"
    for full in ("1234567890", "9876543210", "56987654"):
        assert full not in error.to_json()


@pytest.mark.parametrize(
    ("value", "masked"),
    [("1234", "****"), ("12345", "****2345"), ("", "****"), ("12-34 56", "****3456")],
)
def test_mask_account_number(value: str, masked: str) -> None:
    assert errors.mask_account_number(value) == masked


@pytest.mark.parametrize(
    "key",
    [
        "password",
        "DB_PASSWORD",
        "apiKey",
        "x-api-key",
        "client_secret",
        "refresh_token",
        "Authorization",
        "session_cookie",
        "pin",
    ],
)
def test_secret_key_detection(key: str) -> None:
    assert errors.is_secret_key(key)


@pytest.mark.parametrize(
    "key", ["dbpassword", "UpstreamToken", "mysecret", "xApiKey", "auth", "sessionId", "user_pin"]
)
def test_secret_words_joined_to_other_words_are_detected(key: str) -> None:
    assert errors.is_secret_key(key)


@pytest.mark.parametrize(
    "key", ["author", "account_id", "pinned", "host", "passage", "authority", "otpauth_url"]
)
def test_non_secret_keys_are_not_flagged(key: str) -> None:
    assert not errors.is_secret_key(key)


SECRET_WORDS = ["password", "secret", "token", "api_key", "apikey", "credential", "passphrase"]


@given(
    word=st.sampled_from(SECRET_WORDS),
    prefix=st.from_regex(r"[a-z]{0,6}", fullmatch=True),
    upper=st.booleans(),
    value=st.text(
        alphabet=st.characters(min_codepoint=33, max_codepoint=126), min_size=8, max_size=40
    ),
)
def test_generated_secret_keys_never_expose_their_values(
    word: str, prefix: str, upper: bool, value: str
) -> None:
    key = f"{prefix}_{word}" if prefix else word
    key = key.upper() if upper else key
    baseline = ConfigurationError("bad", details={key: "-", "wrapper": {key: ["-"]}})
    assume(value not in baseline.to_json() + repr(baseline))  # e.g. "CONFIGUR" is in the code
    error = ConfigurationError("bad", details={key: value, "wrapper": {key: [value]}})
    assert value not in error.to_json()
    assert value not in repr(error)


def test_redaction_is_idempotent() -> None:
    once = errors.redact_text(
        "password=hunter2 Bearer abcdefghijkl postgres://a:b@c account no 12345678"
    )
    assert errors.redact_text(once) == once
    assert "hunter2" not in once


def test_contributor_guide_error_table_matches_the_code() -> None:
    guide = Path(__file__).resolve().parents[3] / "docs" / "CONTRIBUTOR_GUIDE.md"
    rows = re.findall(r"^\| `([A-Z_]+)` \| `(\w+)` \|", guide.read_text(encoding="utf-8"), re.M)
    assert {code: name for code, name in rows} == {
        code: cls.__name__ for code, cls in errors.error_codes().items()
    }


# Review finding 2 (P1-I03): free text now follows is_secret_key() exactly.


@pytest.mark.parametrize(
    "text",
    [
        "auth=v4lue-123",
        "x-auth: v4lue-123",
        "session=v4lue-123",
        "sessionId: v4lue-123",
        "otp=v4lue-123",
        "login_otp: v4lue-123",
        "pin=v4lue-123",
        "card_pin: v4lue-123",
        '{"auth": "v4lue-123"}',
    ],
)
def test_whole_word_secret_keys_in_text(text: str) -> None:
    redacted = errors.redact_text(f"before {text} after")
    assert "v4lue-123" not in redacted
    assert REDACTED in redacted
    error = ConfigurationError(f"before {text} after")
    assert "v4lue-123" not in error.to_json()


@pytest.mark.parametrize(
    "text", ["author=bob", "authority: high", "pinned=true", "sessions=3", "option=2", "spin: fast"]
)
def test_ordinary_keys_in_text_are_untouched(text: str) -> None:
    assert errors.redact_text(text) == text


def test_a_non_secret_key_does_not_hide_a_secret_key_after_it() -> None:
    assert errors.redact_text("failed: password=hunter2 user=bob") == (
        f"failed: password={REDACTED} user=bob"
    )
    assert errors.redact_text("a=b=auth=zz99yy") == f"a=b=auth={REDACTED}"
