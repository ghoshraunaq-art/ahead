***# Ahead Architecture***



***## Initial Architecture***



***The initial system will follow a simple layered architecture:***



***User***

***↓***

***Flutter Frontend***

***↓***

***FastAPI Backend***

***↓***

***PostgreSQL Database***



***## Important Principle***



***The frontend will not directly modify the database.***



***The backend will:***



***1. Receive requests from the frontend.***

***2. Validate the input.***

***3. Apply business rules.***

***4. Read or write database data.***

***5. Return a structured response.***



***## AI Safety Principle***



***AI-generated information must be:***



***1. Extracted into structured data.***

***2. Validated by the backend.***

***3. Clarified when ambiguous.***

***4. Confirmed by the user when necessary.***

***5. Saved only through normal backend logic.***



***AI must not directly write to the database.***

### Current backend boundary

The application constructs its SQLAlchemy engine from Pydantic Settings at import time and obtains request-scoped sessions through `get_db()`. Startup and the static health route do not probe PostgreSQL. Datetime inputs representing instants are normalized to UTC; response schemas emit aware UTC timestamps. PostgreSQL remains the primary database, while the regular backend test fixtures use isolated SQLite databases.

