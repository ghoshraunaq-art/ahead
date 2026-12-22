# Ahead Flutter Architecture and Task Analytics Contract

## Scope and current state

The Flutter client is Web-first, with Android as the next target, and communicates only with the FastAPI REST API. The current working tree provides configurable API transport, in-memory bearer authentication, sign-in, an authenticated task-management screen, task categories, status filters, category progress, weekly/monthly activity, explicit deadline confirmation, and typed task/event repositories. The weekly planning view and expanded routine/occurrence management screens are implemented; registration UI and several other feature screens remain unimplemented. The backend adds task lifecycle APIs and migration `d7f6b8c102aa`; SQLite migration/API tests and a scoped PostgreSQL lifecycle integration test passed. Android secure storage and a live browser-to-local-backend smoke test remain unverified.

The client uses Flutter/Dart standard UI/state facilities and one cross-platform HTTP dependency. It does not require a paid API, cloud provider, or AI service.

Verified locally on 2026-12-12 with Flutter 3.50.2 and Dart 3.14.2: format verification found no changes, `flutter analyze` reported no issues, all 20 Flutter tests passed, and the Web target built successfully. Tests use a mock HTTP transport; no live browser-to-backend session was exercised. Android build/device behavior remains unverified.

## Folder boundaries

```text
lib/
  main.dart
  app/                 configuration, app assembly, routing gate, theme
  core/api/            HTTP transport and API error types
  core/time/           IANA account-timezone conversion
  core/widgets/        loading/error/empty and confirmation components
  features/
    auth/              auth repository, in-memory session, controller, sign-in UI
    shell/             authenticated navigation shell
    dashboard/         daily plan presentation (next workflow; not yet implemented)
    tasks/             task lifecycle, category/progress models, repository, controller and UI
    events/             event models/repository and future calendar presentation
    reminders/          reminder management and future delivery UI
    goals/              goal feature
    resources/          resource feature
    context/            personal-context and association UI
    planning/           daily plan/scheduling UI
    recommendations/    deterministic recommendation presentation
    availability/       user availability management
test/                  API, model/repository, auth, and widget tests
```

Feature directories are introduced with their first real slice rather than filled with empty placeholder code. Feature presentation should depend on that feature's repository/controller, not call `http.Client` directly. Shared API/configuration/error types belong under `core/`; avoid a generic application-wide domain framework.

## State and navigation

The client uses `ChangeNotifier` for authentication and task view state, plus Flutter's built-in widget/navigation capabilities. `AheadApp` is the auth gate: signed-out users see sign-in; authenticated users see the task management view. There is no external routing or state-management package. Add named/deep-link routing only when the daily workflow requires multiple destinations.

The Material 3 theme is centralized in `app/ahead_theme.dart`. Feature widgets should use theme tokens and responsive constraints rather than hard-coded desktop-only layouts.

## Configuration and API communication

`AppConfig` reads the non-secret `AHEAD_API_BASE_URL` Dart define. Its local default is `http://localhost:8000`; build/run configuration can override it. Android Emulator normally needs the host-reachable address (for example `http://10.0.2.2:8000`), while deployed APIs must use HTTPS. No production URL is configured.

`ApiClient` owns URL resolution, JSON encoding, `Accept`/`Content-Type`, bearer attachment, timeout conversion, and API error parsing. Its transport is injected for tests. It accepts the backend's existing variation: JSON `detail` strings, FastAPI validation `detail` lists, and generic plain-text server errors. It does not log request/response bodies or tokens. Repositories map the existing API payloads to typed feature models.

Protected API requests use `Authorization: Bearer <token>`. The backend's registered methods are `GET`, `POST`, `PATCH`, and `DELETE`. Cross-origin Flutter Web development must configure the actual Web origin in backend `CORS_ALLOWED_ORIGINS`; do not assume a dev server port. The backend currently returns 401 for an expired/invalid token; the client clears its in-memory session and shows sign-in again.

## Authentication/session lifecycle

The access token is held only in `MemorySessionStore`, never in Web `localStorage` or `sessionStorage`. Page reload therefore requires sign-in again. The backend currently provides no refresh or revocation endpoint. Logout clears local session state; it cannot invalidate a token already copied elsewhere.

Android persistence is not implemented. Before adding it, select an OS-backed secure-storage implementation and test its release behavior. Do not reuse browser storage assumptions on Android. Persistent Web login would require a separately reviewed backend/session design; do not quietly add Web Storage persistence.

## Current backend task contract and lifecycle rules

Task status remains `pending`, `in_progress`, `completed`, or `cancelled`; priority is `low`, `normal`, or `high`. The current working tree adds owner-scoped categories, `original_due_at`, `completed_at`, `cancelled_at`, `cancellation_reason`, `deleted_at`, and timestamped lifecycle events for status changes, rescheduling and removal. `GET /tasks/` returns non-deleted user tasks; `GET /tasks/?include_deleted=true` is available for authorized history inspection. Task deletion is soft so analytics and events remain associated. A task with dependencies must have those links removed before it can be soft-deleted.

