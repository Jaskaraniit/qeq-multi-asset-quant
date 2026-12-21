"""Every registered P1 type round-trips exactly (P1-I14).

Strategies are built from the types' constructors only, so they never produce an
invalid object (the risk row of P1-I14). Each varies the fields that matter for the
encoding (decimals with their exponents, signs, optional fields, enums, instants) on
top of the fixed instances of :mod:`qeq.schema_catalog`. A missing strategy fails
``test_every_schema_has_a_strategy``.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from qeq.core.enums import (
    AccountMode,
    AssetClass,
    CorporateActionType,
    OrderType,
    ReportType,
    Side,
    TimeInForce,
)
from qeq.core.money import INR, QEQT, USD, Currency, FxRate, Money
from qeq.core.quantity import Price, PriceConvention, Quantity, QuantityUnit
from qeq.data.model.market import AvailabilityReference, FieldAvailability, FieldKind
from qeq.schema_catalog import (
    P1_SCHEMAS,
    build_schema_registry,
    canonical_instances,
    rich_instances,
)

BASE = canonical_instances()
RICH = rich_instances()
REGISTRY = build_schema_registry()

decimals = st.integers(-(10**15), 10**15).flatmap(
    lambda n: st.integers(0, 8).map(lambda p: Decimal(n).scaleb(-p))
)
positive = st.integers(1, 10**12).flatmap(
    lambda n: st.integers(0, 6).map(lambda p: Decimal(n).scaleb(-p))
)
currencies = st.sampled_from([INR, USD, QEQT])
instants = st.datetimes(
    min_value=datetime(1990, 1, 1),  # noqa: DTZ001 - Hypothesis bounds are naive
    max_value=datetime(2100, 1, 1),  # noqa: DTZ001 - Hypothesis bounds are naive
    timezones=st.just(UTC),
)
dates = st.dates(min_value=date(1990, 1, 1), max_value=date(2099, 1, 1))


def _replace(schema: str, **fields: st.SearchStrategy[Any]) -> st.SearchStrategy[object]:
    base: Any = BASE[schema]
    return st.fixed_dictionaries(fields).map(lambda changes: dataclasses.replace(base, **changes))


def _either(name: str) -> st.SearchStrategy[object]:
    return st.sampled_from([BASE[name], RICH[name]])


STRATEGIES: dict[str, st.SearchStrategy[object]] = {
    "qeq.core.money": st.builds(Money, decimals, currencies),
    "qeq.core.currency": currencies,
    "qeq.core.quantity": st.builds(Quantity, decimals, st.sampled_from(list(QuantityUnit))),
    "qeq.core.price": st.builds(
        Price, decimals, currencies, st.sampled_from(list(PriceConvention))
    ),
    "qeq.core.fx_rate": st.builds(
        FxRate,
        st.just(USD),
        st.just(INR),
        positive,
        st.sampled_from(["feed", "fixing-1"]),
        instants,
    ),
    "qeq.assets.contract_spec": _either("qeq.assets.contract_spec"),
    "qeq.assets.instrument": _replace(
        "qeq.assets.instrument", asset_class=st.sampled_from(list(AssetClass))
    ),
    "qeq.assets.instrument_identifier": _either("qeq.assets.instrument_identifier"),
    "qeq.assets.listing": _either("qeq.assets.listing"),
    "qeq.data.bar_observation": _replace(
        "qeq.data.bar_observation", revision=st.integers(0, 10**6), event_time=instants
    ),
    "qeq.data.quote_observation": st.one_of(
        _either("qeq.data.quote_observation"),
        _replace("qeq.data.quote_observation", revision=st.integers(0, 99), event_time=instants),
    ),
    "qeq.data.field_availability": st.builds(
        FieldAvailability,
        st.sampled_from(["open", "high", "vwap", "open_interest"]),
        st.sampled_from(list(FieldKind)),
        st.sampled_from(list(AvailabilityReference)),
        st.integers(0, 10**9).map(lambda us: timedelta(microseconds=us)),
    ),
    "qeq.data.corporate_action": st.one_of(
        _either("qeq.data.corporate_action"),
        _replace(
            "qeq.data.corporate_action",
            type=st.just(CorporateActionType.SPLIT),
            ratio_numerator=st.integers(2, 100),
            ratio_denominator=st.just(1),
            ex_date=dates,
            recorded_at=instants,
        ),
    ),
    "qeq.execution.order_intent": st.one_of(
        _either("qeq.execution.order_intent"),
        _replace(
            "qeq.execution.order_intent",
            side=st.sampled_from(list(Side)),
            tif=st.sampled_from(list(TimeInForce)),
            decision_time=instants,
        ),
        _replace(
            "qeq.execution.order_intent",
            order_type=st.just(OrderType.MARKET),
            limit_price=st.none(),
        ),
    ),
    "qeq.execution.execution_report": st.one_of(
        _either("qeq.execution.execution_report"),
        _replace(
            "qeq.execution.execution_report",
            journal_sequence=st.integers(1, 10**9),
            received_at=instants,
        ),
        _replace(
            "qeq.execution.execution_report",
            report_type=st.just(ReportType.TRADE_BUST),
            fees=st.lists(st.builds(Money, decimals, st.just(INR)), max_size=3).map(tuple),
        ),
    ),
    "qeq.execution.fill": _replace(
        "qeq.execution.fill",
        side=st.sampled_from(list(Side)),
        quantity=positive.map(lambda v: Quantity(v, QuantityUnit.SHARES)),
        price=decimals.map(lambda v: Price(v, INR, PriceConvention.PER_UNIT)),
        executed_at=instants,
    ),
    "qeq.accounting.position": _replace(
        "qeq.accounting.position", quantity=decimals.map(lambda v: Quantity(v, QuantityUnit.SHARES))
    ),
    "qeq.accounting.cash_balance": _replace(
        "qeq.accounting.cash_balance", balance=st.builds(Money, decimals, currencies)
    ),
    "qeq.accounting.account_ref": _replace(
        "qeq.accounting.account_ref",
        mode=st.sampled_from(list(AccountMode)),
        base_currency=currencies,
    ),
    "qeq.accounting.portfolio_ref": _replace(
        "qeq.accounting.portfolio_ref",
        name=st.text(
            st.characters(min_codepoint=0x21, max_codepoint=0x7E), min_size=1, max_size=20
        ),
    ),
}


def test_every_schema_has_a_strategy() -> None:
    assert set(STRATEGIES) == {name for name, _ in P1_SCHEMAS}


def _round_trip(schema: str) -> Callable[[object], None]:
    def check(value: object) -> None:
        data = REGISTRY.encode(schema, 1, value).to_bytes()
        decoded = REGISTRY.decode(data)
        assert decoded == value
        assert REGISTRY.encode(schema, 1, decoded).to_bytes() == data

    return check


@given(st.sampled_from(sorted(STRATEGIES)).flatmap(lambda s: st.tuples(st.just(s), STRATEGIES[s])))
def test_every_type_round_trips_exactly(pair: tuple[str, object]) -> None:
    schema, value = pair
    _round_trip(schema)(value)


@given(st.builds(Money, decimals, currencies))
def test_money_keeps_its_exponent(money: Money) -> None:
    decoded = REGISTRY.decode(REGISTRY.encode("qeq.core.money", 1, money).to_bytes())
    assert isinstance(decoded, Money)
    assert decoded.amount.as_tuple() == money.amount.as_tuple()
    assert isinstance(decoded.currency, Currency)
