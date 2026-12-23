"""Corporate actions (P2-I11). Revision 0010, after 0009."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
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
            "CREATE TABLE ref.corporate_action (ca_id uuid NOT NULL, "
            "instrument_id uuid NOT NULL REFERENCES ref.instrument_current (instrument_id), "
            "type text NOT NULL, ex_date date NOT NULL, cancelled boolean NOT NULL, "
            f"{FACT}, CONSTRAINT pk_corporate_action PRIMARY KEY (ca_id, revision))"
        )
    )
    op.execute(
        sa.text(
            "CREATE INDEX ix_corporate_action_instrument_id ON ref.corporate_action (instrument_id)"
        )
    )
    op.execute(
        sa.text(
            "CREATE TABLE ref.action_reference (dataset_id text NOT NULL, "
            f"reference text NOT NULL, ca_id uuid NOT NULL, {FACT}, "
            "CONSTRAINT pk_action_reference PRIMARY KEY (dataset_id, reference, revision), "
            "CONSTRAINT ck_action_reference_written_once CHECK (revision = 1))"
        )
    )
    op.execute(sa.text("CREATE INDEX ix_action_reference_ca_id ON ref.action_reference (ca_id)"))
    for table in ("corporate_action", "action_reference"):
        op.execute(sa.text(f"SELECT catalog.make_append_only('ref.{table}')"))
    op.execute(sa.text("RESET ROLE"))


def downgrade() -> None:
    raise NotImplementedError("QEQ migrations are forward-only: restore a backup instead")
