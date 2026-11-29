from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.dependencies import get_db
from app.models.user import User
from app.schemas.planning import DailyPlanningResponse
from app.services.planning import build_daily_plan


router = APIRouter(
    prefix="/planning",
    tags=["planning"],
)

@router.get(
    "/overview",
    response_model=DailyPlanningResponse,
)
def get_daily_overview(
    plan_date: date | None = Query(
        default=None,
        description="Local planning date in YYYY-MM-DD format. Defaults to the user's current local date.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DailyPlanningResponse:
    try:
        return build_daily_plan(
            db=db,
            user_id=current_user.id,
            plan_date=plan_date,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=404,
            detail="User not found",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=500,
            detail=str(exc),
        ) from exc