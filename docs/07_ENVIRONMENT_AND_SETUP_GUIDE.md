# Ahead — Environment and Setup Guide

## Verified repository setup

This is a Windows development workspace. The repository contains `backend/.venv`, local `backend/.env` and PostgreSQL/psycopg configuration. The exact installed Python version, PostgreSQL server version, local service state and GitHub authentication method were not verified for this handover. Do not infer them from the presence of these files.

## Prerequisites

- Git for Windows.
- A supported Python 3 version compatible with the pinned backend dependencies.
- PostgreSQL running locally or a reachable PostgreSQL database.
- Flutter/Dart for the original MVP client requirement; an initial task-management client is implemented in the working tree, with the authenticated daily planning workflow as the next client milestone.

## Backend setup

From the repository root in PowerShell:

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

Create or edit `backend/.env` (never commit it) with the required configuration keys:

```dotenv
APP_NAME=Ahead API
APP_ENV=development
DATABASE_URL=postgresql+psycopg://<user>:<password>@localhost:5432/<database>
JWT_SECRET_KEY=<unique-local-secret>
```

`DATABASE_URL` is required. Pydantic Settings gives process environment variables precedence over `.env`; a process-scoped `DATABASE_URL` can select a separate database without editing the file. `APP_ENV` supports `development`, `test`, `staging` and `production`. Outside development, the JWT key must be a non-placeholder value of at least 32 bytes; the supported algorithm is HS256 and token lifetime must be positive. Keep actual credentials out of logs and docs.

`CORS_ALLOWED_ORIGINS` is an optional comma-separated list of HTTP/HTTPS origins in development and test; leaving it unset keeps browser calls same-origin-only. Set it to the actual Flutter Web origin(s) when the client is hosted separately. Staging and production require at least one explicit valid origin. Values must be origins only (scheme and ASCII host, with an optional port); internationalized domains must be entered as explicit punycode. Paths, query strings, fragments, wildcards and invalid ports are rejected. Do not put invented or placeholder production domains into deployment configuration. CORS is applied around the outer ASGI app, including unhandled HTTP 500 responses.

## Migration and database adoption

Run Alembic only after confirming the exact target database from the effective `DATABASE_URL`. The `backend/migrations/versions/abe3cbe85e58_baseline_existing_schema.py` baseline creates the initial application tables; it is not a no-op for a database that already contains them.

### Fresh, empty database

1. Create/select an empty database through the approved database administration process.
2. Set `DATABASE_URL` to that database (for a one-off PowerShell process, use `$env:DATABASE_URL = '<target URL>'`; never print the value or persist it in shell profiles).
3. From `backend/`, inspect the effective target and then run `alembic upgrade head`.
4. Verify with `alembic current`, `alembic history`, `alembic check`, and a schema comparison against the SQLAlchemy models. Do not infer success from `/docs` or `/health`.

### Existing schema created before Alembic tracking

1. Take and verify a restorable backup before any adoption or migration operation.
2. Perform a read-only inventory of tables, columns, types, indexes, constraints and foreign keys; compare it with the exact migration revision the schema is believed to represent.
3. Do not run `alembic upgrade head` against an untracked existing schema: the baseline migration creates tables and can fail or leave an inconsistent partial state.
4. Only when the existing schema has been proven to match a specific revision may an operator record that exact revision with `alembic stamp <verified-revision>`. For a schema matching only the baseline, use `abe3cbe85e58`, then apply later revisions with `alembic upgrade head`. Stamp the head only if the full schema is verified to already match that head.
5. Recheck `alembic current` and compare schema objects after adoption. If the matching revision cannot be established confidently, stop and plan a reviewed migration/baseline strategy; do not stamp an arbitrary revision.

For a newly initialized database, the normal sequence is `alembic upgrade head`, followed by read-only revision/schema verification. Do not use `stamp head` as a shortcut for fresh database creation.

The six current migrations were applied to the dedicated PostgreSQL `ahead_test` database through revision `d7f6b8c102aa`. The task lifecycle migration was applied after checking that the configured source was `ahead`, deriving an in-process URL for `ahead_test`, and verifying the connected database and prior revision. The lifecycle integration test verifies the target name and uses an outer transaction with rollback. Do not apply this migration to the development database `ahead`. For the opt-in PostgreSQL test, set both `DATABASE_URL` and `AHEAD_TEST_DATABASE_URL` process-scoped to `ahead_test`; the test rejects any other target and rolls back its fixture rows.

Start the local API with `uvicorn app.main:app --reload` from `backend/`. The engine is constructed from settings at import; the first database-backed request establishes use of the connection. `/health`, `/docs` and `/openapi.json` do not prove database connectivity.

## Tests

From `backend/`, after activating `.venv`, run `python -m pytest`. For a focused file, use `python -m pytest tests/test_time.py`. If PowerShell activation is restricted, call `.venv/Scripts/python.exe -m pytest` directly from `backend/`. The current pytest config sets `pythonpath = .` and `testpaths = tests`. Tests may configure isolated databases; inspect fixtures and environment before running them.

## GitHub workflow

The current branch is `main` tracking `origin/main`. Inspect `git status` and `git diff` before any branch, commit or push action. Never commit `.env`; `.gitignore` excludes it. No GitHub repository URL or remote authentication method was established in these documents; inspect `git remote -v` when needed.

## Flutter

The Flutter scaffold is under `frontend/`; the current foundation targets Web first and includes an Android project for later device testing. Flutter 3.50.2 and Dart 3.14.2 were observed locally at `C:\src\flutter` for this milestone; the SDK is not currently on `PATH`, so the installed SDK's `bin` directory must be added to the user PATH or invoked by absolute path. From `frontend/`, run `flutter pub get`, `flutter analyze`, and `flutter test`. Configure `AHEAD_API_BASE_URL` with a Dart define; use the actual Flutter Web origin in backend `CORS_ALLOWED_ORIGINS` for cross-origin development. For the Android Emulator, the backend host is commonly addressed as `10.0.2.2`; this is a local-development address, not a deployment URL.

The Web token is stored only in memory; reload requires sign-in. Android secure persistence is not implemented yet. Flutter Web and Flutter mobile will use the same REST API. Production can use a same-origin reverse proxy or separate origins; no proxy or production URL is configured by this repository.
