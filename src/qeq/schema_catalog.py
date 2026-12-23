"""The catalogue of every persisted Phase 1 type (P1-I14).

:func:`build_schema_registry` registers all of them in a new
:class:`~qeq.core.serialization.SchemaRegistry`. :func:`canonical_instances` gives one
fixed, valid instance of each schema: it is the input of the golden hashes
(``tests/golden/cases/hashes``), the JSON Schema export (``tools/export_schemas.py``)
and the cross-platform hash comparison. The values are synthetic.

Schema-version rule: any change to the encoded form of a type bumps its schema
version, and the decoder of every earlier version stays registered.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Final, cast
from uuid import UUID

from qeq.accounting.positions import (
    AccountRef,
    CashBalance,
    PortfolioRef,
    Position,
    register_accounting_types,
)
from qeq.assets.base import (
    ContractSpec,
    ExerciseStyle,
    ExposureBasis,
    OptionRight,
    SettlementSpec,
    SettlementType,
    TickBand,
    TickTable,
    register_contract_types,
)
from qeq.assets.instrument import (
    IdentifierScheme,
    Instrument,
    InstrumentIdentifier,
    Listing,
    register_instrument_types,
)
from qeq.core.calendar import ExchangeRef
from qeq.core.enums import (
    AccountMode,
    AssetClass,
    AvailabilityClass,
    CorporateActionType,
    OrderMode,
    OrderOrigin,
    OrderType,
    ReportType,
    RevisionBasis,
    Side,
    TimeInForce,
)
from qeq.core.ids import (
    AccountId,
    ClientOrderId,
    CorporateActionId,
    ExecutionId,
    InstrumentId,
    ListingId,
    OrderId,
    PortfolioId,
)
from qeq.core.money import INR, USD, FxRate, Money, register_money_types
from qeq.core.quantity import (
    Price,
    PriceConvention,
    Quantity,
    QuantityUnit,
    register_quantity_types,
)
from qeq.core.serialization import SchemaRegistry
from qeq.core.time import SessionDate
from qeq.data.model.batch import (
    BatchEvent,
    BatchState,
    RawObject,
    batch_for,
    register_batch_types,
)
from qeq.data.model.commit import (
    BatchCommit,
    Correction,
    Scope,
    register_commit_types,
)
from qeq.data.model.commit import Document as CorrectionDocument
from qeq.data.model.corporate_actions import (
    CashBasis,
    CorporateAction,
    register_corporate_action_types,
)
from qeq.data.model.curated import CuratedFile, Partition, register_curated_types
from qeq.data.model.dataset import (
    AdjustmentBasis,
    ApprovalDecision,
    AssessmentStatus,
    AvailabilityRule,
    AvailabilityTerm,
    Coverage,
    DatasetAssessment,
    DatasetDeclaration,
    DatasetKind,
    DatasetSubject,
    Decision,
    Delisted,
    FieldDeclaration,
    FieldOrigin,
    ProviderCapabilities,
    RiskCategory,
    SessionScope,
    register_dataset_types,
)
from qeq.data.model.market import (
    AvailabilityReference,
    BarObservation,
    FieldAvailability,
    FieldKind,
    QuoteObservation,
    register_market_types,
)
from qeq.data.model.quality import (
    BatchReport,
    Finding,
    QualityIssue,
    RowRejection,
    Severity,
    register_quality_types,
)
from qeq.data.model.rates import (
    DayCount,
    SeriesDefinition,
    SeriesKind,
    SeriesUnit,
    register_series_types,
)
from qeq.data.model.reference import (
    ActionReference,
    ListingSpec,
    ProviderSymbol,
    register_reference_types,
)
from qeq.data.model.rows import FileFormat, FileMapping, MappedColumn, register_row_types
from qeq.data.model.sessions import (
    CalendarVersion,
    ClosingMethod,
    ClosingRule,
    Document,
    GroupMembership,
    Phase,
    PhaseName,
    RuleScope,
    Session,
    SessionKind,
    SourceStatus,
    YearStatus,
    register_session_types,
)
from qeq.data.model.snapshot import (
    ProfileEntry,
    Snapshot,
    SnapshotDataset,
    SnapshotFile,
    SnapshotManifest,
    SnapshotPartition,
    SnapshotReference,
    SnapshotUniverse,
    SnapshotYear,
    SnapshotYearReason,
    register_snapshot_types,
)
from qeq.data.model.universe import (
    Completeness,
    CompletenessRecord,
    Membership,
    UniverseDefinition,
    UniverseKind,
    register_universe_types,
)
from qeq.execution.orders import ExecutionReportRecord, Fill, OrderIntent, register_order_types

__all__ = [
    "P1_SCHEMAS",
    "P2_SCHEMAS",
    "SCHEMAS",
    "build_schema_registry",
    "canonical_instances",
    "instances",
    "rich_instances",
]

#: Every schema Phase 1 persists, at its current version.
P1_SCHEMAS: Final = (
    ("qeq.accounting.account_ref", 1),
    ("qeq.accounting.cash_balance", 1),
    ("qeq.accounting.portfolio_ref", 1),
    ("qeq.accounting.position", 1),
    ("qeq.assets.contract_spec", 1),
    ("qeq.assets.instrument", 1),
    ("qeq.assets.instrument_identifier", 1),
    ("qeq.assets.listing", 1),
    ("qeq.core.currency", 1),
    ("qeq.core.fx_rate", 1),
    ("qeq.core.money", 1),
    ("qeq.core.price", 1),
    ("qeq.core.quantity", 1),
    ("qeq.data.bar_observation", 1),
    ("qeq.data.corporate_action", 1),
    ("qeq.data.field_availability", 1),
    ("qeq.data.quote_observation", 1),
    ("qeq.execution.execution_report", 1),
    ("qeq.execution.fill", 1),
    ("qeq.execution.order_intent", 1),
)

#: Schemas and schema versions that Phase 2 adds. Phase 1's entries never change.
P2_SCHEMAS: Final = (
    ("qeq.data.action_reference", 1),
    ("qeq.data.approval_decision", 1),
    ("qeq.data.availability_rule", 1),
    ("qeq.data.batch_commit", 1),
    ("qeq.data.batch_event", 1),
    ("qeq.data.batch_report", 1),
    ("qeq.data.calendar_version", 1),
    ("qeq.data.closing_rule", 1),
    ("qeq.data.corporate_action", 2),
    ("qeq.data.curated_file", 1),
    ("qeq.data.dataset_assessment", 1),
    ("qeq.data.dataset_declaration", 1),
    ("qeq.data.file_mapping", 1),
    ("qeq.data.group_membership", 1),
    ("qeq.data.ingest_batch", 1),
    ("qeq.data.listing_spec", 1),
    ("qeq.data.provider", 1),
    ("qeq.data.provider_symbol", 1),
    ("qeq.data.quality_issue", 1),
    ("qeq.data.raw_object", 1),
    ("qeq.data.row_rejection", 1),
    ("qeq.data.series", 1),
    ("qeq.data.session", 1),
    ("qeq.data.snapshot", 1),
    ("qeq.data.snapshot_file", 1),
    ("qeq.data.snapshot_manifest", 1),
    ("qeq.data.universe", 1),
    ("qeq.data.universe_completeness", 1),
    ("qeq.data.universe_member", 1),
)
SCHEMAS: Final = tuple(sorted(P1_SCHEMAS + P2_SCHEMAS))


def build_schema_registry() -> SchemaRegistry:
    """A new registry with every schema version registered."""
    registry = SchemaRegistry()
    register_money_types(registry)
    register_quantity_types(registry)
    register_contract_types(registry)
    register_instrument_types(registry)
    register_market_types(registry)
    register_corporate_action_types(registry)
    register_order_types(registry)
    register_accounting_types(registry)
    register_reference_types(registry)
    register_universe_types(registry)
    register_series_types(registry)
    register_snapshot_types(registry)
    register_session_types(registry)
    register_dataset_types(registry)
    register_batch_types(registry)
    register_curated_types(registry)
    register_row_types(registry)
    register_quality_types(registry)
    register_commit_types(registry)
    return registry


def _uid(n: int) -> UUID:
    return UUID(f"019b76da-a800-7000-8000-{n:012x}")


def canonical_instances() -> dict[str, object]:
    """One fixed instance of each schema in :data:`P1_SCHEMAS`, keyed by schema name."""
    instrument_id = InstrumentId(_uid(1))
    listing_id = ListingId(_uid(2))
    account_id = AccountId(_uid(3))
    portfolio_id = PortfolioId(_uid(4))
    order_id = OrderId(_uid(5))
    at = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
    spec = ContractSpec(
        quantity_unit=QuantityUnit.SHARES,
        quantity_increment=Decimal(1),
        lot_size=Decimal(1),
        fractional=False,
        multiplier=Decimal(1),
        price_convention=PriceConvention.PER_UNIT,
        tick_table=TickTable(
            (TickBand(None, Decimal("0.01")), TickBand(Decimal(15), Decimal("0.05")))
        ),
        quote_currency=INR,
        settlement=SettlementSpec(SettlementType.CASH, 1, INR),
        exposure_basis=ExposureBasis.MARKET_VALUE,
        effective_from=date(2026, 1, 1),
    )
    price = Price("2345.65", INR, PriceConvention.PER_UNIT)
    shares = Quantity(10, QuantityUnit.SHARES)
    return {
        "qeq.accounting.account_ref": AccountRef(
            account_id, "Synthetic account", INR, AccountMode.PAPER
        ),
        "qeq.accounting.cash_balance": CashBalance(account_id, Money("100000.00", INR)),
        "qeq.accounting.portfolio_ref": PortfolioRef(portfolio_id, account_id, "Core book"),
        "qeq.accounting.position": Position(
            portfolio_id, instrument_id, Quantity(-25, QuantityUnit.SHARES)
        ),
        "qeq.assets.contract_spec": spec,
        "qeq.assets.instrument": Instrument(instrument_id, AssetClass.EQUITY, "Synthetic Equity"),
        "qeq.assets.instrument_identifier": InstrumentIdentifier(
            instrument_id, IdentifierScheme.ISIN, "XX0000000001", date(2026, 1, 1)
        ),
        "qeq.assets.listing": Listing(
            listing_id, instrument_id, ExchangeRef("XNSE"), "SYNEQ", spec, date(2026, 1, 1)
        ),
        "qeq.core.currency": USD,
        "qeq.core.fx_rate": FxRate(USD, INR, Decimal("83.2145"), "test-feed", at),
        "qeq.core.money": Money("1.10", USD),
        "qeq.core.price": price,
        "qeq.core.quantity": shares,
        "qeq.data.bar_observation": BarObservation(
            listing_id=listing_id,
            session_date=date(2026, 12, 18),
            open=Price("2330.00", INR, PriceConvention.PER_UNIT),
            high=Price("2350.00", INR, PriceConvention.PER_UNIT),
            low=Price("2325.50", INR, PriceConvention.PER_UNIT),
            close=price,
            volume=Quantity(120000, QuantityUnit.SHARES),
            event_time=at,
            available_at=at + timedelta(minutes=30),
            availability_class=AvailabilityClass.MODELLED,
            revision=0,
            batch_id="batch-1",
        ),
        "qeq.data.corporate_action": CorporateAction(
            ca_id=CorporateActionId(_uid(6)),
            instrument_id=instrument_id,
            type=CorporateActionType.SPLIT,
            ex_date=date(2026, 12, 20),
            recorded_at=at,
            batch_id="ca-1",
            revision=0,
            ratio_numerator=2,
            ratio_denominator=1,
        ),
        "qeq.data.field_availability": FieldAvailability(
            "high", FieldKind.EX_POST_RANGE, AvailabilityReference.SESSION_CLOSE
        ),
        "qeq.data.quote_observation": QuoteObservation(
            listing_id=listing_id,
            event_time=at,
            available_at=at,
            availability_class=AvailabilityClass.OBSERVED,
            revision=0,
            batch_id="live-1",
            bid=Price("2345.60", INR, PriceConvention.PER_UNIT),
            ask=price,
        ),
        "qeq.execution.execution_report": ExecutionReportRecord(
            journal_sequence=1,
            account_id=account_id,
            broker="synthetic-broker",
            report_type=ReportType.FILL,
            received_at=at,
            payload_sha256="0" * 64,
            broker_exec_id="X-1",
            last_quantity=shares,
            last_price=price,
        ),
        "qeq.execution.fill": Fill(
            ExecutionId(_uid(7)),
            order_id,
            account_id,
            instrument_id,
            Side.BUY,
            shares,
            price,
            at,
            "X-1",
        ),
        "qeq.execution.order_intent": OrderIntent(
            order_id=order_id,
            client_order_id=ClientOrderId(_uid(8)),
            account_id=account_id,
            portfolio_id=portfolio_id,
            instrument_id=instrument_id,
            spec=spec,
            side=Side.BUY,
            quantity=shares,
            order_type=OrderType.LIMIT,
            tif=TimeInForce.DAY,
            decision_time=at,
            mode=OrderMode.PAPER,
            origin=OrderOrigin.AUTOMATED,
            limit_price=price,
        ),
    }


def rich_instances() -> dict[str, object]:
    """For each schema with optional fields, a second fixed instance in which every
    optional field is present (an option contract, a bar with turnover and VWAP, a
    corporate action with cash and dates ...). With :func:`canonical_instances` it
    shows every field's possible JSON types to the JSON Schema export."""
    base = canonical_instances()
    instrument_id = InstrumentId(_uid(1))
    account_id = AccountId(_uid(3))
    at = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
    usd_px = Price("2.35", USD, PriceConvention.PREMIUM_PER_UNDERLYING_UNIT)
    option = ContractSpec(
        quantity_unit=QuantityUnit.CONTRACTS,
        quantity_increment=Decimal(1),
        lot_size=Decimal(1),
        fractional=False,
        multiplier=Decimal(100),
        price_convention=PriceConvention.PREMIUM_PER_UNDERLYING_UNIT,
        tick_table=TickTable.single("0.01"),
        quote_currency=USD,
        settlement=SettlementSpec(SettlementType.CASH, 1, USD),
        exposure_basis=ExposureBasis.DELTA_ADJUSTED_NOTIONAL,
        effective_from=date(2026, 1, 1),
        effective_to=date(2026, 6, 20),
        margin_model_id="span.synthetic",
        expiry=date(2026, 6, 19),
        exercise_style=ExerciseStyle.EUROPEAN,
        option_right=OptionRight.CALL,
        strike=Price("150", USD, PriceConvention.PER_UNIT),
    )
    contracts = Quantity(3, QuantityUnit.CONTRACTS)
    # canonical_instances() built these types above; cast only restates that.
    bar = cast(BarObservation, base["qeq.data.bar_observation"])
    quote = cast(QuoteObservation, base["qeq.data.quote_observation"])
    fill = cast(Fill, base["qeq.execution.fill"])
    return {
        **base,
        "qeq.assets.contract_spec": option,
        "qeq.assets.instrument_identifier": InstrumentIdentifier(
            instrument_id, IdentifierScheme.TICKER, "SYN", date(2026, 1, 1), date(2027, 1, 1)
        ),
        "qeq.assets.listing": Listing(
            ListingId(_uid(2)),
            instrument_id,
            ExchangeRef("XNSE"),
            "SYNOPT",
            option,
            date(2026, 1, 1),
            date(2026, 6, 20),
        ),
        "qeq.data.bar_observation": replace(
            bar,
            turnover=Money("281478000.00", INR),
            vwap=Price("2340.10", INR, PriceConvention.PER_UNIT),
            open_interest=Quantity(0, QuantityUnit.SHARES),
            availability_class=AvailabilityClass.UNKNOWN,
            available_at=None,
        ),
        "qeq.data.corporate_action": CorporateAction(
            ca_id=CorporateActionId(_uid(6)),
            instrument_id=instrument_id,
            type=CorporateActionType.MERGER_STOCK,
            ex_date=date(2026, 12, 20),
            recorded_at=at,
            batch_id="ca-2",
            revision=1,
            announcement_date=date(2026, 12, 1),
            record_date=date(2026, 12, 21),
            pay_date=date(2027, 1, 5),
            ratio_numerator=3,
            ratio_denominator=2,
            cash_amount=Money("12.50", INR),
            new_instrument_id=InstrumentId(_uid(9)),
            withholding_tax_rate=Decimal("0.10"),
        ),
        "qeq.data.quote_observation": replace(
            quote,
            bid=None,
            ask_size=Quantity(300, QuantityUnit.SHARES),
            availability_class=AvailabilityClass.UNKNOWN,
            available_at=None,
        ),
        "qeq.execution.execution_report": ExecutionReportRecord(
            journal_sequence=2,
            account_id=account_id,
            broker="synthetic-broker",
            report_type=ReportType.STATUS,
            received_at=at,
            payload_sha256="1" * 64,
            broker_order_id="B-1",
            client_order_id=ClientOrderId(_uid(8)),
            broker_sequence=7,
            broker_timestamp=at,
            cumulative_quantity=contracts,
            leaves_quantity=contracts,
            fees=(Money("-0.10", USD),),
        ),
        "qeq.execution.fill": replace(fill, fees=(Money("1.20", INR),)),
        "qeq.execution.order_intent": OrderIntent(
            order_id=OrderId(_uid(10)),
            client_order_id=ClientOrderId(_uid(11)),
            account_id=account_id,
            portfolio_id=PortfolioId(_uid(4)),
            instrument_id=instrument_id,
            spec=option,
            side=Side.SELL,
            quantity=contracts,
            order_type=OrderType.STOP_LIMIT,
            tif=TimeInForce.GTC,
            decision_time=at,
            mode=OrderMode.LIVE,
            origin=OrderOrigin.MANUAL,
            limit_price=usd_px,
            stop_price=usd_px,
            reference_price=usd_px,
            parent_order_id=OrderId(_uid(5)),
            strategy_version_id="momentum-v3",
        ),
    }


