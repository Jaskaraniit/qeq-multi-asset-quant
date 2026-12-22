"""qeq.infra.db.schema: names and declared metadata of the QEQ database (P2-I01).

``METADATA`` is what the database should contain after every migration has run. The
migration tests compare it with a migrated database, in both directions, so a table that
exists in only one of them fails CI. It is empty in P2-I01: the first tables arrive with
P2-I03.
"""

from __future__ import annotations

from typing import Final

from sqlalchemy import MetaData

__all__ = ["APP_ROLE", "METADATA", "MIGRATOR_ROLE", "SCHEMAS"]

#: ``ref`` holds facts about instruments and markets, ``catalog`` which data exist (P2-D02).
SCHEMAS: Final = ("ref", "catalog")

#: Group roles without login. A person or service logs in as a member of one of them.
APP_ROLE: Final = "qeq_app"
MIGRATOR_ROLE: Final = "qeq_migrator"

#: Fixed constraint names, so that migrations can refer to them on every platform.
METADATA: Final = MetaData(
    naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_N_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    }
)
