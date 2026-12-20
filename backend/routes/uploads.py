"""FastAPI route for generating presigned S3 upload URLs."""

from __future__ import annotations

import logging
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from backend.services.quality_analyzer import MAX_IMAGE_BYTES
from backend.services.s3_service import (
    S3ConfigurationError,
    S3ServiceError,
    generate_presigned_download,
    generate_presigned_upload,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["uploads"])


class PresignUploadRequest(BaseModel):
    """Request body for generating a private S3 presigned POST upload."""

    listing_id: UUID
    content_type: Literal["image/jpeg", "image/png"]
    file_size_bytes: int = Field(gt=0, le=MAX_IMAGE_BYTES)


@router.post("/uploads/presign")
async def create_presigned_upload(payload: PresignUploadRequest) -> dict[str, Any]:
    """Generate a temporary presigned POST policy for direct JPEG/PNG upload to S3."""
    try:
        return await run_in_threadpool(
            generate_presigned_upload,
            str(payload.listing_id),
            payload.content_type,
            payload.file_size_bytes,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error
    except S3ConfigurationError as error:
        logger.exception("S3 upload service is not configured.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Image upload service is temporarily unavailable.",
        ) from error
    except S3ServiceError as error:
        logger.exception("Failed to generate presigned S3 upload URL.")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not prepare image upload.",
        ) from error


@router.get("/uploads/download")
async def create_presigned_download(
    listing_id: UUID = Query(...),
    object_key: str = Query(..., min_length=1, max_length=512),
) -> dict[str, Any]:
    """Generate a short-lived presigned GET URL to display a private S3 listing image."""
    try:
        return await run_in_threadpool(
            generate_presigned_download,
            str(listing_id),
            object_key,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error
    except S3ConfigurationError as error:
        logger.exception("S3 download service is not configured.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Image download service is temporarily unavailable.",
        ) from error
    except S3ServiceError as error:
        logger.exception("Failed to generate presigned S3 download URL.")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not load listing image.",
        ) from error
