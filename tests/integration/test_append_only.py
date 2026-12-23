"""Append-only protection on a real server (P2-I01; AC-P2-02 in part, P2-D07).

The tables are probes that exist only in these tests: P2-I01 creates none. The checks
bypass every QEQ adapter and send SQL directly. The real tables are checked through the
catalog, so a new table without protection fails here.
"""

from __future__ import annotations

import pytest
from db_support import APPEND_ONLY, NO_PRIVILEGE, connect, refused, rows, run
from sqlalchemy import Connection
from sqlalchemy.engine import URL

from qeq.infra.db import schema

#: Tables that the application may update (P2-D07: current-state tables). An increment that
#: adds one names it here, and its reviewer sees it.
CURRENT_STATE_TABLES: frozenset[str] = frozenset(
    {
        "ref.store_version",
        "ref.instrument_current",
        "ref.listing_current",
        "ref.instrument_identifier_current",
        "ref.provider_symbol_current",
        "ref.contract_spec_current",
        "ref.closing_price_rule_current",
        "ref.trading_group_member_current",
        "ref.universe_member_current",
    }
)

PROBE = "catalog.probe"
CHANGES = {
    "update": f"UPDATE {PROBE} SET value = 'changed' WHERE id = 1",
    "update of no row": f"UPDATE {PROBE} SET value = 'changed' WHERE false",
    "delete": f"DELETE FROM {PROBE} WHERE id = 1",
    "truncate": f"TRUNCATE {PROBE}",
    "upsert": f"INSERT INTO {PROBE} VALUES (1, 'x') ON CONFLICT (id) DO UPDATE SET value = 'x'",
    "merge": (
        f"MERGE INTO {PROBE} t USING (SELECT 1 AS id) s ON t.id = s.id "
        "WHEN MATCHED THEN UPDATE SET value = 'x'"
    ),
}


@pytest.fixture
def probe(database: URL) -> URL:
    with connect(database) as admin:
        run(
            admin,
            "SET ROLE qeq_migrator",
            f"CREATE TABLE {PROBE} (id integer PRIMARY KEY, value text NOT NULL)",
            f"SELECT catalog.make_append_only('{PROBE}')",
            f"INSERT INTO {PROBE} VALUES (1, 'first')",
        )
        admin.commit()
    return database


def _unprotected(connection: Connection) -> set[str]:
    """Tables of QEQ's schemas that lack the trigger or give the application more rights.

    The list comes from the server's catalog, so a table that somebody forgot is found.
    """
    return {
        str(name)
        for (name,) in rows(
            connection,
            """
            SELECT c.oid::regclass::text
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname IN ('ref', 'catalog') AND c.relkind IN ('r', 'p', 'f')
              AND (
                NOT EXISTS (
                  SELECT FROM pg_trigger t
                  WHERE t.tgrelid = c.oid AND t.tgenabled = 'A'
                    AND t.tgfoid = 'catalog.refuse_change()'::regprocedure
                    AND t.tgtype = 2 + 8 + 16 + 32  -- before; delete, update, truncate
                    AND t.tgqual IS NULL)
                OR has_table_privilege('qeq_app', c.oid, 'UPDATE, DELETE, TRUNCATE, TRIGGER')
                OR has_any_column_privilege('qeq_app', c.oid, 'UPDATE'))
            """,
        )
    } - CURRENT_STATE_TABLES


def test_every_table_in_the_migrated_database_is_protected(database: URL) -> None:
    with connect(database) as admin:
        assert _unprotected(admin) == set()
        stored = "SELECT schemaname || '.' || tablename FROM pg_tables "
        found = {name for (name,) in rows(admin, stored + "WHERE schemaname IN ('ref', 'catalog')")}
        assert found >= CURRENT_STATE_TABLES == schema.CURRENT_STATE_TABLES
        rights = "SELECT has_table_privilege('qeq_app', '{}', 'DELETE, TRUNCATE, TRIGGER')"
        for name in sorted(CURRENT_STATE_TABLES):
            assert rows(admin, rights.format(name)) == [(False,)]


