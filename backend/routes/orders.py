import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from typing import Any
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
    OrderPickup,
    OrderPickupEvent,
    OrderSettlement,
    Owner,
    ResidueListing,
    utc_now,
)
from backend.schemas import (
    OrderCreate,
    OrderList,
    OrderPickupAction,
    OrderPickupEventRead,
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
PICKUP_OTP_TTL = timedelta(minutes=30)
PICKUP_OTP_MAX_ATTEMPTS = 5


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


def _read_order(
    db: Session,
    order: Order,
) -> OrderRead:
    listing = db.get(ResidueListing, order.residue_id)
    farmer = db.get(Farmer, order.farmer_id)
    owner = db.get(Owner, order.owner_id)
    if listing is None or farmer is None or owner is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Order references missing marketplace data.",
        )
    settlement = db.get(OrderSettlement, order.id)
    pickup_record = db.get(OrderPickup, order.id)
    pickup_state = (
        dict(pickup_record.state)
        if pickup_record is not None
        else None
    )
    pickup_events = db.scalars(
        select(OrderPickupEvent)
        .where(OrderPickupEvent.order_id == order.id)
        .order_by(OrderPickupEvent.created_at.asc(), OrderPickupEvent.id.asc())
    ).all()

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
        pickup=pickup_state,
        pickup_events=[
            OrderPickupEventRead.model_validate(event)
            for event in pickup_events
        ],
        settlement=(
            OrderSettlementRead.model_validate(settlement)
            if settlement is not None
            else None
        ),
    )


def _pickup_record(db: Session, order: Order) -> OrderPickup:
    pickup = db.get(OrderPickup, order.id)
    if pickup is None:
        pickup = OrderPickup(
            order_id=order.id,
            state={
                "stage": "inspection",
                "owner_weight_confirmed": False,
                "farmer_weight_confirmed": False,
            },
        )
        db.add(pickup)
        db.flush()
    return pickup


def _add_pickup_event(
    db: Session,
    *,
    order: Order,
    payload: OrderPickupAction,
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        OrderPickupEvent(
            order_id=order.id,
            action=payload.action,
            actor_role=payload.actor_role,
            actor_id=payload.actor_id,
            details=details or {},
        )
    )


def _issue_pickup_otp(pickup: OrderPickup) -> str:
    otp = f"{secrets.randbelow(1_000_000):06d}"
    pickup.pickup_otp_hash = sha256(otp.encode("ascii")).hexdigest()
    pickup.pickup_otp_expires_at = utc_now() + PICKUP_OTP_TTL
    pickup.pickup_otp_attempts = 0
    return otp


def _save_order_settlement(db: Session, order: Order, quantity_t: float) -> None:
    commission = calculate_transaction_commission(
        quantity_t=quantity_t,
        agreed_price_per_tonne_inr=float(order.offered_price_per_tonne_inr),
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
                str(commission["farmer_proceeds_before_other_expenses_inr"])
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


def _update_inventory_availability(db: Session, order: Order) -> None:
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
    listing.is_active = _remaining_listing_quantity(db, listing) > 0
    requirement.is_active = _remaining_requirement_quantity(db, requirement) > 0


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
    return OrderList(
        items=[_read_order(db, order) for order in orders]
    )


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
    if payload.status == "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Use the pickup OTP workflow to complete an accepted order.",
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
            db.add(
                OrderPickup(
                    order_id=order.id,
                    state={
                        "stage": "inspection",
                        "owner_weight_confirmed": False,
                        "farmer_weight_confirmed": False,
                    },
                )
            )
            db.add(
                OrderPickupEvent(
                    order_id=order.id,
                    action="order_accepted",
                    actor_role=payload.actor_role,
                    actor_id=payload.actor_id,
                    details={},
                )
            )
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

    else:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot change order status from {order.status} to {payload.status}.",
        )

    db.commit()
    db.refresh(order)
    return _read_order(db, order)


