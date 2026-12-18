import hmac
import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_db
from backend.models import Farmer, Owner
from backend.schemas import DemoOTPResponse, FarmerRead, OTPRequest, OTPVerify, OwnerRead


router = APIRouter(prefix="/auth", tags=["authentication"])


def _normalize_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) != 10:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Phone number must contain 10 digits.",
        )
    return digits


def _ensure_demo_auth_enabled() -> None:
    if settings.app_environment == "production":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Demo OTP authentication is disabled in production.",
        )


def _find_profile(role: str, phone: str, db: Session) -> Farmer | Owner:
    model = Farmer if role == "farmer" else Owner
    profile = db.scalar(select(model).where(model.contact == phone))
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No account found for this phone number. Please register first.",
        )
    return profile


@router.post("/request-otp", response_model=DemoOTPResponse)
def request_otp(
    payload: OTPRequest,
    db: Session = Depends(get_db),
) -> DemoOTPResponse:
    _ensure_demo_auth_enabled()
    phone = _normalize_phone(payload.phone)
    _find_profile(payload.role, phone, db)
    return DemoOTPResponse(phone=phone, demo_otp=settings.demo_otp)


@router.post("/verify-otp")
def verify_otp(
    payload: OTPVerify,
    db: Session = Depends(get_db),
) -> dict[str, dict]:
    _ensure_demo_auth_enabled()
    phone = _normalize_phone(payload.phone)
    if not hmac.compare_digest(payload.otp, settings.demo_otp):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect demo OTP.",
        )

    profile = _find_profile(payload.role, phone, db)
    if payload.role == "farmer":
        response_profile = FarmerRead.model_validate(profile)
    else:
        response_profile = OwnerRead.model_validate(profile)
    return {"profile": response_profile.model_dump(mode="json")}
