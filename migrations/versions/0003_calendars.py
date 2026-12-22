"""Calendars, sessions, closing-price rules and trading groups (P2-I04).

Revision 0003, after 0002.

* ``ref.trading_calendar`` lists the calendar versions, ``ref.session`` one record per
  weekday and special session. A version stores only the days it changes (P2-D13), so
  ``ref.session`` names the version that brought each revision. The phases of a session are
  part of its canonical bytes.
* Closing-price rules and trading-group memberships have effective ranges and, like the
  ranges of 0002, a current-state table that refuses overlaps.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

FACT = """
    revision integer NOT NULL CHECK (revision >= 1),
    canonical bytea NOT NULL,
    content_hash text NOT NULL CHECK (content_hash ~ '^[0-9a-f]{64}$'),
    event_date date,
    event_at timestamptz,
    available_at timestamptz,
    availability_class text NOT NULL
        CHECK (availability_class IN ('observed', 'provider_reported', 'modelled', 'unknown')),
    availability_rule text,
    recorded_at timestamptz NOT NULL,
    CHECK ((event_date IS NULL) <> (event_at IS NULL)),
    CHECK ((available_at IS NULL) = (availability_class = 'unknown')),
    CHECK ((availability_rule IS NULL) = (availability_class <> 'modelled')),
    CHECK (availability_class <> 'observed' OR available_at <= recorded_at)
"""
RANGE = "valid_from date NOT NULL, valid_to date CHECK (valid_to > valid_from)"
VALID = "valid daterange NOT NULL CHECK (NOT isempty(valid) AND lower(valid) IS NOT NULL)"

TABLES = f"""
CREATE TABLE ref.trading_calendar (
    calendar_id text NOT NULL,
    calendar_version integer NOT NULL CHECK (calendar_version >= 1),
    mic text NOT NULL REFERENCES ref.exchange (mic),
    first_day date NOT NULL,
    last_day date NOT NULL CHECK (last_day >= first_day),
    {FACT},
    CONSTRAINT pk_trading_calendar PRIMARY KEY (calendar_id, calendar_version, revision),
    CONSTRAINT ck_trading_calendar_written_once CHECK (revision = 1)
);
CREATE TABLE ref.session (
    calendar_id text NOT NULL,
    session_date date NOT NULL,
    calendar_version integer NOT NULL CHECK (calendar_version >= 1),
    kind text NOT NULL CHECK (kind IN ('closed', 'regular', 'half_day', 'special')),
    opens_at timestamptz,
    closes_at timestamptz CHECK (closes_at > opens_at),
    {FACT},
    CONSTRAINT pk_session PRIMARY KEY (calendar_id, session_date, revision),
    CHECK ((opens_at IS NULL) = (kind = 'closed')),
    CHECK ((closes_at IS NULL) = (kind = 'closed'))
);

CREATE TABLE ref.closing_price_rule (
    mic text NOT NULL REFERENCES ref.exchange (mic),
    scope text NOT NULL CHECK (scope IN ('all', 'members', 'non_members')),
    trading_group text NOT NULL,
    method text NOT NULL,
    {RANGE},
    {FACT},
    CONSTRAINT pk_closing_price_rule
        PRIMARY KEY (mic, scope, trading_group, valid_from, revision),
    CHECK ((scope = 'all') = (trading_group = ''))
);
CREATE TABLE ref.closing_price_rule_current (
    mic text NOT NULL,
    scope text NOT NULL,
    trading_group text NOT NULL,
    valid_from date NOT NULL,
    {VALID},
    revision integer NOT NULL,
    CONSTRAINT pk_closing_price_rule_current PRIMARY KEY (mic, scope, trading_group, valid_from),
    FOREIGN KEY (mic, scope, trading_group, valid_from, revision)
        REFERENCES ref.closing_price_rule (mic, scope, trading_group, valid_from, revision),
    CHECK (lower(valid) = valid_from),
    CONSTRAINT ex_closing_price_rule_current EXCLUDE USING gist
        (mic WITH =, scope WITH =, trading_group WITH =, valid WITH &&)
);

CREATE TABLE ref.trading_group_member (
    listing_id uuid NOT NULL REFERENCES ref.listing_current (listing_id),
    trading_group text NOT NULL,
    member boolean NOT NULL,
    {RANGE},
    {FACT},
    CONSTRAINT pk_trading_group_member
        PRIMARY KEY (listing_id, trading_group, valid_from, revision)
);
CREATE TABLE ref.trading_group_member_current (
    listing_id uuid NOT NULL,
    trading_group text NOT NULL,
    valid_from date NOT NULL,
    {VALID},
    revision integer NOT NULL,
    CONSTRAINT pk_trading_group_member_current PRIMARY KEY (listing_id, trading_group, valid_from),
    FOREIGN KEY (listing_id, trading_group, valid_from, revision)
        REFERENCES ref.trading_group_member (listing_id, trading_group, valid_from, revision),
    CHECK (lower(valid) = valid_from),
    CONSTRAINT ex_trading_group_member_current EXCLUDE USING gist
        (listing_id WITH =, trading_group WITH =, valid WITH &&)
);
"""
APPEND_ONLY = ("trading_calendar", "session", "closing_price_rule", "trading_group_member")
CURRENT_STATE = ("closing_price_rule_current", "trading_group_member_current")


def upgrade() -> None:
    op.execute(sa.text("SET LOCAL ROLE qeq_migrator"))
    for statement in TABLES.split(";\n"):
        if statement.strip():
            op.execute(sa.text(statement))
    for name in APPEND_ONLY:
        op.execute(sa.text(f"SELECT catalog.make_append_only('ref.{name}')"))
    for name in CURRENT_STATE:
        op.execute(sa.text(f"GRANT SELECT, INSERT, UPDATE ON ref.{name} TO qeq_app"))
    op.execute(sa.text("RESET ROLE"))


def downgrade() -> None:
    raise NotImplementedError("QEQ migrations are forward-only: restore a backup instead")
