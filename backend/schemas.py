from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator


CropType = Literal["Rice", "Wheat", "Maize", "Barley"]


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class FarmerCreate(APIModel):
    name: str = Field(min_length=1, max_length=100)
    contact: str = Field(min_length=1, max_length=25)
    location: str = Field(min_length=1, max_length=150)
    district: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=1, max_length=100)


class FarmerRead(FarmerCreate):
    id: UUID
    created_at: datetime
    updated_at: datetime


class OwnerCreate(APIModel):
    industry_name: str = Field(min_length=1, max_length=100)
    industry_type: str = Field(min_length=1, max_length=100)
    contact: str = Field(min_length=1, max_length=25)
    location: str = Field(min_length=1, max_length=150)
    district: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=1, max_length=100)


class OwnerRead(OwnerCreate):
    id: UUID
    created_at: datetime
    updated_at: datetime


class ResidueListingCreate(APIModel):
    farmer_id: UUID
    crop_type: CropType
    state: str = Field(min_length=1, max_length=100)
    district: str = Field(min_length=1, max_length=100)
    land_area_ha: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    available_quantity_t: float = Field(gt=0, allow_inf_nan=False)
    asking_price_per_tonne_inr: float = Field(ge=0, allow_inf_nan=False)
    harvest_date: date
    field_clearing_deadline: date
    storage_conditions: str = Field(min_length=1, max_length=80)
    latitude: float | None = Field(default=None, ge=-90, le=90, allow_inf_nan=False)
    longitude: float | None = Field(
        default=None,
        ge=-180,
        le=180,
        allow_inf_nan=False,
    )
    image_reference: str | None = None

    @model_validator(mode="after")
    def validate_listing(self) -> "ResidueListingCreate":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together.")
        if self.field_clearing_deadline < self.harvest_date:
            raise ValueError("field_clearing_deadline cannot be before harvest_date.")
        return self


class ResidueListingRead(APIModel):
    id: UUID
    farmer_id: UUID
    crop_type: CropType
    state: str
    district: str
    land_area_ha: float | None = Field(validation_alias="area_ha")
    estimated_generated_residue_t: float | None
    available_quantity_t: float
    asking_price_per_tonne_inr: float
    harvest_date: date
    field_clearing_deadline: date
    storage_conditions: str
    latitude: float | None
    longitude: float | None
    image_reference: str | None
    risk_snapshot: dict[str, Any] | None
    risk_analyzed_at: datetime | None
    visual_analysis_snapshot: dict[str, Any] | None
    visual_analyzed_at: datetime | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ResidueListingList(APIModel):
    items: list[ResidueListingRead]


class BuyerRequirementCreate(APIModel):
    owner_id: UUID
    crop_type: CropType
    quantity: float = Field(gt=0, allow_inf_nan=False)
    price: float = Field(gt=0, allow_inf_nan=False)
    deadline: date
    quality_requirements: str = Field(min_length=1)
    latitude: float | None = Field(default=None, ge=-90, le=90, allow_inf_nan=False)
    longitude: float | None = Field(
        default=None,
        ge=-180,
        le=180,
        allow_inf_nan=False,
    )

    @model_validator(mode="after")
    def validate_coordinates(self) -> "BuyerRequirementCreate":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together.")
        return self


class BuyerRequirementRead(APIModel):
    id: UUID
    owner_id: UUID
    crop_type: CropType
    quantity: float
    price: float
    deadline: date
    quality_requirements: str
    latitude: float | None
    longitude: float | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class BuyerRequirementList(APIModel):
    items: list[BuyerRequirementRead]


class OTPRequest(APIModel):
    role: Literal["farmer", "owner"]
    phone: str = Field(min_length=10, max_length=25)


class OTPVerify(OTPRequest):
    otp: str = Field(min_length=4, max_length=6)


class DemoOTPResponse(APIModel):
    phone: str
    demo_otp: str
    delivery: Literal["development_only"] = "development_only"


class OrderCreate(APIModel):
    owner_id: UUID
    residue_id: UUID
    requirement_id: UUID
    offered_quantity_t: float = Field(
        gt=0,
        allow_inf_nan=False,
        validation_alias=AliasChoices(
            "offered_quantity_t",
            "accepted_quantity",
        ),
    )
    offered_price_per_tonne_inr: float = Field(
        ge=0,
        allow_inf_nan=False,
        validation_alias=AliasChoices(
            "offered_price_per_tonne_inr",
            "offered_price",
        ),
    )


