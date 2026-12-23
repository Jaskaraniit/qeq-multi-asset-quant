"""qeq.infra.db.schema: names and declared metadata of the QEQ database (P2-I01, P2-I03).

``METADATA`` is what the database should contain after every migration has run. The
migration tests compare it with a migrated database, in both directions, so a table that
exists in only one of them fails CI. Checks, exclusion constraints, triggers and rights are
not part of that comparison; the integration tests cover them.

Every fact table has the same columns for the canonical bytes and the three times
(:func:`fact_table`). A ``*_current`` table holds the latest revision of each range, so that
PostgreSQL can refuse overlaps; it can be rebuilt from the history (P2-D07).
"""

from __future__ import annotations

from typing import Any, Final

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    PrimaryKeyConstraint,
    Table,
    Text,
    Uuid,
)
from sqlalchemy.dialects.postgresql import DATERANGE

__all__ = [
    "APP_ROLE",
    "CURRENT_STATE_TABLES",
    "METADATA",
    "MIGRATOR_ROLE",
    "SCHEMAS",
    "STORE_VERSION",
    "current_table",
    "table",
]

#: ``ref`` holds facts about instruments and markets, ``catalog`` which data exist (P2-D02).
SCHEMAS: Final = ("ref", "catalog")

#: Group roles without login. A person or service logs in as a member of one of them.
APP_ROLE: Final = "qeq_app"
MIGRATOR_ROLE: Final = "qeq_migrator"

#: Fixed constraint names, so that migrations can refer to them on every platform.
METADATA: Final = MetaData(
    naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_N_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    }
)


def _text(name: str, *args: Any, **kwargs: Any) -> Column[Any]:
    return Column(name, Text, *args, nullable=kwargs.pop("nullable", False), **kwargs)


def _uuid(name: str, *args: Any) -> Column[Any]:
    return Column(name, Uuid, *args, nullable=False)


def _range() -> tuple[Column[Any], Column[Any]]:
    return Column("valid_from", Date, nullable=False), Column("valid_to", Date)


def fact_table(name: str, key: tuple[str, ...], *columns: Any, schema: str = "ref") -> Table:
    """An append-only history table: one row for each revision of each record."""
    return Table(
        name,
        METADATA,
        *columns,
        Column("revision", Integer, nullable=False),
        Column("canonical", LargeBinary, nullable=False),
        _text("content_hash"),
        Column("event_date", Date),
        Column("event_at", DateTime(timezone=True)),
        Column("available_at", DateTime(timezone=True)),
        _text("availability_class"),
        _text("availability_rule", nullable=True),
        Column("recorded_at", DateTime(timezone=True), nullable=False),
        PrimaryKeyConstraint(*key, "revision"),
        schema=schema,
    )


def _current(history: Table, key: tuple[str, ...], *columns: Any) -> Table:
    """The latest revision of each record of ``history``."""
    return Table(
        f"{history.name}_current",
        METADATA,
        *columns,
        Column("revision", Integer, nullable=False),
        PrimaryKeyConstraint(*key),
        ForeignKeyConstraint([*key, "revision"], [history.c[name] for name in (*key, "revision")]),
        schema=history.schema,
    )


Table(
    "currency",
    METADATA,
    _text("code", primary_key=True),
    _text("name"),
    Column("minor_units", Integer, nullable=False),
    schema="ref",
)
Table(
    "exchange",
    METADATA,
    _text("mic", primary_key=True),
    _text("name"),
    _text("country"),
    _text("timezone"),
    schema="ref",
)
#: One row. Every commit that writes facts increases it, so two writers never both succeed.
STORE_VERSION: Final = Table(
    "store_version",
    METADATA,
    Column("only_row", Boolean, primary_key=True),
    Column("version", BigInteger, nullable=False),
    schema="ref",
)

