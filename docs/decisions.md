---

## Decision: Core Domain and Extension Boundaries

Ahead will distinguish between its core domain and optional integrations/extensions.

### Core domain

The initial core domain will contain concepts fundamental to Ahead's purpose:

- User
- Profile and preferences
- Personal context
- Task
- Event
- Goal
- Reminder
- Resource
- Actions and suggestions

These concepts should remain independent of specific third-party services.

### Extensions and integrations

Capabilities such as:

- Music
- External storage
- External calendars
- Voice services
- Third-party productivity services
- Future specialized services

will be treated as extensions or integrations rather than being embedded directly into the core domain.

### Reason

This separation allows new capabilities to be added without requiring major changes to the existing core system.

The core application should communicate with integrations through defined interfaces and service boundaries rather than tightly coupling domain entities to individual providers.

### AI boundary

AI will operate as an intelligence layer around the core domain.

AI may interpret, extract, classify, summarize, reason, and generate suggestions, but it will not directly control database persistence or bypass application validation and business rules.

The backend remains responsible for validating and executing application actions.

### Architectural principle

> Build the core around stable concepts and allow capabilities to be added around the core.

This decision is intended to reduce future maintenance and make the platform extensible without premature over-engineering.

## Reminder and Context Association

### Decision

For the current MVP, reminders remain independent database entities. A reminder will not directly contain nullable foreign keys such as `task_id` or `event_id`.

### Reason

A reminder may eventually relate to different types of personal context, including tasks, events, goals, resources, and other future domain objects. Adding separate nullable foreign keys for every possible type would make the Reminder model increasingly coupled to the expanding domain.

We will introduce the appropriate association mechanism when the Personal Context / Action layer is designed and the actual set of participating domain objects is established.

### Current Principle

Keep the Reminder model simple for the MVP while preserving the architecture needed for future context-aware reminders.

### Future Direction

The reminder system may later support escalation policies and multiple notification/action channels, such as phone notifications, sound, wearable haptics, and future hardware integrations. These capabilities should remain separate from the core Reminder entity.

## Decision: Hybrid Flutter and FastAPI Deployment

### Decision

Flutter Web and Flutter mobile clients use the same FastAPI REST backend. The frontend and backend remain independently developable. Production may serve Flutter Web and FastAPI through a same-origin reverse proxy, or deploy them on separate origins.

### CORS policy

For separate-origin browser access, the API uses the explicit `CORS_ALLOWED_ORIGINS` allowlist. Hostnames in the setting must be ASCII; internationalized domains must be supplied explicitly in punycode to avoid changing which browser origin is allowed during normalization. It does not use wildcard origins. The current bearer-JWT authentication does not require credentialed CORS, so credentials remain disabled. CORS wraps the outer ASGI application, so allowed origins receive CORS headers on unhandled HTTP 500 responses as well as normal responses. The API permits its registered methods (`GET`, `POST`, `PATCH`, `DELETE`) and required browser request headers (`Authorization`, `Content-Type`). Development and test may leave the list empty for same-origin use; staging and production must provide a valid explicit allowlist.

### Scope

This decision supports both deployment modes; it does not require a reverse proxy to be introduced now. No production domain or frontend development port is prescribed here. Configure the actual origins in each environment.

## Decision: Task lifecycle history and progress calculations

Task categories are user-owned and distinct from priority. Task lifecycle history records actual status transitions and due-date changes as append-only events. The first known due date is retained on the task. API deletion is soft deletion so task/history rows remain available for accounting. Task deletion is rejected while dependency links remain. Deadline changes are explicit, use actual instants, and require user confirmation in Flutter.

Weekly/monthly analytics group events by the authenticated user's IANA timezone. Current completion percentage is completed tasks divided by non-deleted tasks excluding cancelled; the denominator is zero-safe. Current overdue counts are derived from active status plus current due date, not stored as historical status. Pre-migration completion dates are unknown and are not fabricated. Category progress is grouped by the task's current category.

Migration `d7f6b8c102aa` passed isolated SQLite verification and was applied to the authorized PostgreSQL `ahead_test` database after checking its identity and prior revision `b83e91d4c6a2`. Read-only inspection confirmed revision `d7f6b8c102aa` and expected tables, columns, constraints and indexes. The task lifecycle PostgreSQL integration test passed and rolled back its fixture data. Legacy original deadlines remain unset because prior deadline changes were not historically recorded.
