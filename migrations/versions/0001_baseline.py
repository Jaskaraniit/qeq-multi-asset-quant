"""Baseline: roles, schemas, btree_gist and append-only protection (P2-I01).

Revision 0001, after nothing. It creates **no table**.

Run it as a superuser, or as the owner of an empty database who has ``CREATEROLE`` or is
already a member of ``qeq_migrator``.

* Roles ``qeq_app`` (the application) and ``qeq_migrator`` (owner of all objects). They
  cannot log in; logins become members of one of them. Roles belong to the whole server,
  so existing ones are reused, but only if they have no special rights.
* Schemas ``ref`` and ``catalog``, owned by ``qeq_migrator``.
* Extension ``btree_gist``, needed for range constraints on identifiers (P2-D07).
* ``catalog.make_append_only(table)``: gives ``qeq_app`` only ``SELECT`` and ``INSERT``, and
  adds a trigger that refuses ``UPDATE``, ``DELETE`` and ``TRUNCATE`` for everybody else too.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# The statements are written out here, not imported: a migration must never change its
# meaning because other code did.

ROLES = """
DO $do$
DECLARE
    role_name text;
BEGIN
    FOREACH role_name IN ARRAY ARRAY['qeq_app', 'qeq_migrator'] LOOP
        -- The server already has the role if it holds another QEQ database.
        IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = role_name) THEN
            BEGIN
                EXECUTE format(
                    'CREATE ROLE %I NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE '
                    'NOREPLICATION NOBYPASSRLS', role_name);
            EXCEPTION WHEN duplicate_object OR unique_violation THEN
                NULL;  -- another migration run created it at the same moment
            END;
        END IF;
        IF EXISTS (
            SELECT FROM pg_catalog.pg_roles
            WHERE rolname = role_name
              AND (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole
                   OR rolreplication OR rolbypassrls)
        ) THEN
            RAISE EXCEPTION 'role % already exists with login or special rights', role_name;
        END IF;
    END LOOP;
    IF pg_catalog.pg_has_role('qeq_app', 'qeq_migrator', 'MEMBER') THEN
        RAISE EXCEPTION 'qeq_app must not be a member of qeq_migrator';
    END IF;
    IF NOT pg_catalog.pg_has_role(current_user, 'qeq_migrator', 'SET') THEN
        EXECUTE format('GRANT qeq_migrator TO %I', current_user);
    END IF;
END
$do$
"""

REFUSE_CHANGE = """
CREATE FUNCTION catalog.refuse_change() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $fn$
BEGIN
    RAISE EXCEPTION 'append-only table %.% refuses %', TG_TABLE_SCHEMA, TG_TABLE_NAME, TG_OP
        USING ERRCODE = 'restrict_violation';
END
$fn$
"""

MAKE_APPEND_ONLY = """
CREATE FUNCTION catalog.make_append_only(target regclass) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog AS $fn$
BEGIN
    IF NOT EXISTS (
        SELECT FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.oid = target AND c.relkind = 'r' AND n.nspname IN ('ref', 'catalog')
    ) THEN
        RAISE EXCEPTION '% is not an ordinary table in schema ref or catalog', target;
    END IF;
    EXECUTE format('REVOKE ALL ON TABLE %s FROM PUBLIC, qeq_app', target);
    EXECUTE format('GRANT SELECT, INSERT ON TABLE %s TO qeq_app', target);
    EXECUTE format(
        'CREATE TRIGGER append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON %s '
        'FOR EACH STATEMENT EXECUTE FUNCTION catalog.refuse_change()', target);
    -- ALWAYS: also when a session sets session_replication_role to replica.
    EXECUTE format('ALTER TABLE %s ENABLE ALWAYS TRIGGER append_only', target);
END
$fn$
"""

STATEMENTS = (
    ROLES,
    "CREATE EXTENSION btree_gist WITH SCHEMA public",
    "CREATE SCHEMA ref AUTHORIZATION qeq_migrator",
    "CREATE SCHEMA catalog AUTHORIZATION qeq_migrator",
    "GRANT USAGE ON SCHEMA ref, catalog TO qeq_app",
    # Any member of qeq_migrator can run later migrations, not only today's login.
    "GRANT SELECT, INSERT, UPDATE, DELETE ON public.alembic_version TO qeq_migrator",
    "SET LOCAL ROLE qeq_migrator",
    REFUSE_CHANGE,
    MAKE_APPEND_ONLY,
    "REVOKE ALL ON FUNCTION catalog.refuse_change() FROM PUBLIC",
    "REVOKE ALL ON FUNCTION catalog.make_append_only(regclass) FROM PUBLIC",
    "RESET ROLE",
)


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(sa.text(statement))


def downgrade() -> None:
    raise NotImplementedError("QEQ migrations are forward-only: restore a backup instead")
