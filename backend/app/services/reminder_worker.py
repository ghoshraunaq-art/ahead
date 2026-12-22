
"""Standalone PostgreSQL-backed reminder inbox worker.

This worker creates durable in-app inbox records.
It does not claim that a browser or operating system displayed
a notification. A client acknowledges the record through the API.
"""

import logging
import os
import signal
import time
import uuid

from datetime import timedelta

from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.time import utc_now
from app.db.session import SessionLocal
from app.models.reminder import Reminder
from app.models.reminder_delivery import ReminderDelivery


logger = logging.getLogger("ahead.reminder_worker")

POLL_SECONDS = float(os.getenv("REMINDER_WORKER_POLL_SECONDS", "2"))
LEASE_SECONDS = int(os.getenv("REMINDER_WORKER_LEASE_SECONDS", "90"))
MAX_ATTEMPTS = int(os.getenv("REMINDER_MAX_ATTEMPTS", "5"))
BASE_RETRY_SECONDS = int(os.getenv("REMINDER_RETRY_BASE_SECONDS", "30"))

if POLL_SECONDS <= 0:
    raise ValueError("REMINDER_WORKER_POLL_SECONDS must be positive")
if LEASE_SECONDS <= 0:
    raise ValueError("REMINDER_WORKER_LEASE_SECONDS must be positive")
if MAX_ATTEMPTS < 1:
    raise ValueError("REMINDER_MAX_ATTEMPTS must be at least 1")
if BASE_RETRY_SECONDS < 0:
    raise ValueError("REMINDER_RETRY_BASE_SECONDS cannot be negative")

_running = True


def _stop(*_):
    global _running
    _running = False


def _recover_exhausted_expired_claim(db, now) -> bool:
    """Close an expired claim that has already exhausted its retry budget."""

    cutoff = now - timedelta(seconds=LEASE_SECONDS)

    stmt = (
        select(Reminder)
        .where(
            Reminder.status == "processing",
            Reminder.archived_at.is_(None),
            Reminder.claimed_at.is_not(None),
            Reminder.claimed_at <= cutoff,
            Reminder.attempt_count >= MAX_ATTEMPTS,
        )
        .order_by(Reminder.claimed_at, Reminder.id)
        .with_for_update(skip_locked=True)
        .limit(1)
    )

    reminder = db.execute(stmt).scalars().first()

    if reminder is None:
        return False

    if reminder.claim_token:
        abandoned = (
            db.query(ReminderDelivery)
            .filter(
                ReminderDelivery.reminder_id == reminder.id,
                ReminderDelivery.claim_token == reminder.claim_token,
                ReminderDelivery.status == "processing",
            )
            .first()
        )

        if abandoned:
            abandoned.status = "failed"
            abandoned.finished_at = now
            abandoned.error_code = "LEASE_EXPIRED_MAX_ATTEMPTS"
            abandoned.error_message = (
                "Worker lease expired after the retry limit was reached."
            )

    reminder.status = "failed"
    reminder.claimed_at = None
    reminder.claim_token = None
    reminder.next_attempt_at = None
    reminder.updated_at = now

    db.commit()
    return True


def _claim_one(db):
    """Atomically claim a due reminder and create its attempt record."""

    now = utc_now()

    due_snooze = or_(
        Reminder.snoozed_until.is_(None),
        Reminder.snoozed_until <= now,
    )

    due_retry = or_(
        Reminder.next_attempt_at.is_(None),
        Reminder.next_attempt_at <= now,
    )

    expired_lease = or_(
        Reminder.claimed_at.is_(None),
        Reminder.claimed_at <= now - timedelta(seconds=LEASE_SECONDS),
    )

    stmt = (
        select(Reminder)
        .where(
            Reminder.archived_at.is_(None),
            Reminder.status.in_(("pending", "retrying", "processing")),
            Reminder.remind_at <= now,
            due_snooze,
            due_retry,
            or_(
                Reminder.status != "processing",
                expired_lease,
            ),
            Reminder.attempt_count < MAX_ATTEMPTS,
        )
        .order_by(Reminder.remind_at, Reminder.id)
        .with_for_update(skip_locked=True)
        .limit(1)
    )

    reminder = db.execute(stmt).scalars().first()

    if reminder is None:
        return None

    if reminder.status == "processing" and reminder.claim_token:
        abandoned = (
            db.query(ReminderDelivery)
            .filter(
                ReminderDelivery.reminder_id == reminder.id,
                ReminderDelivery.claim_token == reminder.claim_token,
                ReminderDelivery.status == "processing",
            )
            .first()
        )

        if abandoned:
            abandoned.status = "failed"
            abandoned.finished_at = now
            abandoned.error_code = "LEASE_EXPIRED"
            abandoned.error_message = (
                "Worker lease expired before finalization."
            )

    token = str(uuid.uuid4())

    reminder.status = "processing"
    reminder.claimed_at = now
    reminder.claim_token = token
    reminder.attempt_count += 1

    attempt = ReminderDelivery(
        reminder_id=reminder.id,
        attempt_number=reminder.attempt_count,
        channel="in_app",
        status="processing",
        claim_token=token,
        attempted_at=now,
    )

    db.add(attempt)
    db.flush()
    db.commit()

    return reminder.id, token, attempt.id


