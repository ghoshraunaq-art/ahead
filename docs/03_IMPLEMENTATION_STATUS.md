# Ahead — Implementation Status

## Snapshot

Committed baseline: `main` at `a782948` (`test: verify cross-user authorization isolation`); Slice 5 is committed and pushed. The current working tree contains Slice 6 reliability, security and quality hardening changes. `backend/tests/test_auth.py` retains its pre-existing final-newline-only modification and is excluded from Slice 6.

## Implemented in committed backend

- FastAPI app, health/root endpoints, configuration, SQLAlchemy database session and Alembic migrations.
- Registration, login, current-user endpoint, password hashing, JWT bearer authentication and user-scoped records.
- User, profile and preferences; CRUD for tasks, events, reminders, context, goals and resources; user availability windows.
- Initial context associations between tasks/events/reminders and context items, plus goal/resource contextual links and goal-task links. These are a foundation, not the complete cross-domain context/action system in the original vision.
- Context intelligence for tasks/events/reminders and deterministic goal intelligence.
- Deterministic recommendations and daily planning overview.
- Task dependencies with self/duplicate/cycle validation; timezone-aware free availability; deterministic task scheduling and conflict-free allocation.
- Shared timezone-aware day-boundary handling and consistent datetime contracts.
- Secure JWT environment configuration outside development.
- Configurable explicit CORS origin allowlist, validation, and outer ASGI middleware handling (Slice 4, committed in `a1cfac0`).

## Slice 5 authorization audit — committed

- All registered user-data routes and existing ownership/relationship checks were audited. No route-level ownership bypass was found, so production route code was unchanged.
- Regression coverage confirms request-supplied `user_id` values cannot change ownership during creates or updates. Existing tests cover cross-user direct access, CRUD, relationships, task dependencies, availability, profiles/preferences, and authentication failures. Slice 5 is committed in `a782948`.
- Link-table ownership is enforced at the API boundary; see the limitation below regarding direct database writes.

## Slice 6 reliability and quality hardening in the current working tree

- Unexpected server failures retain the existing generic plain-text 500 response and are logged with route, method, exception type and source locations, without exception text or request data.
- Goal intelligence, daily planning and recommendation service `ValueError` failures retain their existing status and JSON `detail` envelope but return a generic message instead of exposing exception text.
- A single cross-endpoint error envelope was not introduced: doing so would change existing response bodies/content types and needs a separately versioned API contract decision.
- Application startup/shutdown logging and concise API/OpenAPI description were added. OpenAPI bearer-auth representation and public registration behavior have regression coverage.
- Static query review found no confirmed N+1 query or missing ownership filter. Existing services batch related-record lookups; user-owned list endpoints return all rows for that user and do not currently paginate. Query-plan/index decisions remain unverified without PostgreSQL measurements.
- Transaction semantics were reviewed. Request-scoped sessions are always closed, failed writes have explicit rollback paths in sensitive multi-step operations, and Event PATCH rollback is already covered. No broader transaction abstraction was justified.
- The five committed migrations form a single static chain ending at `b83e91d4c6a2`. No PostgreSQL migration or query-plan verification was performed; the separately created `ahead_test` database remains unused.

## Milestone status

| Milestone area | Status in current working tree |
| --- | --- |
| Repository, FastAPI and configuration | Implemented |
| SQLAlchemy persistence and Alembic migrations | Implemented |
| User authentication and isolation | Implemented |
| Core tasks/events/reminders/context APIs | Implemented |
| Goals, resources, profile, preferences and availability | Implemented |
| Deterministic context/goal intelligence and recommendations | Implemented |
| Dependencies, free-time calculation, scheduling and allocation | Implemented |
| Daily planning orchestration and timezone contracts | Implemented |
| Event PATCH correctness | Implemented, dedicated tests pass, committed in `91133e4` |
| API CORS configuration | Implemented and committed in `a1cfac0`; focused and full-suite tests pass |
| Authorization and user isolation audit | Audited and committed in `a782948` |
| API error privacy, logging and OpenAPI checks | Implemented and covered by focused Slice 6 tests in the current working tree |
| Backend regression verification | Full Python test suite passes in repository virtual environment |
| Flutter setup and client foundation | Not started in tracked files |
| End-to-end daily planning client workflow | Planned |
| LLM, notifications and external integrations | Planned; no integration committed |

