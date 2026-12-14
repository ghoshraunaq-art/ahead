# Ahead — Architecture and Tech Stack

## Current architecture

The committed backend is a Python modular monolith: FastAPI routes call application services and SQLAlchemy models, with Pydantic schemas at the API boundary and PostgreSQL configured through `DATABASE_URL`. Alembic tracks schema changes. FastAPI is assembled in `backend/app/main.py`; there is no microservice or message-queue architecture.

## Module responsibilities

- `app/api/routes`: HTTP endpoints and request/response orchestration.
- `app/api/dependencies.py`: authenticated-user dependency.
- `app/schemas`: Pydantic request and response contracts.
- `app/models`: SQLAlchemy entities and association tables.
- `app/services`: context intelligence, goal intelligence, recommendations, availability, task dependencies, scheduling, allocation and daily-planning orchestration.
- `app/core`: settings, password/JWT security and time helpers.
- `app/db`: SQLAlchemy base, engine/session and dependency wiring.
- `migrations/versions`: Alembic schema history.

## Data model

The committed model set includes User, UserProfile, UserPreferences, Task, Event, Reminder, ContextItem, Goal, Resource, UserAvailabilityWindow and TaskDependency, plus association models TaskContext, EventContext, ReminderContext, ResourceContext, GoalContext and GoalTask. The current uncommitted working tree adds TaskCategory and TaskLifecycleEvent, completion/cancellation timestamps, original deadline and soft deletion fields. User-owned records and categories are scoped to the authenticated owner. Migration `d7f6b8c102aa` passed isolated SQLite migration tests and was applied to `ahead_test`; it is not yet committed.

For legacy tasks, the historical original deadline is unknown because earlier reschedules were not recorded. The lifecycle migration leaves `original_due_at` null for those rows; the first lifecycle-aware reschedule records the prior current deadline as the earliest known value. New tasks record their initial deadline when created.

## API architecture

Routes are mounted without a global version prefix. Main resource prefixes are `/auth`, `/tasks`, `/events`, `/goals`, `/reminders`, `/resources`, `/context`, `/availability`, `/profile` and `/preferences`; planning and intelligence endpoints use `/planning` and `/intelligence`. `GET /health` and `/` are also mounted. The exact route decorators are in `backend/app/api/routes/` and should be checked before relying on this summary.

The working tree adds authenticated `GET/POST /tasks/categories`, `PATCH/DELETE /tasks/categories/{category_id}`, `POST /tasks/{task_id}/reschedule`, `GET /tasks/{task_id}/history` and `GET /tasks/analytics`. Categories are unique per owner after trimmed case-fold normalization. Category deletion is rejected while tasks still reference it. Rescheduling records prior/new instants and a reason; status transitions record a timestamped history event. `DELETE /tasks/{task_id}` now soft-deletes and retains task/history rows; tasks with dependencies must have those links removed first. Analytics dates are interpreted in the authenticated user's IANA timezone; custom ranges are limited to 366 days.

The completion percentage is `current completed / (non-deleted tasks excluding cancelled)`, with zero when the denominator is zero. Current status counts exclude soft-deleted tasks; total-created and deleted counts retain them. Historical completion/reschedule buckets use recorded lifecycle events. Existing completed tasks have unknown historical completion times, so no completion date is fabricated and they do not appear in historical completion buckets unless they transition to completed after lifecycle tracking is deployed.

FastAPI generates the OpenAPI document and interactive docs from route schemas and dependencies. Protected routes appear with HTTP bearer JWT authentication; registration and health remain public. Validation and handled API errors retain FastAPI's JSON `detail` envelope. Unexpected unhandled failures use a generic plain-text 500 response so exception details are not exposed.

## Flutter Web and CORS

Flutter Web and Flutter mobile use the same FastAPI REST backend. Frontend and backend remain independently developable. Production can route both through a same-origin reverse proxy or serve them from separate origins; no reverse proxy is part of the current implementation. Separate-origin browser access is controlled by the explicit `CORS_ALLOWED_ORIGINS` setting. Development and test may leave it empty for same-origin use; staging and production require a valid explicit origin list. Configured hostnames must be ASCII; internationalized domains must use their explicit punycode form. Wildcards and credentialed CORS are disabled. CORS wraps the outer ASGI application so allowed origins also receive CORS headers on unhandled server errors. The middleware allows the registered API methods (`GET`, `POST`, `PATCH`, `DELETE`) and the required `Authorization` and `Content-Type` headers. No real deployment domains or frontend ports are specified in the repository.

## Authentication and security

Authentication uses password hashing via `pwdlib`/Argon2 and signed JWT access tokens via PyJWT. `get_current_user` verifies the bearer token, resolves its subject to an existing user, and supplies that user to protected routes. User-owned creates assign ownership from this dependency; reads, updates and deletes scope queries by its ID rather than a request-supplied owner ID. Relationship endpoints verify that both the parent and related records belong to that user, and relationship reads filter returned records by owner. Cross-user and missing resource IDs return the same not-found response. Profile and preference schemas reject extra owner fields; other create/update schemas do not use caller-supplied `user_id` values. Settings are loaded by Pydantic Settings from environment and `.env`. `DATABASE_URL` is required. Outside development, `JWT_SECRET_KEY` must be a non-placeholder value of at least 32 bytes; HS256 is the supported algorithm and token lifetime must be positive. Never commit `.env` or copy secret values into documentation.

## Time and scheduling

User timezone is stored on the user and validated through `ZoneInfo` in relevant code. Aware instants are normalized to UTC by shared helpers; local planning dates are converted into timezone-aware UTC day bounds that handle ambiguous and nonexistent midnights. Response schemas serialize persisted instants as aware UTC values, interpreting naive SQLite-loaded values as UTC because Ahead writes normalized UTC instants. The daily overview combines context, availability and deterministic task planning. Inspect `core/time.py`, availability and planning services before changing temporal contracts.

## PostgreSQL verification

The six Alembic revisions were applied to the dedicated `ahead_test` database through `d7f6b8c102aa`. PostgreSQL application verification covered SQLAlchemy `SessionLocal`, registration/persistence, login and authenticated `/auth/me`. The new task lifecycle PostgreSQL integration test verified category/task/history/analytics operations and transaction rollback on 2026-12-12. Other domain and planning routes remain covered by SQLite tests and are not claimed as PostgreSQL-verified. The API engine is constructed from settings at import; startup and `/health` do not establish a database connection.

## AI boundary

There is no LLM provider integration, prompt pipeline or model output validation layer in the committed implementation. Current recommendation, context-intelligence and planning behavior is deterministic application logic. If AI is added, it must not write directly to the database or bypass schema validation, business rules and user confirmation where needed.

## Flutter

Flutter is an original MVP requirement. `frontend/` now contains a Web/Android scaffold, configurable cross-platform API client, in-memory bearer session, sign-in/authenticated shell, and an authenticated task-management/progress screen using real APIs. It does not yet implement the daily planning workflow or other feature screens. Both Flutter Web and mobile must use the API and must not access the database directly. Structured AI input remains a required MVP capability and a pre-release gate; its workflow and validation/confirmation acceptance criteria remain to be specified. The supported deployment options and client milestones are tracked in [Roadmap](06_ROADMAP_AND_NEXT_MILESTONES.md) and [Frontend Architecture](FRONTEND_ARCHITECTURE.md).

## Dependencies

The backend pins production dependencies in `backend/requirements.txt`; development requirements include pytest. The committed stack includes FastAPI, SQLAlchemy 2, Pydantic 2, Alembic, psycopg 3, PyJWT and pwdlib. Confirm exact versions in those files before environment upgrades.
