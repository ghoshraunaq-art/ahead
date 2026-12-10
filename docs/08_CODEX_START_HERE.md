# Ahead — Codex Start Here

## Current state

Ahead is a FastAPI/SQLAlchemy modular-monolith backend with authenticated, user-scoped APIs and deterministic context intelligence, recommendations, timezone-aware availability, task scheduling and daily planning. PostgreSQL is configured through environment settings and schema changes use Alembic. Flutter and structured AI input are original MVP requirements that are not implemented. Flutter foundation is the next approved major milestone; structured AI input remains in scope and its sequencing is pending product confirmation. There is no completed LLM integration.

## Git snapshot

- Branch: `main`, tracking `origin/main`.
- The latest completed backend baseline includes `8a980a2` — `feat: harden backend error handling and observability`; the pre-Flutter hardening milestone is included in current Git history. Use `git log -5 --oneline` for the exact live head.
- Event PATCH interval validation, rollback handling and dedicated tests are committed in `backend/tests/test_events.py`.
- Slice 4 CORS, Slice 5 authorization and Slice 6 reliability/security/quality hardening are committed. The pre-existing final-newline-only change in `backend/tests/test_auth.py` is preserved and excluded.
- On 2026-12-10, the focused configuration, datetime, event, daily-planning, CORS, auth and authorization group passed 106 tests; the full backend suite passed 280 tests. Both runs reported two dependency deprecation warnings. Backend test fixtures use SQLite.
- PostgreSQL migrations and application smoke verification were completed against `ahead_test`: migrations through `b83e91d4c6a2`, `SessionLocal` connection, registration/persistence, login and authenticated `/auth/me`. Other domain/planning routes are not claimed as PostgreSQL-verified. No production deployment is configured.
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
frontend/             present but no tracked Flutter app yet
scripts/              present; inspect contents before use
README.md
```

Key migrations are the baseline schema, password hash, profile/preferences, resources/goals and task dependencies/availability revisions. The chain was applied to `ahead_test` through `b83e91d4c6a2`; do not repeat those migrations. Review the Environment and Setup Guide before adopting any existing database schema. Confirm the exact `DATABASE_URL` target before future database operations.

## Next milestone decision

The backend hardening milestone is complete. The next approved major milestone is the Flutter foundation and API client, followed by a daily planning workflow. Preserve structured AI input as an original MVP requirement; its sequencing is pending product confirmation. Do not repeat completed JWT, temporal, Event PATCH, CORS, authorization, migration or authentication smoke verification unless a concrete regression is found.

## Working rule

Inspect current code, Git status, relevant migration history and tests before changing anything. Implement one small milestone at a time; review its full diff and verify it before moving on. Keep deterministic functionality separate from planned AI, avoid restarting or redesigning working code, and do not claim tests or Git operations that have not happened.
