"""Predict regional active-fire signal from location and Open-Meteo weather.

``risk_level`` is an easy-to-read label for the thresholded binary class:
``Lower`` means class 0 and ``Elevated`` means class 1. These are prototype
advisory labels, not scientifically validated severity categories.
"""

from __future__ import annotations

import importlib
import json
import math
import numbers
import socket
import sys
import threading
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Union
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_TIMEZONE = "Asia/Kolkata"
OPEN_METEO_TIMEOUT_SECONDS = 15
INDIA_TIMEZONE = timezone(timedelta(hours=5, minutes=30))

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODEL_PATH = PROJECT_ROOT / "ml" / "risk_model.pkl"
METADATA_PATH = PROJECT_ROOT / "ml" / "risk_model_metadata.json"

EXPECTED_INPUT_FEATURES = [
    "temperature_max_c",
    "temperature_min_c",
    "rainfall_mm",
    "wind_speed_max_kmh",
    "humidity_mean_pct",
    "latitude",
    "longitude",
    "month",
]

DAILY_API_FIELDS = {
    "temperature_2m_max": "°C",
    "temperature_2m_min": "°C",
    "precipitation_sum": "mm",
    "wind_speed_10m_max": "km/h",
    "relative_humidity_2m_mean": "%",
}

_MODEL_BUNDLE: Optional["_ModelBundle"] = None
_MODEL_LOAD_LOCK = threading.Lock()


class RiskPredictionError(RuntimeError):
    """Base error for a prediction that cannot be safely produced."""


class ModelArtifactError(RiskPredictionError):
    """Raised when the model or its metadata is missing or invalid."""


class ModelCompatibilityError(ModelArtifactError):
    """Raised when the runtime cannot safely use the serialized model."""


class WeatherServiceError(RiskPredictionError):
    """Raised when Open-Meteo fails or returns invalid data."""


class UnsupportedPredictionDateError(WeatherServiceError):
    """Raised when forecast weather is unavailable for the requested date."""


@dataclass(frozen=True)
class _ModelBundle:
    model: Any
    metadata: Dict[str, Any]
    feature_names: list[str]
    threshold: float
    positive_class_index: int


def _finite_number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"{name} must be a finite number.")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number.")
    return number


def _validate_coordinates(latitude: object, longitude: object) -> tuple[float, float]:
    latitude_value = _finite_number(latitude, "latitude")
    longitude_value = _finite_number(longitude, "longitude")
    if not -90.0 <= latitude_value <= 90.0:
        raise ValueError("latitude must be between -90 and 90 degrees.")
    if not -180.0 <= longitude_value <= 180.0:
        raise ValueError("longitude must be between -180 and 180 degrees.")
    return latitude_value, longitude_value


def _resolve_prediction_date(
    prediction_date: Optional[Union[date, datetime, str]],
) -> date:
    if prediction_date is None:
        return datetime.now(timezone.utc).astimezone(INDIA_TIMEZONE).date()
    if isinstance(prediction_date, datetime):
        if prediction_date.tzinfo is None:
            return prediction_date.date()
        return prediction_date.astimezone(INDIA_TIMEZONE).date()
    if isinstance(prediction_date, date):
        return prediction_date
    if isinstance(prediction_date, str):
        try:
            parsed_date = date.fromisoformat(prediction_date)
        except ValueError as error:
            raise ValueError(
                "prediction_date must be a date or an ISO date string (YYYY-MM-DD)."
            ) from error
        if parsed_date.isoformat() != prediction_date:
            raise ValueError(
                "prediction_date must use the ISO format YYYY-MM-DD."
            )
        return parsed_date
    raise ValueError(
        "prediction_date must be a date, datetime, ISO date string, or None."
    )


def _read_metadata() -> Dict[str, Any]:
    try:
        with METADATA_PATH.open("r", encoding="utf-8") as metadata_file:
            metadata = json.load(metadata_file)
    except FileNotFoundError as error:
        raise ModelArtifactError("The fire-risk model metadata file is missing.") from error
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ModelArtifactError("The fire-risk model metadata file is unreadable.") from error
    if not isinstance(metadata, dict):
        raise ModelArtifactError("The fire-risk model metadata has an invalid format.")
    return metadata