_instrument = fact_table(
    "instrument",
    ("instrument_id",),
    _uuid("instrument_id"),
    _text("asset_class"),
    _text("name"),
)
_current(_instrument, ("instrument_id",), _uuid("instrument_id"))
_listing = fact_table(
    "listing",
    ("listing_id",),
    _uuid("listing_id"),
    _uuid("instrument_id", ForeignKey("ref.instrument_current.instrument_id")),
    _text("mic", ForeignKey("ref.exchange.mic")),
    _text("symbol"),
    *_range(),
)
Index(None, _listing.c.mic, _listing.c.symbol)
Index(None, _listing.c.instrument_id)
_current(
    _listing,
    ("listing_id",),
    _uuid("listing_id"),
    _text("mic"),
    _text("symbol"),
    Column("valid", DATERANGE, nullable=False),
)
_identifier = fact_table(
    "instrument_identifier",
    ("instrument_id", "scheme", "value", "valid_from"),
    _uuid("instrument_id"),
    _text("scheme"),
    _text("value"),
    *_range(),
)
Index(None, _identifier.c.scheme, _identifier.c.value)
_current(
    _identifier,
    ("instrument_id", "scheme", "value", "valid_from"),
    _uuid("instrument_id"),
    _text("scheme"),
    _text("value"),
    Column("valid_from", Date, nullable=False),
    Column("valid", DATERANGE, nullable=False),
)
_symbol = fact_table(
    "provider_symbol",
    ("provider", "code", "listing_id", "valid_from"),
    _text("provider"),
    _text("code"),
    _uuid("listing_id", ForeignKey("ref.listing_current.listing_id")),
    *_range(),
)
_current(
    _symbol,
    ("provider", "code", "listing_id", "valid_from"),
    _text("provider"),
    _text("code"),
    _uuid("listing_id"),
    Column("valid_from", Date, nullable=False),
    Column("valid", DATERANGE, nullable=False),
)
_spec = fact_table(
    "contract_spec",
    ("listing_id", "valid_from"),
    _uuid("listing_id"),
    *_range(),
)
_current(
    _spec,
    ("listing_id", "valid_from"),
    _uuid("listing_id"),
    Column("valid_from", Date, nullable=False),
    Column("valid", DATERANGE, nullable=False),
)
fact_table(
    "trading_calendar",
    ("calendar_id", "calendar_version"),
    _text("calendar_id"),
    Column("calendar_version", Integer, nullable=False),
    _text("mic", ForeignKey("ref.exchange.mic")),
    Column("first_day", Date, nullable=False),
    Column("last_day", Date, nullable=False),
)
fact_table(
    "session",
    ("calendar_id", "session_date"),
    _text("calendar_id"),
    Column("session_date", Date, nullable=False),
    Column("calendar_version", Integer, nullable=False),
    _text("kind"),
    Column("opens_at", DateTime(timezone=True)),
    Column("closes_at", DateTime(timezone=True)),
)
_rule = fact_table(
    "closing_price_rule",
    ("mic", "scope", "trading_group", "valid_from"),
    _text("mic", ForeignKey("ref.exchange.mic")),
    _text("scope"),
    _text("trading_group"),
    _text("method"),
    *_range(),
)
_current(
    _rule,
    ("mic", "scope", "trading_group", "valid_from"),
    _text("mic"),
    _text("scope"),
    _text("trading_group"),
    Column("valid_from", Date, nullable=False),
    Column("valid", DATERANGE, nullable=False),
)
_member = fact_table(
    "trading_group_member",
    ("listing_id", "trading_group", "valid_from"),
    _uuid("listing_id", ForeignKey("ref.listing_current.listing_id")),
    _text("trading_group"),
    Column("member", Boolean, nullable=False),
    *_range(),
)
_current(
    _member,
    ("listing_id", "trading_group", "valid_from"),
    _uuid("listing_id"),
    _text("trading_group"),
    Column("valid_from", Date, nullable=False),
    Column("valid", DATERANGE, nullable=False),
)
_action = fact_table(
    "corporate_action",
    ("ca_id",),
    _uuid("ca_id"),
    _uuid("instrument_id", ForeignKey("ref.instrument_current.instrument_id")),
    _text("type"),
    Column("ex_date", Date, nullable=False),
    Column("cancelled", Boolean, nullable=False),
)
Index(None, _action.c.instrument_id)
_reference = fact_table(
    "action_reference",
    ("dataset_id", "reference"),
    _text("dataset_id"),
    _text("reference"),
    _uuid("ca_id"),
)
Index(None, _reference.c.ca_id)
fact_table(
    "series",
    ("series_id", "version"),
    _text("series_id"),
    Column("version", Integer, nullable=False),
    _text("dataset_id"),
    _text("kind"),
)
fact_table(
    "universe",
    ("universe_id", "version"),
    _text("universe_id"),
    Column("version", Integer, nullable=False),
    _text("kind"),
    _text("dataset_id"),
)
_universe_member = fact_table(
    "universe_member",
    ("universe_id", "listing_id", "valid_from"),
    _text("universe_id"),
    _uuid("listing_id", ForeignKey("ref.listing_current.listing_id")),
    *_range(),
)
_current(
    _universe_member,
    ("universe_id", "listing_id", "valid_from"),
    _text("universe_id"),
    _uuid("listing_id"),
    Column("valid_from", Date, nullable=False),
    Column("valid", DATERANGE, nullable=False),
)
fact_table(
    "universe_completeness",
    ("universe_id", "venue", "year"),
    _text("universe_id"),
    _text("venue", ForeignKey("ref.exchange.mic")),
    Column("year", Integer, nullable=False),
    _text("value"),
)


