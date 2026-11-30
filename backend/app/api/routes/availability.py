from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.dependencies import get_db
from app.models.user import User
from app.models.user_availability import UserAvailabilityWindow
from app.schemas.user_availability import (
    UserAvailabilityWindowCreate,
    UserAvailabilityWindowResponse,
    UserAvailabilityWindowUpdate,
)
from app.services.availability import (
    AvailabilityWindowOverlapError,
    validate_availability_window,
)


router = APIRouter(
    prefix="/availability",
    tags=["availability"],
)


def _is_duplicate_window_error(exc: IntegrityError) -> bool:
    constraint_name = getattr(
        getattr(exc.orig, "diag", None),
        "constraint_name",
        None,
    )
    if constraint_name == "uq_user_availability_exact_window":
        return True

    message = str(exc.orig)
    return (
        "UNIQUE constraint failed" in message
        and "user_availability_windows.user_id" in message
        and "user_availability_windows.weekday" in message
        and "user_availability_windows.start_time" in message
        and "user_availability_windows.end_time" in message
    )


def _validate_window(
    db: Session,
    *,
    user_id: int,
    weekday: int,
    start_time,
    end_time,
    exclude_window_id: int | None = None,
) -> None:
    try:
        validate_availability_window(
            db,
            user_id=user_id,
            weekday=weekday,
            start_time=start_time,
            end_time=end_time,
            exclude_window_id=exclude_window_id,
        )
    except AvailabilityWindowOverlapError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        ) from exc


@router.get("/", response_model=list[UserAvailabilityWindowResponse])
def get_availability_windows(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(UserAvailabilityWindow)
        .filter(UserAvailabilityWindow.user_id == current_user.id)
        .order_by(
            UserAvailabilityWindow.weekday.asc(),
            UserAvailabilityWindow.start_time.asc(),
            UserAvailabilityWindow.id.asc(),
        )
        .all()
    )


@router.post(
    "/",
    response_model=UserAvailabilityWindowResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_availability_window(
    window_data: UserAvailabilityWindowCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _validate_window(
        db,
        user_id=current_user.id,
        weekday=window_data.weekday,
        start_time=window_data.start_time,
        end_time=window_data.end_time,
    )

    window = UserAvailabilityWindow(
        user_id=current_user.id,
        weekday=window_data.weekday,
        start_time=window_data.start_time,
        end_time=window_data.end_time,
    )
    db.add(window)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_duplicate_window_error(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Availability window already exists",
            ) from exc
        raise
    except Exception:
        db.rollback()
        raise

    db.refresh(window)
    return window


@router.patch(
    "/{window_id}",
    response_model=UserAvailabilityWindowResponse,
)
def update_availability_window(
    window_id: int,
    window_data: UserAvailabilityWindowUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    window = (
        db.query(UserAvailabilityWindow)
        .filter(
            UserAvailabilityWindow.id == window_id,
            UserAvailabilityWindow.user_id == current_user.id,
        )
        .first()
    )
    if window is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Availability window not found",
        )

    update_data = window_data.model_dump(exclude_unset=True)
    weekday = update_data.get("weekday", window.weekday)
    start_time = update_data.get("start_time", window.start_time)
    end_time = update_data.get("end_time", window.end_time)
    _validate_window(
        db,
        user_id=current_user.id,
        weekday=weekday,
        start_time=start_time,
        end_time=end_time,
        exclude_window_id=window.id,
    )

    for field, value in update_data.items():
        setattr(window, field, value)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_duplicate_window_error(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Availability window already exists",
            ) from exc
        raise
    except Exception:
        db.rollback()
        raise

    db.refresh(window)
    return window


@router.delete("/{window_id}")
def delete_availability_window(
    window_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    window = (
        db.query(UserAvailabilityWindow)
        .filter(
            UserAvailabilityWindow.id == window_id,
            UserAvailabilityWindow.user_id == current_user.id,
        )
        .first()
    )
    if window is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Availability window not found",
        )

    db.delete(window)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"message": "Availability window deleted successfully"}