def _load_model_bundle() -> _ModelBundle:
    metadata = _read_metadata()
    saved_versions = metadata.get("software_versions")
    if not isinstance(saved_versions, dict):
        raise ModelArtifactError("The model metadata has no software version details.")
    saved_sklearn_version = saved_versions.get("scikit_learn")
    if not isinstance(saved_sklearn_version, str):
        raise ModelArtifactError("The model metadata has no scikit-learn version.")

    try:
        import sklearn
        import joblib
        import pandas as pd
    except ImportError as error:
        raise ModelCompatibilityError(
            "Required model libraries are unavailable; install the versions recorded "
            "in risk_model_metadata.json."
        ) from error

    if sklearn.__version__ != saved_sklearn_version:
        raise ModelCompatibilityError(
            "The saved model was trained with scikit-learn "
            f"{saved_sklearn_version}, but this runtime has {sklearn.__version__}. "
            "Use the recorded scikit-learn version to load this artifact safely."
        )

    required_features = metadata.get("required_original_input_features")
    if not isinstance(required_features, list):
        raise ModelArtifactError("The model metadata has no input feature contract.")
    feature_names = []
    for item in required_features:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            raise ModelArtifactError("The model metadata input feature contract is invalid.")
        feature_names.append(item["name"])
    if feature_names != EXPECTED_INPUT_FEATURES:
        raise ModelArtifactError(
            "The model input feature order does not match the live service contract."
        )

    threshold_metadata = metadata.get("threshold")
    if not isinstance(threshold_metadata, dict):
        raise ModelArtifactError("The model metadata has no classification threshold.")
    threshold = threshold_metadata.get("value")
    try:
        threshold_value = _finite_number(threshold, "classification threshold")
    except ValueError as error:
        raise ModelArtifactError("The model classification threshold is invalid.") from error
    if not 0.0 <= threshold_value <= 1.0:
        raise ModelArtifactError("The model classification threshold is outside [0, 1].")

    if not MODEL_PATH.is_file():
        raise ModelArtifactError("The trained fire-risk model file is missing.")

    project_root_text = str(PROJECT_ROOT)
    if project_root_text not in sys.path:
        sys.path.insert(0, project_root_text)

    try:
        importlib.import_module("ml.train")
        model = joblib.load(MODEL_PATH)
    except (ImportError, ModuleNotFoundError) as error:
        raise ModelCompatibilityError(
            "The saved model's preprocessing module could not be imported. "
            "Keep the project ml package available and use its recorded dependencies."
        ) from error
    except (AttributeError, EOFError, OSError, TypeError, ValueError) as error:
        raise ModelCompatibilityError(
            "The saved model could not be loaded with the installed model libraries."
        ) from error

    if not callable(getattr(model, "predict_proba", None)):
        raise ModelArtifactError("The saved model does not provide predict_proba().")
    try:
        classes = list(model.classes_)
    except (AttributeError, TypeError) as error:
        raise ModelArtifactError("The saved model does not expose its class labels.") from error
    positive_indices = [index for index, label in enumerate(classes) if label == 1]
    if len(positive_indices) != 1 or set(classes) != {0, 1}:
        raise ModelArtifactError(
            "The saved model must expose exactly the binary classes 0 and 1."
        )

    saved_model_threshold = getattr(model, "threshold", None)
    try:
        model_threshold = _finite_number(
            saved_model_threshold,
            "saved model threshold",
        )
    except ValueError as error:
        raise ModelArtifactError(
            "The saved model does not contain a valid classification threshold."
        ) from error
    if not math.isclose(model_threshold, threshold_value, rel_tol=0.0, abs_tol=1e-12):
        raise ModelArtifactError(
            "The model threshold differs from the threshold in its metadata."
        )

    if not isinstance(metadata.get("selected_model_name"), str):
        raise ModelArtifactError("The model metadata has no selected model name.")

    return _ModelBundle(
        model=model,
        metadata=metadata,
        feature_names=feature_names,
        threshold=threshold_value,
        positive_class_index=positive_indices[0],
    )


def _get_model_bundle() -> _ModelBundle:
    global _MODEL_BUNDLE
    if _MODEL_BUNDLE is None:
        with _MODEL_LOAD_LOCK:
            if _MODEL_BUNDLE is None:
                _MODEL_BUNDLE = _load_model_bundle()
    return _MODEL_BUNDLE


