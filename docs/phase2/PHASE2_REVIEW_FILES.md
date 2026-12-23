# Phase 2 — Changed files (P2-I01 to P2-I16)

| Field | Value |
|---|---|
| Version | 0.1.0 (2026-12-23) |
| Compared | `main` at `24f567cd56745698b05410482faf57b107d7a829` with `phase-2/p2-i16-snapshots` at `3ca0ca6fc4d510efb743d74eb6497ee22008b5cf` |
| Total | 379 files changed, 39502 insertions(+), 487 deletions(-) |

A = added, M = changed. The last column names the increments that touched the file. The files of the blocked NSE decoder (PR #26) and this report are not part of the list.

## .github (1)

| | File | Increments |
|---|---|---|
| M | `.github/workflows/ci.yml` | 01, 03, 10, 16 |

## Top folder (5)

| | File | Increments |
|---|---|---|
| M | `README.md` | 01, 03 |
| A | `alembic.ini` | 01 |
| M | `noxfile.py` | 01, 03, 12 |
| M | `pyproject.toml` | 01, 03, 04, 05, 07, 08, 12 |
| M | `uv.lock` | 01, 04, 07 |

## benchmarks (3)

| | File | Increments |
|---|---|---|
| A | `benchmarks/curated_store.py` | 07 |
| A | `benchmarks/ingestion.py` | 10 |
| A | `benchmarks/pit_read.py` | 12 |

## configs (9)

| | File | Increments |
|---|---|---|
| M | `configs/defaults/qeq.toml` | 01 |
| A | `configs/venues/arcx.json` | 04 |
| A | `configs/venues/bats.json` | 04 |
| A | `configs/venues/library_differences.json` | 04 |
| A | `configs/venues/xase.json` | 04 |
| A | `configs/venues/xbom.json` | 04 |
| A | `configs/venues/xnas.json` | 04 |
| A | `configs/venues/xnse.json` | 04 |
| A | `configs/venues/xnys.json` | 04 |

## deploy (1)

| | File | Increments |
|---|---|---|
| A | `deploy/compose/postgres.yml` | 01 |

## docs (8)

| | File | Increments |
|---|---|---|
| M | `docs/BACKTESTING_SPEC.md` | 01 |
| M | `docs/CONTRIBUTOR_GUIDE.md` | 01, 02, 06 |
| M | `docs/DATA_ARCHITECTURE.md` | 02, 04, 05, 06, 07, 08, 09, 10, 11, 12, 13, 14, 15, 16 |
| M | `docs/OPEN_DECISIONS.md` | 01, 16 |
| M | `docs/README.md` | 01 |
| M | `docs/REPOSITORY_STRUCTURE.md` | 01, 03, 04, 05, 06, 07, 08, 09, 10, 11, 12, 13, 14, 15, 16 |
| M | `docs/TECH_STACK.md` | 01 |
| M | `docs/TESTING_STRATEGY.md` | 01 |

## docs/adr (6)

| | File | Increments |
|---|---|---|
| M | `docs/adr/0003-python-numpy-kernels-dataframe-agnostic.md` | 07 |
| M | `docs/adr/0004-postgresql-and-parquet-duckdb-storage.md` | 07 |
| M | `docs/adr/0005-bitemporal-point-in-time-data.md` | 02 |
| M | `docs/adr/0019-canonical-json-and-content-hashing.md` | 01 |
| A | `docs/adr/0021-snapshot-identity-from-logical-content.md` | 16 |
| M | `docs/adr/README.md` | 16 |

## docs/onboarding (3)

| | File | Increments |
|---|---|---|
| M | `docs/onboarding/ARCHITECTURE_MAP.md` | 01 |
| A | `docs/onboarding/DATABASE.md` | 01 |
| M | `docs/onboarding/QUICKSTART.md` | 01 |

## docs/phase1 (2)

| | File | Increments |
|---|---|---|
| M | `docs/phase1/PHASE1_ARCHITECTURE_DECISIONS.md` | 01, 16 |
| M | `docs/phase1/PHASE1_CLOSEOUT.md` | 16 |

## docs/phase2 (24)

| | File | Increments |
|---|---|---|
| M | `docs/phase2/PHASE2_ACCEPTANCE_CRITERIA.md` | 16 |
| M | `docs/phase2/PHASE2_ARCHITECTURE_DECISIONS.md` | 01, 02, 16 |
| M | `docs/phase2/PHASE2_IMPLEMENTATION_PLAN.md` | 01, 02 |
| M | `docs/phase2/PHASE2_TASK_BREAKDOWN.md` | 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11, 12, 13, 14, 15, 16 |
| M | `docs/phase2/PHASE2_TEST_STRATEGY.md` | 01, 02 |
| A | `docs/phase2/assessments/FILE-BARS.md` | 05 |
| A | `docs/phase2/assessments/NSE-EOD.md` | 05, 08 |
| A | `docs/phase2/assessments/README.md` | 05 |
| A | `docs/phase2/evidence/I01-evidence.md` | 01 |
| A | `docs/phase2/evidence/I02-evidence.md` | 02 |
| A | `docs/phase2/evidence/I03-evidence.md` | 03 |
| A | `docs/phase2/evidence/I04-evidence.md` | 04, 16 |
| A | `docs/phase2/evidence/I05-evidence.md` | 05 |
| A | `docs/phase2/evidence/I06-evidence.md` | 06 |
| A | `docs/phase2/evidence/I07-evidence.md` | 07 |
| A | `docs/phase2/evidence/I08-evidence.md` | 08 |
| A | `docs/phase2/evidence/I09-evidence.md` | 09 |
| A | `docs/phase2/evidence/I10-evidence.md` | 10 |
| A | `docs/phase2/evidence/I11-evidence.md` | 11 |
| A | `docs/phase2/evidence/I12-evidence.md` | 12 |
| A | `docs/phase2/evidence/I13-evidence.md` | 13 |
| A | `docs/phase2/evidence/I14-evidence.md` | 14 |
| A | `docs/phase2/evidence/I15-evidence.md` | 15 |
| A | `docs/phase2/evidence/I16-evidence.md` | 16 |

## migrations (16)

| | File | Increments |
|---|---|---|
| A | `migrations/checksums.json` | 01, 03, 04, 05, 06, 07, 08, 09, 10, 11, 14, 15, 16 |
| A | `migrations/env.py` | 01 |
| A | `migrations/script.py.mako` | 01 |
| A | `migrations/versions/0001_baseline.py` | 01 |
| A | `migrations/versions/0002_reference_data.py` | 03 |
| A | `migrations/versions/0003_calendars.py` | 04 |
| A | `migrations/versions/0004_datasets.py` | 05 |
| A | `migrations/versions/0005_batches.py` | 06 |
| A | `migrations/versions/0006_curated_files.py` | 07 |
| A | `migrations/versions/0007_file_mappings.py` | 08 |
| A | `migrations/versions/0008_quality.py` | 09 |
| A | `migrations/versions/0009_batch_commits.py` | 10 |
| A | `migrations/versions/0010_corporate_actions.py` | 11 |
| A | `migrations/versions/0011_universes.py` | 14 |
| A | `migrations/versions/0012_series.py` | 15 |
| A | `migrations/versions/0013_snapshots.py` | 16 |

## schemas (29)

| | File | Increments |
|---|---|---|
| A | `schemas/qeq.data.action_reference.v1.json` | 11 |
| A | `schemas/qeq.data.approval_decision.v1.json` | 05 |
| A | `schemas/qeq.data.availability_rule.v1.json` | 05 |
| A | `schemas/qeq.data.batch_commit.v1.json` | 10 |
| A | `schemas/qeq.data.batch_event.v1.json` | 06 |
| A | `schemas/qeq.data.batch_report.v1.json` | 09 |
| A | `schemas/qeq.data.calendar_version.v1.json` | 04 |
| A | `schemas/qeq.data.closing_rule.v1.json` | 04 |
| A | `schemas/qeq.data.corporate_action.v2.json` | 02 |
| A | `schemas/qeq.data.curated_file.v1.json` | 07 |
| A | `schemas/qeq.data.dataset_assessment.v1.json` | 05 |
| A | `schemas/qeq.data.dataset_declaration.v1.json` | 05 |
| A | `schemas/qeq.data.file_mapping.v1.json` | 08 |
| A | `schemas/qeq.data.group_membership.v1.json` | 04 |
| A | `schemas/qeq.data.ingest_batch.v1.json` | 06 |
| A | `schemas/qeq.data.listing_spec.v1.json` | 03 |
| A | `schemas/qeq.data.provider.v1.json` | 05 |
| A | `schemas/qeq.data.provider_symbol.v1.json` | 03 |
| A | `schemas/qeq.data.quality_issue.v1.json` | 09 |
| A | `schemas/qeq.data.raw_object.v1.json` | 06 |
| A | `schemas/qeq.data.row_rejection.v1.json` | 09 |
| A | `schemas/qeq.data.series.v1.json` | 15 |
| A | `schemas/qeq.data.session.v1.json` | 04 |
| A | `schemas/qeq.data.snapshot.v1.json` | 16 |
| A | `schemas/qeq.data.snapshot_file.v1.json` | 16 |
| A | `schemas/qeq.data.snapshot_manifest.v1.json` | 16 |
| A | `schemas/qeq.data.universe.v1.json` | 14 |
| A | `schemas/qeq.data.universe_completeness.v1.json` | 14 |
| A | `schemas/qeq.data.universe_member.v1.json` | 14 |

## src/qeq (88)

| | File | Increments |
|---|---|---|
| A | `src/qeq/app/market_data/__init__.py` | 10, 11, 14, 15 |
| A | `src/qeq/app/market_data/batch_run.py` | 11, 16 |
| A | `src/qeq/app/market_data/facts.py` | 11 |
| A | `src/qeq/app/market_data/ingest.py` | 10, 11 |
| A | `src/qeq/app/market_data/quality.py` | 11, 12 |
| A | `src/qeq/app/market_data/snapshot.py` | 16 |
| M | `src/qeq/bootstrap.py` | 07, 10, 11, 15 |
| M | `src/qeq/cli/main.py` | 07, 10, 11 |
| M | `src/qeq/core/analytics.py` | 07, 13 |
| M | `src/qeq/core/errors.py` | 02, 06 |
| M | `src/qeq/core/serialization.py` | 16 |
| A | `src/qeq/data/batches.py` | 06, 10 |
| A | `src/qeq/data/calendars/__init__.py` | 04 |
| A | `src/qeq/data/calendars/calendar.py` | 04 |
| A | `src/qeq/data/calendars/repository.py` | 04 |
| A | `src/qeq/data/calendars/seeds.py` | 04 |
| A | `src/qeq/data/corporate_actions/__init__.py` | 11 |
| A | `src/qeq/data/corporate_actions/adjust.py` | 13 |
| A | `src/qeq/data/corporate_actions/factors.py` | 11 |
| A | `src/qeq/data/corporate_actions/repository.py` | 11 |
| A | `src/qeq/data/curated.py` | 07, 15 |
| A | `src/qeq/data/datasets.py` | 05, 08 |
| A | `src/qeq/data/facts.py` | 03, 04 |
| A | `src/qeq/data/fx/__init__.py` | 15 |
| A | `src/qeq/data/fx/reader.py` | 15, 16 |
| A | `src/qeq/data/fx/series.py` | 15 |
| A | `src/qeq/data/ingest/__init__.py` | 05 |
| A | `src/qeq/data/ingest/actions.py` | 11 |
| A | `src/qeq/data/ingest/availability.py` | 05, 07 |
| A | `src/qeq/data/ingest/examine.py` | 09, 10 |
| A | `src/qeq/data/ingest/members.py` | 14 |
| A | `src/qeq/data/ingest/normalise.py` | 09 |
| A | `src/qeq/data/ingest/records.py` | 11 |
| A | `src/qeq/data/ingest/revisions.py` | 10 |
| A | `src/qeq/data/ingest/values.py` | 15 |
| A | `src/qeq/data/lineage.py` | 10 |
| A | `src/qeq/data/model/_codec.py` | 04 |
| A | `src/qeq/data/model/bar_table.py` | 07, 10, 12, 15 |
| A | `src/qeq/data/model/batch.py` | 06 |
| A | `src/qeq/data/model/commit.py` | 10 |
| M | `src/qeq/data/model/corporate_actions.py` | 02 |
| A | `src/qeq/data/model/curated.py` | 07 |
| A | `src/qeq/data/model/dataset.py` | 05, 11 |
| A | `src/qeq/data/model/knowledge.py` | 02 |
| A | `src/qeq/data/model/quality.py` | 09 |
| A | `src/qeq/data/model/rates.py` | 15 |
| A | `src/qeq/data/model/reference.py` | 03, 11 |
| A | `src/qeq/data/model/rows.py` | 08 |
| A | `src/qeq/data/model/sessions.py` | 04 |
| A | `src/qeq/data/model/snapshot.py` | 16 |
| A | `src/qeq/data/model/stored_table.py` | 15 |
| A | `src/qeq/data/model/universe.py` | 14 |
| A | `src/qeq/data/pit/__init__.py` | 03 |
| A | `src/qeq/data/pit/bars.py` | 11, 12 |
| A | `src/qeq/data/pit/panel.py` | 12 |
| A | `src/qeq/data/pit/reader.py` | 12, 13, 14, 16 |
| A | `src/qeq/data/pit/selection.py` | 03, 10, 16 |
| A | `src/qeq/data/pit/snapshot.py` | 16 |
| A | `src/qeq/data/pit/view.py` | 12 |
| M | `src/qeq/data/ports.py` | 03, 06, 07, 10, 11, 12, 13, 14, 15 |
| A | `src/qeq/data/providers/__init__.py` | 08 |
| A | `src/qeq/data/providers/base.py` | 08 |
| A | `src/qeq/data/providers/file_bars.py` | 08 |
| A | `src/qeq/data/providers/tables.py` | 08 |
| A | `src/qeq/data/quality.py` | 09, 11, 12, 16 |
| A | `src/qeq/data/reference.py` | 03, 09, 12, 14 |
| A | `src/qeq/data/repositories.py` | 12, 14, 15, 16 |
| A | `src/qeq/data/snapshots.py` | 16 |
| A | `src/qeq/data/universe/__init__.py` | 14 |
| A | `src/qeq/data/universe/completeness.py` | 14, 16 |
| A | `src/qeq/data/universe/reader.py` | 14, 16 |
| A | `src/qeq/data/universe/repository.py` | 14 |
| A | `src/qeq/data/validate/__init__.py` | 09 |
| A | `src/qeq/data/validate/rules.py` | 09, 10 |
| A | `src/qeq/data/validate/run.py` | 09 |
| A | `src/qeq/data/validate/statistics.py` | 11 |
| M | `src/qeq/infra/config.py` | 01 |
| A | `src/qeq/infra/db/__init__.py` | 01 |
| A | `src/qeq/infra/db/engine.py` | 01 |
| A | `src/qeq/infra/db/facts.py` | 03, 04, 05, 06, 07, 09, 11, 12 |
| A | `src/qeq/infra/db/schema.py` | 01, 03, 04, 05, 06, 07, 08, 09, 10, 11, 14, 15, 16 |
| M | `src/qeq/infra/memory/__init__.py` | 03 |
| M | `src/qeq/infra/memory/store.py` | 03, 04, 05, 06, 07, 09, 11, 12, 14, 15, 16 |
| A | `src/qeq/infra/store/__init__.py` | 06 |
| A | `src/qeq/infra/store/curated.py` | 07, 10, 15 |
| A | `src/qeq/infra/store/files.py` | 06, 10 |
| A | `src/qeq/infra/store/raw.py` | 06 |
| M | `src/qeq/schema_catalog.py` | 02, 03, 04, 05, 06, 07, 08, 09, 10, 11, 14, 15, 16 |

## tests (1)

| | File | Increments |
|---|---|---|
| A | `tests/conftest.py` | 01 |

## tests/contracts (5)

| | File | Increments |
|---|---|---|
| A | `tests/contracts/persistence/test_dataset_contract.py` | 05, 08 |
| M | `tests/contracts/persistence/test_persistence_contract.py` | 03 |
| A | `tests/contracts/persistence/test_reference_contract.py` | 03 |
| A | `tests/contracts/providers/provider_suite.py` | 08 |
| A | `tests/contracts/providers/test_file_bars_contract.py` | 08 |

## tests/data_canaries (14)

| | File | Increments |
|---|---|---|
| A | `tests/data_canaries/test_dc_01_later_facts.py` | 12, 15 |
| A | `tests/data_canaries/test_dc_02_provider_correction.py` | 10 |
| A | `tests/data_canaries/test_dc_03_backfill_class.py` | 10 |
| A | `tests/data_canaries/test_dc_04_unknown_session.py` | 09 |
| A | `tests/data_canaries/test_dc_05_adjusted_volume.py` | 05 |
| A | `tests/data_canaries/test_dc_06_backfilled_split.py` | 12, 16 |
| A | `tests/data_canaries/test_dc_07_concurrent_ingest.py` | 10 |
| A | `tests/data_canaries/test_dc_08_crash_before_register.py` | 07 |
| A | `tests/data_canaries/test_dc_09_altered_file.py` | 07, 15 |
| A | `tests/data_canaries/test_dc_10_reused_ticker.py` | 09 |
| A | `tests/data_canaries/test_dc_11_future_delisting.py` | 12 |
| A | `tests/data_canaries/test_dc_12_early_decision.py` | 12 |
| A | `tests/data_canaries/test_dc_13_rights_issue.py` | 13 |
| A | `tests/data_canaries/test_dc_14_survivor_universe.py` | 14 |

## tests/e2e (1)

| | File | Increments |
|---|---|---|
| A | `tests/e2e/test_lineage.py` | 10 |

## tests/fixtures (11)

| | File | Increments |
|---|---|---|
| A | `tests/fixtures/market_data/examined.py` | 09 |
| A | `tests/fixtures/market_data/fixings.py` | 15 |
| A | `tests/fixtures/market_data/panels.py` | 13 |
| A | `tests/fixtures/market_data/pipeline.py` | 10, 11, 12, 15 |
| A | `tests/fixtures/market_data/planted.py` | 11 |
| A | `tests/fixtures/market_data/snapshots.py` | 16 |
| A | `tests/fixtures/market_data/synthetic_bars.py` | 07 |
| A | `tests/fixtures/market_data/synthetic_datasets.py` | 05 |
| A | `tests/fixtures/market_data/synthetic_market.py` | 09, 10 |
| A | `tests/fixtures/market_data/universes.py` | 14 |
| A | `tests/fixtures/market_data/worlds.py` | 12, 16 |

## tests/golden (61)

| | File | Increments |
|---|---|---|
| M | `tests/golden/README.md` | 01, 04, 05 |
| A | `tests/golden/cases/adjustment/J001-split-two-for-one.json` | 13 |
| A | `tests/golden/cases/adjustment/J002-reverse-split.json` | 13 |
| A | `tests/golden/cases/adjustment/J003-bonus-one-for-one.json` | 13 |
| A | `tests/golden/cases/adjustment/J004-dividend.json` | 13 |
| A | `tests/golden/cases/adjustment/J005-special-dividend.json` | 13 |
| A | `tests/golden/cases/adjustment/J006-split-then-dividend.json` | 13 |
| A | `tests/golden/cases/adjustment/J007-same-day-post-split.json` | 13 |
| A | `tests/golden/cases/adjustment/J008-same-day-pre-split.json` | 13 |
| A | `tests/golden/cases/adjustment/J009-stock-dividend.json` | 13 |
| A | `tests/golden/cases/adjustment/J010-not-a-finite-decimal.json` | 13 |
| A | `tests/golden/cases/adjustment/J011-two-dividends-one-day.json` | 13 |
| A | `tests/golden/cases/adjustment/J012-no-adjustment.json` | 13 |
| A | `tests/golden/cases/adjustment/J013-split-method-ignores-dividends.json` | 13 |
| A | `tests/golden/cases/adjustment/J014-ex-date-on-the-first-day.json` | 13 |
| A | `tests/golden/cases/calendar/C001-nse-sessions.json` | 04 |
| A | `tests/golden/cases/calendar/C002-us-sessions.json` | 04 |
| A | `tests/golden/cases/calendar/C003-bse-special-sessions.json` | 16 |
| A | `tests/golden/cases/fx/X001-dollars-half-even.json` | 15 |
| A | `tests/golden/cases/fx/X002-dollars-half-up.json` | 15 |
| A | `tests/golden/cases/fx/X003-a-debt.json` | 15 |
| A | `tests/golden/cases/fx/X004-rupees-by-the-inverse.json` | 15 |
| A | `tests/golden/cases/fx/X005-wrong-direction.json` | 15 |
| A | `tests/golden/cases/fx/X006-cross-rate.json` | 15 |
| A | `tests/golden/cases/fx/X007-seven-per-cent.json` | 15 |
| A | `tests/golden/cases/fx/X008-negative-rate.json` | 15 |
| A | `tests/golden/cases/fx/X009-already-a-fraction.json` | 15 |
| A | `tests/golden/cases/hashes/H021-data-corporate-action-v2.json` | 02 |
| A | `tests/golden/cases/hashes/H022-data-provider-symbol.json` | 03 |
| A | `tests/golden/cases/hashes/H023-data-listing-spec.json` | 03 |
| A | `tests/golden/cases/hashes/H024-data-session.json` | 04 |
| A | `tests/golden/cases/hashes/H025-data-calendar-version.json` | 04 |
| A | `tests/golden/cases/hashes/H026-data-closing-rule.json` | 04 |
| A | `tests/golden/cases/hashes/H027-data-group-membership.json` | 04 |
| A | `tests/golden/cases/hashes/H028-data-provider.json` | 05 |
| A | `tests/golden/cases/hashes/H029-data-availability-rule.json` | 05 |
| A | `tests/golden/cases/hashes/H030-data-dataset-declaration.json` | 05 |
| A | `tests/golden/cases/hashes/H031-data-dataset-assessment.json` | 05 |
| A | `tests/golden/cases/hashes/H032-data-approval-decision.json` | 05 |
| A | `tests/golden/cases/hashes/H033-data-raw-object.json` | 06 |
| A | `tests/golden/cases/hashes/H034-data-ingest-batch.json` | 06 |
| A | `tests/golden/cases/hashes/H035-data-batch-event.json` | 06 |
| A | `tests/golden/cases/hashes/H036-data-curated-file.json` | 07 |
| A | `tests/golden/cases/hashes/H037-data-file-mapping.json` | 08 |
| A | `tests/golden/cases/hashes/H038-data-batch-report.json` | 09 |
| A | `tests/golden/cases/hashes/H039-data-row-rejection.json` | 09 |
| A | `tests/golden/cases/hashes/H040-data-quality-issue.json` | 09 |
| A | `tests/golden/cases/hashes/H041-data-batch-commit.json` | 10 |
| A | `tests/golden/cases/hashes/H042-data-action-reference.json` | 11 |
| A | `tests/golden/cases/hashes/H043-data-universe.json` | 14 |
| A | `tests/golden/cases/hashes/H044-data-universe-completeness.json` | 14 |
| A | `tests/golden/cases/hashes/H045-data-universe-member.json` | 14 |
| A | `tests/golden/cases/hashes/H046-data-series.json` | 15 |
| A | `tests/golden/cases/hashes/H047-data-snapshot-manifest.json` | 16 |
| A | `tests/golden/cases/hashes/H048-data-snapshot.json` | 16 |
| A | `tests/golden/cases/hashes/H049-data-snapshot-file.json` | 16 |
| A | `tests/golden/cases/serialization/S011-config-defaults-v2.json` | 01 |
| A | `tests/golden/cases/snapshot/S001-end-to-end.json` | 16 |
| A | `tests/golden/cases/snapshot/S002-wrong-and-incomplete.json` | 16 |
| M | `tests/golden/hash_report.json` | 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11, 14, 15, 16 |
| M | `tests/golden/test_loader.py` | 01 |

## tests/integration (33)

| | File | Increments |
|---|---|---|
| A | `tests/integration/crash.py` | 06, 07 |
| A | `tests/integration/database_fixtures.py` | 01, 03 |
| A | `tests/integration/db_support.py` | 01 |
| A | `tests/integration/faults/test_ingestion_faults.py` | 10 |
| A | `tests/integration/faults/test_raw_store_faults.py` | 06 |
| A | `tests/integration/ingest_file.py` | 10, 11 |
| A | `tests/integration/land_raw.py` | 06 |
| A | `tests/integration/migrations/test_migrations.py` | 01, 03 |
| A | `tests/integration/pg_stores.py` | 03, 07 |
| A | `tests/integration/secret_reports.py` | 01 |
| A | `tests/integration/store_bars.py` | 07 |
| A | `tests/integration/test_adjusted_reads.py` | 13 |
| A | `tests/integration/test_append_only.py` | 01, 03, 04, 14 |
| A | `tests/integration/test_authoritative_gate.py` | 16 |
| A | `tests/integration/test_availability_rules.py` | 16 |
| A | `tests/integration/test_calendars.py` | 04 |
| A | `tests/integration/test_connectivity.py` | 01 |
| A | `tests/integration/test_corporate_action_store.py` | 11 |
| A | `tests/integration/test_curated_store.py` | 07 |
| A | `tests/integration/test_database_guard.py` | 01 |
| A | `tests/integration/test_execution_view.py` | 12 |
| A | `tests/integration/test_fx.py` | 15 |
| A | `tests/integration/test_raw_store.py` | 06 |
| A | `tests/integration/test_reference_database.py` | 03 |
| A | `tests/integration/test_revisions.py` | 10 |
| A | `tests/integration/test_rules.py` | 09 |
| A | `tests/integration/test_secret_redaction.py` | 01 |
| A | `tests/integration/test_snapshot_labels.py` | 16 |
| A | `tests/integration/test_snapshot_rebuild.py` | 16 |
| A | `tests/integration/test_statistics.py` | 11 |
| A | `tests/integration/test_three_times.py` | 10, 11, 14 |
| A | `tests/integration/test_uniqueness.py` | 07 |
| A | `tests/integration/test_universe.py` | 14 |

## tests/property (8)

| | File | Increments |
|---|---|---|
| A | `tests/property/data/test_adjustment.py` | 13 |
| A | `tests/property/data/test_calendar_properties.py` | 04 |
| A | `tests/property/data/test_identifier_history.py` | 03 |
| A | `tests/property/data/test_vintages.py` | 11 |
| A | `tests/property/test_cell_status.py` | 12 |
| A | `tests/property/test_ingestion.py` | 10 |
| A | `tests/property/test_point_in_time.py` | 12, 14, 15, 16 |
| A | `tests/property/test_row_accounting.py` | 09 |

## tests/static (7)

| | File | Increments |
|---|---|---|
| M | `tests/static/test_float_boundary.py` | 07 |
| A | `tests/static/test_no_filling.py` | 12 |
| A | `tests/static/test_no_implicit_conversion.py` | 15, 16 |
| M | `tests/static/test_no_pit_logic.py` | 02 |
| A | `tests/static/test_no_self_approval.py` | 05 |
| A | `tests/static/test_no_total_return_label.py` | 13 |
| A | `tests/static/test_raw_files_are_kept.py` | 06, 10 |

## tests/tools (6)

| | File | Increments |
|---|---|---|
| A | `tests/tools/test_check_calendars.py` | 04 |
| M | `tests/tools/test_check_coverage.py` | 03 |
| A | `tests/tools/test_check_database.py` | 01 |
| M | `tests/tools/test_export_schemas.py` | 02 |
| M | `tests/tools/test_hash_report.py` | 01, 02 |
| M | `tests/tools/test_import_contracts.py` | 01, 12 |

## tests/typing (2)

| | File | Increments |
|---|---|---|
| M | `tests/typing/README.md` | 13 |
| A | `tests/typing/adjusted_as_raw.py` | 13 |

## tests/unit (29)

| | File | Increments |
|---|---|---|
| M | `tests/unit/cli/test_main.py` | 07, 10 |
| M | `tests/unit/core/test_analytics.py` | 07 |
| M | `tests/unit/core/test_errors.py` | 02, 06 |
| M | `tests/unit/core/test_serialization.py` | 01, 16 |
| A | `tests/unit/data/calendars/test_seeds.py` | 04 |
| A | `tests/unit/data/test_adjust.py` | 13 |
| A | `tests/unit/data/test_bar_table.py` | 07 |
| A | `tests/unit/data/test_batch.py` | 06 |
| A | `tests/unit/data/test_codec.py` | 04 |
| A | `tests/unit/data/test_commit.py` | 10 |
| M | `tests/unit/data/test_corporate_actions.py` | 02 |
| A | `tests/unit/data/test_curated_record.py` | 07 |
| A | `tests/unit/data/test_dataset.py` | 05 |
| A | `tests/unit/data/test_factors.py` | 11 |
| A | `tests/unit/data/test_knowledge.py` | 02 |
| A | `tests/unit/data/test_providers.py` | 08 |
| A | `tests/unit/data/test_quality.py` | 09, 16 |
| A | `tests/unit/data/test_recorded_view.py` | 12 |
| A | `tests/unit/data/test_reference_model.py` | 03 |
| A | `tests/unit/data/test_stored_table.py` | 15 |
| M | `tests/unit/infra/test_config.py` | 01 |
| A | `tests/unit/infra/test_config_versions.py` | 01 |
| A | `tests/unit/infra/test_db_engine.py` | 01, 03 |
| A | `tests/unit/infra/test_harness_variable.py` | 01 |
| A | `tests/unit/infra/test_harness_variable_process.py` | 01 |
| A | `tests/unit/infra/test_migration_files.py` | 01 |
| A | `tests/unit/infra/test_patience.py` | 10 |
| M | `tests/unit/test_bootstrap.py` | 01, 07 |
| M | `tests/unit/test_schema_catalog.py` | 02 |

## tools (6)

| | File | Increments |
|---|---|---|
| A | `tools/check_calendars.py` | 04 |
| M | `tools/check_coverage.py` | 03 |
| A | `tools/check_database.py` | 01 |
| M | `tools/check_static.py` | 07 |
| M | `tools/export_schemas.py` | 02 |
| M | `tools/hash_report.py` | 02 |
