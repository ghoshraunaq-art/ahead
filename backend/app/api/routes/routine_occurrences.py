from datetime import date, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.time import utc_now
from app.db.dependencies import get_db
from app.models.routine import Routine
from app.models.routine_occurrence import RoutineOccurrence
from app.models.user import User
from app.schemas.routine_occurrence import (
    MAX_OCCURRENCE_RANGE_DAYS,
    OccurrenceRange,
    OccurrenceStatus,
    RoutineOccurrenceResponse,
    RoutineOccurrenceUpdate,
)
from app.services.routine_occurrences import generate_occurrences


router = APIRouter(prefix="/routine-occurrences", tags=["routine-occurrences"])


def _as_utc(value):
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


@router.post("/generate", response_model=list[RoutineOccurrenceResponse])
def generate_for_range(
    date_range: OccurrenceRange,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    routine_query = db.query(Routine).filter(Routine.user_id == current_user.id)
    if date_range.routine_id is not None:
        routine_query = routine_query.filter(Routine.id == date_range.routine_id)
        routines = routine_query.all()
        if not routines:
            raise HTTPException(status_code=404, detail="Routine not found")
    else:
        routines = routine_query.all()

    if not routines:
        return []

    routine_ids = [routine.id for routine in routines]
    existing_pairs = set(
        db.query(RoutineOccurrence.routine_id, RoutineOccurrence.local_date)
        .filter(
            RoutineOccurrence.user_id == current_user.id,
            RoutineOccurrence.routine_id.in_(routine_ids),
            RoutineOccurrence.local_date >= date_range.start_date,
            RoutineOccurrence.local_date <= date_range.end_date,
        )
        .all()
    )

    created: list[RoutineOccurrence] = []
    for routine in routines:
        for occurrence in generate_occurrences(
            routine, date_range.start_date, date_range.end_date,
        ):
            if (routine.id, occurrence.local_date) not in existing_pairs:
                existing_pairs.add((routine.id, occurrence.local_date))
                created.append(
                    RoutineOccurrence(
                        user_id=current_user.id,
                        routine_id=routine.id,
                        local_date=occurrence.local_date,
                        starts_at=occurrence.starts_at,
                        ends_at=occurrence.ends_at,
                    )
                )

    if not created:
        return []

    db.add_all(created)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Occurrence generation conflicted; retry safely",
        ) from exc
    except Exception:
        db.rollback()
        raise

    for item in created:
        db.refresh(item)
    return created


@router.get("/", response_model=list[RoutineOccurrenceResponse])
def list_occurrences(
    start_date: date,
    end_date: date,
    routine_id: int | None = Query(default=None),
    status: OccurrenceStatus | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if end_date < start_date:
        raise HTTPException(status_code=422, detail="end_date must not precede start_date")
    if (end_date - start_date).days + 1 > MAX_OCCURRENCE_RANGE_DAYS:
        raise HTTPException(
            status_code=422,
            detail=f"date range must not exceed {MAX_OCCURRENCE_RANGE_DAYS} days",
        )

    query = db.query(RoutineOccurrence).filter(
        RoutineOccurrence.user_id == current_user.id,
        RoutineOccurrence.local_date >= start_date,
        RoutineOccurrence.local_date <= end_date,
    )
    if routine_id is not None:
        query = query.filter(RoutineOccurrence.routine_id == routine_id)
    if status is not None:
        query = query.filter(RoutineOccurrence.status == status)
    return query.order_by(RoutineOccurrence.starts_at.asc(), RoutineOccurrence.id.asc()).all()


@router.patch("/{occurrence_id}", response_model=RoutineOccurrenceResponse)
def update_occurrence(
    occurrence_id: int,
    update: RoutineOccurrenceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    occurrence = (
        db.query(RoutineOccurrence)
        .filter(
            RoutineOccurrence.id == occurrence_id,
            RoutineOccurrence.user_id == current_user.id,
        )
        .first()
    )
    if occurrence is None:
        raise HTTPException(status_code=404, detail="Routine occurrence not found")

    values = update.model_dump(exclude_unset=True)
    final_starts_at = values.get("starts_at", occurrence.starts_at)
    final_ends_at = values.get("ends_at", occurrence.ends_at)
    if (
        final_ends_at is not None
        and _as_utc(final_ends_at) <= _as_utc(final_starts_at)
    ):
        raise HTTPException(status_code=422, detail="ends_at must be later than starts_at")

    for field, value in values.items():
        setattr(occurrence, field, value)
    occurrence.updated_at = utc_now()

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(occurrence)
    return occurrence
