# Ahead — Implementation Status

## Snapshot

The latest completed backend-hardening commit is `055e9a6` (`fix: complete pre-flutter backend hardening`), following Slice 6 (`8a980a2`). The Flutter foundation and task lifecycle/progress increment are currently uncommitted. The pre-existing final-newline-only change in `backend/tests/test_auth.py` is preserved and excluded from this milestone.

## Implemented in committed backend

- FastAPI app, health/root endpoints, configuration, SQLAlchemy database session and Alembic migrations.
- Registration, login, current-user endpoint, password hashing, JWT bearer authentication and user-scoped records.
- User, profile and preferences; CRUD for tasks, events, reminders, context, goals and resources; user availability windows.
- Initial context associations between tasks/events/reminders and context items, plus goal/resource contextual links and goal-task links. These are a foundation, not the complete cross-domain context/action system in the original vision.
- Context intelligence for tasks/events/reminders and deterministic goal intelligence.
- Deterministic recommendations and daily planning overview.
- Task dependencies with self/duplicate/cycle validation; timezone-aware free availability; deterministic task scheduling and conflict-free allocation.
- Shared timezone-aware day-boundary handling and consistent datetime contracts.
- Secure JWT environment configuration: non-development secrets must be non-placeholder values of at least 32 bytes, HS256 is the supported algorithm, and token lifetime must be positive.
- Datetime request validation and UTC response serialization, including SQLite-backed response values.
- Configurable explicit CORS origin allowlist, validation, and outer ASGI middleware handling (Slice 4, committed in `a1cfac0`).

## Slice 5 authorization audit — committed

- All registered user-data routes and existing ownership/relationship checks were audited. No route-level ownership bypass was found, so production route code was unchanged.
- Regression coverage confirms request-supplied `user_id` values cannot change ownership during creates or updates. Existing tests cover cross-user direct access, CRUD, relationships, task dependencies, availability, profiles/preferences, and authentication failures. Slice 5 is committed in `a782948`.
- Link-table ownership is enforced at the API boundary; see the limitation below regarding direct database writes.

## Slice 6 reliability and quality hardening — committed

- Unexpected server failures retain the existing generic plain-text 500 response and are logged with route, method, exception type and source locations, without exception text or request data.
- Goal intelligence, daily planning and recommendation service `ValueError` failures retain their existing status and JSON `detail` envelope but return a generic message instead of exposing exception text.
- A single cross-endpoint error envelope was not introduced: doing so would change existing response bodies/content types and needs a separately versioned API contract decision.
- Application startup/shutdown logging and concise API/OpenAPI description were added. OpenAPI bearer-auth representation and public registration behavior have regression coverage.
- Static query review found no confirmed N+1 query or missing ownership filter. Existing services batch related-record lookups; user-owned list endpoints return all rows for that user and do not currently paginate. Query-plan/index decisions remain unverified without PostgreSQL measurements.
- Transaction semantics were reviewed. Request-scoped sessions are always closed, failed writes have explicit rollback paths in sensitive multi-step operations, and Event PATCH rollback is already covered. No broader transaction abstraction was justified.
- The five committed baseline migrations end at `b83e91d4c6a2`; the current working tree adds `d7f6b8c102aa`. All six are now applied to `ahead_test`; see PostgreSQL verification below. Query-plan verification was not performed.

## Milestone status

| Milestone area | Current status |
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
| API error privacy, logging and OpenAPI checks | Implemented and committed in `8a980a2` |
| JWT key strength, algorithm and token lifetime validation | Implemented with focused configuration tests |
| UTC datetime response contract | Implemented with schema and API regression tests |
| Planner canonical `task_results` response contract | Implemented and asserted by endpoint regression tests |
| Backend regression verification | See current verified result below; tests use isolated SQLite |
| Flutter setup and client foundation | Initial scaffold, API client, in-memory auth, task/event models and architecture docs implemented in the current working tree; Flutter analysis/tests and Web build passed |
| Task lifecycle and progress intelligence | Implemented in the current working tree: user-owned categories, original/current deadlines, timestamped status/reschedule events, soft deletion, scoped analytics endpoint and real-data Flutter task UI |
| Planning client workflow | Weekly planning view implemented in the current review copy; a dedicated daily-plan screen and full daily task workflow remain incomplete |
| LLM, notifications and external integrations | Planned; no integration committed |

