from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import BuyerRequirement, Owner
from backend.schemas import (
    BuyerRequirementCreate,
    BuyerRequirementList,
    BuyerRequirementRead,
    OwnerCreate,
    OwnerRead,
)


router = APIRouter(tags=["owners"])


@router.post(
    "/owners",
    response_model=OwnerRead,
    status_code=status.HTTP_201_CREATED,
)
def create_owner(payload: OwnerCreate, db: Session = Depends(get_db)) -> Owner:
    owner = Owner(**payload.model_dump())
    db.add(owner)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An owner with this contact already exists.",
        ) from error
    db.refresh(owner)
    return owner


@router.get("/owners/{owner_id}", response_model=OwnerRead)
def get_owner(owner_id: UUID, db: Session = Depends(get_db)) -> Owner:
    owner = db.get(Owner, owner_id)
    if owner is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Owner not found.",
        )
    return owner


@router.post(
    "/owners/requirements",
    response_model=BuyerRequirementRead,
    status_code=status.HTTP_201_CREATED,
)
def create_buyer_requirement(
    payload: BuyerRequirementCreate,
    db: Session = Depends(get_db),
) -> BuyerRequirement:
    if db.get(Owner, payload.owner_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Owner not found.",
        )

    requirement = BuyerRequirement(
        owner_id=payload.owner_id,
        crop_type=payload.crop_type,
        quantity_t=payload.quantity,
        price_per_tonne_inr=payload.price,
        deadline=payload.deadline,
        quality_requirements=payload.quality_requirements,
        latitude=payload.latitude,
        longitude=payload.longitude,
    )
    db.add(requirement)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The buyer requirement conflicts with stored data.",
        ) from error
    db.refresh(requirement)
    return BuyerRequirementRead(
        id=requirement.id,
        owner_id=requirement.owner_id,
        crop_type=requirement.crop_type,
        quantity=requirement.quantity_t,
        price=requirement.price_per_tonne_inr,
        deadline=requirement.deadline,
        quality_requirements=requirement.quality_requirements,
        latitude=requirement.latitude,
        longitude=requirement.longitude,
        is_active=requirement.is_active,
        created_at=requirement.created_at,
        updated_at=requirement.updated_at,
    )


@router.get(
    "/owners/{owner_id}/requirements",
    response_model=BuyerRequirementList,
)
def list_owner_requirements(
    owner_id: UUID,
    db: Session = Depends(get_db),
) -> BuyerRequirementList:
    if db.get(Owner, owner_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Owner not found.",
        )

    requirements = db.scalars(
        select(BuyerRequirement)
        .where(BuyerRequirement.owner_id == owner_id)
        .order_by(BuyerRequirement.created_at.desc())
    ).all()
    items = [
        BuyerRequirementRead(
            id=item.id,
            owner_id=item.owner_id,
            crop_type=item.crop_type,
            quantity=item.quantity_t,
            price=item.price_per_tonne_inr,
            deadline=item.deadline,
            quality_requirements=item.quality_requirements,
            latitude=item.latitude,
            longitude=item.longitude,
            is_active=item.is_active,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )
        for item in requirements
    ]
    return BuyerRequirementList(items=items)
