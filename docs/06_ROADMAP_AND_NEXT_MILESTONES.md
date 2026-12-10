# Ahead — Roadmap and Next Milestones

This roadmap stages delivery based on repository state; it does not remove the original MVP requirements. The original MVP includes a FastAPI backend, PostgreSQL persistence, a Flutter frontend and structured AI input. Backend and PostgreSQL support are present in the repository; the Flutter client and structured AI input are not implemented. The approved next major milestone is Flutter; sequencing of structured AI input relative to the first client workflow remains pending product confirmation.

## 1. Event PATCH and handover — committed and verified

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

## 3. Flutter MVP requirement — next approved milestone

- Install Flutter/Dart and platform tooling on Windows; create the Flutter app under `frontend/`.
- Establish navigation, configuration, API client, secure token handling, error/loading states and a small UI test baseline.
- Keep credentials and persistence behind the backend; avoid embedding server secrets in the client.

## 4. First end-to-end daily planning workflow

- Authenticate, load the user's local date and planning overview, show tasks/events/availability and explain recommendations.
- Add the minimum create/update interactions needed to complete a daily plan.
- Verify timezone behavior and user-data isolation across API and UI.

## 5. Context and goal management

- Expose useful context, goals, resources and task associations in the client.
- Keep links understandable and ensure deterministic insights explain their inputs.

## 6. Structured AI input MVP requirement — sequencing pending confirmation

- Implement structured AI input through a defined workflow, with backend schema/business-rule validation, clarification for ambiguity and user confirmation where appropriate.
- Keep AI from directly persisting data or bypassing normal application logic.
- Confirm the implementation order and rationale with the product owner; the original MVP requirement remains in scope.

## 7. Later capabilities

- Evaluate additional LLM capabilities only after a concrete user workflow exists; use structured outputs, backend validation and user confirmation for consequential actions. This does not remove or replace the original MVP requirement for structured AI input, whose implementation order remains pending confirmation (see milestone 6).
- Add notification delivery, calendar/storage integrations, documents, voice or analytics only as scoped milestones with privacy and failure behavior defined.

## After this milestone

Event PATCH, handover, CORS, Slice 5 authorization and Slice 6 backend reliability work are committed. PostgreSQL migrations and the authentication/user persistence smoke flow have been verified on `ahead_test`; this is not a claim that every route or production deployment has been PostgreSQL-tested. The next approved major milestone is the Flutter foundation, followed by the first end-to-end daily planning workflow. Structured AI input remains an original MVP requirement; its sequencing is pending product confirmation.
