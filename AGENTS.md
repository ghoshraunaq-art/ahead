# AHEAD — Agent Instructions & Project Handover

> Permanent engineering instructions for autonomous coding agents (Antigravity, Codex, Copilot, OpenCode, and others) working in this repository.

## 1. Product Mission

**Ahead** (*Stay ahead of life.*) is a chat-first AI personal assistant and intelligent scheduling platform.
Users describe responsibilities, deadlines, goals, events, recurring routines, and availability naturally through conversation.

Core architectural invariants:
- **Not a generic CRUD task manager:** Domain features must connect personal context, schedules, and proactive assistance.
- **Strict AI persistence boundary:** AI / LLM providers may extract, classify, reason, and propose structured actions, but **must never write arbitrary database records directly**. All persistence must pass through validated Pydantic schemas, deterministic application services, and explicit user confirmation.
- **User data isolation:** Every user-owned query, write, and cross-resource association must be scoped to the authenticated `current_user.id`. Cross-user and missing resource IDs must return the same not-found response (`404`).

## 2. Verified Repository Structure

```text
ahead/
  backend/
    app/
      api/
        dependencies.py       # get_current_user (JWT bearer auth)
        errors.py             # Generic 500 handler (no secret/trace leakage)
        routes/               # FastAPI routers (no global version prefix)
      core/
        config.py             # Pydantic Settings (loads .env when cwd=backend)
        security.py           # Argon2 password hashing (pwdlib) & HS256 JWT (PyJWT)
        time.py               # UTC normalization & DST-safe local day bounds
      db/
        base.py               # SQLAlchemy declarative Base
        dependencies.py       # get_db request-scoped session
        session.py            # Engine & SessionLocal
      models/                 # SQLAlchemy 2.0 mapped models (imported in __init__.py)
      schemas/                # Pydantic v2 contracts (UTCResponseDateTime for instants)
      services/               # Deterministic business logic, scheduling, planning, AI
    migrations/
      env.py                  # Alembic config importing app.models & settings.database_url
      versions/               # Linear Alembic migration history
    tests/                    # Pytest suite (isolated SQLite by default; opt-in Postgres test)
    .venv/                    # Python 3.12 virtual environment (gitignored)
    .env                      # Local secrets & DATABASE_URL (gitignored; NEVER modify/commit)
  frontend/
    lib/
      app/                    # AppConfig, AheadApp auth gate, Material 3 theme
      core/                   # ApiClient, ApiException, IANA timezone helpers, shared widgets
      features/               # Feature modules: auth, shell, tasks, events, assistant, routines
    test/                     # Flutter unit & widget tests (mock HTTP transport)
  docs/                       # Master spec, architecture, status, decisions, guidelines, setup
```

## 3. Technology Stack

- **Backend:** Python 3.12 (`backend/.venv`), FastAPI, SQLAlchemy 2.0, Pydantic v2, Alembic, psycopg 3, PyJWT, pwdlib (Argon2).
- **Database:** PostgreSQL (`ahead` for local dev, `ahead_test` for opt-in integration tests). Unit/API tests run against isolated in-memory SQLite.
- **Frontend:** Flutter / Dart (Flutter Web first, Android planned). Uses `ChangeNotifier`, `http`, `material_ui`, and `timezone` (IANA). Web session token is stored in memory only (`MemorySessionStore`).

## 4. Mandatory Safety & Database Rules

1. **Never modify or print secrets:** Never inspect/print/modify `backend/.env`, `DATABASE_URL`, `JWT_SECRET_KEY`, API keys, or credentials.
2. **Protected databases:**
   - **Never** connect to, migrate, or write to the `ahead` database.
   - **Never** execute migrations or database writes against `ahead_test` without explicit user authorization.
   - Always inspect Alembic scripts and test schema/migrations against isolated SQLite unless authorized for `ahead_test`.
3. **Never commit sensitive or generated files:** Never stage/commit `.env`, database files, `.venv/`, `build/`, `build-web-verify/`, `.dart_tool/`, `.pytest_cache/`, or temporary caches.
4. **Preserve uncommitted work:** Never run `git reset --hard`, `git clean`, or discard existing modifications without explicit instruction.
5. **No mandatory paid services:** AI, scheduling, reminders, and document intake must support local/free/deterministic operation without requiring paid cloud APIs.

## 5. Engineering Conventions

- **Layering:** Keep HTTP concerns in `app/api/routes/`, contracts in `app/schemas/`, ORM tables in `app/models/`, and business rules in `app/services/`.
- **Temporal contracts:**
  - Request datetimes must include timezone info and normalize to UTC (`normalize_aware_datetime`).
  - Response instants persisted in DB must use `UTCResponseDateTime` (`app/schemas/types.py`) so SQLite naive UTC values serialize as aware UTC ISO-8601 strings (`Z` / `+00:00`).
  - Always handle DST transitions (ambiguous `fold=0/1` and nonexistent local wall-clock times) explicitly using `zoneinfo.ZoneInfo` and `app/core/time.py` helpers.
- **Migrations:** Never edit an already-applied migration revision; always create a new Alembic revision chained cleanly off the current head. Register every new SQLAlchemy model in `app/models/__init__.py`.
- **Error privacy:** Do not expose raw exception messages or stack traces in HTTP 500 responses or service `ValueError` handlers.

## 6. Validation Commands

### Backend (run from `backend/`)
```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m pytest -q
```
Note: `test_task_lifecycle_postgres.py` skips unless `AHEAD_TEST_DATABASE_URL` and `DATABASE_URL` both target `ahead_test` (do not set without explicit user authorization).

### Frontend (run from `frontend/`)
```powershell
Set-Location frontend
flutter analyze
flutter test
flutter build web --dart-define=AHEAD_API_BASE_URL=http://localhost:8000
```
**Windows Sandbox Note:** `C:\src\flutter\bin\internal\shared.bat` acquires an exclusive lockfile (`C:\src\flutter\bin\cache\flutter.bat.lock`) and `dart analyze` writes analytics state under `%APPDATA%`. Inside a read-only filesystem sandbox, `flutter` will loop silently waiting for the lockfile. Run Flutter CLI commands with host/unsandboxed filesystem access when needed rather than killing or deleting SDK caches.

## 7. GitHub Checkpoint Policy

- Branch: `main` tracking `origin/main`.
- After each substantial, coherent, and validated milestone:
  1. Check `git status` and review `git diff`.
  2. Stage only intended files (explicit paths; never `git add -A` blindly).
  3. Run backend and/or frontend tests covering the milestone.
  4. Commit with a conventional commit message (`feat:`, `fix:`, `docs:`, `test:`).
  5. Push to `origin/main` (never force-push or rewrite history) and verify `HEAD` matches `origin/main`.