def _phase_2() -> dict[tuple[str, int], tuple[object, object]]:
    """The canonical and the rich instance of each entry of :data:`P2_SCHEMAS`."""
    at = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
    split = CorporateAction(
        ca_id=CorporateActionId(_uid(6)),
        instrument_id=InstrumentId(_uid(1)),
        type=CorporateActionType.SPLIT,
        ex_date=date(2015, 6, 10),
        recorded_at=at,
        batch_id="ca-1",
        revision=1,
        announcement_date=date(2015, 5, 20),
        ratio_numerator=2,
        ratio_denominator=1,
        available_at=datetime(2015, 5, 20, 18, 30, tzinfo=UTC),
        availability_class=AvailabilityClass.MODELLED,
        availability_rule="announcement-day-end/1",
    )
    dividend = replace(
        cast(CorporateAction, rich_instances()["qeq.data.corporate_action"]),
        type=CorporateActionType.MERGER_STOCK,
        availability_class=AvailabilityClass.UNKNOWN,
        cancelled=True,
        cash_basis=CashBasis.POST_SPLIT,
    )
    listing_id = ListingId(_uid(2))
    spec = cast(ContractSpec, canonical_instances()["qeq.assets.contract_spec"])
    option = cast(ContractSpec, rich_instances()["qeq.assets.contract_spec"])
    fixing = SeriesDefinition(
        "syn-usdinr",
        1,
        "syn-fx",
        SeriesKind.FX_FIXING,
        SeriesUnit.QUOTE_PER_BASE,
        "USD",
        "INR",
        None,
        None,
        None,
        None,
        "Asia/Kolkata",
        "13:00",
        "13:30",
        0,
        "Synthetic",
    )
    bill = SeriesDefinition(
        "syn-bill",
        1,
        "syn-rates",
        SeriesKind.INTEREST_RATE,
        SeriesUnit.PERCENT,
        None,
        None,
        "INR",
        DayCount.ACT_365,
        True,
        91,
        "Asia/Kolkata",
        "12:00",
        None,
        0,
        "Synthetic",
    )
    whole = UniverseDefinition(
        "syn-market", 1, UniverseKind.IMPORTED, "syn-members", ("XNSE",), True, None, None, "All"
    )
    top = replace(
        whole, kind=UniverseKind.TOP_TURNOVER, whole_market=False, size=50, window=60, version=2
    )
    evidence = CompletenessRecord("syn-market", "XNSE", 2018, Completeness.COMPLETE, "list 1")
    member = Membership("syn-market", listing_id, date(2018, 1, 1))
    reference = ActionReference("syn-actions", "17", CorporateActionId(_uid(6)))
    code = ProviderSymbol("nse-eod", "SYNEQ", listing_id, date(2026, 1, 1))
    return {
        ("qeq.data.corporate_action", 2): (split, dividend),
        ("qeq.data.listing_spec", 1): (
            ListingSpec(listing_id, spec),
            ListingSpec(listing_id, option),
        ),
        ("qeq.data.series", 1): (fixing, bill),
        ("qeq.data.universe", 1): (whole, top),
        ("qeq.data.universe_completeness", 1): (
            evidence,
            replace(evidence, value=Completeness.UNKNOWN, evidence=None),
        ),
        ("qeq.data.universe_member", 1): (member, replace(member, valid_to=date(2021, 7, 1))),
        ("qeq.data.action_reference", 1): (reference, replace(reference, reference="CA/2024-17")),
        ("qeq.data.provider_symbol", 1): (code, replace(code, valid_to=date(2027, 1, 1))),
        **_calendar_instances(),
        **_dataset_instances(),
        **_batch_instances(),
        **_snapshot_instances(),
    }


