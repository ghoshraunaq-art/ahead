# Ahead — Environment and Setup Guide

## Verified repository setup

This is a Windows development workspace. The repository contains `backend/.venv`, local `backend/.env` and PostgreSQL/psycopg configuration. The exact installed Python version, PostgreSQL server version, local service state and GitHub authentication method were not verified for this handover. Do not infer them from the presence of these files.

## Prerequisites

- Git for Windows.
- A supported Python 3 version compatible with the pinned backend dependencies.
- PostgreSQL running locally or a reachable PostgreSQL database.
- Flutter/Dart for the original MVP client requirement; its implementation order is pending confirmation.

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

`DATABASE_URL` is required. `APP_ENV` supports `development`, `test`, `staging` and `production`. A non-development environment must use a non-default JWT secret. Keep actual credentials out of logs and docs.

`CORS_ALLOWED_ORIGINS` is an optional comma-separated list of HTTP/HTTPS origins in development and test; leaving it unset keeps browser calls same-origin-only. Set it to the actual Flutter Web origin(s) when the client is hosted separately. Staging and production require at least one explicit valid origin. Values must be origins only (scheme and ASCII host, with an optional port); internationalized domains must be entered as explicit punycode. Paths, query strings, fragments, wildcards and invalid ports are rejected. Do not put invented or placeholder production domains into deployment configuration. CORS is applied around the outer ASGI app, including unhandled HTTP 500 responses.

Apply migrations with `alembic upgrade head`, then start the local API with `uvicorn app.main:app --reload`. The working directory is `backend/` so `.env` and `alembic.ini` resolve as configured. Check `/health`, `/docs` and `/openapi.json` locally.

## Tests

From `backend/`, after activating `.venv`, run `python -m pytest`. For a focused file, use `python -m pytest tests/test_time.py`. If PowerShell activation is restricted, call `.venv/Scripts/python.exe -m pytest` directly from `backend/`. The current pytest config sets `pythonpath = .` and `testpaths = tests`. Tests may configure isolated databases; inspect fixtures and environment before running them.

## GitHub workflow

The current branch is `main` tracking `origin/main`. Inspect `git status` and `git diff` before any branch, commit or push action. Never commit `.env`; `.gitignore` excludes it. No GitHub repository URL or remote authentication method was established in these documents; inspect `git remote -v` when needed.

## Flutter

No Flutter project is present yet. Flutter Web and Flutter mobile will use the same REST API. For production, the product supports either a same-origin reverse proxy or separate origins; no proxy is configured by this repository. Install Flutter and platform prerequisites according to the official setup for the target platform when the frontend milestone begins, then record the verified SDK versions and run configuration here.
