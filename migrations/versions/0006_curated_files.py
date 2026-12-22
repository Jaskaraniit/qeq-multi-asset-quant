"""The register of curated files (P2-I07).

Revision 0006, after 0005. A Parquet file counts only if it is named here (P2-D09). The
database holds its path, range, counts and hashes, never a price.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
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
CREATE TABLE catalog.curated_file (
    path text NOT NULL,
    dataset_id text NOT NULL,
    venue text NOT NULL,
    year integer NOT NULL,
    batch_id text NOT NULL,
    row_count bigint NOT NULL CHECK (row_count >= 1),
    sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{{64}}$'),
    logical_hash text NOT NULL CHECK (logical_hash ~ '^[0-9a-f]{{64}}$'),
    {FACT},
    CONSTRAINT pk_curated_file PRIMARY KEY (path, revision),
    CONSTRAINT ck_curated_file_written_once CHECK (revision = 1)
);
CREATE INDEX ix_curated_file_dataset_id_venue_year
    ON catalog.curated_file (dataset_id, venue, year);
"""


def upgrade() -> None:
    op.execute(sa.text("SET LOCAL ROLE qeq_migrator"))
    for statement in TABLES.split(";\n"):
        if statement.strip():
            op.execute(sa.text(statement))
    op.execute(sa.text("SELECT catalog.make_append_only('catalog.curated_file')"))
    op.execute(sa.text("RESET ROLE"))


def downgrade() -> None:
    raise NotImplementedError("QEQ migrations are forward-only: restore a backup instead")
