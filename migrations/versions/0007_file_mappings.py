"""File mappings (P2-I08). Revision 0007, after 0006. Written once under a name and version."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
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


def upgrade() -> None:
    op.execute(sa.text("SET LOCAL ROLE qeq_migrator"))
    op.execute(
        sa.text(
            f"CREATE TABLE catalog.file_mapping (mapping_id text NOT NULL, {FACT}, "
            "CONSTRAINT pk_file_mapping PRIMARY KEY (mapping_id, revision), "
            "CONSTRAINT ck_file_mapping_written_once CHECK (revision = 1))"
        )
    )
    op.execute(sa.text("SELECT catalog.make_append_only('catalog.file_mapping')"))
    op.execute(sa.text("RESET ROLE"))


def downgrade() -> None:
    raise NotImplementedError("QEQ migrations are forward-only: restore a backup instead")
