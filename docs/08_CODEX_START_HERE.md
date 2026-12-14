# Ahead — Codex Start Here

## Current state

Ahead is a FastAPI/SQLAlchemy modular-monolith backend with authenticated, user-scoped APIs and deterministic context intelligence, recommendations, timezone-aware availability, task scheduling and daily planning. PostgreSQL is configured through environment settings and schema changes use Alembic. The current working tree adds task categories, task lifecycle history and an authenticated Flutter task-management/progress view. The daily planning client workflow is not implemented. Structured AI input remains an original MVP requirement and a mandatory pre-release milestone; no LLM integration is complete.

## Git snapshot

- Branch: `main`, tracking `origin/main`.
- The latest completed backend baseline includes `8a980a2` — `feat: harden backend error handling and observability`; the pre-Flutter hardening milestone is included in current Git history. Use `git log -5 --oneline` for the exact live head.
- The latest backend hardening commit is `055e9a6` — `fix: complete pre-flutter backend hardening`.
- Event PATCH interval validation, rollback handling and dedicated tests are committed in `backend/tests/test_events.py`.
- Slice 4 CORS, Slice 5 authorization and Slice 6 reliability/security/quality hardening are committed. The pre-existing final-newline-only change in `backend/tests/test_auth.py` is preserved and excluded.
- On 2026-12-10, the focused configuration, datetime, event, daily-planning, CORS, auth and authorization group passed 106 tests; the full backend suite passed 280 tests. Both runs reported two dependency deprecation warnings. Backend test fixtures use SQLite.
- On 2026-12-12, lifecycle and SQLite migration tests passed 14 tests; the full backend suite passed 294 tests with 1 opt-in PostgreSQL integration test skipped and two dependency deprecation warnings. Running the opt-in PostgreSQL integration test separately passed 1 test with the same two dependency warnings.
- Migration `d7f6b8c102aa` is in the working tree and was applied to `ahead_test` after verifying the target database and prior revision `b83e91d4c6a2`. Read-only verification confirmed the new revision and expected schema objects. Legacy original deadlines remain unknown and unset.
- PostgreSQL migrations and application smoke verification were completed against `ahead_test`: migrations through `b83e91d4c6a2`, `SessionLocal` connection, registration/persistence, login and authenticated `/auth/me`. Other domain/planning routes are not claimed as PostgreSQL-verified. No production deployment is configured.
- On 2026-12-12, Flutter 3.50.2 / Dart 3.14.2 analysis passed with no issues, all 20 Flutter tests passed, and `flutter build web` succeeded. Android target/device behavior is not verified.
- Git history is the authoritative milestone record; see [Development History](04_DEVELOPMENT_HISTORY.md).

## Read next

1. [Development Guidelines](05_CODEX_DEVELOPMENT_GUIDELINES.md)
2. [Implementation Status](03_IMPLEMENTATION_STATUS.md)
3. [Architecture](02_ARCHITECTURE_AND_TECH_STACK.md)
4. [Product Specification](01_PROJECT_MASTER_SPECIFICATION.md)
5. [Roadmap](06_ROADMAP_AND_NEXT_MILESTONES.md)

## Repository layout

```text
backend/
  app/{api/routes,core,db,models,schemas,services}/
  migrations/versions/
  tests/
  requirements*.txt, alembic.ini, pytest.ini
docs/                 product, architecture, decisions, history, handover
frontend/             Flutter Web/Android scaffold, task screen and task feature in progress
scripts/              present; inspect contents before use
README.md
```

Key migrations are the baseline schema, password hash, profile/preferences, resources/goals, task dependencies/availability, and task lifecycle revisions. The chain is applied to `ahead_test` through `d7f6b8c102aa`; do not repeat those migrations. Review the Environment and Setup Guide before adopting any existing database schema. Confirm the exact `DATABASE_URL` target before future database operations.

## Next milestone decision

The task lifecycle and management feature is implemented in the current working tree and migration `d7f6b8c102aa` plus its PostgreSQL lifecycle integration test passed on `ahead_test`. The next client work is the authenticated daily planning workflow. Preserve structured AI input as a mandatory pre-release MVP capability; confirm its workflow and acceptance criteria, and do not postpone it beyond MVP release. Legacy original deadlines and historical completion timestamps remain unknown when not recorded; do not infer them. Do not repeat completed JWT, temporal, Event PATCH, CORS, authorization, migration or PostgreSQL smoke verification unless a concrete regression is found.

## Working rule

Inspect current code, Git status, relevant migration history and tests before changing anything. Implement one small milestone at a time; review its full diff and verify it before moving on. Keep deterministic functionality separate from planned AI, avoid restarting or redesigning working code, and do not claim tests or Git operations that have not happened.
