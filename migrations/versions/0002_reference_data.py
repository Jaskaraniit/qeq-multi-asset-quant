"""Reference data: instruments, listings, identifiers, provider symbols, specifications (P2-I03).

Revision 0002, after 0001.

* History tables are append-only and hold every revision with its canonical bytes and its
  three times (P2-D04, P2-D07). Ranges of old revisions may overlap, so they carry no
  exclusion constraint.
* A ``*_current`` table holds the latest revision of each range and refuses overlaps. The
  application writes it in the same transaction; it can be rebuilt from the history.
* ``ref.store_version`` has one row. Every writing commit increases it, so that two
  writers never both succeed.

An instrument identifier and a contract specification may be stored before the instrument
or listing they name, as the Phase 1 persistence contract allows. They therefore have no
foreign key to it.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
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
CREATE TABLE ref.currency (
    code text NOT NULL CONSTRAINT pk_currency PRIMARY KEY CHECK (code ~ '^[A-Z]{{3}}$'),
    name text NOT NULL,
    minor_units integer NOT NULL CHECK (minor_units >= 0)
);
CREATE TABLE ref.exchange (
    mic text NOT NULL CONSTRAINT pk_exchange PRIMARY KEY CHECK (mic ~ '^[A-Z0-9]{{4}}$'),
    name text NOT NULL,
    country text NOT NULL,
    timezone text NOT NULL
);
CREATE TABLE ref.store_version (
    only_row boolean NOT NULL CONSTRAINT pk_store_version PRIMARY KEY CHECK (only_row),
    version bigint NOT NULL
);

CREATE TABLE ref.instrument (
    instrument_id uuid NOT NULL,
    asset_class text NOT NULL,
    name text NOT NULL,
    {FACT},
    CONSTRAINT pk_instrument PRIMARY KEY (instrument_id, revision)
);
CREATE TABLE ref.instrument_current (
    instrument_id uuid NOT NULL CONSTRAINT pk_instrument_current PRIMARY KEY,
    revision integer NOT NULL,
    FOREIGN KEY (instrument_id, revision) REFERENCES ref.instrument (instrument_id, revision)
);

CREATE TABLE ref.listing (
    listing_id uuid NOT NULL,
    instrument_id uuid NOT NULL REFERENCES ref.instrument_current (instrument_id),
    mic text NOT NULL REFERENCES ref.exchange (mic),
    symbol text NOT NULL,
    {RANGE},
    {FACT},
    CONSTRAINT pk_listing PRIMARY KEY (listing_id, revision)
);
CREATE INDEX ix_listing_mic_symbol ON ref.listing (mic, symbol);
CREATE INDEX ix_listing_instrument_id ON ref.listing (instrument_id);
CREATE TABLE ref.listing_current (
    listing_id uuid NOT NULL CONSTRAINT pk_listing_current PRIMARY KEY,
    mic text NOT NULL,
    symbol text NOT NULL,
    {VALID},
    revision integer NOT NULL,
    FOREIGN KEY (listing_id, revision) REFERENCES ref.listing (listing_id, revision),
    CONSTRAINT ex_listing_current EXCLUDE USING gist
        (mic WITH =, symbol WITH =, valid WITH &&)
);

CREATE TABLE ref.instrument_identifier (
    instrument_id uuid NOT NULL,
    scheme text NOT NULL,
    value text NOT NULL,
    {RANGE},
    {FACT},
    CONSTRAINT pk_instrument_identifier
        PRIMARY KEY (instrument_id, scheme, value, valid_from, revision)
);
CREATE INDEX ix_instrument_identifier_scheme_value ON ref.instrument_identifier (scheme, value);
CREATE TABLE ref.instrument_identifier_current (
    instrument_id uuid NOT NULL,
    scheme text NOT NULL,
    value text NOT NULL,
    valid_from date NOT NULL,
    {VALID},
    revision integer NOT NULL,
    CONSTRAINT pk_instrument_identifier_current
        PRIMARY KEY (instrument_id, scheme, value, valid_from),
    FOREIGN KEY (instrument_id, scheme, value, valid_from, revision)
        REFERENCES ref.instrument_identifier (instrument_id, scheme, value, valid_from, revision),
    CHECK (lower(valid) = valid_from),
    CONSTRAINT ex_instrument_identifier_current EXCLUDE USING gist
        (scheme WITH =, value WITH =, valid WITH &&)
);

CREATE TABLE ref.provider_symbol (
    provider text NOT NULL,
    code text NOT NULL,
    listing_id uuid NOT NULL REFERENCES ref.listing_current (listing_id),
    {RANGE},
    {FACT},
    CONSTRAINT pk_provider_symbol PRIMARY KEY (provider, code, listing_id, valid_from, revision)
);
CREATE TABLE ref.provider_symbol_current (
    provider text NOT NULL,
    code text NOT NULL,
    listing_id uuid NOT NULL,
    valid_from date NOT NULL,
    {VALID},
    revision integer NOT NULL,
    CONSTRAINT pk_provider_symbol_current PRIMARY KEY (provider, code, listing_id, valid_from),
    FOREIGN KEY (provider, code, listing_id, valid_from, revision)
        REFERENCES ref.provider_symbol (provider, code, listing_id, valid_from, revision),
    CHECK (lower(valid) = valid_from),
    CONSTRAINT ex_provider_symbol_current EXCLUDE USING gist
        (provider WITH =, code WITH =, valid WITH &&)
);

CREATE TABLE ref.contract_spec (
    listing_id uuid NOT NULL,
    {RANGE},
    {FACT},
    CONSTRAINT pk_contract_spec PRIMARY KEY (listing_id, valid_from, revision)
);
CREATE TABLE ref.contract_spec_current (
    listing_id uuid NOT NULL,
    valid_from date NOT NULL,
    {VALID},
    revision integer NOT NULL,
    CONSTRAINT pk_contract_spec_current PRIMARY KEY (listing_id, valid_from),
    FOREIGN KEY (listing_id, valid_from, revision)
        REFERENCES ref.contract_spec (listing_id, valid_from, revision),
    CHECK (lower(valid) = valid_from),
    CONSTRAINT ex_contract_spec_current EXCLUDE USING gist
        (listing_id WITH =, valid WITH &&)
);
"""

