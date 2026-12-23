"""Snapshots and the files that they read (P2-I16). Revision 0013, after 0012."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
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
CREATE TABLE catalog.snapshot (
    snapshot_id text NOT NULL CHECK (snapshot_id ~ '^[0-9a-f]{{64}}$'),
    knowledge_ceiling timestamptz NOT NULL,
    recorded_ceiling timestamptz NOT NULL,
    completeness text NOT NULL CHECK (completeness IN ('complete', 'unknown', 'incomplete')),
    {FACT},
    CHECK (knowledge_ceiling <= recorded_ceiling),
    CONSTRAINT pk_snapshot PRIMARY KEY (snapshot_id, revision),
    CONSTRAINT ck_snapshot_written_once CHECK (revision = 1)
);
CREATE TABLE catalog.snapshot_file (
    snapshot_id text NOT NULL,
    path text NOT NULL,
    sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{{64}}$'),
    {FACT},
    CONSTRAINT pk_snapshot_file PRIMARY KEY (snapshot_id, path, revision),
    CONSTRAINT ck_snapshot_file_written_once CHECK (revision = 1),
    CONSTRAINT fk_snapshot_file_snapshot_id_revision_snapshot
        FOREIGN KEY (snapshot_id, revision) REFERENCES catalog.snapshot (snapshot_id, revision),
    CONSTRAINT fk_snapshot_file_path_revision_curated_file
        FOREIGN KEY (path, revision) REFERENCES catalog.curated_file (path, revision)
);
"""


def upgrade() -> None:
    op.execute(sa.text("SET LOCAL ROLE qeq_migrator"))
    for statement in TABLES.split(";\n"):
        if statement.strip():
            op.execute(sa.text(statement))
    for name in ("snapshot", "snapshot_file"):
        op.execute(sa.text(f"SELECT catalog.make_append_only('catalog.{name}')"))
    op.execute(sa.text("RESET ROLE"))


def downgrade() -> None:
    raise NotImplementedError("QEQ migrations are forward-only: restore a backup instead")