## API modules

Mounted routers: `health`, `auth`, `availability`, `tasks`, `events`, `goals`, `reminders`, `resources`, `context`, `context_links`, `intelligence`, `planning`, `profile`, `preferences` and `recommendations`. Route prefixes overlap under `/intelligence` by design. Inspect route files or generated OpenAPI from the running app for exact operations and status codes.

## Models, schemas and services

Model modules: `user`, `user_profile`, `user_preferences`, `task`, `event`, `reminder`, `context`, `context_links`, `goal`, `resource`, `resource_goal_links`, `task_dependency`, `user_availability`. Corresponding API schemas live in `app/schemas/`; service modules include `availability`, `free_availability`, `task_dependencies`, `task_scheduling`, `task_allocation`, `context_intelligence`, `goal_intelligence`, `recommendations`, `planning` and `daily_planning`.

## Existing verification assets and latest run

Test files include `test_auth.py`, `test_authorization.py`, `test_api_contract.py`, `test_events.py`, `test_cors.py`, `test_configuration.py`, `test_daily_planning.py`, `test_free_availability.py`, `test_goal_intelligence.py`, `test_planning.py`, `test_recommendations.py`, `test_resources_goals.py`, `test_task_allocation.py`, `test_task_dependency_availability.py`, `test_task_scheduling.py`, `test_task_lifecycle.py`, `test_task_lifecycle_migration.py`, the opt-in `test_task_lifecycle_postgres.py`, `test_temporal_contracts.py`, `test_time.py` and `test_user_profile_preferences.py`.

On 2026-12-09, from `backend/`, `.venv/Scripts/python.exe -m pytest -q` passed 266 tests with two dependency deprecation warnings. On 2026-12-10, the focused configuration, datetime, event, daily-planning, CORS, auth and authorization group passed 106 tests, and the full backend suite passed 280 tests. Both runs reported the same two dependency deprecation warnings. Backend test fixtures use isolated SQLite, not PostgreSQL.

On 2026-12-12, from `backend/`, `.venv/Scripts/python.exe -m pytest tests/test_task_lifecycle.py tests/test_task_lifecycle_migration.py -q` passed 14 tests. The full `.venv/Scripts/python.exe -m pytest -q` run passed 294 tests, with 1 opt-in PostgreSQL integration test skipped and two dependency deprecation warnings. The PostgreSQL lifecycle integration test was then run separately against `ahead_test` and passed (1 test, same two dependency warnings).

On 2026-12-12, from `frontend/`, Flutter 3.50.2 / Dart 3.14.2 ran format verification with no changes, `flutter analyze` with no issues, and `flutter test` with 20 tests passing. `flutter build web --dart-define=AHEAD_API_BASE_URL=https://api.example.invalid` completed successfully; that placeholder was compile-time configuration only and no API request was made. Flutter widget/repository tests use a mock HTTP transport; no live browser-to-backend session was exercised. The Android target was not built or run in this milestone.

The current uncommitted task-management work adds migration `d7f6b8c102aa`, category/history/analytics APIs and a Flutter task progress view. The migration passed isolated SQLite tests and was applied to `ahead_test` after verifying the target identity and prior revision `b83e91d4c6a2`; read-only inspection confirmed the new revision, tables, columns, owner constraint and indexes. The PostgreSQL lifecycle integration test passed. Legacy original deadlines and completion timestamps are left unknown rather than inferred. No claim is made for PostgreSQL verification of unrelated domain or planning routes.

PostgreSQL verification on 2026-12-10: the five migrations then present were successfully applied to `ahead_test` through revision `b83e91d4c6a2`; a catalog inspection found `alembic_version` plus 17 application tables. The application's `SessionLocal` connected to `ahead_test`. A process-scoped FastAPI run verified registration, persistence, login and authenticated `/auth/me` with a temporary smoke account. This historical check did not verify domain endpoints or production deployment; the task lifecycle API received a separate targeted PostgreSQL integration test on 2026-12-12.

## Not implemented / planned

