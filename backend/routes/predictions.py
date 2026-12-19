import logging
import socket
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from starlette.concurrency import run_in_threadpool

from backend.schemas import FireRiskRequest, ResidueEstimateRequest
from backend.services.quality_analyzer import (
    MAX_IMAGE_BYTES,
    ImageAnalysisError,
    InvalidImageError,
    analyze_quality,
)
from backend.services.residue_estimator import estimate_residue
from backend.services.risk_predictor import (
    ModelArtifactError,
    RiskPredictionError,
    UnsupportedPredictionDateError,
    WeatherServiceError,
    predict_fire_risk,
)


logger = logging.getLogger(__name__)
router = APIRouter(tags=["predictions"])


@router.post("/predict/residue")
def predict_residue(payload: ResidueEstimateRequest) -> dict[str, Any]:
    try:
        return estimate_residue(**payload.model_dump())
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error
    except (OSError, ImportError) as error:
        logger.exception("Residue estimation data or dependencies are unavailable.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Residue estimation is temporarily unavailable.",
        ) from error


@router.post("/predict/risk")
def predict_risk(payload: FireRiskRequest) -> dict[str, Any]:
    try:
        return predict_fire_risk(
            latitude=payload.latitude,
            longitude=payload.longitude,
            prediction_date=payload.prediction_date,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error
    except UnsupportedPredictionDateError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Weather data is unavailable for the requested date.",
        ) from error
    except ModelArtifactError as error:
        logger.exception("The fire-risk model is unavailable or incompatible.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Fire-risk prediction is temporarily unavailable.",
        ) from error
    except WeatherServiceError as error:
        if _is_timeout(error):
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="The weather service timed out.",
            ) from error
        logger.warning("Weather service request failed: %s", error)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Weather data could not be retrieved.",
        ) from error
    except RiskPredictionError as error:
        logger.exception("Fire-risk prediction failed.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Fire-risk prediction is temporarily unavailable.",
        ) from error


def _is_timeout(error: BaseException) -> bool:
    cause = error.__cause__
    while cause is not None:
        if isinstance(cause, (TimeoutError, socket.timeout)):
            return True
        cause = cause.__cause__
    return False


@router.post("/quality/analyze")
async def analyze_uploaded_image(
    file: UploadFile = File(...),
) -> dict[str, Any]:
    try:
        image_bytes = await file.read(MAX_IMAGE_BYTES + 1)
        if len(image_bytes) > MAX_IMAGE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="The uploaded image exceeds the 10 MiB limit.",
            )
        return await run_in_threadpool(analyze_quality, image_bytes)
    except InvalidImageError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error
    except ImageAnalysisError as error:
        logger.exception("Image analysis is unavailable.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Image analysis is temporarily unavailable.",
        ) from error
    finally:
        await file.close()
