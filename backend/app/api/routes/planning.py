from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.api.errors import internal_server_error
from app.db.dependencies import get_db
from app.models.user import User
from app.schemas.daily_planning import (
    DailyPlanningOrchestratorResponse,
    WeeklyPlanningResponse,
)
from app.services.daily_planning import build_daily_planning
from app.services.weekly_planning import build_weekly_planning


router = APIRouter(
    prefix="/planning",
    tags=["planning"],
)


@router.get(
    "/overview",
    response_model=DailyPlanningOrchestratorResponse,
)
def get_daily_overview(
    plan_date: date | None = Query(
        default=None,
        description="Local planning date in YYYY-MM-DD format. Defaults to the user's current local date.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DailyPlanningOrchestratorResponse:
    try:
        return build_daily_planning(
            db=db,
            user_id=current_user.id,
            plan_date=plan_date,
            timezone_name=current_user.timezone,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=404,
            detail="User not found",
        ) from exc
    except ValueError as exc:
        raise internal_server_error(
            exc,
            operation="daily_planning",
        ) from exc



@router.get(
    "/week",
    response_model=WeeklyPlanningResponse,
)
def get_weekly_overview(
    start_date: date | None = Query(
        default=None,
        description=(
            "First local date in the seven-day planning window. "
            "Defaults to the Monday of the user's current local week."
        ),
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> WeeklyPlanningResponse:
    try:
        return build_weekly_planning(
            db=db,
            user_id=current_user.id,
            start_date=start_date,
            timezone_name=current_user.timezone,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="User not found") from exc
    except ValueError as exc:
        raise internal_server_error(
            exc,
            operation="weekly_planning",
        ) from exc