def _queue_in_app(
    db,
    reminder_id: int,
    token: str,
    attempt_id: int,
) -> bool:
    """Finalize only while this worker owns the reminder lease."""

    now = utc_now()

    reminder = db.get(Reminder, reminder_id)
    attempt = db.get(ReminderDelivery, attempt_id)

    if reminder is None or attempt is None:
        return False

    if reminder.claim_token != token or attempt.claim_token != token:
        return False

    if reminder.status != "processing" or attempt.status != "processing":
        return False

    attempt.status = "queued"
    attempt.finished_at = now

    reminder.status = "queued"
    reminder.delivered_at = None
    reminder.claimed_at = None
    reminder.claim_token = None
    reminder.next_attempt_at = None
    reminder.updated_at = now

    db.commit()
    return True


def _record_failure(
    db,
    reminder_id: int,
    token: str,
    attempt_id: int,
    exc: Exception,
):
    now = utc_now()

    reminder = db.get(Reminder, reminder_id)
    attempt = db.get(ReminderDelivery, attempt_id)

    if reminder is None or attempt is None:
        return

    if reminder.claim_token != token or attempt.claim_token != token:
        return

    attempt.status = "failed"
    attempt.finished_at = now
    attempt.error_code = "IN_APP_QUEUE_FAILED"
    attempt.error_message = str(exc)[:2000]

    reminder.claimed_at = None
    reminder.claim_token = None

    if reminder.attempt_count >= MAX_ATTEMPTS:
        reminder.status = "failed"
        reminder.next_attempt_at = None
    else:
        delay = BASE_RETRY_SECONDS * (
            2 ** max(0, reminder.attempt_count - 1)
        )
        retry_at = now + timedelta(seconds=delay)

        reminder.status = "retrying"
        reminder.next_attempt_at = retry_at
        attempt.next_retry_at = retry_at

    reminder.updated_at = now
    db.commit()


def process_one() -> bool:
    db = SessionLocal()

    try:
        # Recover exhausted leases before looking for another claim.
        if _recover_exhausted_expired_claim(db, utc_now()):
            return True

        claim = _claim_one(db)

        if claim is None:
            return False

        reminder_id, token, attempt_id = claim

        try:
            _queue_in_app(db, reminder_id, token, attempt_id)
        except Exception as exc:
            db.rollback()
            _record_failure(db, reminder_id, token, attempt_id, exc)

            logger.exception(
                "Reminder queue failed reminder_id=%s",
                reminder_id,
            )

        return True

    except SQLAlchemyError:
        db.rollback()
        logger.exception("Reminder worker database operation failed")
        return False

    except Exception:
        db.rollback()
        logger.exception("Unexpected reminder worker failure")
        return False

    finally:
        db.close()


def run_worker(poll_seconds: float = POLL_SECONDS):
    global _running

    if poll_seconds <= 0:
        raise ValueError("poll_seconds must be positive")

    _running = True
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    logger.info(
        "Ahead reminder worker started poll_seconds=%s",
        poll_seconds,
    )

    while _running:
        if not process_one():
            time.sleep(poll_seconds)

    logger.info("Ahead reminder worker stopped")


if __name__ == "__main__":
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    run_worker()
