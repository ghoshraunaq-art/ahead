from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import Reminder, ReminderDelivery
from app.services import reminder_worker


@pytest.fixture
def db_factory(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    monkeypatch.setattr(
        reminder_worker,
        "SessionLocal",
        factory,
    )

    try:
        yield factory
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_worker_claims_due_reminder_and_records_attempt(db_factory):
    now = datetime.now(timezone.utc)

    with db_factory() as db:
        reminder = Reminder(
            user_id=1,
            title="Test reminder",
            remind_at=now - timedelta(minutes=1),
            status="pending",
            attempt_count=0,
        )

        db.add(reminder)
        db.commit()
        reminder_id = reminder.id

    assert reminder_worker.process_one() is True

    with db_factory() as db:
        reminder = db.get(Reminder, reminder_id)

        assert reminder.status == "queued"
        assert reminder.attempt_count == 1
        assert reminder.delivered_at is None
        assert reminder.claimed_at is None
        assert reminder.claim_token is None

        attempts = (
            db.query(ReminderDelivery)
            .filter_by(reminder_id=reminder_id)
            .all()
        )

        assert len(attempts) == 1
        assert attempts[0].status == "queued"
        assert attempts[0].finished_at is not None


def test_worker_ignores_future_reminder(db_factory):
    with db_factory() as db:
        reminder = Reminder(
            user_id=1,
            title="Future",
            remind_at=datetime.now(timezone.utc)
            + timedelta(days=1),
            status="pending",
            attempt_count=0,
        )

        db.add(reminder)
        db.commit()

    assert reminder_worker.process_one() is False


def test_worker_recovers_expired_processing_claim(db_factory):
    now = datetime.now(timezone.utc)

    with db_factory() as db:
        reminder = Reminder(
            user_id=1,
            title="Abandoned",
            remind_at=now - timedelta(minutes=5),
            status="processing",
            attempt_count=1,
            claimed_at=now - timedelta(hours=1),
            claim_token="old-token",
        )

        db.add(reminder)
        db.commit()
        reminder_id = reminder.id

    assert reminder_worker.process_one() is True

    with db_factory() as db:
        reminder = db.get(Reminder, reminder_id)

        assert reminder.status == "queued"
        assert reminder.claim_token is None
        assert reminder.claimed_at is None
        assert reminder.attempt_count == 2

        attempts = (
            db.query(ReminderDelivery)
            .filter_by(reminder_id=reminder_id)
            .order_by(ReminderDelivery.attempt_number)
            .all()
        )

        assert len(attempts) == 1
        assert attempts[0].status == "queued"


def test_worker_marks_exhausted_expired_claim_failed(db_factory, monkeypatch):
    now = datetime.now(timezone.utc)
    monkeypatch.setattr(reminder_worker, "MAX_ATTEMPTS", 1)

    with db_factory() as db:
        reminder = Reminder(
            user_id=1,
            title="Exhausted reminder",
            remind_at=now - timedelta(minutes=5),
            status="processing",
            attempt_count=1,
            claimed_at=now - timedelta(hours=1),
            claim_token="exhausted-token",
        )
        db.add(reminder)
        db.flush()

        attempt = ReminderDelivery(
            reminder_id=reminder.id,
            attempt_number=1,
            channel="in_app",
            status="processing",
            claim_token="exhausted-token",
            attempted_at=now - timedelta(hours=1),
        )
        db.add(attempt)
        db.commit()
        reminder_id = reminder.id
        attempt_id = attempt.id

    assert reminder_worker.process_one() is True

    with db_factory() as db:
        reminder = db.get(Reminder, reminder_id)
        attempt = db.get(ReminderDelivery, attempt_id)

        assert reminder.status == "failed"
        assert reminder.claim_token is None
        assert reminder.claimed_at is None
        assert reminder.next_attempt_at is None

        assert attempt.status == "failed"
        assert attempt.error_code == "LEASE_EXPIRED_MAX_ATTEMPTS"
        assert attempt.finished_at is not None


def test_worker_records_abandoned_attempt_before_reclaiming(db_factory):
    now = datetime.now(timezone.utc)

    with db_factory() as db:
        reminder = Reminder(
            user_id=1,
            title="Abandoned with attempt",
            remind_at=now - timedelta(minutes=5),
            status="processing",
            attempt_count=1,
            claimed_at=now - timedelta(hours=1),
            claim_token="old-token",
        )
        db.add(reminder)
        db.flush()

        old_attempt = ReminderDelivery(
            reminder_id=reminder.id,
            attempt_number=1,
            channel="in_app",
            status="processing",
            claim_token="old-token",
            attempted_at=now - timedelta(hours=1),
        )
        db.add(old_attempt)
        db.commit()
        reminder_id = reminder.id
        old_attempt_id = old_attempt.id

    assert reminder_worker.process_one() is True

    with db_factory() as db:
        reminder = db.get(Reminder, reminder_id)
        old_attempt = db.get(ReminderDelivery, old_attempt_id)

        attempts = (
            db.query(ReminderDelivery)
            .filter_by(reminder_id=reminder_id)
            .order_by(ReminderDelivery.attempt_number)
            .all()
        )

        assert reminder.status == "queued"
        assert reminder.attempt_count == 2
        assert old_attempt.status == "failed"
        assert old_attempt.error_code == "LEASE_EXPIRED"
        assert old_attempt.finished_at is not None

        assert len(attempts) == 2
        assert attempts[1].status == "queued"
