"""Universes, their members and completeness (P2-I14). Revision 0011, after 0010."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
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
CREATE TABLE ref.universe (
    universe_id text NOT NULL,
    version integer NOT NULL CHECK (version >= 1),
    kind text NOT NULL,
    dataset_id text NOT NULL,
    {FACT},
    CONSTRAINT pk_universe PRIMARY KEY (universe_id, version, revision),
    CONSTRAINT ck_universe_written_once CHECK (revision = 1)
);
CREATE TABLE ref.universe_member (
    universe_id text NOT NULL,
    listing_id uuid NOT NULL REFERENCES ref.listing_current (listing_id),
    {RANGE},
    {FACT},
    CONSTRAINT pk_universe_member PRIMARY KEY (universe_id, listing_id, valid_from, revision)
);
CREATE TABLE ref.universe_member_current (
    universe_id text NOT NULL,
    listing_id uuid NOT NULL,
    valid_from date NOT NULL,
    {VALID},
    revision integer NOT NULL,
    CONSTRAINT pk_universe_member_current PRIMARY KEY (universe_id, listing_id, valid_from),
    FOREIGN KEY (universe_id, listing_id, valid_from, revision)
        REFERENCES ref.universe_member (universe_id, listing_id, valid_from, revision),
    CHECK (lower(valid) = valid_from),
    CONSTRAINT ex_universe_member_current EXCLUDE USING gist
        (universe_id WITH =, listing_id WITH =, valid WITH &&)
);
CREATE TABLE ref.universe_completeness (
    universe_id text NOT NULL,
    venue text NOT NULL REFERENCES ref.exchange (mic),
    year integer NOT NULL,
    value text NOT NULL CHECK (value IN ('complete', 'unknown', 'incomplete')),
    {FACT},
    CONSTRAINT pk_universe_completeness PRIMARY KEY (universe_id, venue, year, revision)
);
"""
APPEND_ONLY = ("universe", "universe_member", "universe_completeness")
CURRENT_STATE = ("universe_member_current",)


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
