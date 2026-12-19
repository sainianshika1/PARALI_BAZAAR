import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Farmer(Base):
    __tablename__ = "farmers"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    contact: Mapped[str] = mapped_column(String(25), unique=True, index=True)
    location: Mapped[str] = mapped_column(String(150), nullable=False)
    district: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class Owner(Base):
    __tablename__ = "owners"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    industry_name: Mapped[str] = mapped_column(String(100), nullable=False)
    industry_type: Mapped[str] = mapped_column(String(100), nullable=False)
    contact: Mapped[str] = mapped_column(String(25), unique=True, index=True)
    location: Mapped[str] = mapped_column(String(150), nullable=False)
    district: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class ResidueListing(Base):
    __tablename__ = "residue_listings"
    __table_args__ = (
        CheckConstraint(
            "available_quantity_t > 0",
            name="ck_residue_available_quantity_positive",
        ),
        CheckConstraint(
            "asking_price_per_tonne_inr >= 0",
            name="ck_residue_asking_price_nonnegative",
        ),
        CheckConstraint(
            "area_ha IS NULL OR area_ha > 0",
            name="ck_residue_area_positive",
        ),
        CheckConstraint(
            "field_clearing_deadline >= harvest_date",
            name="ck_residue_clearance_after_harvest",
        ),
        CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR "
            "(latitude IS NOT NULL AND longitude IS NOT NULL)",
            name="ck_residue_coordinates_pair",
        ),
        CheckConstraint(
            "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",
            name="ck_residue_latitude_range",
        ),
        CheckConstraint(
            "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
            name="ck_residue_longitude_range",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    farmer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("farmers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    crop_type: Mapped[str] = mapped_column(String(40), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    district: Mapped[str] = mapped_column(String(100), nullable=False)
    area_ha: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    estimated_generated_residue_t: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 3)
    )
    available_quantity_t: Mapped[Decimal] = mapped_column(
        Numeric(12, 3),
        nullable=False,
    )
    asking_price_per_tonne_inr: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )
    harvest_date: Mapped[date] = mapped_column(Date, nullable=False)
    field_clearing_deadline: Mapped[date] = mapped_column(Date, nullable=False)
    storage_conditions: Mapped[str] = mapped_column(String(80), nullable=False)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    image_reference: Mapped[str | None] = mapped_column(Text)
    risk_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    risk_analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    visual_analysis_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    visual_analyzed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class BuyerRequirement(Base):
    __tablename__ = "buyer_requirements"
    __table_args__ = (
        CheckConstraint("quantity_t > 0", name="ck_requirement_quantity_positive"),
        CheckConstraint(
            "price_per_tonne_inr > 0",
            name="ck_requirement_price_positive",
        ),
        CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR "
            "(latitude IS NOT NULL AND longitude IS NOT NULL)",
            name="ck_requirement_coordinates_pair",
        ),
        CheckConstraint(
            "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",
            name="ck_requirement_latitude_range",
        ),
        CheckConstraint(
            "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
            name="ck_requirement_longitude_range",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("owners.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    crop_type: Mapped[str] = mapped_column(String(40), nullable=False)
    quantity_t: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    price_per_tonne_inr: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    deadline: Mapped[date] = mapped_column(Date, nullable=False)
    quality_requirements: Mapped[str] = mapped_column(Text, nullable=False)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('offered', 'accepted', 'rejected', 'cancelled', 'completed')",
            name="ck_order_status",
        ),
        CheckConstraint(
            "offered_quantity_t > 0",
            name="ck_order_offered_quantity_positive",
        ),
        CheckConstraint(
            "accepted_quantity_t IS NULL OR accepted_quantity_t > 0",
            name="ck_order_accepted_quantity_positive",
        ),
        CheckConstraint(
            "actual_quantity_delivered_t IS NULL OR actual_quantity_delivered_t >= 0",
            name="ck_order_delivered_quantity_positive",
        ),
        CheckConstraint(
            "offered_price_per_tonne_inr >= 0",
            name="ck_order_offered_price_nonnegative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    residue_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("residue_listings.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    requirement_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("buyer_requirements.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    farmer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("farmers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("owners.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    offered_quantity_t: Mapped[Decimal] = mapped_column(
        Numeric(12, 3),
        nullable=False,
    )
    accepted_quantity_t: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    actual_quantity_delivered_t: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 3)
    )
    offered_price_per_tonne_inr: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(30),
        default="offered",
        nullable=False,
    )
    delivery_confirmed: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    verified_quality_notes: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class OrderPickup(Base):
    __tablename__ = "order_pickups"

    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    state: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    pickup_otp_hash: Mapped[str | None] = mapped_column(String(64))
    pickup_otp_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    pickup_otp_attempts: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    otp_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class OrderPickupEvent(Base):
    __tablename__ = "order_pickup_events"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(10), nullable=False)
    actor_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )


class OrderSettlement(Base):
    __tablename__ = "order_settlements"
    __table_args__ = (
        CheckConstraint(
            "gross_transaction_value_inr >= 0",
            name="ck_settlement_gross_value_nonnegative",
        ),
        CheckConstraint(
            "farmer_commission_inr >= 0",
            name="ck_settlement_farmer_commission_nonnegative",
        ),
        CheckConstraint(
            "owner_commission_inr >= 0",
            name="ck_settlement_owner_commission_nonnegative",
        ),
        CheckConstraint(
            "total_platform_commission_inr >= 0",
            name="ck_settlement_platform_commission_nonnegative",
        ),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    agreed_price_per_tonne_inr: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )
    gross_transaction_value_inr: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )
    farmer_commission_rate_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        nullable=False,
    )
    owner_commission_rate_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        nullable=False,
    )
    farmer_commission_inr: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )
    owner_commission_inr: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )
    farmer_proceeds_before_other_expenses_inr: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )
    owner_total_payable_inr: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )
    total_platform_commission_inr: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