def _snapshot_instances() -> dict[tuple[str, int], tuple[object, object]]:
    at = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
    bars = SnapshotDataset(
        dataset_id="syn-bars",
        kind=DatasetKind.BAR_DAILY,
        schema_version=1,
        declaration_version=1,
        declaration_hash="a" * 64,
        provider_hash="b" * 64,
        availability_rule="syn-eod/1",
        availability_rule_hash="c" * 64,
        revision_basis=RevisionBasis.LATEST_ONLY,
        risk=RiskCategory.LOW,
        assessment=AssessmentStatus.PROPOSED,
        assessment_version=1,
        assessment_hash="d" * 64,
        decision_version=None,
        declarations_used=(1,),
        mappings=("syn/1",),
        mapping_hashes=("e" * 64,),
        rule_sets=("bars/1",),
        raw=("f" * 64,),
        partitions=(SnapshotPartition("XNSE", 2024, 2, "0" * 64),),
        first=date(2024, 3, 1),
        last=date(2024, 3, 4),
        refused=0,
        refused_hash="1" * 64,
        profile=(ProfileEntry(2024, AvailabilityClass.MODELLED, 2),),
    )
    actions = replace(
        bars,
        dataset_id="syn-actions",
        kind=DatasetKind.CORPORATE_ACTION,
        schema_version=None,
        assessment=AssessmentStatus.OWNER_APPROVED,
        decision_version=1,
        mappings=("qeq-actions/1",),
        mapping_hashes=(),
        partitions=(),
        first=None,
        last=None,
        profile=(),
    )
    manifest = SnapshotManifest(
        knowledge_ceiling=at,
        datasets=(bars,),
        universes=(
            SnapshotUniverse(
                "syn-bars", None, (SnapshotYear("XNSE", 2024, Completeness.INCOMPLETE),)
            ),
        ),
        references=(SnapshotReference("listing", 1, "2" * 64),),
        unsourced_actions=0,
    )
    snapshot = Snapshot(
        "3" * 64,
        manifest,
        at,
        (SnapshotYearReason("syn-bars", "XNSE", 2024, "2 of 2 sessions have no complete file"),),
        0,
        ("pyarrow 22.0.0",),
    )
    rich = replace(manifest, datasets=(actions, bars), unsourced_actions=2)
    file = SnapshotFile(
        "3" * 64, "curated/bar_daily/syn-bars/venue=xnse/year=2024/part-b-0.parquet", "4" * 64
    )
    return {
        ("qeq.data.snapshot_manifest", 1): (manifest, rich),
        ("qeq.data.snapshot", 1): (snapshot, replace(snapshot, manifest=rich, issues=3)),
        ("qeq.data.snapshot_file", 1): (file, replace(file, sha256="5" * 64)),
    }