for _name, _owner in (
    ("provider", "provider"),
    ("dataset_declaration", "dataset_id"),
    ("dataset_assessment", "dataset_id"),
    ("dataset_approval", "dataset_id"),
):
    fact_table(
        _name,
        (_owner, "version"),
        _text(_owner),
        Column("version", Integer, nullable=False),
        schema="catalog",
    )
fact_table("availability_rule", ("rule_id",), _text("rule_id"), schema="catalog")
fact_table("file_mapping", ("mapping_id",), _text("mapping_id"), schema="catalog")
fact_table(
    "raw_object",
    ("dataset_id", "sha256"),
    _text("dataset_id"),
    _text("sha256"),
    Column("size", BigInteger, nullable=False),
    schema="catalog",
)
_batch = fact_table(
    "ingest_batch",
    ("batch_id",),
    _text("batch_id"),
    _text("dataset_id"),
    _text("mapping"),
    Column("generation", Integer, nullable=False),
    schema="catalog",
)
Index(None, _batch.c.dataset_id)
fact_table(
    "batch_event",
    ("batch_id", "sequence"),
    _text("batch_id"),
    Column("sequence", Integer, nullable=False),
    _text("state"),
    schema="catalog",
)
_commit = fact_table(
    "batch_commit", ("batch_id",), _text("batch_id"), _text("dataset_id"), schema="catalog"
)
Index(None, _commit.c.dataset_id)
_file = fact_table(
    "curated_file",
    ("path",),
    _text("path"),
    _text("dataset_id"),
    _text("venue"),
    Column("year", Integer, nullable=False),
    _text("batch_id"),
    Column("row_count", BigInteger, nullable=False),
    _text("sha256"),
    _text("logical_hash"),
    schema="catalog",
)
Index(None, _file.c.dataset_id, _file.c.venue, _file.c.year)
_snapshot = fact_table(
    "snapshot",
    ("snapshot_id",),
    _text("snapshot_id"),
    Column("knowledge_ceiling", DateTime(timezone=True), nullable=False),
    Column("recorded_ceiling", DateTime(timezone=True), nullable=False),
    _text("completeness"),
    schema="catalog",
)
#: Both keys are written once, so the revision is always 1. A file in use cannot go.
_snapshot_file = fact_table(
    "snapshot_file",
    ("snapshot_id", "path"),
    _text("snapshot_id"),
    _text("path"),
    _text("sha256"),
    schema="catalog",
)
_snapshot_file.append_constraint(
    ForeignKeyConstraint(
        ["snapshot_id", "revision"], [_snapshot.c.snapshot_id, _snapshot.c.revision]
    )
)
_snapshot_file.append_constraint(
    ForeignKeyConstraint(["path", "revision"], [_file.c.path, _file.c.revision])
)
fact_table(
    "batch_report",
    ("batch_id", "attempt"),
    _text("batch_id"),
    Column("attempt", Integer, nullable=False),
    Column("records", BigInteger, nullable=False),
    Column("accepted", BigInteger, nullable=False),
    Column("rejected", BigInteger, nullable=False),
    Column("quarantined", Boolean, nullable=False),
    schema="catalog",
)
_rejection = fact_table(
    "row_rejection",
    ("batch_id", "attempt", "record"),
    _text("batch_id"),
    Column("attempt", Integer, nullable=False),
    Column("record", BigInteger, nullable=False),
    Column("listing_id", Uuid),
    Column("session_date", Date),
    schema="catalog",
)
Index(None, _rejection.c.listing_id, _rejection.c.session_date)
_issue = fact_table(
    "quality_issue",
    ("issue_id",),
    _text("issue_id"),
    _text("dataset_id"),
    _text("rule"),
    _text("severity"),
    Column("listing_id", Uuid),
    Column("session_date", Date),
    schema="catalog",
)
Index(None, _issue.c.dataset_id)


def table(name: str) -> Table:
    """The declared table ``name``; names are unique across the schemas."""
    found = [METADATA.tables.get(f"{schema}.{name}") for schema in SCHEMAS]
    (only,) = (item for item in found if item is not None)
    return only


def current_table(name: str) -> Table | None:
    return METADATA.tables.get(f"ref.{name}_current")


#: The only tables that the application may update (P2-D07).
CURRENT_STATE_TABLES: Final = frozenset(
    {"ref.store_version"} | {key for key in METADATA.tables if key.endswith("_current")}
)
