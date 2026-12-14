from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.time import utc_now
from app.db.dependencies import get_db
from app.models.routine import Routine
from app.models.routine_occurrence import RoutineOccurrence
from app.models.user import User
from app.schemas.routine_occurrence import (
    OccurrenceRange,
    RoutineOccurrenceResponse,
    RoutineOccurrenceUpdate,
)
from app.services.routine_occurrences import generate_occurrences


router = APIRouter(prefix="/routine-occurrences", tags=["routine-occurrences"])


@router.post("/generate", response_model=list[RoutineOccurrenceResponse])
def generate_for_range(
    date_range: OccurrenceRange,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if date_range.end_date < date_range.start_date:
        raise HTTPException(status_code=422, detail="end_date must not precede start_date")
    routines = db.query(Routine).filter(Routine.user_id == current_user.id).all()
    created: list[RoutineOccurrence] = []
    for routine in routines:
        for occurrence in generate_occurrences(routine, date_range.start_date, date_range.end_date):
            existing = db.query(RoutineOccurrence).filter(
                RoutineOccurrence.routine_id == routine.id,
                RoutineOccurrence.local_date == occurrence.local_date,
            ).first()
            if existing is None:
                created.append(RoutineOccurrence(
                    user_id=current_user.id,
                    routine_id=routine.id,
                    local_date=occurrence.local_date,
                    starts_at=occurrence.starts_at,
                    ends_at=occurrence.ends_at,
                ))
    db.add_all(created)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Occurrence generation conflicted; retry safely")
    for item in created:
        db.refresh(item)
    return created


@router.get("/", response_model=list[RoutineOccurrenceResponse])
def list_occurrences(
    start_date: date,
    end_date: date,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if end_date < start_date:
        raise HTTPException(status_code=422, detail="end_date must not precede start_date")
    return db.query(RoutineOccurrence).filter(
        RoutineOccurrence.user_id == current_user.id,
        RoutineOccurrence.local_date >= start_date,
        RoutineOccurrence.local_date <= end_date,
    ).order_by(RoutineOccurrence.starts_at.asc()).all()


@router.patch("/{occurrence_id}", response_model=RoutineOccurrenceResponse)
def update_occurrence(
    occurrence_id: int,
    update: RoutineOccurrenceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    occurrence = db.query(RoutineOccurrence).filter(
        RoutineOccurrence.id == occurrence_id,
        RoutineOccurrence.user_id == current_user.id,
    ).first()
    if occurrence is None:
        raise HTTPException(status_code=404, detail="Routine occurrence not found")
    occurrence.status = update.status
    occurrence.updated_at = utc_now()
    db.commit()
    db.refresh(occurrence)
    return occurrence
