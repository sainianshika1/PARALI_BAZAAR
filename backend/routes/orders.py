from datetime import datetime
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import (
    BuyerRequirement,
    Farmer,
    Order,
    OrderSettlement,
    Owner,
    ResidueListing,
    utc_now,
)
from backend.schemas import (
    OrderCreate,
    OrderList,
    OrderRead,
    OrderSettlementRead,
    OrderStatusUpdate,
)
from backend.services.earnings_calculator import calculate_transaction_commission
from backend.services.inventory import (
    RESERVING_STATUSES,
    quantity_consumed,
)


router = APIRouter(tags=["orders"])
INDIA_TIMEZONE = ZoneInfo("Asia/Kolkata")


def _related_orders(
    db: Session,
    *,
    residue_id: UUID | None = None,
    requirement_id: UUID | None = None,
) -> list[Order]:
    statement = select(Order)
    if residue_id is not None:
        statement = statement.where(Order.residue_id == residue_id)
    if requirement_id is not None:
        statement = statement.where(Order.requirement_id == requirement_id)
    statement = statement.where(Order.status.in_(RESERVING_STATUSES))
    return list(db.scalars(statement.with_for_update()).all())


def _remaining_listing_quantity(db: Session, listing: ResidueListing) -> Decimal:
    reserved = quantity_consumed(
        _related_orders(db, residue_id=listing.id)
    )
    return listing.available_quantity_t - reserved


def _remaining_requirement_quantity(
    db: Session,
    requirement: BuyerRequirement,
) -> Decimal:
    committed = quantity_consumed(
        _related_orders(db, requirement_id=requirement.id)
    )
    return requirement.quantity_t - committed


def _read_order(db: Session, order: Order) -> OrderRead:
    listing = db.get(ResidueListing, order.residue_id)
    farmer = db.get(Farmer, order.farmer_id)
    owner = db.get(Owner, order.owner_id)
    if listing is None or farmer is None or owner is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Order references missing marketplace data.",
        )
    settlement = db.get(OrderSettlement, order.id)

    return OrderRead(
        id=order.id,
        residue_id=order.residue_id,
        requirement_id=order.requirement_id,
        farmer_id=order.farmer_id,
        owner_id=order.owner_id,
        crop_type=listing.crop_type,
        farmer_name=farmer.name,
        owner_name=owner.industry_name,
        offered_quantity_t=float(order.offered_quantity_t),
        accepted_quantity_t=(
            float(order.accepted_quantity_t)
            if order.accepted_quantity_t is not None
            else None
        ),
        actual_quantity_delivered_t=(
            float(order.actual_quantity_delivered_t)
            if order.actual_quantity_delivered_t is not None
            else None
        ),
        offered_price_per_tonne_inr=float(order.offered_price_per_tonne_inr),
        status=order.status,
        delivery_confirmed=order.delivery_confirmed,
        verified_quality_notes=order.verified_quality_notes,
        completed_at=order.completed_at,
        created_at=order.created_at,
        updated_at=order.updated_at,
        accepted_quantity=float(
            order.accepted_quantity_t
            if order.accepted_quantity_t is not None
            else order.offered_quantity_t
        ),
        offered_price=float(order.offered_price_per_tonne_inr),
        settlement=(
            OrderSettlementRead.model_validate(settlement)
            if settlement is not None
            else None
        ),
    )


@router.post(
    "/orders",
    response_model=OrderRead,
    status_code=status.HTTP_201_CREATED,
)
def create_order_offer(
    payload: OrderCreate,
    db: Session = Depends(get_db),
) -> OrderRead:
    listing = db.scalar(
        select(ResidueListing)
        .where(ResidueListing.id == payload.residue_id)
        .with_for_update()
    )
    requirement = db.scalar(
        select(BuyerRequirement)
        .where(BuyerRequirement.id == payload.requirement_id)
        .with_for_update()
    )
    if listing is None or requirement is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Residue listing or buyer requirement not found.",
        )
    if requirement.owner_id != payload.owner_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The owner does not own this buyer requirement.",
        )
    if not listing.is_active or not requirement.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The listing or buyer requirement is no longer active.",
        )
    if listing.crop_type != requirement.crop_type:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The listing crop does not match the buyer requirement.",
        )
    if requirement.deadline > listing.field_clearing_deadline:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The collection deadline is after the field-clearing deadline.",
        )
    if requirement.deadline < datetime.now(INDIA_TIMEZONE).date():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The buyer requirement deadline has passed.",
        )

    remaining_listing = _remaining_listing_quantity(db, listing)
    remaining_requirement = _remaining_requirement_quantity(db, requirement)
    if payload.offered_quantity_t > min(
        remaining_listing,
        remaining_requirement,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The offered quantity exceeds currently available supply or demand.",
        )

    order = Order(
        residue_id=listing.id,
        requirement_id=requirement.id,
        farmer_id=listing.farmer_id,
        owner_id=requirement.owner_id,
        offered_quantity_t=Decimal(str(payload.offered_quantity_t)),
        offered_price_per_tonne_inr=Decimal(
            str(payload.offered_price_per_tonne_inr)
        ),
        status="offered",
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return _read_order(db, order)


@router.get("/orders", response_model=OrderList)
def list_orders(
    farmer_id: UUID | None = Query(default=None),
    owner_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
) -> OrderList:
    if (farmer_id is None) == (owner_id is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide exactly one of farmer_id or owner_id.",
        )
    statement = select(Order)
    if farmer_id is not None:
        statement = statement.where(Order.farmer_id == farmer_id)
    else:
        statement = statement.where(Order.owner_id == owner_id)
    orders = db.scalars(
        statement.order_by(Order.created_at.desc(), Order.id.asc())
    ).all()
    return OrderList(items=[_read_order(db, order) for order in orders])


@router.get("/orders/{order_id}", response_model=OrderRead)
def get_order(order_id: UUID, db: Session = Depends(get_db)) -> OrderRead:
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found.",
        )
    return _read_order(db, order)