def _batch_instances() -> dict[tuple[str, int], tuple[object, object]]:
    at = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
    raw = RawObject("synthetic", "syn-bars", "a" * 64, 120, "bars.csv", "file import", at)
    batch = batch_for("syn-bars", ["a" * 64], "syn/1")
    event = BatchEvent(batch.batch_id, 1, BatchState.LANDED, at, None)
    file = CuratedFile(
        path=f"curated/bar_daily/syn-bars/venue=xnse/year=2024/part-{batch.batch_id}-0.parquet",
        partition=Partition("syn-bars", "XNSE", 2024),
        schema_version=1,
        batch_id=batch.batch_id,
        rows=2,
        first_session=date(2024, 3, 1),
        last_session=date(2024, 3, 4),
        size=4096,
        sha256="b" * 64,
        logical_hash="c" * 64,
    )
    names = ("code", "session_date", "open", "high", "low", "close", "volume")
    mapping = FileMapping(
        mapping_id="syn/1",
        format=FileFormat.CSV,
        columns=tuple(MappedColumn(name, name, Decimal(1)) for name in names),
        ignored=("note",),
        venue="XNSE",
        currency="INR",
        date_format="%Y-%m-%d",
        encoding="utf-8",
        delimiter=",",
    )
    extra = tuple(MappedColumn(name, name, Decimal(1)) for name in ("venue", "currency"))
    whole = replace(mapping, columns=mapping.columns + extra, venue=None, currency=None)
    finding = Finding("V02/1", "the high is not the highest price")
    report = BatchReport(batch.batch_id, 1, "blocking/1", ("xnse@1",), 3, 2, 1, None)
    rejection = RowRejection(batch.batch_id, 1, 3, '{"code": "SYN"}', (finding,), None, None)
    issue = QualityIssue("syn-bars", finding, Severity.WARNING, None, None, None)
    listing_id, day = ListingId(_uid(2)), date(2024, 3, 1)
    commit = BatchCommit(
        batch.batch_id,
        "syn-bars",
        at,
        Correction.PROVIDER,
        None,
        (Scope("XNSE", date(2024, 3, 1), date(2024, 3, 4)),),
        "blocking/1",
        first=2,
        corrected=0,
        withdrawn=0,
        unchanged=0,
        outdated=0,
    )
    manual = replace(
        commit,
        correction=Correction.MANUAL,
        document=CorrectionDocument("Circular 1/2024", date(2024, 4, 1)),
        complete=(),
    )
    return {
        ("qeq.data.batch_commit", 1): (commit, manual),
        ("qeq.data.batch_report", 1): (report, replace(report, quarantined="V01/1: empty")),
        ("qeq.data.row_rejection", 1): (
            rejection,
            replace(rejection, listing_id=listing_id, session_date=day),
        ),
        ("qeq.data.quality_issue", 1): (
            issue,
            replace(issue, venue="XNSE", listing_id=listing_id, session_date=day),
        ),
        ("qeq.data.file_mapping", 1): (mapping, whole),
        ("qeq.data.curated_file", 1): (file, file),
        ("qeq.data.batch_event", 1): (
            event,
            replace(event, sequence=2, state=BatchState.QUARANTINED, detail="V01: no header"),
        ),
        ("qeq.data.ingest_batch", 1): (batch, batch),
        ("qeq.data.raw_object", 1): (raw, raw),
    }


