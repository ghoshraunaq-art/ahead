# Ahead — Codex Start Here

## Current state

Ahead is a FastAPI/SQLAlchemy modular-monolith backend with authenticated, user-scoped APIs and deterministic context intelligence, recommendations, timezone-aware availability, task scheduling and daily planning. PostgreSQL is configured through environment settings and schema changes use Alembic. Flutter and structured AI input are original MVP requirements that are not implemented; their later sequencing is pending confirmation. There is no completed LLM integration.

## Git snapshot

- Branch: `main`, tracking `origin/main`.
- Current committed head: `a782948` — `test: verify cross-user authorization isolation`; Slice 5 is committed and pushed.
- Event PATCH interval validation, rollback handling and dedicated tests are committed in `backend/tests/test_events.py`.
- Slice 4 CORS and Slice 5 authorization audit/tests are committed. Slice 6 reliability/security/quality hardening is in the working tree. The pre-existing final-newline-only change in `backend/tests/test_auth.py` is preserved and excluded.
- Verified on 2026-12-09 from `backend/` using `.venv/Scripts/python.exe`: Slice 6 focused group 114 passed; full backend suite 266 passed. Both runs reported two dependency deprecation warnings. Tests use isolated SQLite fixtures; PostgreSQL, production deployment and real frontend origins were not verified. Slice 5's 260-pass result is recorded in the implementation status.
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

Key migrations are the baseline schema, password hash, profile/preferences, resources/goals and task dependencies/availability revisions. Their static head is `b83e91d4c6a2`; the applied PostgreSQL revision has not been verified. The `ahead_test` database exists but has not been used for migration verification. Do not run Alembic or database-changing commands without separate approval.

## Next milestone decision

Slices 3–5 are committed through `a782948`. Non-database Slice 6 error privacy, logging and OpenAPI checks are implemented and verified; static query and transaction review findings are recorded. PostgreSQL/Alembic verification remains pending separate approval. Flutter and structured AI input remain original MVP requirements; their sequencing awaits product confirmation.

## Working rule

Inspect current code, Git status, relevant migration history and tests before changing anything. Implement one small milestone at a time; review its full diff and verify it before moving on. Keep deterministic functionality separate from planned AI, avoid restarting or redesigning working code, and do not claim tests or Git operations that have not happened.
