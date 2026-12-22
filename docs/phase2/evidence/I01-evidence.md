# P2-I01 — Evidence: PostgreSQL platform and migration harness

| Field | Value |
|---|---|
| Status | **In review.** Written by the implementer; not reviewed independently and not accepted. The owner has not run it locally |
| Version | 0.1.0 (2026-12-22) |
| Results below | CI run [51095712968](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/51095712968) on commit `ef5b091beb9cf64b7734a29df96091e048accd81`. The pull request gives the run of its final commit |

## 1. Servers

| Platform | Source | Version read from the server |
|---|---|---|
| Linux (`ubuntu-26.04` image) | Official image `postgres:17.12`, digest `sha256:1b1eb5b6a5814539681da4115da7c68dba070af277f94e0a771b05d3b2ff4b3a`, through `deploy/compose/postgres.yml` | PostgreSQL 17.12 (Debian 17.12-1.pgdg13+1) |
| Windows (`windows-2025-vs2026` image) | Preinstalled programs in `C:\Program Files\PostgreSQL\17\bin`, with a new cluster in the runner's temporary folder | PostgreSQL 17.12 |

Both use encoding UTF8 and the built-in locale `C.UTF-8`.

## 2. Results on both platforms

| Session | Linux | Windows |
|---|---|---|
| `tests` (no database) | 1661 passed, 39 s | 1661 passed, 66 s |
| `integration` | 72 passed, 11 s | 72 passed, 25 s |
| `migrations` | 19 passed, 6 s | 19 passed, 12 s |
| `contracts` | 26 kept, 0 broken | 26 kept, 0 broken |
| `audit` | 77 of 77 audited, 0 vulnerable | 78 of 78 audited, 0 vulnerable |
| `evidence` | 10 of 10 steps | 10 of 10 steps |
| Whole job | 4 min | 7 min |

No test was skipped or marked as an expected failure. Every other session passed too.

## 3. What the tests show

| Requirement | Evidence |
|---|---|
| Clean initialisation | The documented command migrates an empty database. The baseline creates two schemas, two roles, one extension and two functions, and no table apart from Alembic's version table |
| Creation | A revision made from the template is numbered, forward-only, runs under an ordinary member of `qeq_migrator`, and keeps rows that exist already |
| Upgrade | Empty database; a second run changes nothing; three runs at once apply the baseline once; a failing migration leaves no trace |
| Downgrade policy | `downgrade` raises, and the catalog is identical afterwards |
| No drift | `alembic check` is clean, and reports a planted difference in either direction |
| Connectivity | Serialisable isolation, UTC, statement timeout, bounded pool, one of two conflicting transactions refused, same text order on both platforms |
| Append-only | `UPDATE`, `DELETE`, `TRUNCATE`, upsert and `MERGE` fail for the application role (no right), and for the table owner and a superuser (trigger), also with `session_replication_role = replica`. The table list is read from the server's catalog |
| Range constraints | Exclusion constraints with `btree_gist` refuse overlapping ranges and accept adjacent ones. Planning had not probed this |
| Secrets | A password and a parameter value never appear in logs, errors, `repr` or command output |
| Guard | A missing URL, another host, a wrong name and an unreachable server each end the session with exit code 1 and zero skipped tests |
| Import contracts | Seven planted violations of C11 are detected |

**Do the append-only tests notice a weaker protection?** The implementer weakened the baseline in four ways and ran them on a local PostgreSQL 16.15, with the version check replaced by a script outside the repository. This was a check of the tests, not evidence for version 17.

| Change | Failing tests (of 46) |
|---|---|
| None | 0 |
| Trigger without `TRUNCATE` | 5 |
| Trigger not `ENABLE ALWAYS` | 13 |
| `UPDATE` granted to the application role | 6 |
| Trigger that never fires | 25 |

## 4. Added packages

| Package | Version | Licence (package metadata) | CPython 3.13 wheels |
|---|---|---|---|
| `sqlalchemy` | 2.1.10 | MIT | `win_amd64`, `manylinux` x86-64 |
| `alembic` | 1.20.1 | MIT | Pure Python |
| `psycopg` | 3.3.10 | LGPL-3.0-only | Pure Python |
| `psycopg-binary` | 3.3.10 | LGPL-3.0-only | `win_amd64`, `manylinux` x86-64 |
| `mako` (needed by Alembic) | 1.4.3 | MIT | Pure Python |
| `markupsafe` (needed by Mako) | 3.0.4 | BSD-3-Clause | `win_amd64`, `manylinux` x86-64 |

`uv.lock` gained these six packages, and no locked version changed. `psycopg-binary` also contains compiled libraries of other projects, such as libpq, OpenSSL and Kerberos. Their licences were not examined; that matters for OD-018 before QEQ is distributed.

## 5. Deviations and open points

1. **Windows server.** CI uses the preinstalled PostgreSQL 17 programs with its own cluster, not the preinstalled service (P2-D08).
2. **Wrong major version.** CI has no other server, so this case uses a stand-in connection there. The implementer also ran the unchanged tool against a real PostgreSQL 16.15 once: it was refused, and every test that needs a server ended in an error.
3. **Configuration hash.** The new `database` section changes the encoded form. The configuration schema is now version 2, and the hash of the defaults changed from golden case S009 to S011. S011 is `proposed`, like every golden case.
4. **P1-D20.** `QEQ_TEST_DATABASE_URL` joins the variables that the configuration ignores. The owner approved the original list, and has not yet confirmed this addition.
5. **Seeded database.** There is no business table to seed, so the test uses a probe table. P2-I03 repeats it with real tables.
6. **Local run.** The full `uv run --locked nox` has not been run outside CI: the implementer's workspace has no PostgreSQL 17. The owner's local run (IG2-9) is open.
7. **Limits of the protection.** The owner of a table and a superuser can drop it, or remove the trigger, on purpose. The drift check does not see triggers, functions, rights, or check and exclusion constraints.

## Change log

| Version | Change |
|---|---|
| 0.1.0 (2026-12-22) | Created by P2-I01 |
