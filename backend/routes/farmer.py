from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Farmer, ResidueListing
from backend.schemas import (
    FarmerCreate,
    FarmerRead,
    ResidueListingCreate,
    ResidueListingList,
    ResidueListingRead,
)


router = APIRouter(tags=["farmers"])


@router.post(
    "/farmers",
    response_model=FarmerRead,
    status_code=status.HTTP_201_CREATED,
)
def create_farmer(payload: FarmerCreate, db: Session = Depends(get_db)) -> Farmer:
    farmer = Farmer(**payload.model_dump())
    db.add(farmer)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A farmer with this contact already exists.",
        ) from error
    db.refresh(farmer)
    return farmer


@router.get("/farmers/{farmer_id}", response_model=FarmerRead)
def get_farmer(farmer_id: UUID, db: Session = Depends(get_db)) -> Farmer:
    farmer = db.get(Farmer, farmer_id)
    if farmer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Farmer not found.",
        )
    return farmer


@router.post(
    "/farmers/residue",
    response_model=ResidueListingRead,
    status_code=status.HTTP_201_CREATED,
)
def create_residue_listing(
    payload: ResidueListingCreate,
    db: Session = Depends(get_db),
) -> ResidueListing:
    if db.get(Farmer, payload.farmer_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Farmer not found.",
        )

    listing_data = payload.model_dump(exclude={"land_area_ha"})
    listing = ResidueListing(
        **listing_data,
        area_ha=payload.land_area_ha,
    )
    db.add(listing)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The residue listing conflicts with stored data.",
        ) from error
    db.refresh(listing)
    return listing


@router.get(
    "/farmers/{farmer_id}/residue",
    response_model=ResidueListingList,
)
def list_farmer_residue(
    farmer_id: UUID,
    db: Session = Depends(get_db),
) -> ResidueListingList:
    if db.get(Farmer, farmer_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Farmer not found.",
        )

    listings = db.scalars(
        select(ResidueListing)
        .where(ResidueListing.farmer_id == farmer_id)
        .order_by(ResidueListing.created_at.desc())
    ).all()
    return ResidueListingList(items=listings)