def _fetch_weather_json(
    latitude: float,
    longitude: float,
    requested_date: date,
) -> Dict[str, Any]:
    query = {
        "latitude": latitude,
        "longitude": longitude,
        "daily": ",".join(DAILY_API_FIELDS),
        "timezone": OPEN_METEO_TIMEZONE,
        "temperature_unit": "celsius",
        "wind_speed_unit": "kmh",
        "precipitation_unit": "mm",
        "start_date": requested_date.isoformat(),
        "end_date": requested_date.isoformat(),
    }
    request = Request(
        f"{OPEN_METEO_FORECAST_URL}?{urlencode(query)}",
        headers={
            "Accept": "application/json",
            "User-Agent": "PARALI_BAZAAR/1.0",
        },
    )
    try:
        with urlopen(request, timeout=OPEN_METEO_TIMEOUT_SECONDS) as response:
            response_body = response.read()
    except HTTPError as error:
        if error.code == 400:
            raise UnsupportedPredictionDateError(
                "Open-Meteo cannot serve the requested date; it may be outside "
                "the API's available past or forecast range."
            ) from error
        if error.code == 429:
            raise WeatherServiceError(
                "Open-Meteo rate limit reached; retry the request later."
            ) from error
        raise WeatherServiceError(
            f"Open-Meteo returned HTTP {error.code} while requesting weather."
        ) from error
    except (TimeoutError, socket.timeout) as error:
        raise WeatherServiceError("The Open-Meteo request timed out.") from error
    except URLError as error:
        raise WeatherServiceError(
            "The Open-Meteo service could not be reached."
        ) from error
    except OSError as error:
        raise WeatherServiceError(
            "The Open-Meteo request failed because of a network error."
        ) from error

    try:
        payload = json.loads(response_body)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise WeatherServiceError("Open-Meteo returned invalid JSON.") from error
    if not isinstance(payload, dict):
        raise WeatherServiceError("Open-Meteo returned an invalid response format.")
    if payload.get("error") is True:
        raise UnsupportedPredictionDateError(
            "Open-Meteo does not have weather data for the requested date."
        )
    return payload


def _weather_value(
    daily: Dict[str, Any],
    api_field: str,
    date_index: int,
) -> float:
    values = daily.get(api_field)
    if not isinstance(values, list) or date_index >= len(values):
        raise WeatherServiceError(
            f"Open-Meteo did not return the required {api_field} value."
        )
    value = values[date_index]
    try:
        number = _finite_number(value, api_field)
    except ValueError as error:
        raise WeatherServiceError(
            f"Open-Meteo returned a missing or invalid {api_field} value."
        ) from error
    return number


def _extract_weather_parameters(
    payload: Dict[str, Any],
    requested_date: date,
) -> Dict[str, float]:
    if payload.get("timezone") != OPEN_METEO_TIMEZONE:
        raise WeatherServiceError(
            "Open-Meteo returned data in an unexpected timezone."
        )
    daily_units = payload.get("daily_units")
    daily = payload.get("daily")
    if not isinstance(daily_units, dict) or not isinstance(daily, dict):
        raise WeatherServiceError("Open-Meteo did not return daily weather data.")
    for field, expected_unit in DAILY_API_FIELDS.items():
        if daily_units.get(field) != expected_unit:
            raise WeatherServiceError(
                f"Open-Meteo returned an unexpected or missing unit for {field}."
            )

    returned_dates = daily.get("time")
    if not isinstance(returned_dates, list):
        raise WeatherServiceError("Open-Meteo did not return daily date values.")
    requested_date_text = requested_date.isoformat()
    try:
        date_index = returned_dates.index(requested_date_text)
    except ValueError as error:
        available_dates = [
            item for item in returned_dates if isinstance(item, str)
        ]
        if available_dates:
            available_range = (
                f" Available dates were {min(available_dates)} through "
                f"{max(available_dates)}."
            )
        else:
            available_range = ""
        raise UnsupportedPredictionDateError(
            f"Open-Meteo returned no data for {requested_date_text}."
            f"{available_range}"
        ) from error

    for field in DAILY_API_FIELDS:
        values = daily.get(field)
        if not isinstance(values, list) or date_index >= len(values):
            raise WeatherServiceError(
                f"Open-Meteo omitted the required {field} weather parameter."
            )

    temperature_max = _weather_value(
        daily,
        "temperature_2m_max",
        date_index,
    )
    temperature_min = _weather_value(
        daily,
        "temperature_2m_min",
        date_index,
    )
    rainfall = _weather_value(daily, "precipitation_sum", date_index)
    wind_speed = _weather_value(daily, "wind_speed_10m_max", date_index)
    humidity = _weather_value(
        daily,
        "relative_humidity_2m_mean",
        date_index,
    )

    if temperature_min > temperature_max:
        raise WeatherServiceError(
            "Open-Meteo returned a minimum temperature above the maximum."
        )
    if rainfall < 0:
        raise WeatherServiceError("Open-Meteo returned negative precipitation.")
    if wind_speed < 0:
        raise WeatherServiceError("Open-Meteo returned a negative wind speed.")
    if not 0.0 <= humidity <= 100.0:
        raise WeatherServiceError("Open-Meteo returned humidity outside [0, 100].")

    return {
        "temperature_max_c": temperature_max,
        "temperature_min_c": temperature_min,
        "rainfall_mm": rainfall,
        "wind_speed_max_kmh": wind_speed,
        "humidity_mean_pct": humidity,
    }