def test_the_check_finds_an_unprotected_table(probe: URL) -> None:
    with connect(probe) as admin:
        assert _unprotected(admin) == set()
        run(admin, "CREATE TABLE ref.forgotten (id integer)")
        assert _unprotected(admin) == {"ref.forgotten"}
        run(admin, "SELECT catalog.make_append_only('ref.forgotten')")
        assert _unprotected(admin) == set()
        run(admin, "GRANT UPDATE (id) ON ref.forgotten TO qeq_app")
        assert _unprotected(admin) == {"ref.forgotten"}
        run(admin, "REVOKE UPDATE (id) ON ref.forgotten FROM qeq_app")
        run(admin, "ALTER TABLE ref.forgotten DISABLE TRIGGER append_only")
        assert _unprotected(admin) == {"ref.forgotten"}


def test_the_application_can_insert_and_read(probe: URL, app_url: URL) -> None:
    with connect(app_url) as app:
        run(app, f"INSERT INTO {PROBE} VALUES (2, 'second')")
        assert rows(app, f"SELECT * FROM {PROBE} ORDER BY id") == [(1, "first"), (2, "second")]


@pytest.mark.parametrize("change", CHANGES.values(), ids=CHANGES.keys())
def test_the_application_role_cannot_change_rows(probe: URL, app_url: URL, change: str) -> None:
    with connect(app_url) as app:
        assert refused(app, change) == NO_PRIVILEGE
        assert rows(app, f"SELECT * FROM {PROBE}") == [(1, "first")]


@pytest.mark.parametrize(
    "statement",
    [
        f"ALTER TABLE {PROBE} DISABLE TRIGGER append_only",
        f"DROP TRIGGER append_only ON {PROBE}",
        f"DROP TABLE {PROBE}",
        "SET ROLE qeq_migrator",
        "SET session_replication_role = replica",
        "CREATE TABLE catalog.own (id integer)",
        "CREATE TABLE public.own (id integer)",
        "SELECT catalog.make_append_only('catalog.probe')",
        "UPDATE public.alembic_version SET version_num = '0000'",
    ],
)
def test_the_application_role_cannot_remove_the_protection(
    probe: URL, app_url: URL, statement: str
) -> None:
    with connect(app_url) as app:
        assert refused(app, statement) == NO_PRIVILEGE


def test_the_application_role_cannot_give_itself_more_rights(probe: URL, app_url: URL) -> None:
    with connect(app_url) as app:
        # Not an error in PostgreSQL: it warns that nothing was granted.
        run(app, f"GRANT UPDATE, DELETE ON {PROBE} TO CURRENT_USER")
        assert refused(app, CHANGES["update"]) == NO_PRIVILEGE
        assert refused(app, CHANGES["delete"]) == NO_PRIVILEGE


@pytest.mark.parametrize("replication", ["origin", "replica"])
@pytest.mark.parametrize("role", ["owner", "superuser"])
@pytest.mark.parametrize("change", CHANGES.values(), ids=CHANGES.keys())
def test_the_trigger_refuses_changes_by_every_other_role(
    probe: URL, role: str, replication: str, change: str
) -> None:
    with connect(probe) as admin:
        run(admin, f"SET session_replication_role = {replication}")
        if role == "owner":
            run(admin, "SET ROLE qeq_migrator")
        assert refused(admin, change) == APPEND_ONLY
        assert rows(admin, f"SELECT * FROM {PROBE}") == [(1, "first")]


@pytest.mark.parametrize(
    ("create", "name"),
    [
        ("CREATE VIEW catalog.v AS SELECT 1 AS id", "catalog.v"),
        ("CREATE TABLE catalog.p (id integer) PARTITION BY RANGE (id)", "catalog.p"),
        ("CREATE TABLE public.t (id integer)", "public.t"),
    ],
)
def test_only_ordinary_tables_of_the_qeq_schemas_can_be_protected(
    database: URL, create: str, name: str
) -> None:
    with connect(database) as admin:
        run(admin, create)
        assert refused(admin, f"SELECT catalog.make_append_only('{name}')") == "P0001"
