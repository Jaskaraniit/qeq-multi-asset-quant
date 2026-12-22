"""${message}

Revision ${up_revision}, after ${down_revision or "nothing"}.

Rules (docs/onboarding/DATABASE.md): forward-only; never edit a merged migration; call
``catalog.make_append_only`` for every table that keeps history.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
${imports if imports else ""}
revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Objects belong to qeq_migrator, whichever member of that role runs the migration.
    op.execute(sa.text("SET LOCAL ROLE qeq_migrator"))
    ${upgrades if upgrades else "pass"}
    op.execute(sa.text("RESET ROLE"))


def downgrade() -> None:
    raise NotImplementedError("QEQ migrations are forward-only: restore a backup instead")
