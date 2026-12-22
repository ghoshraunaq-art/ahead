# Ahead â€” Roadmap and Next Milestones

This roadmap stages delivery based on repository state; it does not remove the original MVP requirements. The original MVP includes a FastAPI backend, PostgreSQL persistence, a Flutter frontend and structured AI input. The working tree adds a Flutter task-management client and task lifecycle/analytics APIs. The daily planning workflow and structured AI input are not implemented. Structured AI input is a mandatory pre-release MVP milestone, not optional scope.

## 1. Event PATCH and handover â€” committed and verified

- Merged-interval validation and rollback handling are implemented in the Event PATCH route.
- Dedicated event tests preserve valid/omitted/null/invalid interval, persistence and rollback coverage.
- Event, auth and full backend test suites pass in the repository virtual environment; see [Implementation Status](03_IMPLEMENTATION_STATUS.md).
- This slice and its documentation handover are committed in `91133e4`.

## 2. Backend hardening

- Configurable CORS for the approved hybrid Flutter Web/mobile and FastAPI deployment is implemented and locally tested; no reverse proxy or actual deployment origins are configured.
- Slice 5 authorization and user-isolation audit completed: existing route ownership checks and cross-resource relationship checks were reviewed; request-supplied owner IDs are covered by a regression test. No route code change or schema change was needed.
- Slice 6 API error privacy, operational logging, OpenAPI regression coverage and static query/transaction review are complete in `8a980a2`.
- PostgreSQL migration and schema verification were completed on `ahead_test` through `b83e91d4c6a2`. A process-scoped FastAPI smoke run verified `SessionLocal`, registration/persistence, login and authenticated `/auth/me` on 2026-12-10. Do not rerun these checks routinely.
- Remaining PostgreSQL coverage for domain CRUD, associations and planning/intelligence routes is not a blocker to Flutter development; the existing test suite for those areas uses isolated SQLite.
- Pre-Flutter hardening constrains JWT key strength/algorithm/lifetime, normalizes response instants to UTC, and asserts the planner's canonical `task_results` contract. Migration adoption instructions distinguish fresh databases from existing schemas.
- Review API contracts, validation, isolation and failure/rollback behavior across resource routes.
- Document supported configuration and actual runtime/test commands; add deployment practices only when deployment is chosen.

## 3. Flutter foundation â€” implemented in working tree

- The Web/Android scaffold, API URL configuration, central HTTP client, in-memory bearer session, sign-in/authenticated shell, and initial task/event models/repositories are implemented in the current working tree.
- Flutter Web authentication is memory-only; page reload requires sign-in. Android secure token persistence is not implemented.
- Run `flutter analyze` and `flutter test` from `frontend/`; use the actual API and Web origins in local configuration.
- The task lifecycle and management implementation is recorded in milestone 4; the daily planning workflow is the following client milestone.

## 4. Task lifecycle and progress intelligence â€” implemented and PostgreSQL-verified on ahead_test

- The working tree adds user-owned categories, completion/cancellation timestamps, original/current deadlines, append-only status/reschedule history, soft deletion and authenticated category/history/analytics endpoints.
- The Flutter task screen uses those APIs for current status counts, overdue tasks, category progress, weekly/monthly history and repeated-reschedule indicators.
- Completion percentage is completed divided by non-deleted tasks excluding cancelled; deleted tasks remain in total-created/deleted counts. Overdue is current-state only.
- Lifecycle data starts after migration. Existing completed tasks have no known completion date and are excluded from historic completion buckets rather than assigned invented dates.
- SQLite migration/API tests pass. Migration `d7f6b8c102aa` and the task lifecycle integration test passed on the isolated `ahead_test` database. The test used an outer transaction and verified its test user was rolled back.
- Legacy original deadlines remain unknown because previous reschedules were not recorded; the migration leaves them unset. A later lifecycle-aware reschedule captures the prior current deadline as the earliest known value.
- Idempotent task creation is not implemented and must be addressed before the application relies on retry-safe creation.

## 5. First end-to-end daily planning workflow

- Authenticate, load the user's local date and planning overview, show tasks/events/availability and explain recommendations.
- Add the minimum create/update interactions needed to complete a daily plan.
- Verify timezone behavior and user-data isolation across API and UI.

## 6. Context and goal management

- Expose useful context, goals, resources and task associations in the client.
- Keep links understandable and ensure deterministic insights explain their inputs.

## 7. Structured AI input MVP requirement â€” mandatory before MVP release

- Complete structured AI input after the first end-to-end daily workflow and before declaring the MVP ready for release.
- Implement structured AI input through a defined workflow, with backend schema/business-rule validation, clarification for ambiguity and user confirmation where appropriate.
- Keep AI from directly persisting data or bypassing normal application logic.
- The exact workflow and acceptance criteria require product-owner confirmation; the requirement itself is not optional and must not be postponed beyond MVP release.

## 8. Later capabilities

- Evaluate additional LLM capabilities only after a concrete user workflow exists; use structured outputs, backend validation and user confirmation for consequential actions. This does not remove or replace the required structured AI input MVP milestone (see milestone 7).
- Add notification delivery, calendar/storage integrations, documents, voice or analytics only as scoped milestones with privacy and failure behavior defined.

## After this milestone

Event PATCH, handover, CORS, authorization, backend hardening, PostgreSQL migration/auth smoke verification, the initial Flutter foundation, and task lifecycle/progress implementation are complete or recorded as described above. The next client milestone is the authenticated daily planning workflow. Structured AI input must be implemented and verified before MVP release; its exact workflow requires product-owner confirmation.

## 9. Routine scheduling and weekly planning — implemented and validated

- Routine occurrence projection, persisted occurrence generation/status updates, conflict detection, and non-mutating reschedule proposals are connected to daily planning.
- `GET /planning/week` produces a seven-day schedule and allocates each eligible task at most once across the week, excludes elapsed days from future allocation, and clips today's availability at the current instant.
- Flutter routine management includes recurrence/date bounds and occurrence status controls; the authenticated shell includes a weekly planning view.
- Validation: 339 backend tests passed, 1 opt-in PostgreSQL test skipped, Flutter analyze reported no issues, all 30 Flutter tests passed, and the Flutter Web production build succeeded.
- Routine migrations `f2a4c6d8e901` and `a3b5c7d9e012` must be verified in the target database before deployment. No production database operations were performed during this validation.

