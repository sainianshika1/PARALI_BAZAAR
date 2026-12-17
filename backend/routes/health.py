import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.database import get_db


logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


@router.get("/health")
def liveness_check() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
def readiness_check(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        logger.exception("Database readiness check failed.")
        raise HTTPException(
            status_code=503,
            detail="Database is unavailable.",
        ) from error

    return {"status": "ok", "database": "connected"}
