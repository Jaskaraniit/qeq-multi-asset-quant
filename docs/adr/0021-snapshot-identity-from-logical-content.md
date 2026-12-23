# ADR-0021: Snapshot identity from logical content

| Field | Value |
|---|---|
| Status | Proposed. Decision P2-D10 was **decided by the implementer under the owner's delegation** (2026-12-22); the owner has not reviewed it. This record stays Proposed until the owner accepts the phase (P1-D11) |
| Date | 2026-12-23 |
| Deciders | Implementer, under the owner's delegation |
| Related | ADR-0004, ADR-0005, ADR-0019; `phase2/PHASE2_ARCHITECTURE_DECISIONS.md` section 3.10; DATA §5.4; `qeq/data/pit/snapshot.py` |

## Context

A run must name its inputs by one ID, and that ID must be reproducible. The first design hashed the IDs and checksums of the curated files. Both change without any change of the data: batch IDs depend on how files were grouped, and the bytes of a Parquet file depend on the version of the library that wrote it. A restore, a library upgrade or another batch split would have given another ID for the same data.

## Decision

1. **The ID is the content hash of a manifest** in the canonical encoding of ADR-0019. The manifest holds everything that influences what a read returns, and nothing else.
2. **Rows are hashed per partition** (dataset, venue, year): SHA-256 over all their canonical rows in key order, whatever files they are in.
3. **Reference records are hashed per kind**, with revision and public times: instruments, listings, identifiers, specifications, calendars, closing-price rules, trading groups, corporate actions, universes and series. Only records that the snapshot's reads can use are included.
4. **Also in the ID:** the latest knowledge time that may be asked about; versions and hashes of declarations, availability rules, mappings and rule sets; checksums of the raw files; the days of refused rows; assessment and approval; completeness; the availability profile.
5. **Beside the ID, not in it:** file names and checksums, batch IDs, `recorded_at`, the number of open issues, reasons in words, library versions.
6. **A snapshot has two limits.** Facts recorded after it was made do not exist for it. A question about a knowledge time after its ceiling is an error.
7. **Four statements are kept apart:** reproducible, complete, checked, approved. A stable ID proves only the first.
8. **Authoritative use** needs an approval by the owner that stands now and covers exactly the data in the snapshot (P2-D15).

## Alternatives considered

- **Hash of file checksums.** Simple and fast, but identical data get different IDs.
- **Hash of logical content per file.** Depends on how rows were split into batches.
- **A copy of all data per snapshot.** Safe, but storage grows with every snapshot, and the ID problem stays.

## Consequences

- A rebuild from raw files and reference data can be compared by one string. If it differs, the manifest says which part.
- Making a snapshot reads and hashes every row again. That takes about 27 seconds for 500 listings over ten years on the implementer's machine.
- Losing the reference data means losing reproducibility, because internal IDs are given once. They belong in every backup.
- Files that a snapshot uses may never be removed; a foreign key enforces it.
- A clock that runs backwards could place a new fact below an old ceiling. Opening the snapshot checks its reference hashes and then fails instead of answering differently.

## Follow-up

- Licence deletions with the mark `NOT_RECONSTRUCTABLE`, commands and a restore drill come with P2-I19.
