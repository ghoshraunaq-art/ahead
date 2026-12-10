# Ahead — Codex Development Guidelines

## Working sequence

1. Read `CODEX_START_HERE.md`, this guide and the relevant product/architecture/status docs.
2. Inspect `git status`, recent commits, relevant code, migrations and tests before editing.
3. State the requirement and a small implementation plan; keep each milestone independently reviewable.
4. Implement only the agreed slice and avoid unrelated refactoring or feature expansion.
5. Review the complete diff, run focused tests and relevant regression tests, and report exact commands/results.
6. Update implementation status, history and roadmap when the milestone changes them.
7. Commit and push only when explicitly requested/authorized for that milestone; never claim unrun verification.

## Engineering standards

- Follow the existing FastAPI, Pydantic, SQLAlchemy and service patterns. Keep HTTP concerns in routes, validation/contracts in schemas, persistence in models/database code and business rules in services.
- Keep user data isolated by authenticated user ID in reads, writes and associations.
- Use deterministic logic for invariants and planning; keep errors explicit and responses typed.
- Preserve timezone-aware contracts and use shared helpers instead of ad hoc local-time arithmetic.
- Do not add an AI dependency or describe deterministic logic as an LLM capability.
- Add focused tests for changed behavior and regression coverage for affected contracts.

## Database and migration rules

- Treat committed migrations as the schema history. Never edit an already-applied migration to change its meaning; create a new migration for schema changes.
- Inspect model and migration impact before changing relationships, constraints or ownership.
- Never run destructive schema/database operations against an environment without confirming the target and preserving data.
- For an existing schema without Alembic tracking, inventory and compare the schema to an exact revision before stamping it. Never recommend `stamp head` for an arbitrary database; follow the preconditions in the Environment and Setup Guide.
- Verify timestamp output as well as input validation. Instants returned by API response schemas must serialize as aware UTC values, including when SQLite has dropped timezone metadata from persisted UTC values.
- Keep JWT algorithm, key strength and positive token lifetime constrained by settings; do not add insecure secret fallbacks.
- Keep local secrets in ignored `.env`; do not print or commit secret values.

## Git and review

- Start from a clean or understood working tree. Slice 6 reliability/security/quality work is committed in `8a980a2`. The pre-existing final-newline-only modification in `backend/tests/test_auth.py` is intentionally preserved and excluded from the pre-Flutter hardening milestone.
- Use a focused branch/commit per milestone as appropriate. Review `git diff` and status before commit.
- Do not rewrite history, force push, or push unreviewed work.
- Distinguish committed behavior from uncommitted changes and from plans in every status report.

## Avoid premature redesign

Do not restart the project, replace working code, introduce microservices or refactor broad areas without a concrete need. Prefer the smallest safe change that completes the requested milestone. If a design change affects a documented decision, explain the tradeoff and update the decision record.
