# Ahead

**Stay ahead of life.**

Ahead is a personal context and action intelligence platform. Its current backend provides authenticated, user-scoped APIs and deterministic context, recommendation and planning capabilities. It is built as a Python/FastAPI modular monolith with SQLAlchemy, Alembic and PostgreSQL configuration.

The original MVP includes a FastAPI backend, PostgreSQL persistence, a Flutter frontend and structured AI input. Flutter and structured AI input remain required and are not yet implemented; Flutter is the next major milestone. Current planning and recommendations are deterministic. Notifications and external integrations are longer-term possibilities.

The five Alembic revisions have been applied successfully to the dedicated `ahead_test` database. A PostgreSQL application smoke test also verified registration, persistence, login and authenticated `/auth/me` on 2026-12-10. The complete backend suite uses isolated SQLite fixtures; PostgreSQL behavior for the remaining domain and planning routes has not been claimed. See the [setup guide](docs/07_ENVIRONMENT_AND_SETUP_GUIDE.md) for migration safety and existing-schema adoption.

## Project handover

Start with [Codex Start Here](docs/08_CODEX_START_HERE.md). The full handover is in [`docs/`](docs/):

1. [Project Master Specification](docs/01_PROJECT_MASTER_SPECIFICATION.md)
2. [Architecture and Tech Stack](docs/02_ARCHITECTURE_AND_TECH_STACK.md)
3. [Implementation Status](docs/03_IMPLEMENTATION_STATUS.md)
4. [Development History](docs/04_DEVELOPMENT_HISTORY.md)
5. [Codex Development Guidelines](docs/05_CODEX_DEVELOPMENT_GUIDELINES.md)
6. [Roadmap and Next Milestones](docs/06_ROADMAP_AND_NEXT_MILESTONES.md)
7. [Environment and Setup Guide](docs/07_ENVIRONMENT_AND_SETUP_GUIDE.md)
8. [Codex Start Here](docs/08_CODEX_START_HERE.md)

## Backend quick start

See [Environment and Setup Guide](docs/07_ENVIRONMENT_AND_SETUP_GUIDE.md) for prerequisites, environment variables, migrations and test commands. Never commit `.env` or secrets.
