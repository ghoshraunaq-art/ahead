# Ahead — Roadmap and Next Milestones

This roadmap stages delivery based on repository state; it does not remove the original MVP requirements. The original MVP includes a FastAPI backend, PostgreSQL persistence, a Flutter frontend and structured AI input. Backend and PostgreSQL support are present in the repository; the Flutter client and structured AI input are not implemented. The reasons for sequencing Flutter and AI later have not been confirmed, so that scope/order decision remains pending confirmation.

## 1. Event PATCH and handover — committed and verified

- Merged-interval validation and rollback handling are implemented in the Event PATCH route.
- Dedicated event tests preserve valid/omitted/null/invalid interval, persistence and rollback coverage.
- Event, auth and full backend test suites pass in the repository virtual environment; see [Implementation Status](03_IMPLEMENTATION_STATUS.md).
- This slice and its documentation handover are committed in `91133e4`.

## 2. Backend hardening

- Configurable CORS for the approved hybrid Flutter Web/mobile and FastAPI deployment is implemented and locally tested; no reverse proxy or actual deployment origins are configured.
- Slice 5 authorization and user-isolation audit completed: existing route ownership checks and cross-resource relationship checks were reviewed; request-supplied owner IDs are covered by a regression test. No route code change or schema change was needed.
- Slice 6 is hardening API error privacy, operational logging, OpenAPI regression coverage, and documenting static query/transaction review findings. PostgreSQL migration verification remains pending; do not claim it is complete from SQLite tests.
- Verify clean database creation and upgrade from the current migration head against a disposable local PostgreSQL database.
- The `ahead_test` database has been created but not used for migrations. Run this verification only after separate authorization; SQLite test results do not verify PostgreSQL behavior.
- Review API contracts, validation, isolation and failure/rollback behavior across resource routes.
- Document supported configuration and actual runtime/test commands; add deployment practices only when deployment is chosen.

## 3. Flutter MVP requirement — sequencing pending confirmation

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

## After this slice

Event PATCH, handover, CORS and Slice 5 authorization are committed through `a782948`. The non-database Slice 6 hardening work is implemented and verified in the current working tree. PostgreSQL migration verification against the separately created `ahead_test` database remains pending separate approval. Flutter and structured AI input remain original MVP requirements; their sequencing is still pending product confirmation.