@router.patch("/orders/{order_id}/status", response_model=OrderRead)
def update_order_status(
    order_id: UUID,
    payload: OrderStatusUpdate,
    db: Session = Depends(get_db),
) -> OrderRead:
    order = db.scalar(
        select(Order).where(Order.id == order_id).with_for_update()
    )
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found.",
        )

    if order.status == "offered" and payload.status in {"accepted", "rejected"}:
        if payload.actor_role != "farmer" or payload.actor_id != order.farmer_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the farmer for this order can accept or reject it.",
            )
        if payload.status == "accepted":
            listing = db.scalar(
                select(ResidueListing)
                .where(ResidueListing.id == order.residue_id)
                .with_for_update()
            )
            requirement = db.scalar(
                select(BuyerRequirement)
                .where(BuyerRequirement.id == order.requirement_id)
                .with_for_update()
            )
            if listing is None or requirement is None:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Order references missing marketplace data.",
                )
            remaining_listing = _remaining_listing_quantity(db, listing)
            remaining_requirement = _remaining_requirement_quantity(
                db,
                requirement,
            )
            if order.offered_quantity_t > min(
                remaining_listing,
                remaining_requirement,
            ):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="The offer can no longer be accepted because supply or demand changed.",
                )
            order.accepted_quantity_t = order.offered_quantity_t
            order.status = "accepted"
            if order.offered_quantity_t == remaining_listing:
                listing.is_active = False
            if order.offered_quantity_t == remaining_requirement:
                requirement.is_active = False
        else:
            order.status = "rejected"

    elif order.status == "offered" and payload.status == "cancelled":
        if payload.actor_role != "owner" or payload.actor_id != order.owner_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the owner who sent this offer can cancel it.",
            )
        order.status = "cancelled"

    elif order.status == "accepted" and payload.status == "completed":
        if payload.actor_role != "owner" or payload.actor_id != order.owner_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the owner for this order can complete it.",
            )
        delivered_quantity = payload.actual_quantity_delivered_t
        if delivered_quantity is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Actual delivered quantity is required to complete an order.",
            )
        if order.accepted_quantity_t is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Accepted order is missing its agreed quantity.",
            )
        if delivered_quantity > order.accepted_quantity_t:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "Delivered quantity cannot exceed the accepted quantity. "
                    "Agree an order amendment first."
                ),
            )
        listing = db.scalar(
            select(ResidueListing)
            .where(ResidueListing.id == order.residue_id)
            .with_for_update()
        )
        requirement = db.scalar(
            select(BuyerRequirement)
            .where(BuyerRequirement.id == order.requirement_id)
            .with_for_update()
        )
        if listing is None or requirement is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Order references missing marketplace data.",
            )
        order.actual_quantity_delivered_t = Decimal(
            str(delivered_quantity)
        )
        commission = calculate_transaction_commission(
            quantity_t=delivered_quantity,
            agreed_price_per_tonne_inr=float(
                order.offered_price_per_tonne_inr
            ),
            farmer_commission_rate_pct=2.5,
            buyer_commission_rate_pct=2.5,
        )
        db.add(
            OrderSettlement(
                order_id=order.id,
                agreed_price_per_tonne_inr=Decimal(
                    str(commission["agreed_price_per_tonne_inr"])
                ),
                gross_transaction_value_inr=Decimal(
                    str(commission["gross_transaction_value_inr"])
                ),
                farmer_commission_rate_pct=Decimal(
                    str(commission["farmer_commission_rate_pct"])
                ),
                owner_commission_rate_pct=Decimal(
                    str(commission["buyer_commission_rate_pct"])
                ),
                farmer_commission_inr=Decimal(
                    str(commission["farmer_commission_inr"])
                ),
                owner_commission_inr=Decimal(
                    str(commission["buyer_commission_inr"])
                ),
                farmer_proceeds_before_other_expenses_inr=Decimal(
                    str(
                        commission[
                            "farmer_proceeds_before_other_expenses_inr"
                        ]
                    )
                ),
                owner_total_payable_inr=Decimal(
                    str(commission["buyer_total_payable_inr"])
                ),
                total_platform_commission_inr=Decimal(
                    str(commission["total_platform_commission_inr"])
                ),
                currency=commission["currency"],
            )
        )
        order.delivery_confirmed = True
        order.verified_quality_notes = payload.verified_quality_notes
        order.completed_at = utc_now()
        order.status = "completed"
        db.flush()
        listing.is_active = _remaining_listing_quantity(db, listing) > 0
        requirement.is_active = _remaining_requirement_quantity(db, requirement) > 0

    else:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot change order status from {order.status} to {payload.status}.",
        )

    db.commit()
    db.refresh(order)
    return _read_order(db, order)
