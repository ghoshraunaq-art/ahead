# Ahead — Project Master Specification

## Vision

Ahead is a personal context and action intelligence platform intended to help people manage connected responsibilities and information. Its long-term aim is to turn fragmented tasks, events, resources, goals, reminders and preferences into usable context, then help the user decide what to do.

**Tagline:** Stay ahead of life.

## Purpose and differentiation

Ahead is differentiated by the relationships between personal information and the planning assistance built on those relationships. It is not differentiated by simply accumulating standalone features. The current code already has deterministic context, recommendations and planning capabilities; the long-term AI vision is not yet implemented.

## Product principles

- Keep the user in control of personal data and consequential actions.
- Validate input and enforce business rules in the backend.
- Keep planning and persistence deterministic and explainable.
- Treat AI output, when introduced, as untrusted structured input; validate it through normal application logic.
- Prefer privacy, reliability, clear boundaries, testing and maintainability.
- Add features only when they contribute to personal context and action.
- Build a modular monolith and avoid premature infrastructure or refactoring.

## Target users and problems

The intended users are people whose responsibilities and relevant information are scattered across separate task, calendar, notes, reminder, document and assistance tools. Ahead aims to reduce the repeated manual effort of joining that information and planning around it. These are product goals, not validated market research.

## Direction and MVP boundary

The original MVP requirements include user identity, personal context, tasks, events and deadlines, reminders, basic planning assistance, **structured AI input**, PostgreSQL persistence, a FastAPI backend and a **Flutter frontend**. The repository now contains an initial Flutter foundation, but not the authenticated daily workflow or structured AI input. Structured AI input remains a required pre-release MVP capability; its concrete workflow and acceptance criteria require product confirmation before implementation. This handover records implementation state and does not remove either requirement from the original MVP scope.

The backend currently provides a substantial foundation beyond basic CRUD, including profiles, preferences, goals, resources, dependency-aware scheduling and deterministic recommendations. The current working tree adds user-owned task categories and durable status/reschedule history as a foundation for progress intelligence. Its context associations connect selected domain entities; they are an initial foundation toward, not completion of, the broad cross-domain context/action system in the product vision.

Longer-term possibilities include document and voice handling, notifications, external calendar/storage/productivity integrations and behavioral insights. Natural-language understanding beyond the structured AI input MVP requirement is also a future possibility. These remain unimplemented unless noted otherwise in the status document.

## What Ahead should and should not become

Ahead should become a coherent personal context platform with optional capabilities connected to its core. It should not become merely a to-do list, calendar, reminder app, file store, music player, generic chatbot, thin AI wrapper or collection of unrelated mini-apps.

See [Architecture and Tech Stack](02_ARCHITECTURE_AND_TECH_STACK.md), [Implementation Status](03_IMPLEMENTATION_STATUS.md) and the original product detail in [product-specification.md](product-specification.md).
