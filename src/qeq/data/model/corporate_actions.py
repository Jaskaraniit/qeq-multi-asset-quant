"""Corporate-action records (P1-I12; DATA §4.8).

A :class:`CorporateAction` is validated as one record: its ratio, cash amount and new
instrument must fit its type. It is never applied: adjustment and processing are
DATA §8 (Phase 2 and Phase 5).

Version 2 of the schema (P2-I02; P2-D04) says when the action became publicly known, which
is not when QEQ recorded it, and adds two facts that a price adjustment needs: whether the
action was cancelled, and on which share basis a cash amount is stated. A version 1 record
decodes with availability ``UNKNOWN``, because version 1 never stated it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Final, cast

from qeq.core.enums import AvailabilityClass, CorporateActionType
from qeq.core.ids import CorporateActionId, InstrumentId
from qeq.core.money import Money, _to_decimal
from qeq.core.serialization import Reader, SchemaRegistry
from qeq.data.model._common import (
    availability,
    batch_id,
    fail,
    instant,
    money_data,
    money_from,
    revision,
)
from qeq.data.model.knowledge import rule_id

__all__ = [
    "CORPORATE_ACTION_SCHEMA",
    "CashBasis",
    "CorporateAction",
    "register_corporate_action_types",
]

T = CorporateActionType
#: Types that carry a ratio (new : old).
RATIO_TYPES: Final = frozenset(
    {T.STOCK_DIVIDEND, T.SPLIT, T.REVERSE_SPLIT, T.BONUS, T.RIGHTS, T.SPIN_OFF, T.MERGER_STOCK}
)
#: Types that must carry a cash amount, and those that may.
CASH_REQUIRED: Final = frozenset(
    {T.CASH_DIVIDEND, T.SPECIAL_DIVIDEND, T.RETURN_OF_CAPITAL, T.MERGER_CASH}
)
CASH_OPTIONAL: Final = frozenset({T.RIGHTS, T.MERGER_STOCK})
#: Types that name a new instrument.
NEW_INSTRUMENT: Final = frozenset({T.SPIN_OFF, T.MERGER_STOCK})


class CashBasis(StrEnum):
    """The share count that a cash amount per share refers to, when a split or bonus has
    the same ex-date. Without such an action the two are equal."""

    PRE_SPLIT = "pre_split"
    POST_SPLIT = "post_split"


@dataclass(frozen=True, slots=True)
class CorporateAction:
    """One corporate action on one instrument (DATA §4.8). ``ratio_numerator :
    ratio_denominator`` is new : old. ``available_at`` is when the public could know this
    revision; ``recorded_at`` is when QEQ recorded it and never decides visibility."""

    ca_id: CorporateActionId
    instrument_id: InstrumentId
    type: CorporateActionType
    ex_date: date
    recorded_at: datetime
    batch_id: str
    revision: int
    announcement_date: date | None = None
    record_date: date | None = None
    pay_date: date | None = None
    ratio_numerator: int | None = None
    ratio_denominator: int | None = None
    cash_amount: Money | None = None
    new_instrument_id: InstrumentId | None = None
    withholding_tax_rate: Decimal | None = None
    available_at: datetime | None = None
    availability_class: AvailabilityClass = AvailabilityClass.UNKNOWN
    availability_rule: str | None = None
    cancelled: bool = False
    cash_basis: CashBasis | None = None

    def __post_init__(self) -> None:
        path = "corporate_action"
        if not isinstance(self.ca_id, CorporateActionId):
            raise fail(f"{path}.ca_id", "ca_id is a CorporateActionId", "not_corporate_action_id")
        if not isinstance(self.instrument_id, InstrumentId):
            raise fail(
                f"{path}.instrument_id", "instrument_id is an InstrumentId", "not_instrument_id"
            )
        kind: object = self.type
        if not isinstance(kind, CorporateActionType):
            raise fail(f"{path}.type", "type is a CorporateActionType member", "invalid_type")
        for name in ("ex_date", "announcement_date", "record_date", "pay_date"):
            value: object = getattr(self, name)
            if not (type(value) is date or (value is None and name != "ex_date")):
                raise fail(f"{path}.{name}", f"{name} is a date", "not_date")
        if self.announcement_date is not None and self.announcement_date > self.ex_date:
            raise fail(
                f"{path}.announcement_date",
                "announcement is not after the ex-date",
                "announced_after_ex",
            )
        self._check_ratio(kind, path)
        self._check_cash(kind, path)
        new: object = self.new_instrument_id
        if kind in NEW_INSTRUMENT:
            if not isinstance(new, InstrumentId):
                raise fail(
                    f"{path}.new_instrument_id",
                    f"a {kind.value} names the new instrument",
                    "missing_new_instrument",
                )
            if new == self.instrument_id:
                raise fail(
                    f"{path}.new_instrument_id",
                    "the new instrument differs from the old",
                    "same_instrument",
                )
        elif new is not None:
            raise fail(
                f"{path}.new_instrument_id",
                f"a {kind.value} has no new instrument",
                "unexpected_new_instrument",
            )
        object.__setattr__(self, "recorded_at", instant(self.recorded_at, f"{path}.recorded_at"))
        batch_id(self.batch_id, path)
        revision(self.revision, path)
        self._check_version_2(path)

    def _check_version_2(self, path: str) -> None:
        known = availability(self.available_at, self.availability_class, path)
        object.__setattr__(self, "available_at", known)
        if self.availability_class is AvailabilityClass.MODELLED:
            rule_id(self.availability_rule, f"{path}.availability_rule")
        elif self.availability_rule is not None:
            raise fail(
                f"{path}.availability_rule", "only a modelled time names a rule", "unexpected_rule"
            )
        flag: object = self.cancelled
        if type(flag) is not bool:
            raise fail(f"{path}.cancelled", "cancelled is a bool", "not_bool")
        basis: object = self.cash_basis
        if basis is not None and (not isinstance(basis, CashBasis) or self.cash_amount is None):
            raise fail(
                f"{path}.cash_basis", "a CashBasis, only with a cash amount", "invalid_cash_basis"
            )

    def _check_ratio(self, kind: CorporateActionType, path: str) -> None:
        numerator: object = self.ratio_numerator
        denominator: object = self.ratio_denominator
        if kind not in RATIO_TYPES:
            if numerator is not None or denominator is not None:
                raise fail(
                    f"{path}.ratio_numerator", f"a {kind.value} has no ratio", "unexpected_ratio"
                )
            return
        if type(numerator) is not int or numerator <= 0:
            raise fail(
                f"{path}.ratio_numerator",
                f"a {kind.value} needs a positive integer ratio",
                "invalid_ratio",
            )
        if type(denominator) is not int or denominator <= 0:
            raise fail(
                f"{path}.ratio_denominator",
                f"a {kind.value} needs a positive integer ratio",
                "invalid_ratio",
            )
        if kind is T.SPLIT and numerator <= denominator:
            raise fail(
                f"{path}.ratio_numerator", "a split has more new shares than old", "invalid_ratio"
            )
        if kind is T.REVERSE_SPLIT and numerator >= denominator:
            raise fail(
                f"{path}.ratio_numerator",
                "a reverse split has fewer new shares than old",
                "invalid_ratio",
            )

    def _check_cash(self, kind: CorporateActionType, path: str) -> None:
        cash: object = self.cash_amount
        if cash is None:
            if kind in CASH_REQUIRED:
                raise fail(
                    f"{path}.cash_amount", f"a {kind.value} needs a cash amount", "missing_cash"
                )
        elif kind not in CASH_REQUIRED | CASH_OPTIONAL:
            raise fail(
                f"{path}.cash_amount", f"a {kind.value} has no cash amount", "unexpected_cash"
            )
        elif not isinstance(cash, Money) or cash.amount <= 0:
            raise fail(f"{path}.cash_amount", "the cash amount is positive Money", "invalid_cash")
        rate: object = self.withholding_tax_rate
        if rate is not None:
            if cash is None:
                raise fail(
                    f"{path}.withholding_tax_rate",
                    "withholding needs a cash amount",
                    "unexpected_withholding",
                )
            number = _to_decimal(rate, f"{path}.withholding_tax_rate")
            if not 0 <= number <= 1:
                raise fail(
                    f"{path}.withholding_tax_rate", "a rate from 0 to 1", "invalid_withholding"
                )
            object.__setattr__(self, "withholding_tax_rate", number)


# --------------------------------------------------------------------------- serialization

CORPORATE_ACTION_SCHEMA: Final = "qeq.data.corporate_action"


def _encode(obj: object) -> dict[str, object]:
    if not isinstance(obj, CorporateAction):
        raise fail("value", "expected a CorporateAction", "wrong_type")
    return {
        "announcement_date": obj.announcement_date,
        "batch_id": obj.batch_id,
        "ca_id": str(obj.ca_id),
        "cash_amount": money_data(obj.cash_amount),
        "ex_date": obj.ex_date,
        "instrument_id": str(obj.instrument_id),
        "new_instrument_id": None if obj.new_instrument_id is None else str(obj.new_instrument_id),
        "pay_date": obj.pay_date,
        "ratio_denominator": obj.ratio_denominator,
        "ratio_numerator": obj.ratio_numerator,
        "record_date": obj.record_date,
        "recorded_at": obj.recorded_at,
        "revision": obj.revision,
        "type": obj.type,
        "withholding_tax_rate": obj.withholding_tax_rate,
    }


def _encode_v1(obj: object) -> dict[str, object]:
    data = _encode(obj)
    if isinstance(obj, CorporateAction) and (
        obj.availability_class is not AvailabilityClass.UNKNOWN
        or obj.cancelled
        or obj.cash_basis is not None
    ):
        raise fail(
            "corporate_action", "version 1 cannot hold these fields; use version 2", "needs_v2"
        )
    return data


def _encode_v2(obj: object) -> dict[str, object]:
    data = _encode(obj)
    action = cast(CorporateAction, obj)  # _encode checked it
    return data | {
        "availability_class": action.availability_class,
        "availability_rule": action.availability_rule,
        "available_at": action.available_at,
        "cancelled": action.cancelled,
        "cash_basis": action.cash_basis,
    }


_V1_FIELDS: Final = (
    "announcement_date",
    "batch_id",
    "ca_id",
    "cash_amount",
    "ex_date",
    "instrument_id",
    "new_instrument_id",
    "pay_date",
    "ratio_denominator",
    "ratio_numerator",
    "record_date",
    "recorded_at",
    "revision",
    "type",
    "withholding_tax_rate",
)


def _decode_v1(reader: Reader) -> CorporateAction:
    return _action(reader.fields(*_V1_FIELDS))


def _decode_v2(reader: Reader) -> CorporateAction:
    f = reader.fields(
        *_V1_FIELDS,
        "availability_class",
        "availability_rule",
        "available_at",
        "cancelled",
        "cash_basis",
    )
    known, rule, basis = f["available_at"], f["availability_rule"], f["cash_basis"]
    return replace(
        _action(f),
        available_at=None if known.is_null() else known.as_instant(),
        availability_class=f["availability_class"].as_enum(AvailabilityClass),
        availability_rule=None if rule.is_null() else rule.as_str(),
        cancelled=f["cancelled"].as_bool(),
        cash_basis=None if basis.is_null() else basis.as_enum(CashBasis),
    )


def _action(f: Mapping[str, Reader]) -> CorporateAction:
    def optional_date(r: Reader) -> date | None:
        return None if r.is_null() else r.as_date()

    def optional_int(r: Reader) -> int | None:
        return None if r.is_null() else r.as_int()

    new = f["new_instrument_id"]
    rate = f["withholding_tax_rate"]
    return CorporateAction(
        ca_id=CorporateActionId.from_str(f["ca_id"].as_str()),
        instrument_id=InstrumentId.from_str(f["instrument_id"].as_str()),
        type=f["type"].as_enum(CorporateActionType),
        ex_date=f["ex_date"].as_date(),
        recorded_at=f["recorded_at"].as_instant(),
        batch_id=f["batch_id"].as_str(),
        revision=f["revision"].as_int(),
        announcement_date=optional_date(f["announcement_date"]),
        record_date=optional_date(f["record_date"]),
        pay_date=optional_date(f["pay_date"]),
        ratio_numerator=optional_int(f["ratio_numerator"]),
        ratio_denominator=optional_int(f["ratio_denominator"]),
        cash_amount=money_from(f["cash_amount"]),
        new_instrument_id=None if new.is_null() else InstrumentId.from_str(new.as_str()),
        withholding_tax_rate=None if rate.is_null() else rate.as_decimal(),
    )


def register_corporate_action_types(registry: SchemaRegistry) -> None:
    """Register ``qeq.data.corporate_action``, versions 1 and 2."""
    registry.register(CORPORATE_ACTION_SCHEMA, 1, _encode_v1, _decode_v1)
    registry.register(CORPORATE_ACTION_SCHEMA, 2, _encode_v2, _decode_v2)
