# Slice 1 · Core backend

The user approved the uploaded source as the baseline because the ZIP omitted the prioritized audit. Local baseline commit `0f639fe` captures the supplied files. Only the raw logs prefixed with `slice1-` are evidence for this gate.

## API contract

All routes below sit under `/api` and use the existing local authentication. Collections support GET and POST. Items support GET, PUT and DELETE. POST returns 201 and successful DELETE returns 204.

| Resource | Collection | Item | Editable data |
|---|---|---|---|
| Project | `/projects` | `/projects/{pid}` | Existing create form. PUT replaces name and prompt on a created project. |
| Worker | `/workers` | `/workers/{id}` | Shared configuration. Create with an optional ID, or accept an allocated ID. The existing settings PUT remains compatible. |
| Stage | `/projects/{pid}/stages` | Append `/{number}` | Project-local number, display name and optional worker assignment. PUT replaces the name and assignment. |
| Artifact metadata | `/projects/{pid}/artifact-metadata` | Append `/{id}` | Create a named record for an existing stage. PUT renames it. Actual archives retain their original download IDs. |

Project records and their stage and artifact metadata responses carry the stored Simulation or Live mode. Worker settings apply across modes. A metadata-only artifact has a null archive ID. Only a stored archive can supply a download ID. Stage assignments here are descriptive data for the core API. Workflow scheduling belongs to the next gate.

An invalid field yields 422, a missing item yields 404, and a duplicate key or conflicting relationship yields 409. Delete dependent metadata and stages before deleting their parents. Projects with an input upload or workflow history and metadata linked to stored archives return 409 on deletion.

## Migration

The migration runner locks the database before reading its schema version and applies pending schema changes and default seeds in one transaction. Version 2 indexes historical artifacts under their original IDs, preserves stage numbers observed in artifacts or attempts, and indexes newly produced archives. Reopening a version 2 database preserves worker deletions. The existing application startup still performs recovery after migration. Calling the migration alone leaves workflow state intact.

## Executed checks

| Check | Mode | Result | Raw output |
|---|---|---|---|
| CRUD, relationships, validation, persistence, upgrade, rollback, newer schema rejection, deleted worker behavior and project mode labels | Simulation and inert Live-labelled metadata | PASS · 9 tests | [Core](raw/slice1-test_core.log) |
| Entire supplied backend test module | Simulation and mocked or disabled Live paths | PASS · 36 tests | [Regression](raw/slice1-test_platform.log) |
| Ruff on changed Python files | Static | PASS after correcting a test import | [Initial failure](raw/slice1-lint-initial.log) · [Final run](raw/slice1-lint.log) |
| Locked dependency sync and baseline comparison for the existing tests, lockfile and initial migration | Local | PASS | [Tools and versions](raw/slice1-tools.log) |

The tests used an isolated home, temporary database directories and a null keyring backend. Official documentation references are recorded in [documentation checks](raw/slice1-docs.log). Test results establish local backend behavior only.

## NOT RUN

- Live Claude calls, provider-backed worker execution, real credential operations and GitHub publishing.
- A separately launched HTTP server, frontend tests, frontend build, browser end-to-end tests, container sandbox execution, coverage measurement, and CI.
- Acceptance gates for Slices 2–9. The supplied backend regressions exercising those areas are recorded only as compatibility checks.
