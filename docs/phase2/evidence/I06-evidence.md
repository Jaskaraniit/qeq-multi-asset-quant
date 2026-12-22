# P2-I06 — Evidence: raw store and batch lifecycle

| Field | Value |
|---|---|
| Status | **In review.** Written by the implementer; not reviewed independently and not accepted |
| Version | 0.1.0 (2026-12-22) |

| Requirement | Test |
|---|---|
| Bytes come back unchanged; the same bytes are stored once per dataset; a changed or missing file is an error (AC-P2-06, first part) | `tests/integration/test_raw_store.py` |
| Failure points 1 and 2: a process killed while writing, after writing and before the catalog leaves nothing or a complete file, and the next run completes the work | `tests/integration/faults/test_raw_store_faults.py`, with `os._exit` in a second process |
| Full disk, read-only disk, denied access, input/output error: reported, nothing left | Same file; the errors are simulated at `fsync` |
| A disk that returns other bytes is noticed before publishing | Same file |
| Path traversal, reserved Windows names, long paths, unsafe characters refused | `tests/integration/test_raw_store.py` |
| Metadata cannot hold a credential: an origin with a query, fragment or user part is refused | Same file |
| Illegal state changes refused; a batch is found again by its content; bytes and columns agree in PostgreSQL | Same file, on both stores |
| No code path rewrites or deletes a final file | `tests/static/test_raw_files_are_kept.py` |

**Limits.** A real power failure is not tested. Windows has no way to flush a folder; the read-back check and the checksums cover that gap (P2-D09). A file system without hard links is refused on Linux with a storage error.