@router.patch("/orders/{order_id}/pickup", response_model=OrderRead)
def update_order_pickup(
    order_id: UUID,
    payload: OrderPickupAction,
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
    if order.status != "accepted":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Pickup steps are available only for accepted orders.",
        )
    expected_actor_id = (
        order.farmer_id if payload.actor_role == "farmer" else order.owner_id
    )
    if payload.actor_id != expected_actor_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The actor is not a participant in this order.",
        )

    pickup = _pickup_record(db, order)
    state = dict(pickup.state)
    stage = state.get("stage", "inspection")
    details: dict[str, Any] = {}
    issued_otp: str | None = None

    if payload.action == "inspection_passed":
        if payload.actor_role != "owner":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the buyer can submit the inspection checklist.",
            )
        if stage != "inspection":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Inspection has already been completed.",
            )
        if payload.checklist is None or not all(payload.checklist):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="All inspection checklist items must pass before loading.",
            )
        state.update(
            {
                "stage": "funds",
                "inspection_status": "passed",
                "checklist": payload.checklist,
                "inspected_at": utc_now().isoformat(),
            }
        )
        details = {"checklist": payload.checklist}

    elif payload.action == "inspection_rejected":
        if payload.actor_role != "owner":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the buyer can reject the inspection.",
            )
        if stage != "inspection":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Inspection has already been completed.",
            )
        state.update(
            {
                "stage": "inspection_rejected",
                "inspection_status": "rejected",
                "checklist": payload.checklist,
                "reject_reason": payload.reason,
                "payout_status": "paused",
            }
        )
        order.status = "cancelled"
        db.flush()
        _update_inventory_availability(db, order)
        details = {"reason": payload.reason, "checklist": payload.checklist}

    elif payload.action == "secure_funds_demo":
        if payload.actor_role != "owner":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the buyer can record the simulated payment.",
            )
        if stage != "funds" or state.get("inspection_status") != "passed":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Pass the pickup inspection before recording demo funds.",
            )
        accepted_quantity = order.accepted_quantity_t
        if accepted_quantity is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Accepted order is missing its agreed quantity.",
            )
        amount = calculate_transaction_commission(
            quantity_t=float(accepted_quantity),
            agreed_price_per_tonne_inr=float(order.offered_price_per_tonne_inr),
            farmer_commission_rate_pct=2.5,
            buyer_commission_rate_pct=2.5,
        )["buyer_total_payable_inr"]
        payment_ref = f"DEMO-{secrets.token_hex(5).upper()}"
        state.update(
            {
                "stage": "weigh",
                "funds_status": "secured_simulated",
                "payment_status": "paid_simulated",
                "payment_method": payload.payment_method,
                "payment_amount_inr": amount,
                "payment_ref": payment_ref,
                "payment_at": utc_now().isoformat(),
                "payout_status": "held_simulated",
            }
        )
        details = {
            "payment_method": payload.payment_method,
            "payment_amount_inr": amount,
            "payment_ref": payment_ref,
            "demo_only": True,
        }

    elif payload.action == "record_weights":
        if stage != "weigh":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Record weights only after inspection and simulated funds.",
            )
        if state.get("payment_status") != "paid_simulated":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Record the simulated buyer payment before weighing/loading.",
            )
        empty_weight = Decimal(str(payload.empty_weight_t))
        loaded_weight = Decimal(str(payload.loaded_weight_t))
        if loaded_weight <= empty_weight:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Loaded truck weight must exceed empty truck weight.",
            )
        net_weight = (loaded_weight - empty_weight).quantize(Decimal("0.001"))
        if net_weight <= 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Net delivered weight must be greater than zero.",
            )
        if (
            order.accepted_quantity_t is None
            or net_weight > order.accepted_quantity_t
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Net delivered weight cannot exceed the agreed quantity.",
            )
        state.update(
            {
                "empty_weight_t": float(empty_weight),
                "loaded_weight_t": float(loaded_weight),
                "net_weight_t": float(net_weight),
                "owner_weight_confirmed": payload.actor_role == "owner",
                "farmer_weight_confirmed": payload.actor_role == "farmer",
            }
        )
        details = {
            "empty_weight_t": float(empty_weight),
            "loaded_weight_t": float(loaded_weight),
            "net_weight_t": float(net_weight),
        }

    elif payload.action == "confirm_weight":
        if stage != "weigh" or state.get("net_weight_t") is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Both truck weights must be recorded before confirmation.",
            )
        state[f"{payload.actor_role}_weight_confirmed"] = True
        if (
            state.get("owner_weight_confirmed")
            and state.get("farmer_weight_confirmed")
        ):
            state["stage"] = "otp"
            state["weight_confirmed_at"] = utc_now().isoformat()
        details = {"net_weight_t": state["net_weight_t"]}

    elif payload.action == "issue_pickup_otp":
        if payload.actor_role != "farmer":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the farmer can request a pickup OTP.",
            )
        if stage != "otp" or pickup.otp_verified_at is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A pickup OTP can be issued only after both parties confirm weight.",
            )
        issued_otp = _issue_pickup_otp(pickup)
        details = {"issued": True}

    elif payload.action == "verify_pickup_otp":
        if payload.actor_role != "owner":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the buyer can verify the farmer's pickup OTP.",
            )
        if (
            stage != "otp"
            or state.get("payment_status") != "paid_simulated"
            or not state.get("owner_weight_confirmed")
            or not state.get("farmer_weight_confirmed")
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Pickup is not ready for OTP verification.",
            )
        if (
            pickup.pickup_otp_hash is None
            or pickup.pickup_otp_expires_at is None
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Request a new pickup OTP from the farmer.",
            )
        expiry = pickup.pickup_otp_expires_at
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if expiry <= utc_now():
            pickup.pickup_otp_hash = None
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="Pickup OTP expired. Ask the farmer to issue a new one.",
            )
        if pickup.pickup_otp_attempts >= PICKUP_OTP_MAX_ATTEMPTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many incorrect OTP attempts. Ask the farmer to issue a new one.",
            )
        supplied_hash = sha256(payload.otp.encode("ascii")).hexdigest()
        if not secrets.compare_digest(supplied_hash, pickup.pickup_otp_hash):
            pickup.pickup_otp_attempts += 1
            _add_pickup_event(
                db,
                order=order,
                payload=payload,
                details={"result": "incorrect"},
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Incorrect pickup OTP.",
            )

        quantity = Decimal(str(state["net_weight_t"]))
        pickup.pickup_otp_hash = None
        pickup.otp_verified_at = utc_now()
        state.update(
            {
                "stage": "done",
                "otp_verified": True,
                "otp_verified_at": pickup.otp_verified_at.isoformat(),
                "payout_status": "released_simulated",
            }
        )
        order.actual_quantity_delivered_t = quantity
        order.delivery_confirmed = True
        order.verified_quality_notes = (
            "Pickup inspection passed; truck weight confirmed and OTP "
            "verified (demo)."
        )
        order.completed_at = utc_now()
        order.status = "completed"
        _save_order_settlement(db, order, float(quantity))
        db.flush()
        _update_inventory_availability(db, order)
        details = {"result": "verified", "net_weight_t": float(quantity)}

    elif payload.action == "report_dispute":
        if stage in {"disputed", "inspection_rejected", "done"}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This order can no longer be disputed.",
            )
        state.update(
            {
                "stage": "disputed",
                "dispute_reason": payload.reason,
                "dispute_by": payload.actor_role,
                "dispute_at": utc_now().isoformat(),
                "payout_status": "paused",
            }
        )
        details = {"reason": payload.reason}

    pickup.state = state
    pickup.updated_at = utc_now()
    _add_pickup_event(db, order=order, payload=payload, details=details)
    db.commit()
    db.refresh(order)
    response = _read_order(db, order)
    if issued_otp is not None and response.pickup is not None:
        response.pickup["pickup_otp"] = issued_otp
    return response
