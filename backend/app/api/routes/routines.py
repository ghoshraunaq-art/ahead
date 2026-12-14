from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.time import utc_now
from app.db.dependencies import get_db
from app.models.routine import Routine
from app.models.user import User
from app.schemas.routine import RoutineCreate, RoutineFields, RoutineResponse, RoutineUpdate


router = APIRouter(prefix="/routines", tags=["routines"])


def _owned(db: Session, routine_id: int, user_id: int) -> Routine:
    routine = db.query(Routine).filter(
        Routine.id == routine_id, Routine.user_id == user_id,
    ).first()
    if routine is None:
        raise HTTPException(status_code=404, detail="Routine not found")
    return routine


@router.get("/", response_model=list[RoutineResponse])
def list_routines(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    return db.query(Routine).filter(Routine.user_id == current_user.id).order_by(
        Routine.is_active.desc(), Routine.start_time.asc(), Routine.id.asc(),
    ).all()


@router.get("/{routine_id}", response_model=RoutineResponse)
def get_routine(
    routine_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _owned(db, routine_id, current_user.id)


@router.post("/", response_model=RoutineResponse, status_code=status.HTTP_201_CREATED)
def create_routine(
    routine_data: RoutineCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    routine = Routine(user_id=current_user.id, **routine_data.model_dump())
    db.add(routine)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(routine)
    return routine


@router.patch("/{routine_id}", response_model=RoutineResponse)
def update_routine(
    routine_id: int,
    routine_data: RoutineUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    routine = _owned(db, routine_id, current_user.id)
    values = routine_data.model_dump(exclude_unset=True)
    merged = {
        "title": values.get("title", routine.title),
        "description": values.get("description", routine.description),
        "recurrence_rule": values.get("recurrence_rule", routine.recurrence_rule),
        "weekdays": values.get("weekdays", routine.weekdays),
        "start_time": values.get("start_time", routine.start_time),
        "end_time": values.get("end_time", routine.end_time),
        "start_date": values.get("start_date", routine.start_date),
        "end_date": values.get("end_date", routine.end_date),
        "timezone": values.get("timezone", routine.timezone),
    }
    validated = RoutineFields(**merged)
    for field, value in values.items():
        setattr(routine, field, value)
    routine.updated_at = utc_now()
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(routine)
    return routine


@router.delete("/{routine_id}")
def delete_routine(
    routine_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    routine = _owned(db, routine_id, current_user.id)
    db.delete(routine)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"message": "Routine deleted successfully"}
