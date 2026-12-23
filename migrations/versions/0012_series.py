"""Definitions of fixings and rate series (P2-I15). Revision 0012, after 0011."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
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
            "CREATE TABLE ref.series (series_id text NOT NULL, "
            "version integer NOT NULL CHECK (version >= 1), dataset_id text NOT NULL, "
            f"kind text NOT NULL CHECK (kind IN ('fx_fixing', 'interest_rate')), {FACT}, "
            "CONSTRAINT pk_series PRIMARY KEY (series_id, version, revision), "
            "CONSTRAINT ck_series_written_once CHECK (revision = 1))"
        )
    )
    op.execute(sa.text("SELECT catalog.make_append_only('ref.series')"))
    op.execute(sa.text("RESET ROLE"))


def downgrade() -> None:
    raise NotImplementedError("QEQ migrations are forward-only: restore a backup instead")