def predict_fire_risk(
    latitude: float,
    longitude: float,
    prediction_date: Optional[Union[date, datetime, str]] = None,
) -> Dict[str, Any]:
    """Predict regional satellite-fire signal for a location and local date.

    The date defaults to today's date in Asia/Kolkata. Operational failures are
    raised as ``RiskPredictionError`` subclasses; invalid caller inputs raise
    ``ValueError``. This function never trains a model or fabricates weather.
    """
    latitude_value, longitude_value = _validate_coordinates(latitude, longitude)
    requested_date = _resolve_prediction_date(prediction_date)
    model_bundle = _get_model_bundle()

    weather_payload = _fetch_weather_json(
        latitude_value,
        longitude_value,
        requested_date,
    )
    weather_parameters = _extract_weather_parameters(
        weather_payload,
        requested_date,
    )

    try:
        import pandas as pd
    except ImportError as error:
        raise ModelCompatibilityError(
            "pandas is required to prepare the saved model's input features."
        ) from error

    input_values: Dict[str, Union[float, int]] = {
        **weather_parameters,
        "latitude": latitude_value,
        "longitude": longitude_value,
        "month": requested_date.month,
    }
    model_input = pd.DataFrame(
        [[input_values[name] for name in model_bundle.feature_names]],
        columns=model_bundle.feature_names,
    )
    try:
        raw_probabilities = model_bundle.model.predict_proba(model_input)
        probability_row = list(raw_probabilities[0])
    except (IndexError, TypeError, ValueError, AttributeError) as error:
        raise ModelArtifactError(
            "The saved model could not produce a probability for these inputs."
        ) from error
    if len(probability_row) != 2:
        raise ModelArtifactError(
            "The saved model returned an invalid binary probability shape."
        )
    try:
        probabilities = [
            _finite_number(value, "model probability")
            for value in probability_row
        ]
    except ValueError as error:
        raise ModelArtifactError("The saved model returned an invalid probability.") from error
    if any(value < 0.0 or value > 1.0 for value in probabilities):
        raise ModelArtifactError(
            "The saved model returned probabilities outside [0, 1]."
        )
    if not math.isclose(sum(probabilities), 1.0, rel_tol=0.0, abs_tol=1e-6):
        raise ModelArtifactError(
            "The saved model probabilities do not sum to one."
        )

    positive_probability = probabilities[model_bundle.positive_class_index]
    prediction = int(positive_probability >= model_bundle.threshold)
    risk_level = "Elevated" if prediction == 1 else "Lower"
    if prediction == 1:
        advisory_message = (
            "The model indicates an elevated regional satellite-fire signal, not "
            "that this farm or its residue will catch fire. Keep crop residue dry, "
            "away from heat, flames, and electrical sources; maintain safe storage "
            "separation and follow local fire-safety guidance."
        )
    else:
        advisory_message = (
            "The model did not cross its regional advisory threshold; this does "
            "not guarantee that a fire cannot occur. Continue to keep crop residue "
            "dry and away from ignition sources, and follow local fire-safety guidance."
        )

    limitations = [
        (
            "The model estimates regional satellite-detected active-fire "
            "occurrence, not verified crop-residue fires or accidental ignition "
            "at an individual farm."
        ),
        (
            "Performance on unseen locations was lower than the overall "
            "chronological test; predictions far from represented locations are "
            "less certain."
        ),
        (
            "Historical ERA5 weather estimates used for training can differ from "
            "live Open-Meteo forecast weather."
        ),
        (
            "No satellite detection does not guarantee that no fire occurred."
        ),
        (
            "This is an advisory estimate and is not a guaranteed outcome or "
            "replacement for local fire-safety guidance."
        ),
    ]

    return {
        "status": "success",
        "prediction_date": requested_date.isoformat(),
        "latitude": latitude_value,
        "longitude": longitude_value,
        "weather_parameters": weather_parameters,
        "fire_risk_probability": positive_probability,
        "fire_risk_percentage": round(positive_probability * 100.0, 2),
        "fire_detected_prediction": prediction,
        "risk_level": risk_level,
        "classification_threshold": model_bundle.threshold,
        "model_name": model_bundle.metadata["selected_model_name"],
        "weather_source": (
            "Open-Meteo Forecast API (daily data, automatic model selection, "
            "Asia/Kolkata timezone)"
        ),
        "advisory_message": advisory_message,
        "limitations": limitations,
    }