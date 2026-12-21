"""Order intent, execution-report and fill records (P1-I13; EXEC §5.1, §5.2).

Immutable records only. There is no order status, no state machine and no
transition function here: an order's status is a projection of the journal (EXEC
§5.3, ADR-0016) and belongs to the order management system (P9).
``tests/static/test_execution_has_no_state_logic.py`` keeps it that way.

``OrderIntent.mode`` has no default: a live (or paper) order must say so explicitly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from qeq.assets.base import ContractSpec, contract_spec_data, contract_spec_from, is_multiple_of
from qeq.core.codecs import (
    money_data,
    money_from,
    price_data,
    price_from,
    quantity_data,
    quantity_from,
    required,
)
from qeq.core.enums import OrderMode, OrderOrigin, OrderType, ReportType, Side, TimeInForce
from qeq.core.errors import DomainValidationError
from qeq.core.ids import AccountId, ClientOrderId, ExecutionId, InstrumentId, OrderId, PortfolioId
from qeq.core.money import Money
from qeq.core.quantity import Price, Quantity
from qeq.core.serialization import Reader, SchemaRegistry
from qeq.core.time import utc_instant

__all__ = [
    "EXECUTION_REPORT_SCHEMA",
    "FILL_SCHEMA",
    "ORDER_INTENT_SCHEMA",
    "ExecutionReportRecord",
    "Fill",
    "OrderIntent",
    "register_order_types",
]

_TEXT: Final = re.compile(r"[\x21-\x7e]{1,128}", re.ASCII)
_HEX64: Final = re.compile(r"[0-9a-f]{64}", re.ASCII)
_NEEDS_LIMIT: Final = frozenset({OrderType.LIMIT, OrderType.STOP_LIMIT})
_NEEDS_STOP: Final = frozenset({OrderType.STOP, OrderType.STOP_LIMIT})
_FILL_TYPES: Final = frozenset({ReportType.FILL, ReportType.TRADE_BUST})


def _fail(path: str, message: str, reason: str) -> DomainValidationError:
    return DomainValidationError(path, message, details={"reason": reason})


def _is(value: object, cls: type, path: str, reason: str) -> None:
    if not isinstance(value, cls):
        raise _fail(path, f"expected {cls.__name__}", reason)


def _text(value: object, path: str, *, optional: bool = False) -> None:
    if value is None and optional:
        return
    if not isinstance(value, str) or not _TEXT.fullmatch(value):
        raise _fail(path, "1-128 printable ASCII characters, no spaces", "invalid_text")


def _instant(value: object, path: str) -> datetime:
    if not isinstance(value, datetime):
        raise _fail(path, "a timezone-aware datetime", "not_datetime")
    return utc_instant(value, field_path=path)


def _fees(value: object, path: str) -> None:
    if not isinstance(value, tuple) or not all(isinstance(fee, Money) for fee in value):
        raise _fail(path, "fees is a tuple of Money (rebates may be negative)", "invalid_fees")


@dataclass(frozen=True, slots=True)
class OrderIntent:
    """What a strategy or a person asked to trade (EXEC §5.1, intent fields only).

    ``spec`` is the contract specification the order was checked against: the
    quantity is positive, in its unit and on its increment; prices use its currency
    and convention. A limit or stop-limit order has a limit price; a stop or
    stop-limit order has a stop price; other prices are absent.
    """

    order_id: OrderId
    client_order_id: ClientOrderId
    account_id: AccountId
    portfolio_id: PortfolioId
    instrument_id: InstrumentId
    spec: ContractSpec
    side: Side
    quantity: Quantity
    order_type: OrderType
    tif: TimeInForce
    decision_time: datetime
    mode: OrderMode
    origin: OrderOrigin
    limit_price: Price | None = None
    stop_price: Price | None = None
    reference_price: Price | None = None
    parent_order_id: OrderId | None = None
    strategy_version_id: str | None = None

    def __post_init__(self) -> None:
        p = "order"
        _is(self.order_id, OrderId, f"{p}.order_id", "not_order_id")
        _is(self.client_order_id, ClientOrderId, f"{p}.client_order_id", "not_client_order_id")
        _is(self.account_id, AccountId, f"{p}.account_id", "not_account_id")
        _is(self.portfolio_id, PortfolioId, f"{p}.portfolio_id", "not_portfolio_id")
        _is(self.instrument_id, InstrumentId, f"{p}.instrument_id", "not_instrument_id")
        _is(self.spec, ContractSpec, f"{p}.spec", "not_contract_spec")
        _is(self.side, Side, f"{p}.side", "invalid_side")
        _is(self.order_type, OrderType, f"{p}.order_type", "invalid_order_type")
        _is(self.tif, TimeInForce, f"{p}.tif", "invalid_tif")
        _is(self.mode, OrderMode, f"{p}.mode", "invalid_mode")
        _is(self.origin, OrderOrigin, f"{p}.origin", "invalid_origin")
        quantity: object = self.quantity
        if not isinstance(quantity, Quantity) or quantity.unit is not self.spec.quantity_unit:
            raise _fail(
                f"{p}.quantity", f"a quantity in {self.spec.quantity_unit.value}", "unit_mismatch"
            )
        if quantity.value <= 0:
            raise _fail(
                f"{p}.quantity",
                "an order quantity is positive (the side gives the direction)",
                "not_positive",
            )
        if not is_multiple_of(quantity.value, self.spec.quantity_increment):
            raise _fail(
                f"{p}.quantity",
                f"the quantity is a multiple of the increment {self.spec.quantity_increment}",
                "off_increment",
            )
        for name in ("limit_price", "stop_price", "reference_price"):
            price: object = getattr(self, name)
            if price is None:
                continue
            if (
                not isinstance(price, Price)
                or price.currency != self.spec.quote_currency
                or price.convention is not self.spec.price_convention
            ):
                raise _fail(
                    f"{p}.{name}",
                    "a Price in the contract's currency and convention",
                    "price_mismatch",
                )
        if (self.limit_price is None) == (self.order_type in _NEEDS_LIMIT):
            needed = self.order_type in _NEEDS_LIMIT
            raise _fail(
                f"{p}.limit_price",
                f"a {self.order_type.value} order {'needs' if needed else 'has no'} limit price",
                "missing_limit_price" if needed else "unexpected_limit_price",
            )
        if (self.stop_price is None) == (self.order_type in _NEEDS_STOP):
            needed = self.order_type in _NEEDS_STOP
            raise _fail(
                f"{p}.stop_price",
                f"a {self.order_type.value} order {'needs' if needed else 'has no'} stop price",
                "missing_stop_price" if needed else "unexpected_stop_price",
            )
        object.__setattr__(
            self, "decision_time", _instant(self.decision_time, f"{p}.decision_time")
        )
        parent: object = self.parent_order_id
        if parent is not None:
            _is(parent, OrderId, f"{p}.parent_order_id", "not_order_id")
            if parent == self.order_id:
                raise _fail(f"{p}.parent_order_id", "an order is not its own parent", "self_parent")
        _text(self.strategy_version_id, f"{p}.strategy_version_id", optional=True)


@dataclass(frozen=True, slots=True)
class ExecutionReportRecord:
    """One broker message as journaled, facts only (EXEC §5.2).

    Fills and trade busts carry ``broker_exec_id``, a positive ``last_quantity`` and a
    ``last_price``; other report types carry neither. Quantities share one unit and are
    not negative. ``payload_sha256`` is the lowercase hex SHA-256 of the raw message.
    """

    journal_sequence: int
    account_id: AccountId
    broker: str
    report_type: ReportType
    received_at: datetime
    payload_sha256: str
    broker_order_id: str | None = None
    client_order_id: ClientOrderId | None = None
    broker_exec_id: str | None = None
    broker_sequence: int | None = None
    broker_timestamp: datetime | None = None
    last_quantity: Quantity | None = None
    last_price: Price | None = None
    cumulative_quantity: Quantity | None = None
    leaves_quantity: Quantity | None = None
    fees: tuple[Money, ...] = ()

    def __post_init__(self) -> None:
        p = "report"
        sequence: object = self.journal_sequence
        if type(sequence) is not int or sequence < 1:
            raise _fail(f"{p}.journal_sequence", "an int of at least 1", "invalid_sequence")
        _is(self.account_id, AccountId, f"{p}.account_id", "not_account_id")
        _text(self.broker, f"{p}.broker")
        _is(self.report_type, ReportType, f"{p}.report_type", "invalid_report_type")
        object.__setattr__(self, "received_at", _instant(self.received_at, f"{p}.received_at"))
        payload: object = self.payload_sha256
        if not isinstance(payload, str) or not _HEX64.fullmatch(payload):
            raise _fail(f"{p}.payload_sha256", "64 lowercase hex characters", "invalid_hash")
        _text(self.broker_order_id, f"{p}.broker_order_id", optional=True)
        if self.client_order_id is not None:
            _is(self.client_order_id, ClientOrderId, f"{p}.client_order_id", "not_client_order_id")
        _text(self.broker_exec_id, f"{p}.broker_exec_id", optional=True)
        broker_sequence: object = self.broker_sequence
        if broker_sequence is not None and (
            type(broker_sequence) is not int or broker_sequence < 0
        ):
            raise _fail(f"{p}.broker_sequence", "an int of at least 0", "invalid_sequence")
        if self.broker_timestamp is not None:
            object.__setattr__(
                self, "broker_timestamp", _instant(self.broker_timestamp, f"{p}.broker_timestamp")
            )
        is_fill = self.report_type in _FILL_TYPES
        if is_fill:
            if self.broker_exec_id is None:
                raise _fail(
                    f"{p}.broker_exec_id",
                    "a fill or bust has a broker execution ID",
                    "missing_exec_id",
                )
            if self.last_quantity is None or self.last_price is None:
                raise _fail(
                    f"{p}.last_quantity",
                    "a fill or bust has a quantity and a price",
                    "missing_fill_values",
                )
        elif self.last_quantity is not None or self.last_price is not None:
            raise _fail(
                f"{p}.last_quantity",
                "only fills and busts carry a last quantity and price",
                "unexpected_fill_values",
            )
        units = set()
        for name in ("last_quantity", "cumulative_quantity", "leaves_quantity"):
            value: object = getattr(self, name)
            if value is None:
                continue
            if not isinstance(value, Quantity) or value.value < 0:
                raise _fail(f"{p}.{name}", "a non-negative Quantity", "invalid_quantity")
            units.add(value.unit)
        if len(units) > 1:
            raise _fail(f"{p}.cumulative_quantity", "all quantities use one unit", "unit_mismatch")
        if is_fill and self.last_quantity is not None and self.last_quantity.is_zero():
            raise _fail(f"{p}.last_quantity", "a fill quantity is positive", "invalid_quantity")
        if self.last_price is not None:
            _is(self.last_price, Price, f"{p}.last_price", "not_price")
        _fees(self.fees, f"{p}.fees")


@dataclass(frozen=True, slots=True)
class Fill:
    """A unique execution of an order (EXEC §5.2): what was traded, at what price, when."""

    execution_id: ExecutionId
    order_id: OrderId
    account_id: AccountId
    instrument_id: InstrumentId
    side: Side
    quantity: Quantity
    price: Price
    executed_at: datetime
    broker_exec_id: str
    fees: tuple[Money, ...] = ()

    def __post_init__(self) -> None:
        p = "fill"
        _is(self.execution_id, ExecutionId, f"{p}.execution_id", "not_execution_id")
        _is(self.order_id, OrderId, f"{p}.order_id", "not_order_id")
        _is(self.account_id, AccountId, f"{p}.account_id", "not_account_id")
        _is(self.instrument_id, InstrumentId, f"{p}.instrument_id", "not_instrument_id")
        _is(self.side, Side, f"{p}.side", "invalid_side")
        quantity: object = self.quantity
        if not isinstance(quantity, Quantity) or quantity.value <= 0:
            raise _fail(f"{p}.quantity", "a positive Quantity", "invalid_quantity")
        _is(self.price, Price, f"{p}.price", "not_price")
        object.__setattr__(self, "executed_at", _instant(self.executed_at, f"{p}.executed_at"))
        _text(self.broker_exec_id, f"{p}.broker_exec_id")
        _fees(self.fees, f"{p}.fees")


# --------------------------------------------------------------------------- serialization

ORDER_INTENT_SCHEMA: Final = "qeq.execution.order_intent"
EXECUTION_REPORT_SCHEMA: Final = "qeq.execution.execution_report"
FILL_SCHEMA: Final = "qeq.execution.fill"


def _id(value: object) -> str | None:
    return None if value is None else str(value)


def _fees_data(fees: tuple[Money, ...]) -> list[object]:
    return [money_data(fee) for fee in fees]


def _fees_from(reader: Reader) -> tuple[Money, ...]:
    return tuple(required(money_from(item), "fees") for item in reader.as_list())


def _encode_order(obj: object) -> dict[str, object]:
    if not isinstance(obj, OrderIntent):
        raise _fail("value", "expected an OrderIntent", "wrong_type")
    return {
        "account_id": str(obj.account_id),
        "client_order_id": str(obj.client_order_id),
        "decision_time": obj.decision_time,
        "instrument_id": str(obj.instrument_id),
        "limit_price": price_data(obj.limit_price),
        "mode": obj.mode,
        "order_id": str(obj.order_id),
        "order_type": obj.order_type,
        "origin": obj.origin,
        "parent_order_id": _id(obj.parent_order_id),
        "portfolio_id": str(obj.portfolio_id),
        "quantity": quantity_data(obj.quantity),
        "reference_price": price_data(obj.reference_price),
        "side": obj.side,
        "spec": contract_spec_data(obj.spec),
        "stop_price": price_data(obj.stop_price),
        "strategy_version_id": obj.strategy_version_id,
        "tif": obj.tif,
    }


def _decode_order(r: Reader) -> OrderIntent:
    f = r.fields(
        "account_id",
        "client_order_id",
        "decision_time",
        "instrument_id",
        "limit_price",
        "mode",
        "order_id",
        "order_type",
        "origin",
        "parent_order_id",
        "portfolio_id",
        "quantity",
        "reference_price",
        "side",
        "spec",
        "stop_price",
        "strategy_version_id",
        "tif",
    )
    parent = f["parent_order_id"]
    strategy = f["strategy_version_id"]
    return OrderIntent(
        order_id=OrderId.from_str(f["order_id"].as_str()),
        client_order_id=ClientOrderId.from_str(f["client_order_id"].as_str()),
        account_id=AccountId.from_str(f["account_id"].as_str()),
        portfolio_id=PortfolioId.from_str(f["portfolio_id"].as_str()),
        instrument_id=InstrumentId.from_str(f["instrument_id"].as_str()),
        spec=contract_spec_from(f["spec"]),
        side=f["side"].as_enum(Side),
        quantity=required(quantity_from(f["quantity"]), "order.quantity"),
        order_type=f["order_type"].as_enum(OrderType),
        tif=f["tif"].as_enum(TimeInForce),
        decision_time=f["decision_time"].as_instant(),
        mode=f["mode"].as_enum(OrderMode),
        origin=f["origin"].as_enum(OrderOrigin),
        limit_price=price_from(f["limit_price"]),
        stop_price=price_from(f["stop_price"]),
        reference_price=price_from(f["reference_price"]),
        parent_order_id=None if parent.is_null() else OrderId.from_str(parent.as_str()),
        strategy_version_id=None if strategy.is_null() else strategy.as_str(),
    )


def _encode_report(obj: object) -> dict[str, object]:
    if not isinstance(obj, ExecutionReportRecord):
        raise _fail("value", "expected an ExecutionReportRecord", "wrong_type")
    return {
        "account_id": str(obj.account_id),
        "broker": obj.broker,
        "broker_exec_id": obj.broker_exec_id,
        "broker_order_id": obj.broker_order_id,
        "broker_sequence": obj.broker_sequence,
        "broker_timestamp": obj.broker_timestamp,
        "client_order_id": _id(obj.client_order_id),
        "cumulative_quantity": quantity_data(obj.cumulative_quantity),
        "fees": _fees_data(obj.fees),
        "journal_sequence": obj.journal_sequence,
        "last_price": price_data(obj.last_price),
        "last_quantity": quantity_data(obj.last_quantity),
        "leaves_quantity": quantity_data(obj.leaves_quantity),
        "payload_sha256": obj.payload_sha256,
        "received_at": obj.received_at,
        "report_type": obj.report_type,
    }


def _decode_report(r: Reader) -> ExecutionReportRecord:
    f = r.fields(
        "account_id",
        "broker",
        "broker_exec_id",
        "broker_order_id",
        "broker_sequence",
        "broker_timestamp",
        "client_order_id",
        "cumulative_quantity",
        "fees",
        "journal_sequence",
        "last_price",
        "last_quantity",
        "leaves_quantity",
        "payload_sha256",
        "received_at",
        "report_type",
    )

    def text(reader: Reader) -> str | None:
        return None if reader.is_null() else reader.as_str()

    client = f["client_order_id"]
    sequence = f["broker_sequence"]
    stamp = f["broker_timestamp"]
    return ExecutionReportRecord(
        journal_sequence=f["journal_sequence"].as_int(),
        account_id=AccountId.from_str(f["account_id"].as_str()),
        broker=f["broker"].as_str(),
        report_type=f["report_type"].as_enum(ReportType),
        received_at=f["received_at"].as_instant(),
        payload_sha256=f["payload_sha256"].as_str(),
        broker_order_id=text(f["broker_order_id"]),
        client_order_id=None if client.is_null() else ClientOrderId.from_str(client.as_str()),
        broker_exec_id=text(f["broker_exec_id"]),
        broker_sequence=None if sequence.is_null() else sequence.as_int(),
        broker_timestamp=None if stamp.is_null() else stamp.as_instant(),
        last_quantity=quantity_from(f["last_quantity"]),
        last_price=price_from(f["last_price"]),
        cumulative_quantity=quantity_from(f["cumulative_quantity"]),
        leaves_quantity=quantity_from(f["leaves_quantity"]),
        fees=_fees_from(f["fees"]),
    )


def _encode_fill(obj: object) -> dict[str, object]:
    if not isinstance(obj, Fill):
        raise _fail("value", "expected a Fill", "wrong_type")
    return {
        "account_id": str(obj.account_id),
        "broker_exec_id": obj.broker_exec_id,
        "executed_at": obj.executed_at,
        "execution_id": str(obj.execution_id),
        "fees": _fees_data(obj.fees),
        "instrument_id": str(obj.instrument_id),
        "order_id": str(obj.order_id),
        "price": price_data(obj.price),
        "quantity": quantity_data(obj.quantity),
        "side": obj.side,
    }


def _decode_fill(r: Reader) -> Fill:
    f = r.fields(
        "account_id",
        "broker_exec_id",
        "executed_at",
        "execution_id",
        "fees",
        "instrument_id",
        "order_id",
        "price",
        "quantity",
        "side",
    )
    return Fill(
        execution_id=ExecutionId.from_str(f["execution_id"].as_str()),
        order_id=OrderId.from_str(f["order_id"].as_str()),
        account_id=AccountId.from_str(f["account_id"].as_str()),
        instrument_id=InstrumentId.from_str(f["instrument_id"].as_str()),
        side=f["side"].as_enum(Side),
        quantity=required(quantity_from(f["quantity"]), "fill.quantity"),
        price=required(price_from(f["price"]), "fill.price"),
        executed_at=f["executed_at"].as_instant(),
        broker_exec_id=f["broker_exec_id"].as_str(),
        fees=_fees_from(f["fees"]),
    )


def register_order_types(registry: SchemaRegistry) -> None:
    """Register the order-intent, execution-report and fill schemas (version 1)."""
    registry.register(ORDER_INTENT_SCHEMA, 1, _encode_order, _decode_order)
    registry.register(EXECUTION_REPORT_SCHEMA, 1, _encode_report, _decode_report)
    registry.register(FILL_SCHEMA, 1, _encode_fill, _decode_fill)
