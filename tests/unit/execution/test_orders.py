"""Tests for qeq.execution.orders (P1-I13; EXEC §5.1, §5.2)."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest
import synthetic_specs

from qeq.core.enums import OrderMode, OrderOrigin, OrderType, ReportType, Side, TimeInForce
from qeq.core.errors import DomainValidationError
from qeq.core.ids import AccountId, ClientOrderId, ExecutionId, InstrumentId, OrderId, PortfolioId
from qeq.core.money import INR, USD, Money
from qeq.core.quantity import Price, PriceConvention, Quantity, QuantityUnit
from qeq.core.serialization import SchemaRegistry
from qeq.execution.orders import ExecutionReportRecord, Fill, OrderIntent, register_order_types


def uid(n: int) -> UUID:
    return UUID(f"019b76da-a802-7000-8000-{n:012x}")


OID, OID2 = OrderId(uid(1)), OrderId(uid(2))
COID = ClientOrderId(uid(3))
ACC = AccountId(uid(4))
PF = PortfolioId(uid(5))
IID = InstrumentId(uid(6))
EID = ExecutionId(uid(7))
AT = datetime(2026, 12, 18, 9, 15, tzinfo=UTC)
SPEC = synthetic_specs.equity()
HASH = "a" * 64


def order(**changes: object) -> OrderIntent:
    base = OrderIntent(
        order_id=OID,
        client_order_id=COID,
        account_id=ACC,
        portfolio_id=PF,
        instrument_id=IID,
        spec=SPEC,
        side=Side.BUY,
        quantity=SPEC.quantity(10),
        order_type=OrderType.LIMIT,
        tif=TimeInForce.DAY,
        decision_time=AT,
        mode=OrderMode.PAPER,
        origin=OrderOrigin.AUTOMATED,
        limit_price=SPEC.price("2345.65"),
        reference_price=SPEC.price("2345.00"),
    )
    return dataclasses.replace(base, **changes)  # type: ignore[arg-type]


def reason(info: pytest.ExceptionInfo[DomainValidationError]) -> object:
    return info.value.details["reason"]


def test_mode_has_no_default() -> None:
    with pytest.raises(TypeError, match="mode"):
        OrderIntent(  # type: ignore[call-arg]
            order_id=OID,
            client_order_id=COID,
            account_id=ACC,
            portfolio_id=PF,
            instrument_id=IID,
            spec=SPEC,
            side=Side.BUY,
            quantity=SPEC.quantity(10),
            order_type=OrderType.MARKET,
            tif=TimeInForce.DAY,
            decision_time=AT,
            origin=OrderOrigin.MANUAL,
        )
    assert order(mode=OrderMode.LIVE).mode is OrderMode.LIVE


def test_valid_order_types() -> None:
    assert order(order_type=OrderType.MARKET, limit_price=None).limit_price is None
    stop = order(order_type=OrderType.STOP, limit_price=None, stop_price=SPEC.price("2300"))
    assert stop.stop_price == SPEC.price("2300")
    stop_limit = order(order_type=OrderType.STOP_LIMIT, stop_price=SPEC.price("2300"))
    assert stop_limit.limit_price is not None
    ist = timezone(timedelta(hours=5, minutes=30))
    assert order(decision_time=datetime(2026, 12, 18, 14, 45, tzinfo=ist)).decision_time == AT
    assert order(parent_order_id=OID2, strategy_version_id="momentum-v3").parent_order_id == OID2


@pytest.mark.parametrize(
    ("changes", "path", "why"),
    [
        ({"limit_price": None}, "order.limit_price", "missing_limit_price"),
        ({"order_type": OrderType.MARKET}, "order.limit_price", "unexpected_limit_price"),
        ({"order_type": OrderType.STOP_LIMIT}, "order.stop_price", "missing_stop_price"),
        ({"stop_price": SPEC.price("2300")}, "order.stop_price", "unexpected_stop_price"),
        ({"quantity": SPEC.quantity(0)}, "order.quantity", "not_positive"),
        ({"quantity": SPEC.quantity(-10)}, "order.quantity", "not_positive"),
        ({"quantity": SPEC.quantity("10.5")}, "order.quantity", "off_increment"),
        ({"quantity": Quantity(10, QuantityUnit.CONTRACTS)}, "order.quantity", "unit_mismatch"),
        ({"quantity": Decimal(10)}, "order.quantity", "unit_mismatch"),
        (
            {"limit_price": Price("1", USD, PriceConvention.PER_UNIT)},
            "order.limit_price",
            "price_mismatch",
        ),
        (
            {"reference_price": Price("1", INR, PriceConvention.INDEX_POINTS)},
            "order.reference_price",
            "price_mismatch",
        ),
        ({"reference_price": Decimal(1)}, "order.reference_price", "price_mismatch"),
        ({"parent_order_id": OID}, "order.parent_order_id", "self_parent"),
        ({"parent_order_id": COID}, "order.parent_order_id", "not_order_id"),
        ({"strategy_version_id": "has space"}, "order.strategy_version_id", "invalid_text"),
        ({"decision_time": "2026-12-18"}, "order.decision_time", "not_datetime"),
        ({"order_id": COID}, "order.order_id", "not_order_id"),
        ({"client_order_id": OID}, "order.client_order_id", "not_client_order_id"),
        ({"account_id": PF}, "order.account_id", "not_account_id"),
        ({"portfolio_id": ACC}, "order.portfolio_id", "not_portfolio_id"),
        ({"instrument_id": OID}, "order.instrument_id", "not_instrument_id"),
        ({"spec": None}, "order.spec", "not_contract_spec"),
        ({"side": "buy"}, "order.side", "invalid_side"),
        ({"order_type": "limit"}, "order.order_type", "invalid_order_type"),
        ({"tif": "day"}, "order.tif", "invalid_tif"),
        ({"mode": "live"}, "order.mode", "invalid_mode"),
        ({"origin": "manual"}, "order.origin", "invalid_origin"),
    ],
)
def test_order_invariants(changes: dict[str, object], path: str, why: str) -> None:
    with pytest.raises(DomainValidationError) as info:
        order(**changes)
    assert (info.value.field_path, reason(info)) == (path, why)


def report(**changes: object) -> ExecutionReportRecord:
    base = ExecutionReportRecord(
        journal_sequence=1,
        account_id=ACC,
        broker="synthetic-broker",
        report_type=ReportType.FILL,
        received_at=AT,
        payload_sha256=HASH,
        broker_order_id="B-1",
        client_order_id=COID,
        broker_exec_id="X-1",
        broker_sequence=0,
        broker_timestamp=AT,
        last_quantity=SPEC.quantity(4),
        last_price=SPEC.price("2345.65"),
        cumulative_quantity=SPEC.quantity(4),
        leaves_quantity=SPEC.quantity(6),
        fees=(Money("1.20", INR),),
    )
    return dataclasses.replace(base, **changes)  # type: ignore[arg-type]


def test_reports() -> None:
    ack = report(
        report_type=ReportType.ACK,
        broker_exec_id=None,
        last_quantity=None,
        last_price=None,
        fees=(),
    )
    assert ack.report_type is ReportType.ACK
    assert report(report_type=ReportType.TRADE_BUST).report_type is ReportType.TRADE_BUST
    assert report(fees=(Money("-0.10", INR),)).fees[0].amount == Decimal("-0.10")  # a rebate


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"broker_exec_id": None}, "missing_exec_id"),
        ({"last_price": None}, "missing_fill_values"),
        ({"report_type": ReportType.STATUS}, "unexpected_fill_values"),
        ({"last_quantity": SPEC.quantity(0)}, "invalid_quantity"),
        ({"leaves_quantity": SPEC.quantity(-1)}, "invalid_quantity"),
        ({"cumulative_quantity": Quantity(4, QuantityUnit.CONTRACTS)}, "unit_mismatch"),
        ({"last_price": Decimal(1)}, "not_price"),
        ({"journal_sequence": 0}, "invalid_sequence"),
        ({"journal_sequence": True}, "invalid_sequence"),
        ({"broker_sequence": -1}, "invalid_sequence"),
        ({"payload_sha256": "A" * 64}, "invalid_hash"),
        ({"payload_sha256": "a" * 63}, "invalid_hash"),
        ({"broker": ""}, "invalid_text"),
        ({"broker_order_id": "a b"}, "invalid_text"),
        ({"client_order_id": OID}, "not_client_order_id"),
        ({"fees": [Money(1, INR)]}, "invalid_fees"),
        ({"fees": (Decimal(1),)}, "invalid_fees"),
        ({"received_at": None}, "not_datetime"),
        ({"broker_timestamp": "now"}, "not_datetime"),
        ({"report_type": "fill"}, "invalid_report_type"),
    ],
)
def test_report_invariants(changes: dict[str, object], why: str) -> None:
    with pytest.raises(DomainValidationError) as info:
        report(**changes)
    assert reason(info) == why


def fill(**changes: object) -> Fill:
    base = Fill(
        EID,
        OID,
        ACC,
        IID,
        Side.SELL,
        SPEC.quantity(4),
        SPEC.price("2345.65"),
        AT,
        "X-1",
        (Money("1.20", INR),),
    )
    return dataclasses.replace(base, **changes)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"quantity": SPEC.quantity(0)}, "invalid_quantity"),
        ({"quantity": Decimal(4)}, "invalid_quantity"),
        ({"price": Decimal(1)}, "not_price"),
        ({"execution_id": OID}, "not_execution_id"),
        ({"side": "sell"}, "invalid_side"),
        ({"broker_exec_id": ""}, "invalid_text"),
        ({"executed_at": None}, "not_datetime"),
        ({"fees": None}, "invalid_fees"),
    ],
)
def test_fill_invariants(changes: dict[str, object], why: str) -> None:
    with pytest.raises(DomainValidationError) as info:
        fill(**changes)
    assert reason(info) == why


def test_round_trips() -> None:
    reg = SchemaRegistry()
    register_order_types(reg)
    values: list[tuple[str, object]] = [
        ("qeq.execution.order_intent", order()),
        (
            "qeq.execution.order_intent",
            order(parent_order_id=OID2, strategy_version_id="m-v3", mode=OrderMode.LIVE),
        ),
        (
            "qeq.execution.order_intent",
            order(order_type=OrderType.STOP, limit_price=None, stop_price=SPEC.price("1")),
        ),
        ("qeq.execution.execution_report", report()),
        (
            "qeq.execution.execution_report",
            report(
                report_type=ReportType.REJECT,
                broker_exec_id=None,
                last_quantity=None,
                last_price=None,
                client_order_id=None,
                broker_order_id=None,
                broker_sequence=None,
                broker_timestamp=None,
                cumulative_quantity=None,
                leaves_quantity=None,
                fees=(),
            ),
        ),
        ("qeq.execution.fill", fill()),
        ("qeq.execution.fill", fill(fees=())),
    ]
    for schema, value in values:
        assert reg.decode(reg.encode(schema, 1, value).to_bytes()) == value
    for schema in (
        "qeq.execution.order_intent",
        "qeq.execution.execution_report",
        "qeq.execution.fill",
    ):
        with pytest.raises(DomainValidationError):
            reg.encode(schema, 1, object())
