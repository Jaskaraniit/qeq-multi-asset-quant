"""Raw objects, ingestion batches and their events (P2-I06).

Revision 0005, after 0004. All three tables are append-only, one revision per record. The
state of a batch is its last event; the order of states is checked by the application.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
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
TABLES = f"""
CREATE TABLE catalog.raw_object (
    dataset_id text NOT NULL,
    sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{{64}}$'),
    size bigint NOT NULL CHECK (size >= 0),
    {FACT},
    CONSTRAINT pk_raw_object PRIMARY KEY (dataset_id, sha256, revision),
    CONSTRAINT ck_raw_object_written_once CHECK (revision = 1)
);
CREATE TABLE catalog.ingest_batch (
    batch_id text NOT NULL CHECK (batch_id ~ '^b-[0-9a-f]{{32}}$'),
    dataset_id text NOT NULL,
    mapping text NOT NULL,
    generation integer NOT NULL CHECK (generation >= 1),
    {FACT},
    CONSTRAINT pk_ingest_batch PRIMARY KEY (batch_id, revision),
    CONSTRAINT ck_ingest_batch_written_once CHECK (revision = 1)
);
CREATE INDEX ix_ingest_batch_dataset_id ON catalog.ingest_batch (dataset_id);
CREATE TABLE catalog.batch_event (
    batch_id text NOT NULL,
    sequence integer NOT NULL CHECK (sequence >= 1),
    state text NOT NULL CHECK (state IN
        ('landed', 'normalised', 'validated', 'committed', 'quarantined', 'abandoned')),
    {FACT},
    CONSTRAINT pk_batch_event PRIMARY KEY (batch_id, sequence, revision),
    CONSTRAINT ck_batch_event_written_once CHECK (revision = 1),
    CHECK ((sequence = 1) = (state = 'landed'))
);
"""


def upgrade() -> None:
    op.execute(sa.text("SET LOCAL ROLE qeq_migrator"))
    for statement in TABLES.split(";\n"):
        if statement.strip():
            op.execute(sa.text(statement))
    for name in ("raw_object", "ingest_batch", "batch_event"):
        op.execute(sa.text(f"SELECT catalog.make_append_only('catalog.{name}')"))
    op.execute(sa.text("RESET ROLE"))


def downgrade() -> None:
    raise NotImplementedError("QEQ migrations are forward-only: restore a backup instead")
