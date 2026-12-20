import logging
from decimal import Decimal
from typing import Any, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import (
    BuyerRequirement,
    Farmer,
    Order,
    OrderSettlement,
    Owner,
    ResidueListing,
)
from backend.schemas import PriceRecommendationRequest
from backend.services.buyer_matcher import match_buyers, match_farmers
from backend.services.earnings_calculator import recommend_dynamic_price
from backend.services.impact_calculator import calculate_impact
from backend.services.inventory import (
    RESERVING_STATUSES,
    quantities_consumed_by_record,
)


router = APIRouter(tags=["recommendations"])
logger = logging.getLogger(__name__)


def _committed_orders(
    db: Session,
    *,
    listing_ids: list[UUID],
    requirement_ids: list[UUID],
) -> list[Order]:
    conditions = []
    if listing_ids:
        conditions.append(Order.residue_id.in_(listing_ids))
    if requirement_ids:
        conditions.append(Order.requirement_id.in_(requirement_ids))
    if not conditions:
        return []
    statement = select(Order).where(
        Order.status.in_(RESERVING_STATUSES),
        or_(*conditions),
    )
    return list(db.scalars(statement).all())


def _remaining_quantity(available: Decimal, committed: Decimal) -> Decimal:
    return max(available - committed, Decimal("0"))


def _pricing_storage_condition(value: str) -> str:
    normalized = value.strip().casefold()
    storage_conditions = {
        "dry and covered": "Dry and covered",
        "covered": "Dry and covered",
        "indoors": "Dry and covered",
        "partially covered": "Partially covered",
        "open field": "Open field",
        "in the field": "Open field",
        "uncovered pile": "Open field",
    }
    mapped = storage_conditions.get(normalized)
    if mapped is None:
        logger.error("Unsupported stored listing storage condition: %r", value)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Price recommendation is unavailable due to invalid listing data.",
        )
    return mapped


def _owner_map(
    db: Session,
    requirements: list[BuyerRequirement],
) -> dict[UUID, Owner]:
    owner_ids = {requirement.owner_id for requirement in requirements}
    if not owner_ids:
        return {}
    owners = db.scalars(select(Owner).where(Owner.id.in_(owner_ids))).all()
    return {owner.id: owner for owner in owners}


def _service_data_error(
    message: str,
    error: TypeError | ValueError,
) -> NoReturn:
    logger.exception("Recommendation service received invalid stored data.")
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail=message,
    ) from error


@router.get("/matches/farmer/{farmer_id}")
def get_farmer_matches(
    farmer_id: UUID,
    top_k: int = Query(default=5, ge=1, le=20),
    db: Session = Depends(get_db),
) -> dict[str, list[dict[str, Any]]]:
    farmer = db.get(Farmer, farmer_id)
    if farmer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Farmer not found.",
        )

    listings = list(
        db.scalars(
            select(ResidueListing)
            .where(
                ResidueListing.farmer_id == farmer_id,
                ResidueListing.is_active.is_(True),
            )
            .order_by(ResidueListing.created_at.desc())
        ).all()
    )
    requirements = list(
        db.scalars(
            select(BuyerRequirement).where(BuyerRequirement.is_active.is_(True))
        ).all()
    )
    owners = _owner_map(db, requirements)
    committed_orders = _committed_orders(
        db,
        listing_ids=[listing.id for listing in listings],
        requirement_ids=[requirement.id for requirement in requirements],
    )
    committed_listings, committed_requirements = quantities_consumed_by_record(
        committed_orders
    )

    buyer_records = []
    requirement_by_id = {}
    for requirement in requirements:
        owner = owners.get(requirement.owner_id)
        if owner is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="A buyer requirement references a missing owner.",
            )
        if requirement.latitude is None or requirement.longitude is None:
            continue
        remaining_demand = _remaining_quantity(
            requirement.quantity_t,
            committed_requirements.get(requirement.id, Decimal("0")),
        )
        if remaining_demand <= 0:
            continue
        requirement_key = str(requirement.id)
        requirement_by_id[requirement_key] = (requirement, owner)
        buyer_records.append(
            {
                "buyer_id": requirement_key,
                "factory_name": owner.industry_name,
                "accepted_crop_types": [requirement.crop_type],
                "required_quantity_t": float(remaining_demand),
                "latitude": float(requirement.latitude),
                "longitude": float(requirement.longitude),
                "offered_price_per_tonne": float(
                    requirement.price_per_tonne_inr
                ),
                "collection_date": requirement.deadline,
                "is_active": True,
            }
        )

    items = []
    for listing in listings:
        if listing.latitude is None or listing.longitude is None:
            continue
        remaining_supply = _remaining_quantity(
            listing.available_quantity_t,
            committed_listings.get(listing.id, Decimal("0")),
        )
        if remaining_supply <= 0:
            continue
        try:
            recommendations = match_buyers(
                {
                    "listing_id": str(listing.id),
                    "crop_type": listing.crop_type,
                    "available_quantity_t": float(remaining_supply),
                    "latitude": float(listing.latitude),
                    "longitude": float(listing.longitude),
                    "clearance_deadline": listing.field_clearing_deadline,
                },
                buyer_records,
                top_k=top_k,
            )
        except (TypeError, ValueError) as error:
            _service_data_error(
                "Matching is temporarily unavailable due to invalid marketplace data.",
                error,
            )
        for recommendation in recommendations:
            requirement, owner = requirement_by_id[recommendation["buyer_id"]]
            items.append(
                {
                    **recommendation,
                    "residue_id": str(listing.id),
                    "farmer_id": str(farmer.id),
                    "farmer_name": farmer.name,
                    "requirement_id": str(requirement.id),
                    "buyer_requirement_id": str(requirement.id),
                    "owner_id": str(owner.id),
                    "industry_name": owner.industry_name,
                    "location": owner.location,
                    "district": owner.district,
                    "state": owner.state,
                    "quality_requirements": requirement.quality_requirements,
                }
            )
    return {"items": items}


