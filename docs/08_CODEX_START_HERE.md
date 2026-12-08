# Ahead — Codex Start Here

## Current state

Ahead is a FastAPI/SQLAlchemy modular-monolith backend with authenticated, user-scoped APIs and deterministic context intelligence, recommendations, timezone-aware availability, task scheduling and daily planning. PostgreSQL is configured through environment settings and schema changes use Alembic. Flutter and structured AI input are original MVP requirements that are not implemented; their later sequencing is pending confirmation. There is no completed LLM integration.

## Git snapshot

- Branch: `main`, tracking `origin/main`.
- Current committed head: `a1cfac0` — `feat: configure secure CORS for web clients` (2026-12-08).
- Event PATCH interval validation, rollback handling and dedicated tests are committed in `backend/tests/test_events.py`.
- Slice 4 CORS is committed. Slice 5 adds an authorization audit, docs and a regression test in the working tree. The pre-existing final-newline-only change in `backend/tests/test_auth.py` is preserved and excluded from Slice 5.
- Verified on 2026-12-08 from `backend/` using `.venv/Scripts/python.exe`: Slice 5 focused group 107 passed (including the new authorization test); full backend suite 260 passed. Both runs reported two dependency deprecation warnings. Tests use isolated SQLite fixtures; PostgreSQL, production deployment and real frontend origins were not verified.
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

Key migrations are the baseline schema, password hash, profile/preferences, resources/goals and task dependencies/availability revisions. Check `backend/migrations/versions/` and `alembic history` for exact current revision ancestry before changing the database.

## Next milestone decision

The Event PATCH and documentation handover are committed, and Slice 4 CORS is committed in `a1cfac0`. Slice 5 authorization audit and regression coverage are complete in the working tree and await review. Before selecting another implementation milestone, confirm sequencing for the original MVP requirements of Flutter and structured AI input. Their later order is pending confirmation; neither requirement is removed from scope.

## Working rule

Inspect current code, Git status, relevant migration history and tests before changing anything. Implement one small milestone at a time; review its full diff and verify it before moving on. Keep deterministic functionality separate from planned AI, avoid restarting or redesigning working code, and do not claim tests or Git operations that have not happened.
