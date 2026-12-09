from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.api.errors import internal_server_error
from app.db.dependencies import get_db
from app.models.user import User
from app.schemas.recommendation import RecommendationResponse
from app.services.recommendations import generate_recommendations


router = APIRouter(
    prefix="/intelligence",
    tags=["intelligence"],
)

@router.get(
    "/recommendations",
    response_model=RecommendationResponse,
)
def get_recommendations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RecommendationResponse:
    try:
        return generate_recommendations(
            db=db,
            user_id=current_user.id,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=404,
            detail="User not found",
        ) from exc
    except ValueError as exc:
        raise internal_server_error(
            exc,
            operation="recommendations",
        ) from exc
