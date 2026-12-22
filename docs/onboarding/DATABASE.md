# QEQ — PostgreSQL 17 set-up and migrations

| Field | Value |
|---|---|
| Status | Onboarding document (P2-I01). Needed for `uv run --locked nox`, and for the `integration` and `migrations` sessions |
| Version | 0.1.0 (2026-12-22) |

QEQ supports one major version: **PostgreSQL 17**. The database must use encoding UTF8 and the built-in locale `C.UTF-8`, so that text sorts the same on Windows and Linux. Any other server or database is refused with an error.

## 1. Get a server

Choose one. Both listen on this machine only.

**A. The official Windows installer** (linked from `https://www.postgresql.org/download/windows/`). Choose version 17, note the password you set for `postgres`, and keep port 5432. Then create the test database in PowerShell; it asks for that password:

```powershell
$sql = "CREATE DATABASE qeq_test TEMPLATE template0 ENCODING 'UTF8' LOCALE 'C' LOCALE_PROVIDER builtin BUILTIN_LOCALE 'C.UTF-8'"
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -h 127.0.0.1 -U postgres -c $sql
```

**B. Docker Desktop.** This starts the official image, pinned by digest, and creates `qeq_test`:

```powershell
$env:QEQ_POSTGRES_PASSWORD = Read-Host "New password for the local server" -MaskInput
docker compose -f deploy/compose/postgres.yml up --detach --wait
```

`-MaskInput` needs PowerShell 7. The password is stored in the volume when the server first starts. To use another port, set `QEQ_POSTGRES_PORT`.

## 2. Tell the tests where it is

```powershell
$env:QEQ_TEST_DATABASE_URL = "postgresql://postgres:<password>@127.0.0.1:5432/qeq_test"
uv run --locked python tools/check_database.py
```

Special characters in the password must be percent-encoded in the URL. Do not write the URL into a file in the repository. The variable is for the tests only: the application ignores it and never uses this database. Windows ignores case in its name; Linux does not. Its value is treated as a secret, and the check and the test reports remove it from their messages. The second command prints the server version, or says what is wrong.

The tests refuse a host that is not this machine, a database whose name does not end in `_test`, and a login that is not a superuser. They create databases and logins with random names, and drop them again. The database that the URL names is never changed. The two roles `qeq_app` and `qeq_migrator` belong to the whole server and stay.

```powershell
uv run --locked nox -s integration migrations
```

Without the variable, both sessions **fail**. They never skip.

## 3. Run the migrations on a database

This is not needed for the tests. QEQ stores nothing in PostgreSQL yet; the baseline creates no table.

```powershell
$env:QEQ_DATABASE__MIGRATION_URL = "postgresql://<login>:<password>@127.0.0.1:5432/<database>"
uv run --locked alembic upgrade head
```

| Role | Purpose | Rights |
|---|---|---|
| `qeq_migrator` | Owns every QEQ object. Migrations run as this role | Everything inside the schemas `ref` and `catalog` |
| `qeq_app` | The running application (`QEQ_DATABASE__URL`) | Reads and inserts. No `UPDATE`, `DELETE` or `TRUNCATE` on append-only tables |

Neither role can log in. Create a login for each purpose and make it a member, for example `CREATE ROLE my_app LOGIN IN ROLE qeq_app`, then `\password my_app` in `psql`. The baseline must be run by a superuser, or by the owner of the database if that login is already a member of `qeq_migrator`.

## 4. Write a migration

```powershell
uv run --locked alembic revision -m "add listings"
```

This needs the variable of section 3 and a reachable database, because the environment checks the server first. The file gets the next number. Rules:

1. **Forward-only.** `downgrade()` always raises. Recovery is a restore from a backup (P2-D07).
2. **Never edit a merged migration.** Add its SHA-256 (of the file with LF line ends) to `migrations/checksums.json`; a test compares them.
3. **Protect history.** Call `SELECT catalog.make_append_only('schema.table')` for each table that keeps history. `tests/integration/test_append_only.py` lists every table from the server's catalog and fails for one without protection.
4. **Declare the same tables** in `qeq.infra.db.schema.METADATA`. A difference in either direction fails the `migrations` session. This comparison covers tables, columns, indexes, foreign keys and unique constraints. It does not see triggers, functions, rights or check and exclusion constraints; those need their own tests.

## 5. What the protection does not cover

The trigger refuses `UPDATE`, `DELETE` and `TRUNCATE` for every role, superusers included, also when `session_replication_role` is `replica`. The owner of a table and a superuser can still drop the table, or remove the trigger on purpose. That is a schema change, so it belongs in a reviewed migration.

## Change log

| Version | Change |
|---|---|
| 0.1.0 (2026-12-22) | Created by P2-I01 |