@router.get("/matches/owner/{owner_id}")
def get_owner_matches(
    owner_id: UUID,
    top_k: int = Query(default=5, ge=1, le=20),
    db: Session = Depends(get_db),
) -> dict[str, list[dict[str, Any]]]:
    owner = db.get(Owner, owner_id)
    if owner is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Owner not found.",
        )

    requirements = list(
        db.scalars(
            select(BuyerRequirement)
            .where(
                BuyerRequirement.owner_id == owner_id,
                BuyerRequirement.is_active.is_(True),
            )
            .order_by(BuyerRequirement.created_at.desc())
        ).all()
    )
    listings = list(
        db.scalars(
            select(ResidueListing).where(ResidueListing.is_active.is_(True))
        ).all()
    )
    committed_orders = _committed_orders(
        db,
        listing_ids=[listing.id for listing in listings],
        requirement_ids=[requirement.id for requirement in requirements],
    )
    committed_listings, committed_requirements = quantities_consumed_by_record(
        committed_orders
    )

    listing_records = []
    listing_by_id = {}
    for listing in listings:
        if listing.latitude is None or listing.longitude is None:
            continue
        remaining_supply = _remaining_quantity(
            listing.available_quantity_t,
            committed_listings.get(listing.id, Decimal("0")),
        )
        if remaining_supply <= 0:
            continue
        listing_key = str(listing.id)
        listing_by_id[listing_key] = listing
        listing_records.append(
            {
                "listing_id": listing_key,
                "farmer_id": str(listing.farmer_id),
                "crop_type": listing.crop_type,
                "available_quantity_t": float(remaining_supply),
                "latitude": float(listing.latitude),
                "longitude": float(listing.longitude),
                "clearance_deadline": listing.field_clearing_deadline,
                "is_active": True,
                "asking_price_per_tonne": float(
                    listing.asking_price_per_tonne_inr
                ),
            }
        )

    farmer_ids = {listing.farmer_id for listing in listings}
    farmers = (
        {
            farmer.id: farmer
            for farmer in db.scalars(
                select(Farmer).where(Farmer.id.in_(farmer_ids))
            ).all()
        }
        if farmer_ids
        else {}
    )
    items = []
    for requirement in requirements:
        if requirement.latitude is None or requirement.longitude is None:
            continue
        remaining_demand = _remaining_quantity(
            requirement.quantity_t,
            committed_requirements.get(requirement.id, Decimal("0")),
        )
        if remaining_demand <= 0:
            continue
        try:
            recommendations = match_farmers(
                {
                    "buyer_id": str(requirement.id),
                    "accepted_crop_types": [requirement.crop_type],
                    "required_quantity_t": float(remaining_demand),
                    "latitude": float(requirement.latitude),
                    "longitude": float(requirement.longitude),
                    "offered_price_per_tonne": float(
                        requirement.price_per_tonne_inr
                    ),
                    "collection_date": requirement.deadline,
                    "is_active": True,
                },
                listing_records,
                top_k=top_k,
            )
        except (TypeError, ValueError) as error:
            _service_data_error(
                "Matching is temporarily unavailable due to invalid marketplace data.",
                error,
            )
        for recommendation in recommendations:
            listing = listing_by_id[recommendation["listing_id"]]
            farmer = farmers.get(listing.farmer_id)
            if farmer is None:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="A residue listing references a missing farmer.",
                )
            items.append(
                {
                    **recommendation,
                    "residue_id": str(listing.id),
                    "requirement_id": str(requirement.id),
                    "buyer_requirement_id": str(requirement.id),
                    "owner_id": str(owner.id),
                    "farmer_name": farmer.name,
                    "location": farmer.location,
                    "district": farmer.district,
                    "state": farmer.state,
                    "field_clearing_deadline": listing.field_clearing_deadline,
                    "storage_conditions": listing.storage_conditions,
                }
            )
    return {"items": items}