## API modules

Mounted routers: `health`, `auth`, `availability`, `tasks`, `events`, `goals`, `reminders`, `resources`, `context`, `context_links`, `intelligence`, `planning`, `profile`, `preferences` and `recommendations`. Route prefixes overlap under `/intelligence` by design. Inspect route files or generated OpenAPI from the running app for exact operations and status codes.

## Models, schemas and services

Model modules: `user`, `user_profile`, `user_preferences`, `task`, `event`, `reminder`, `context`, `context_links`, `goal`, `resource`, `resource_goal_links`, `task_dependency`, `user_availability`. Corresponding API schemas live in `app/schemas/`; service modules include `availability`, `free_availability`, `task_dependencies`, `task_scheduling`, `task_allocation`, `context_intelligence`, `goal_intelligence`, `recommendations`, `planning` and `daily_planning`.

## Existing verification assets and latest run

Test files include `test_auth.py`, `test_authorization.py`, `test_api_contract.py`, `test_events.py`, `test_cors.py`, `test_configuration.py`, `test_daily_planning.py`, `test_free_availability.py`, `test_goal_intelligence.py`, `test_planning.py`, `test_recommendations.py`, `test_resources_goals.py`, `test_task_allocation.py`, `test_task_dependency_availability.py`, `test_task_scheduling.py`, `test_temporal_contracts.py`, `test_time.py` and `test_user_profile_preferences.py`.

On 2026-12-08, from `backend/`, `.venv/Scripts/python.exe` ran the focused Slice 5 group (107 passed), including `test_authorization.py` (1 passed), and the full backend suite (260 passed). Both runs reported two dependency deprecation warnings. On 2026-12-09, from `backend/`, `.venv/Scripts/python.exe -m pytest tests/test_api_contract.py tests/test_configuration.py tests/test_cors.py tests/test_daily_planning.py tests/test_goal_intelligence.py tests/test_recommendations.py tests/test_events.py tests/test_auth.py tests/test_authorization.py -q` passed 114 tests; `.venv/Scripts/python.exe -m pytest -q` passed 266 tests. Both Slice 6 runs reported the same two dependency deprecation warnings. API tests use isolated SQLite fixtures; PostgreSQL and production have not been verified.

## Not implemented / planned

- Flutter client and end-to-end user workflow. Flutter remains an original MVP requirement; its later sequencing has no confirmed rationale and is pending product confirmation.
- Structured AI input: an original MVP requirement with no current implementation. No model/API integration is complete; current planning and recommendations are deterministic. Deferring this requirement is pending product confirmation.
- Notification delivery/scheduling, external calendar/storage/productivity integrations, voice, document ingestion and behavioral analytics.
- Production deployment/hosting configuration is not established by the checked-in repository.

## Limitations and review points

- No deployed production environment or runtime verification was established during this handover.
- Event PATCH interval validation/rollback and dedicated event tests are committed in `91133e4` and passed the recorded verification.
- No PostgreSQL or production verification was performed.
- The `ahead_test` database was created separately but has not been used for migration verification. Database and Alembic operations remain pending separate approval.
- CORS origin validation, allowed/denied preflights, request headers, credentials policy and unhandled HTTP 500 behavior are covered by local tests, but deployed frontend origins and a production reverse proxy have not been configured or verified.
- Cross-owner restrictions for context, goal and resource link tables are enforced by API routes and scoped reads. Those association tables do not have composite database constraints tying both records to the same owner; direct database writes can bypass the API checks and are outside the supported application path.
- The environment-specific `.env` exists locally and is ignored by Git; documentation records variable names only.
- The README now links to the handover; its product summary should continue to distinguish original MVP requirements from current implementation status.
