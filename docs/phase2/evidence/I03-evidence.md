# P2-I03 — Evidence: reference data in PostgreSQL

| Field | Value |
|---|---|
| Status | **In review.** Written by the implementer; not reviewed independently and not accepted |
| Version | 0.1.1 (2026-12-22) |

## Contract suites

| Suite | In memory | PostgreSQL 17 |
|---|---|---|
| Phase 1: `test_persistence_contract.py` | 11 tests, plus 1 for the memory store only | The same 11 |
| Phase 2: `test_reference_contract.py` | 12 | The same 12 |

The Phase 1 file changed only in its list of store factories and one import. No test function changed. CI runs both on Windows and Linux.

## What the tests show

| Requirement | Test |
|---|---|
| A reused ticker, a changed ISIN and a provider code resolve by date and never guess | `tests/contracts/persistence/test_reference_contract.py` |
| Start and end of a backfilled listing have their own `available_at`; `recorded_at` decides nothing | Same file |
| Overlapping owners are refused today and at every earlier knowledge time | Same file; property test in `tests/property/data/test_identifier_history.py` |
| PostgreSQL refuses overlaps by itself, also when the adapter's check is removed | `tests/integration/test_reference_database.py` |
| Old revisions with overlapping ranges are accepted | Contract suite: a closed range is stored as an open and a closed revision |
| Stored bytes match their hash and typed columns; the current state equals the history; five kinds of planted damage are found | `tests/integration/test_reference_database.py` |
| The three times are enforced by database checks | Same file, 12 cases |
| Only named current-state tables can be updated by the application, and never deleted from | `tests/integration/test_append_only.py` |

## Coverage

The first CI run of this increment (51172510376) failed the coverage floors on both platforms: the coverage session left out the tests that need a database, so the PostgreSQL adapter looked untested (30.5 % of lines). No floor was changed and no module was exempted. Now:

- the coverage session and the evidence pack measure every test, with and without a database, and CI runs that session after PostgreSQL has started;
- `tools/check_coverage.py` also reads the Phase 2 floors, which nothing enforced before;
- `qeq.data.model.reference` got its own unit tests, because 85.9 % was a real gap.

## Not tested here

Performance with many records. Only synthetic companies are used.
