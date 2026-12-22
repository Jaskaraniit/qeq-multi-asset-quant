"""Providers, dataset declarations, availability rules, assessments, owner decisions (P2-I05).

Revision 0004, after 0003.

Every record is written once under its ID and version. ``catalog.dataset_approval`` holds
decisions of the owner. QEQ checks them and never creates one (P2-D15).
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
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
#: Table, and the column that names the owner of the versions.
VERSIONED = {
    "provider": "provider",
    "dataset_declaration": "dataset_id",
    "dataset_assessment": "dataset_id",
    "dataset_approval": "dataset_id",
}


def upgrade() -> None:
    op.execute(sa.text("SET LOCAL ROLE qeq_migrator"))
    for name, owner in VERSIONED.items():
        op.execute(
            sa.text(
                f"CREATE TABLE catalog.{name} ({owner} text NOT NULL, "
                f"version integer NOT NULL CHECK (version >= 1), {FACT}, "
                f"CONSTRAINT pk_{name} PRIMARY KEY ({owner}, version, revision), "
                f"CONSTRAINT ck_{name}_written_once CHECK (revision = 1))"
            )
        )
    op.execute(
        sa.text(
            f"CREATE TABLE catalog.availability_rule (rule_id text NOT NULL, {FACT}, "
            "CONSTRAINT pk_availability_rule PRIMARY KEY (rule_id, revision), "
            "CONSTRAINT ck_availability_rule_written_once CHECK (revision = 1))"
        )
    )
    for name in (*VERSIONED, "availability_rule"):
        op.execute(sa.text(f"SELECT catalog.make_append_only('catalog.{name}')"))
    op.execute(sa.text("RESET ROLE"))


def downgrade() -> None:
    raise NotImplementedError("QEQ migrations are forward-only: restore a backup instead")