def _dataset_instances() -> dict[tuple[str, int], tuple[object, object]]:
    rule = AvailabilityRule(
        "syn-eod/1", (AvailabilityTerm(date(2015, 1, 1), None, None, None, 0, None),)
    )
    first = AvailabilityTerm(date(2015, 1, 1), date(2020, 1, 1), None, None, 0, None)
    second = AvailabilityTerm(
        date(2020, 1, 1), None, "17:30", "20:00", 0, "https://example.org/times"
    )
    entry = FieldDeclaration(
        "close",
        AdjustmentBasis.RAW,
        "currency",
        Decimal(1),
        SessionScope.REGULAR,
        "closing auction",
        FieldOrigin.REPORTED,
        "https://example.org/fields",
    )
    declaration = DatasetDeclaration(
        dataset_id="syn-bars",
        version=1,
        provider="synthetic",
        product="Synthetic daily bars",
        delivery="file import",
        kind=DatasetKind.ADJUSTED_BY_PROVIDER,
        frequency="daily",
        asset_classes=(AssetClass.EQUITY,),
        venues=("XNSE",),
        declared=(entry,),
        availability_rule="syn-eod/1",
        revision_basis=RevisionBasis.LATEST_ONLY,
        contemporaneity_sessions=1,
        rejection_threshold=Decimal("0.01"),
        claim=None,
        licence="none: synthetic",
    )
    open_entry = replace(entry, price_source=None, source=None)
    provider = ProviderCapabilities(
        "synthetic", 1, ("XNSE",), None, Delisted.INCLUDED, False, "none", "none"
    )
    coverage = Coverage(("XNSE",), (AssetClass.EQUITY,), date(2015, 1, 1), None, Delisted.INCLUDED)
    subject = DatasetSubject(
        provider="synthetic",
        product="Synthetic daily bars",
        delivery="file import",
        dataset_id="syn-bars",
        coverage=coverage,
        declaration_version=1,
        declaration_hash="1" * 64,
        mapping="syn/1",
        availability_rule="syn-eod/1",
        availability_rule_hash="2" * 64,
        revision_basis=RevisionBasis.LATEST_ONLY,
        licence="none: synthetic",
    )
    closed = replace(subject, coverage=replace(coverage, last_session=date(2020, 1, 1)))
    assessment = DatasetAssessment(
        dataset_id="syn-bars",
        version=1,
        subject=subject,
        availability_class=AvailabilityClass.MODELLED,
        risk=RiskCategory.LOW,
        risk_reason="Synthetic data are never revised",
        gaps=(),
        corporate_actions="none",
        evidence=(),
        known_defects=(),
    )
    # An example of the stored form, not a decision: the register has no entry P2-A001.
    decision = ApprovalDecision(
        "syn-bars", 1, Decision.REJECTED, subject, 1, "3" * 64, date(2026, 12, 22), "P2-A001"
    )
    return {
        ("qeq.data.approval_decision", 1): (decision, replace(decision, subject=closed)),
        ("qeq.data.availability_rule", 1): (rule, AvailabilityRule("syn-eod/2", (first, second))),
        ("qeq.data.dataset_assessment", 1): (
            assessment,
            replace(
                assessment,
                subject=closed,
                gaps=("close: price source",),
                evidence=("https://example.org/fields",),
                known_defects=("none known",),
            ),
        ),
        ("qeq.data.dataset_declaration", 1): (
            declaration,
            replace(declaration, declared=(open_entry,), claim="unadjusted"),
        ),
        ("qeq.data.provider", 1): (provider, replace(provider, history_from=date(2015, 1, 1))),
    }