class OrderStatusUpdate(APIModel):
    status: Literal["accepted", "rejected", "cancelled", "completed"]
    actor_role: Literal["farmer", "owner"]
    actor_id: UUID
    actual_quantity_delivered_t: float | None = Field(
        default=None,
        gt=0,
        allow_inf_nan=False,
    )
    verified_quality_notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_delivery_fields(self) -> "OrderStatusUpdate":
        if self.status == "completed" and self.actual_quantity_delivered_t is None:
            raise ValueError(
                "actual_quantity_delivered_t is required to complete an order."
            )
        if self.status != "completed" and (
            self.actual_quantity_delivered_t is not None
            or self.verified_quality_notes is not None
        ):
            raise ValueError(
                "Delivery details can only be supplied when completing an order."
            )
        return self


class OrderPickupAction(APIModel):
    action: Literal[
        "inspection_passed",
        "inspection_rejected",
        "secure_funds_demo",
        "record_weights",
        "confirm_weight",
        "issue_pickup_otp",
        "verify_pickup_otp",
        "report_dispute",
    ]
    actor_role: Literal["farmer", "owner"]
    actor_id: UUID
    checklist: list[bool] | None = Field(
        default=None,
        min_length=4,
        max_length=4,
    )
    reason: str | None = Field(default=None, min_length=1, max_length=500)
    payment_method: Literal["upi", "bank_transfer", "escrow_wallet"] | None = None
    empty_weight_t: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    loaded_weight_t: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    otp: str | None = Field(default=None, pattern=r"^\d{6}$")

    @model_validator(mode="after")
    def validate_action_fields(self) -> "OrderPickupAction":
        if self.action in {"inspection_passed", "inspection_rejected"}:
            if self.checklist is None:
                raise ValueError("checklist is required for an inspection action.")
        if self.action == "inspection_rejected" and not self.reason:
            raise ValueError("reason is required when rejecting an inspection.")
        if self.action == "secure_funds_demo" and self.payment_method is None:
            raise ValueError("payment_method is required to record demo funds.")
        if self.action == "record_weights" and (
            self.empty_weight_t is None or self.loaded_weight_t is None
        ):
            raise ValueError("Both empty and loaded truck weights are required.")
        if self.action == "verify_pickup_otp" and self.otp is None:
            raise ValueError("A six-digit pickup OTP is required.")
        if self.action == "report_dispute" and not self.reason:
            raise ValueError("reason is required when reporting a dispute.")
        return self


class OrderSettlementRead(APIModel):
    agreed_price_per_tonne_inr: float
    gross_transaction_value_inr: float
    farmer_commission_rate_pct: float
    owner_commission_rate_pct: float
    farmer_commission_inr: float
    owner_commission_inr: float
    farmer_proceeds_before_other_expenses_inr: float
    owner_total_payable_inr: float
    total_platform_commission_inr: float
    currency: Literal["INR"]
    calculated_at: datetime


class OrderPickupEventRead(APIModel):
    action: str
    actor_role: Literal["farmer", "owner"]
    actor_id: UUID
    details: dict[str, Any]
    created_at: datetime


class OrderRead(APIModel):
    id: UUID
    residue_id: UUID
    requirement_id: UUID
    farmer_id: UUID
    owner_id: UUID
    crop_type: CropType
    farmer_name: str
    owner_name: str
    offered_quantity_t: float
    accepted_quantity_t: float | None
    actual_quantity_delivered_t: float | None
    offered_price_per_tonne_inr: float
    status: Literal["offered", "accepted", "rejected", "cancelled", "completed"]
    delivery_confirmed: bool
    verified_quality_notes: str | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    accepted_quantity: float
    offered_price: float
    pickup: dict[str, Any] | None = None
    pickup_events: list[OrderPickupEventRead] = Field(default_factory=list)
    settlement: OrderSettlementRead | None = None


class OrderList(APIModel):
    items: list[OrderRead]


class PriceRecommendationRequest(APIModel):
    listing_id: UUID
    calculation_date: date | None = None


class ResidueEstimateRequest(APIModel):
    crop_type: CropType
    state: str = Field(min_length=1, max_length=100)
    district: str = Field(min_length=1, max_length=100)
    area_ha: float = Field(gt=0, allow_inf_nan=False)
    recoverable_fraction: float | None = Field(
        default=None,
        ge=0,
        le=1,
        allow_inf_nan=False,
    )
    recovery_source: str | None = Field(default=None, min_length=1, max_length=500)
    reserved_or_committed_t: float | None = Field(
        default=None,
        ge=0,
        allow_inf_nan=False,
    )


class FireRiskRequest(APIModel):
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)
    prediction_date: date | None = None
