# P2-I01 — Evidence: PostgreSQL platform and migration harness

| Field | Value |
|---|---|
| Status | **In review.** Written by the implementer; not reviewed independently and not accepted. The owner has not run it locally |
| Version | 0.2.0 (2026-12-22) |
| Results in sections 1 to 4 | CI run [51095712968](https://github.com/Jaskaraniit/qeq-multi-asset-quant/actions/runs/51095712968) on commit `ef5b091beb9cf64b7734a29df96091e048accd81`. The pull request gives the run of its final commit |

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
3. **Configuration hash.** The new `database` section changes the encoded form. The configuration schema is now version 2, and the hash of the defaults changed from golden case S009 to S011. **S011 stays `proposed`** until its golden-vector semantics have been reviewed and approved. Section 6 covers compatibility.
4. **P1-D20.** The owner clarified the decision on 2026-12-22: `QEQ_TEST_DATABASE_URL` is permitted for the test harness only. Section 7 shows how each restriction is met.
5. **Seeded database.** There is no business table to seed, so the test uses a probe table. P2-I03 repeats it with real tables.
6. **Local run.** The full `uv run --locked nox` has not been run outside CI: the implementer's workspace has no PostgreSQL 17. The owner's local run (IG2-9) is open.
7. **Limits of the protection.** The owner of a table and a superuser can drop it, or remove the trigger, on purpose. The drift check does not see triggers, functions, rights, or check and exclusion constraints.

## 6. Configuration schema version 2

Measured with the code of `main` (version 1) and of this branch (version 2). The version 1 hashes were also computed with coreutils `sha256sum` from hand-written bytes.

| Input | Version 1 code | Version 2 code |
|---|---|---|
| Defaults, or a version 1 file with `enabled = false` | `a71206a3df7bcc557fe4116f0364383ca0767d1d8e2cdafdebd6b8a909358f96` | Loads; `aee6790c1bc590f6f6d1ab741fff10bdbb0358ce62b83435a7bfa6f98bc0519a` |
| Version 1 file with `enabled = true` | `6a454d77a764bde024fc2e55150b0a34fe83e9adbf256dcadeb94a4f6a8b3081` | Loads; `f8006414fb94f9bd31dad731a70cd44051aa7fd6a577e1f033098cbd3a38c8a2` |
| A file or a variable with `database` keys | Rejected | Loads |
| Version 1 envelope, encoded directly | The version 1 hash | The same version 1 hash |

- **Loading is backward-compatible.** Version 1 has one public key, so the two rows above are all its possible configurations.
- **Hashes are not.** The same file has another hash under version 2. That is intended (P1-D32).
- **Old hashes are reproducible** under version 1, from the version 1 envelope. Version 2 code has no function that computes a version 1 hash from loaded settings.
- **Open point.** `qeq config show` prints the hash and its scheme, but not the configuration schema version. Nothing stores configuration hashes yet; the first increment that does should store the version too.

## 7. The restrictions on `QEQ_TEST_DATABASE_URL`

| Restriction | How it is met | Test |
|---|---|---|
| Test harness only | In `src/`, only the loader names it, in order to step over it. The tools and tests read it | No other file of `src/`, `migrations/`, `configs/` or `deploy/` mentions it |
| Overrides nothing | The loader never reads its value | Settings and database URLs are the same with and without it; alone, it does not supply a URL |
| Not in settings, hash, serialization or logs | As above | Settings, hash, public values, `qeq config show` and `secret_values` are unchanged |
| Secret, redacted from diagnostics | `tools/check_database.py` removes the value and its password from messages. A pytest hook does the same for the reports of the integration tests | A planted failing test shows neither, in the terminal or in the JUnit file |
| Exact name only | Compared exactly, before names are put in upper case | Nine similar names are rejected, lower case included |

## Change log

| Version | Change |
|---|---|
| 0.2.0 (2026-12-22) | Owner clarification of P1-D20 (section 7); configuration compatibility (section 6) |
| 0.1.0 (2026-12-22) | Created by P2-I01 |
