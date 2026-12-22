"""Batch reports, rejected rows and quality issues (P2-I09).

Revision 0008, after 0007. A rejected row is kept as raw text inside its canonical bytes,
because it was never accepted (P2-D02).
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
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
CREATE TABLE catalog.batch_report (
    batch_id text NOT NULL,
    attempt integer NOT NULL CHECK (attempt >= 1),
    records bigint NOT NULL,
    accepted bigint NOT NULL CHECK (accepted >= 0),
    rejected bigint NOT NULL CHECK (rejected >= 0),
    quarantined boolean NOT NULL,
    {FACT},
    CONSTRAINT pk_batch_report PRIMARY KEY (batch_id, attempt, revision),
    CONSTRAINT ck_batch_report_written_once CHECK (revision = 1),
    CHECK (records = accepted + rejected)
);
CREATE TABLE catalog.row_rejection (
    batch_id text NOT NULL,
    attempt integer NOT NULL,
    record bigint NOT NULL CHECK (record >= 1),
    listing_id uuid,
    session_date date,
    {FACT},
    CONSTRAINT pk_row_rejection PRIMARY KEY (batch_id, attempt, record, revision),
    CONSTRAINT ck_row_rejection_written_once CHECK (revision = 1)
);
CREATE INDEX ix_row_rejection_listing_id_session_date
    ON catalog.row_rejection (listing_id, session_date);
CREATE TABLE catalog.quality_issue (
    issue_id text NOT NULL,
    dataset_id text NOT NULL,
    rule text NOT NULL,
    severity text NOT NULL CHECK (severity IN ('blocking', 'warning', 'info')),
    listing_id uuid,
    session_date date,
    {FACT},
    CONSTRAINT pk_quality_issue PRIMARY KEY (issue_id, revision),
    CONSTRAINT ck_quality_issue_written_once CHECK (revision = 1)
);
CREATE INDEX ix_quality_issue_dataset_id ON catalog.quality_issue (dataset_id);
"""


def upgrade() -> None:
    op.execute(sa.text("SET LOCAL ROLE qeq_migrator"))
    for statement in TABLES.split(";\n"):
        if statement.strip():
            op.execute(sa.text(statement))
    for name in ("batch_report", "row_rejection", "quality_issue"):
        op.execute(sa.text(f"SELECT catalog.make_append_only('catalog.{name}')"))
    op.execute(sa.text("RESET ROLE"))


def downgrade() -> None:
    raise NotImplementedError("QEQ migrations are forward-only: restore a backup instead")
