from datetime import datetime, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from app.core.config import settings


def test_lifecycle_migration_leaves_unknown_legacy_deadlines_and_completion_unknown(
    tmp_path: Path, monkeypatch,
):
    database_path = tmp_path / "ahead_lifecycle_migration.sqlite"
    database_url = f"sqlite:///{database_path.as_posix()}"
    monkeypatch.setattr(settings, "database_url", database_url)
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))

    command.upgrade(config, "b83e91d4c6a2")
    due_at = "2035-02-03 10:00:00.000000"
    created_at = "2035-01-01 10:00:00.000000"
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO users (id, name, email, timezone, created_at, password_hash) "
            "VALUES (1, 'Migration User', 'migration@example.test', 'UTC', :created, NULL)"
        ), {"created": created_at})
        connection.execute(text(
            "INSERT INTO tasks (id, user_id, title, description, status, priority, due_at, "
            "created_at, estimated_duration_minutes) VALUES "
            "(1, 1, 'Existing task', NULL, 'completed', 'normal', :due, :created, NULL)"
        ), {"due": due_at, "created": created_at})
    engine.dispose()

    command.upgrade(config, "head")
    engine = create_engine(database_url)
    try:
        inspector = inspect(engine)
        assert "task_categories" in inspector.get_table_names()
        assert "task_lifecycle_events" in inspector.get_table_names()
        task_columns = {column["name"] for column in inspector.get_columns("tasks")}
        assert {"original_due_at", "completed_at", "cancelled_at", "deleted_at"} <= task_columns
        with engine.connect() as connection:
            row = connection.execute(text(
                "SELECT due_at, original_due_at, completed_at FROM tasks WHERE id = 1"
            )).one()
        # Earlier deadline changes were not recorded, so the historical original is unknown.
        assert row.original_due_at is None
        # Existing rows have no completion timestamp because the true date is unknown.
        assert row.completed_at is None
    finally:
        engine.dispose()