- Daily planning client workflow and feature screens. Flutter remains an original MVP requirement; the initial foundation is in the current working tree.
- Structured AI input: an original MVP requirement with no current implementation. No model/API integration is complete; current planning and recommendations are deterministic. Its workflow and implementation sequencing require product-owner confirmation, but the capability remains mandatory before MVP release.
- Idempotent task creation is not implemented. Existing pre-migration completed tasks have no known completion timestamp, and lifecycle history begins after migration; historical charts do not fabricate those dates. See `docs/FRONTEND_ARCHITECTURE.md`.
- Notification delivery/scheduling, external calendar/storage/productivity integrations, voice, document ingestion and behavioral analytics.
- Production deployment/hosting configuration is not established by the checked-in repository.

## Limitations and review points

- No deployed production environment or runtime verification was established during this handover.
- Event PATCH interval validation/rollback and dedicated event tests are committed in `91133e4` and passed the recorded verification.
- PostgreSQL migrations and an authentication/user persistence smoke flow were verified on `ahead_test` on 2026-12-10. Do not repeat those operations as part of routine tests. Other feature routes are covered by SQLite tests and have not all been exercised against PostgreSQL.
- Use an explicit process-scoped database URL for isolated work and confirm its target before any database operation.
- CORS origin validation, allowed/denied preflights, request headers, credentials policy and unhandled HTTP 500 behavior are covered by local tests, but deployed frontend origins and a production reverse proxy have not been configured or verified.
- Cross-owner restrictions for context, goal and resource link tables are enforced by API routes and scoped reads. Those association tables do not have composite database constraints tying both records to the same owner; direct database writes can bypass the API checks and are outside the supported application path.
- The environment-specific `.env` exists locally and is ignored by Git; documentation records variable names only.
- The README now links to the handover; its product summary should continue to distinguish original MVP requirements from current implementation status.
### Routine foundation (prepared, migration not executed)

The implementation contains a user-owned routine model, validated CRUD API, assistant pending-routine confirmation handling, recurrence rules, persisted occurrence generation, and a Flutter routine management surface. Routines remain separate from tasks and events; confirmed routine drafts are returned as `pending_routines` until explicitly confirmed. Routine occurrence generation, lifecycle handling, and scheduling integration are implemented and covered by the current backend tests. Migration `f2a4c6d8e901_add_routines.py` and its successor must be verified in the target database before deploying these endpoints.


### Routine scheduling and daily/weekly planning integration (implemented and pushed)

- Routine recurrence projection and persisted occurrence handling are connected to the daily planning overview. The response now includes projected/persisted routine occurrences, event/routine and routine/routine overlap conflicts, deadline-risk conflicts, and non-mutating reschedule proposals. The Flutter planning view requires explicit confirmation before applying supported task-deadline or persisted routine-occurrence changes.
- `GET /planning/week` returns a seven-day schedule. It combines each day's remaining free intervals and allocates eligible tasks once across the complete week, avoiding duplicate assignment of the same task on multiple days. Elapsed days are not used as future task slots, and today's intervals are clipped at the generation instant.
- Rescheduling proposal matching includes the occurrence's local date, so projected occurrences of the same routine on different dates cannot be confused. Routine-overlap proposals target the later-starting occurrence deterministically.
- Editing a routine's recurrence, schedule, date bounds, timezone, or active state invalidates future persisted occurrences still in `scheduled` status. Past and non-scheduled occurrence history is retained; the client regenerates the upcoming range after edits.
- The Flutter routine screen now exposes recurrence/date-bound editing, uses the authenticated account timezone, can generate a 14-day occurrence window, and can mark individual occurrences completed or skipped. A weekly planning tab displays daily schedules, conflicts, unscheduled tasks and read-only proposals.
- No new database migration was added in this implementation slice. The existing routine migrations `f2a4c6d8e901` and `a3b5c7d9e012` must be present in the target deployment database before deploying the routine endpoints.
- Verification: full backend suite passed **339 tests**, with **1 opt-in PostgreSQL test skipped**. Flutter analysis reported no issues, all **30 Flutter tests passed**, and the Flutter Web production build completed successfully. Tests use isolated SQLite; no production database operations were performed during this verification.