SEEDS = """
INSERT INTO ref.store_version VALUES (true, 0);
INSERT INTO ref.currency (code, name, minor_units) VALUES
    ('INR', 'Indian Rupee', 2),
    ('USD', 'US Dollar', 2);
INSERT INTO ref.exchange (mic, name, country, timezone) VALUES
    ('XNSE', 'National Stock Exchange of India', 'IN', 'Asia/Kolkata'),
    ('XBOM', 'BSE', 'IN', 'Asia/Kolkata'),
    ('XNYS', 'New York Stock Exchange', 'US', 'America/New_York'),
    ('XNAS', 'Nasdaq', 'US', 'America/New_York'),
    ('ARCX', 'NYSE Arca', 'US', 'America/New_York'),
    ('XASE', 'NYSE American', 'US', 'America/New_York'),
    ('BATS', 'Cboe BZX U.S. Equities Exchange', 'US', 'America/New_York');
"""

APPEND_ONLY = (
    "currency",
    "exchange",
    "instrument",
    "listing",
    "instrument_identifier",
    "provider_symbol",
    "contract_spec",
)
CURRENT_STATE = (
    "store_version",
    "instrument_current",
    "listing_current",
    "instrument_identifier_current",
    "provider_symbol_current",
    "contract_spec_current",
)


def upgrade() -> None:
    op.execute(sa.text("SET LOCAL ROLE qeq_migrator"))
    for statement in (TABLES + SEEDS).split(";\n"):
        if statement.strip():
            op.execute(sa.text(statement))
    for name in APPEND_ONLY:
        op.execute(sa.text(f"SELECT catalog.make_append_only('ref.{name}')"))
    for name in CURRENT_STATE:
        op.execute(sa.text(f"GRANT SELECT, INSERT, UPDATE ON ref.{name} TO qeq_app"))
    op.execute(sa.text("RESET ROLE"))


def downgrade() -> None:
    raise NotImplementedError("QEQ migrations are forward-only: restore a backup instead")
