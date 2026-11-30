from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.dependencies import get_db
from app.models.context import ContextItem
from app.models.resource import Resource
from app.models.resource_goal_links import ResourceContext
from app.models.user import User
from app.schemas.context import ContextResponse
from app.schemas.resource import ResourceCreate, ResourceResponse, ResourceUpdate


router = APIRouter(
    prefix="/resources",
    tags=["resources"],
)


@router.post("/", response_model=ResourceResponse, status_code=201)
def create_resource(
    resource_data: ResourceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    values = resource_data.model_dump()
    if values["uri"] is not None:
        values["uri"] = str(values["uri"])

    resource = Resource(user_id=current_user.id, **values)
    db.add(resource)
    db.commit()
    db.refresh(resource)
    return resource


@router.get("/", response_model=list[ResourceResponse])
def get_resources(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(Resource)
        .filter(Resource.user_id == current_user.id)
        .order_by(Resource.created_at.desc())
        .all()
    )


@router.get("/{resource_id}", response_model=ResourceResponse)
def get_resource(
    resource_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resource = (
        db.query(Resource)
        .filter(
            Resource.id == resource_id,
            Resource.user_id == current_user.id,
        )
        .first()
    )
    if resource is None:
        raise HTTPException(status_code=404, detail="Resource not found")
    return resource


@router.patch("/{resource_id}", response_model=ResourceResponse)
def update_resource(
    resource_id: int,
    resource_data: ResourceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resource = (
        db.query(Resource)
        .filter(
            Resource.id == resource_id,
            Resource.user_id == current_user.id,
        )
        .first()
    )
    if resource is None:
        raise HTTPException(status_code=404, detail="Resource not found")

    update_data = resource_data.model_dump(exclude_unset=True)
    if update_data.get("uri") is not None:
        update_data["uri"] = str(update_data["uri"])
    for field, value in update_data.items():
        setattr(resource, field, value)

    db.commit()
    db.refresh(resource)
    return resource


@router.delete("/{resource_id}")
def delete_resource(
    resource_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resource = (
        db.query(Resource)
        .filter(
            Resource.id == resource_id,
            Resource.user_id == current_user.id,
        )
        .first()
    )
    if resource is None:
        raise HTTPException(status_code=404, detail="Resource not found")

    db.delete(resource)
    db.commit()
    return {"message": "Resource deleted successfully"}


@router.post(
    "/{resource_id}/context/{context_id}",
    response_model=ContextResponse,
)
def attach_context_to_resource(
    resource_id: int,
    context_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resource = (
        db.query(Resource)
        .filter(
            Resource.id == resource_id,
            Resource.user_id == current_user.id,
        )
        .first()
    )
    if resource is None:
        raise HTTPException(status_code=404, detail="Resource not found")

    context_item = (
        db.query(ContextItem)
        .filter(
            ContextItem.id == context_id,
            ContextItem.user_id == current_user.id,
        )
        .first()
    )
    if context_item is None:
        raise HTTPException(status_code=404, detail="Context item not found")

    link = ResourceContext(resource_id=resource_id, context_id=context_id)
    db.add(link)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Context is already attached to this resource",
        ) from exc
    return context_item


@router.get(
    "/{resource_id}/context",
    response_model=list[ContextResponse],
)
def get_resource_context(
    resource_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resource = (
        db.query(Resource)
        .filter(
            Resource.id == resource_id,
            Resource.user_id == current_user.id,
        )
        .first()
    )
    if resource is None:
        raise HTTPException(status_code=404, detail="Resource not found")

    return (
        db.query(ContextItem)
        .join(ResourceContext, ResourceContext.context_id == ContextItem.id)
        .filter(
            ResourceContext.resource_id == resource_id,
            ContextItem.user_id == current_user.id,
        )
        .order_by(ContextItem.created_at.desc())
        .all()
    )


@router.delete("/{resource_id}/context/{context_id}")
def detach_context_from_resource(
    resource_id: int,
    context_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    resource = (
        db.query(Resource)
        .filter(
            Resource.id == resource_id,
            Resource.user_id == current_user.id,
        )
        .first()
    )
    if resource is None:
        raise HTTPException(status_code=404, detail="Resource not found")

    context_item = (
        db.query(ContextItem)
        .filter(
            ContextItem.id == context_id,
            ContextItem.user_id == current_user.id,
        )
        .first()
    )
    if context_item is None:
        raise HTTPException(status_code=404, detail="Context item not found")

    link = (
        db.query(ResourceContext)
        .filter(
            ResourceContext.resource_id == resource_id,
            ResourceContext.context_id == context_id,
        )
        .first()
    )
    if link is None:
        raise HTTPException(
            status_code=404,
            detail="Context is not attached to this resource",
        )

    db.delete(link)
    db.commit()
    return {"message": "Context detached from resource successfully"}