Existing tasks have no recorded original deadline history; the new migration leaves `original_due_at` unset for them. When an existing task is first rescheduled, its prior deadline becomes the earliest known deadline. Newly created tasks record their initial deadline.

User categories are independent of priority and unique per owner using case-folded normalized names. `GET/POST /tasks/categories` and `PATCH/DELETE /tasks/categories/{id}` manage them. A referenced category cannot be deleted until its tasks are reassigned.

`POST /tasks/{id}/reschedule` provides an explicit reschedule operation; `PATCH /tasks/{id}` also records an event when its due date actually changes. Comparisons use actual instants, so a different UTC offset for the same instant does not create a false reschedule. The task retains its first known deadline; the history endpoint retains every later deadline change, status transition and reason. Changing a deadline requires user confirmation in the Flutter UI. Completed or cancelled tasks reject an actual deadline change. Overdue is derived at request time from current deadlines and active statuses; it is not stored as an irreversible status.

`GET /tasks/analytics` supports weekly/monthly buckets and an optional custom local-date range up to 366 days. The authenticated user's IANA timezone defines date boundaries and bucket labels. Current summary/category counts use non-deleted task state. The completion percentage denominator is non-deleted tasks excluding cancelled; deleted records are separately counted and remain in total-created. Historical completion and reschedule buckets are based on recorded events. Lifecycle history starts after the migration; existing completed records lack an actual completion date, so their history is unknown and the client does not fabricate it. Repeated-reschedule indicators require at least two recorded changes.

Idempotent task creation is not implemented; clients should not automatically retry a task-creation POST after an ambiguous network failure. PostgreSQL lifecycle verification covers the targeted task/category/history/analytics flow only; other domain routes have not all been exercised against PostgreSQL.

The current API list is not paginated; large histories need a separately scoped pagination contract. Task-category progress is based on the task's current category, not category-at-completion history.

## Other backend integration notes

- Registration returns a user but does not automatically sign them in; login is a separate request.
- `/auth/me` returns the user's IANA timezone. Daily planning accepts a local date (`YYYY-MM-DD`) in `plan_date`; it is not an instant to convert to UTC.
- Events permit a point event with `ends_at: null`; event/task/reminder instants are timezone-aware and returned as UTC.
- Profile/preferences have separate create and update operations; GET/PATCH may return 404 when no row exists.
- Creation success status is not uniform (some endpoints return 200, some 201). Deletes return a message object.
- API lists are not paginated. The first client workflow should stay small and this limit should be revisited before larger histories are surfaced.
- Structured AI input and its Pydantic/ambiguity/confirmation flow are not implemented. It remains a mandatory original MVP requirement and a release gate.

## Testing strategy

- Unit tests cover API URL/config validation, JSON and bearer headers, validation/network/server errors, timeout, and unauthorized-session clearing.
- Model/repository tests cover backend task/category/analytics fields, writable-only task payloads, nullable deadlines/point events, status serialization, malformed responses and UTC/IANA timestamp handling.
- Widget tests cover sign-in/logout and creating a task through the authenticated task screen with an injected test transport.
- Later Web integration tests should exercise browser CORS, actual configured origin, route refresh, responsive layouts, and auth expiry in Chrome/Edge.
- Later Android tests should cover API reachability, app lifecycle/session behavior, secure storage, and device/emulator notification behavior once those features exist.
- Backend tests remain a separate regression gate. The lifecycle migration and APIs pass isolated SQLite tests. Before release, run the opt-in PostgreSQL lifecycle route suite against `ahead_test` after the migration is approved and applied; existing backend tests primarily use SQLite.

## Extension principles

Keep AI, file storage, jobs, notifications, music, and hosting behind small provider-neutral boundaries when those features are approved. No provider is selected here. The core remains usable without paid inference. Persistent reminders will eventually need scheduling, retry/idempotency, delivery state, and device permission behavior; ordinary Web notifications must not be represented as guaranteed alarms. Local audio can remain independent from optional online music services.


## Routine and weekly planning client increment

The routine screen edits recurrence rules, weekdays, start/end dates and local wall-clock times using the authenticated account timezone. It supports rolling 14-day occurrence generation, persisted occurrence listing, and scheduled occurrence completion or skipping.

The Planning tab calls `GET /planning/week` and displays seven daily schedules, free-time totals, scheduled task time, conflicts, unscheduled tasks and read-only rescheduling suggestions. Suggestions remain non-mutating until the user explicitly confirms an apply action. Supported task deadline changes go through the task reschedule API and lifecycle history; persisted routine-occurrence shifts update only that occurrence, not the recurring routine definition.

Validated locally on 2026-12-22: Flutter analyze reported no issues, all 30 Flutter tests passed, and the Flutter Web production build succeeded. Backend regression validation passed 339 tests with 1 opt-in PostgreSQL test skipped. No live browser-to-backend smoke test or Android device test has been completed yet.

