import asyncio
from datetime import date
from typing import Any

import httpx

from backend.main import app
from backend.routes import predictions
from backend.services.quality_analyzer import (
    MAX_IMAGE_BYTES,
    ImageAnalysisError,
    InvalidImageError,
)
from backend.services.risk_predictor import (
    ModelArtifactError,
    UnsupportedPredictionDateError,
    WeatherServiceError,
)


def request(method: str, path: str, body: dict[str, Any]) -> httpx.Response:
    async def send_request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            return await client.request(method, path, json=body)

    return asyncio.run(send_request())


def upload_image(image: bytes) -> httpx.Response:
    async def send_request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            return await client.post(
                "/quality/analyze",
                files={"file": ("sample.png", image, "image/png")},
            )

    return asyncio.run(send_request())


def test_residue_endpoint_passes_optional_recovery_inputs(
    monkeypatch,
) -> None:
    captured: dict[str, Any] = {}
    result = {"status": "gross_estimate_only"}

    def estimate(**kwargs: Any) -> dict[str, Any]:
        captured.update(kwargs)
        return result

    monkeypatch.setattr(predictions, "estimate_residue", estimate)

    response = request(
        "POST",
        "/predict/residue",
        {
            "crop_type": "Rice",
            "state": "Punjab",
            "district": "Ludhiana",
            "area_ha": 1.5,
        },
    )

    assert response.status_code == 200
    assert response.json() == result
    assert captured == {
        "crop_type": "Rice",
        "state": "Punjab",
        "district": "Ludhiana",
        "area_ha": 1.5,
        "recoverable_fraction": None,
        "recovery_source": None,
        "reserved_or_committed_t": None,
    }


def test_residue_endpoint_maps_service_validation_errors_to_422(
    monkeypatch,
) -> None:
    def estimate(**_kwargs: Any) -> dict[str, Any]:
        raise ValueError("No matching historical yield data.")

    monkeypatch.setattr(predictions, "estimate_residue", estimate)

    response = request(
        "POST",
        "/predict/residue",
        {
            "crop_type": "Rice",
            "state": "Punjab",
            "district": "Unknown",
            "area_ha": 1,
        },
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": "No matching historical yield data."
    }


def test_residue_endpoint_maps_missing_dependencies_to_503(
    monkeypatch,
) -> None:
    def estimate(**_kwargs: Any) -> dict[str, Any]:
        raise ImportError("pandas is missing")

    monkeypatch.setattr(predictions, "estimate_residue", estimate)

    response = request(
        "POST",
        "/predict/residue",
        {
            "crop_type": "Rice",
            "state": "Punjab",
            "district": "Ludhiana",
            "area_ha": 1,
        },
    )

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Residue estimation is temporarily unavailable."
    }


def test_risk_endpoint_returns_service_payload_without_relabeling(
    monkeypatch,
) -> None:
    result = {"risk_level": "Elevated", "fire_risk_probability": 0.6}
    captured: dict[str, Any] = {}

    def predict(**kwargs: Any) -> dict[str, Any]:
        captured.update(kwargs)
        return result

    monkeypatch.setattr(predictions, "predict_fire_risk", predict)

    response = request(
        "POST",
        "/predict/risk",
        {
            "latitude": 30.9,
            "longitude": 75.85,
            "prediction_date": "2026-12-19",
        },
    )

    assert response.status_code == 200
    assert response.json() == result
    assert captured == {
        "latitude": 30.9,
        "longitude": 75.85,
        "prediction_date": date(2026, 12, 19),
    }


def test_risk_endpoint_maps_unsupported_weather_date_to_422(
    monkeypatch,
) -> None:
    def predict(**_kwargs: Any) -> dict[str, Any]:
        raise UnsupportedPredictionDateError("date is not available")

    monkeypatch.setattr(predictions, "predict_fire_risk", predict)

    response = request(
        "POST",
        "/predict/risk",
        {"latitude": 30.9, "longitude": 75.85},
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": "Weather data is unavailable for the requested date."
    }


def test_risk_endpoint_maps_weather_timeouts_to_504(
    monkeypatch,
) -> None:
    def predict(**_kwargs: Any) -> dict[str, Any]:
        try:
            raise TimeoutError("upstream timeout")
        except TimeoutError as cause:
            raise WeatherServiceError("Weather request timed out.") from cause

    monkeypatch.setattr(predictions, "predict_fire_risk", predict)

    response = request(
        "POST",
        "/predict/risk",
        {"latitude": 30.9, "longitude": 75.85},
    )

    assert response.status_code == 504
    assert response.json() == {"detail": "The weather service timed out."}


def test_risk_endpoint_does_not_expose_model_failure_details(
    monkeypatch,
) -> None:
    def predict(**_kwargs: Any) -> dict[str, Any]:
        raise ModelArtifactError("private model path is unavailable")

    monkeypatch.setattr(predictions, "predict_fire_risk", predict)

    response = request(
        "POST",
        "/predict/risk",
        {"latitude": 30.9, "longitude": 75.85},
    )

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Fire-risk prediction is temporarily unavailable."
    }


def test_image_endpoint_returns_visual_analysis_payload(monkeypatch) -> None:
    captured: list[bytes] = []
    result = {"status": "visual_metrics_only"}

    def analyze(image_bytes: bytes) -> dict[str, Any]:
        captured.append(image_bytes)
        return result

    monkeypatch.setattr(predictions, "analyze_quality", analyze)

    response = upload_image(b"image bytes")

    assert response.status_code == 200
    assert response.json() == result
    assert captured == [b"image bytes"]


def test_image_endpoint_maps_invalid_images_to_422(monkeypatch) -> None:
    def analyze(_image_bytes: bytes) -> dict[str, Any]:
        raise InvalidImageError("The uploaded image is invalid.")

    monkeypatch.setattr(predictions, "analyze_quality", analyze)

    response = upload_image(b"invalid image")

    assert response.status_code == 422
    assert response.json() == {"detail": "The uploaded image is invalid."}


def test_image_endpoint_maps_analyzer_failures_to_503(monkeypatch) -> None:
    def analyze(_image_bytes: bytes) -> dict[str, Any]:
        raise ImageAnalysisError("private OpenCV processing details")

    monkeypatch.setattr(predictions, "analyze_quality", analyze)

    response = upload_image(b"valid-looking image")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Image analysis is temporarily unavailable."
    }


def test_image_endpoint_rejects_oversized_upload_before_analysis(
    monkeypatch,
) -> None:
    called = False

    def analyze(image_bytes: bytes) -> dict[str, Any]:
        nonlocal called
        called = True
        return {}

    monkeypatch.setattr(predictions, "analyze_quality", analyze)

    response = upload_image(b"x" * (MAX_IMAGE_BYTES + 1))

    assert response.status_code == 413
    assert not called