@router.post("/pricing/recommendation")
def get_price_recommendation(
    payload: PriceRecommendationRequest,
    db: Session = Depends(get_db),
) -> dict:
    listing = db.get(ResidueListing, payload.listing_id)
    if listing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Residue listing not found.",
        )
    if not listing.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Price recommendation is unavailable for an inactive listing.",
        )

    market_listings = list(
        db.scalars(
            select(ResidueListing).where(
                ResidueListing.state == listing.state,
                ResidueListing.district == listing.district,
                ResidueListing.crop_type == listing.crop_type,
                ResidueListing.is_active.is_(True),
            )
        ).all()
    )
    market_requirements = list(
        db.scalars(
            select(BuyerRequirement)
            .join(Owner, BuyerRequirement.owner_id == Owner.id)
            .where(
                Owner.state == listing.state,
                Owner.district == listing.district,
                BuyerRequirement.crop_type == listing.crop_type,
                BuyerRequirement.is_active.is_(True),
            )
        ).all()
    )
    committed_orders = _committed_orders(
        db,
        listing_ids=[row.id for row in market_listings],
        requirement_ids=[row.id for row in market_requirements],
    )
    committed_listings, committed_requirements = quantities_consumed_by_record(
        committed_orders
    )

    available_by_listing = {
        row.id: _remaining_quantity(
            row.available_quantity_t,
            committed_listings.get(row.id, Decimal("0")),
        )
        for row in market_listings
    }
    available_by_requirement = {
        row.id: _remaining_quantity(
            row.quantity_t,
            committed_requirements.get(row.id, Decimal("0")),
        )
        for row in market_requirements
    }
    target_quantity = available_by_listing.get(listing.id, Decimal("0"))
    if target_quantity <= 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No uncommitted quantity remains in this listing.",
        )

    farmer_listing = {
        "listing_id": str(listing.id),
        "crop_type": listing.crop_type,
        "available_quantity_t": float(target_quantity),
        "clearance_deadline": listing.field_clearing_deadline,
        "harvest_date": listing.harvest_date,
        "storage_condition": _pricing_storage_condition(
            listing.storage_conditions
        ),
        "is_active": listing.is_active,
    }
    buyers = [
        {
            "buyer_id": str(requirement.id),
            "buyer_requirement_id": str(requirement.id),
            "accepted_crop_types": [requirement.crop_type],
            "required_quantity_t": float(
                available_by_requirement[requirement.id]
            ),
            "offered_price_per_tonne": float(
                requirement.price_per_tonne_inr
            ),
            "collection_date": requirement.deadline,
            "is_active": (
                requirement.is_active
                and available_by_requirement[requirement.id] > 0
            ),
            "expires_on": requirement.deadline,
        }
        for requirement in market_requirements
    ]
    supply = [
        {
            "listing_id": str(row.id),
            "crop_type": row.crop_type,
            "available_quantity_t": float(available_by_listing[row.id]),
            "clearance_deadline": row.field_clearing_deadline,
            "is_active": (
                row.is_active and available_by_listing[row.id] > 0
            ),
        }
        for row in market_listings
    ]
    try:
        return recommend_dynamic_price(
            farmer_listing,
            buyers,
            supply,
            calculation_date=payload.calculation_date,
        )
    except (TypeError, ValueError) as error:
        _service_data_error(
            "Price recommendation is temporarily unavailable due to invalid marketplace data.",
            error,
        )


@router.get("/impact")
def get_impact_summary(db: Session = Depends(get_db)) -> dict:
    rows = db.execute(
        select(Order, ResidueListing, OrderSettlement)
        .join(ResidueListing, Order.residue_id == ResidueListing.id)
        .outerjoin(OrderSettlement, OrderSettlement.order_id == Order.id)
        .where(
            Order.status == "completed",
            Order.delivery_confirmed.is_(True),
        )
        .order_by(Order.completed_at.asc(), Order.id.asc())
    ).all()
    transactions = []
    for order, listing, settlement in rows:
        transaction = {
            "transaction_id": str(order.id),
            "status": order.status,
            "crop_type": listing.crop_type,
            "delivery_confirmed": order.delivery_confirmed,
            "actual_quantity_delivered_t": float(
                order.actual_quantity_delivered_t
            ),
            "completed_at": order.completed_at,
            "actual_price_per_tonne_inr": float(
                settlement.agreed_price_per_tonne_inr
                if settlement is not None
                else order.offered_price_per_tonne_inr
            ),
        }
        if settlement is not None:
            transaction.update(
                {
                    "farmer_commission_rate_pct": float(
                        settlement.farmer_commission_rate_pct
                    ),
                    "buyer_commission_rate_pct": float(
                        settlement.owner_commission_rate_pct
                    ),
                    "farmer_commission_inr": float(
                        settlement.farmer_commission_inr
                    ),
                    "buyer_commission_inr": float(
                        settlement.owner_commission_inr
                    ),
                    "total_platform_commission_inr": float(
                        settlement.total_platform_commission_inr
                    ),
                }
            )
        transactions.append(transaction)
    try:
        return calculate_impact(transactions)
    except (TypeError, ValueError) as error:
        _service_data_error(
            "Impact summary is temporarily unavailable due to invalid transaction data.",
            error,
        )