def _calendar_instances() -> dict[tuple[str, int], tuple[object, object]]:
    verified, unverified = SourceStatus.VERIFIED, SourceStatus.UNVERIFIED
    opens = datetime(2026, 2, 1, 3, 45, tzinfo=UTC)
    session = Session(
        "syn",
        1,
        SessionDate(date(2026, 2, 1)),
        SessionKind.SPECIAL,
        (Phase(PhaseName.CONTINUOUS, opens, opens + timedelta(hours=6, minutes=15)),),
        "Synthetic special session",
        "doc-1",
        verified,
    )
    closed = Session(
        "syn", 1, SessionDate(date(2026, 1, 26)), SessionKind.CLOSED, (), None, None, unverified
    )
    calendar = CalendarVersion(
        "syn",
        1,
        "XNSE",
        "Asia/Kolkata",
        date(2026, 1, 1),
        date(2026, 12, 31),
        "2026.6",
        (YearStatus(2026, unverified),),
        (),
        "0" * 64,
    )
    document = Document("doc-1", "Synthetic", "https://example.org/1", date(2025, 12, 1))
    documents = (document, replace(document, document_id="doc-2", published=None))
    rule = ClosingRule(
        "XNSE",
        RuleScope.ALL,
        "",
        date(2015, 1, 1),
        None,
        ClosingMethod.AVERAGE_LAST_30_MINUTES,
        None,
        unverified,
    )
    members = replace(
        rule,
        scope=RuleScope.MEMBERS,
        group="auction",
        valid_to=date(2027, 1, 1),
        source="doc-1",
        status=verified,
    )
    member = GroupMembership(ListingId(_uid(2)), "auction", True, date(2026, 8, 3))
    return {
        ("qeq.data.calendar_version", 1): (calendar, replace(calendar, documents=documents)),
        ("qeq.data.closing_rule", 1): (rule, members),
        ("qeq.data.group_membership", 1): (member, replace(member, valid_to=date(2027, 1, 1))),
        ("qeq.data.session", 1): (session, closed),
    }


def instances() -> dict[tuple[str, int], tuple[object, object]]:
    """The canonical and the rich instance of every schema version, in order."""
    canonical, rich = canonical_instances(), rich_instances()
    first = {(name, version): (canonical[name], rich[name]) for name, version in P1_SCHEMAS}
    return dict(sorted((first | _phase_2()).items(), key=lambda item: item[0]))
