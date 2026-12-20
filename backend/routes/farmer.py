from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from backend.database import get_db
from backend.models import Farmer, ResidueListing
from backend.services.s3_service import (
    S3ConfigurationError,
    S3ServiceError,
    validate_uploaded_image,
)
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


class AttachListingImageRequest(BaseModel):
    object_key: str = Field(min_length=1, max_length=512)


@router.patch(
    "/farmers/residue/{listing_id}/image",
    response_model=ResidueListingRead,
)
async def attach_residue_image(
    listing_id: UUID,
    payload: AttachListingImageRequest,
    db: Session = Depends(get_db),
) -> ResidueListing:
    listing = db.get(ResidueListing, listing_id)
    if listing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Residue listing not found.",
        )

    try:
        metadata = await run_in_threadpool(
            validate_uploaded_image,
            str(listing_id),
            payload.object_key,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error
    except S3ConfigurationError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Image storage service is temporarily unavailable.",
        ) from error
    except S3ServiceError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not verify uploaded image in S3.",
        ) from error

    listing.image_reference = metadata["object_key"]
    db.commit()
    db.refresh(listing)
    return listing
