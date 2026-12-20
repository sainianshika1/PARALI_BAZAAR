import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

from backend.services import risk_predictor as risk


def weather_payload(requested_date):
    return {
        "timezone": risk.OPEN_METEO_TIMEZONE,
        "daily_units": dict(risk.DAILY_API_FIELDS),
        "daily": {
            "time": [requested_date.isoformat()],
            "temperature_2m_max": [27.5],
            "temperature_2m_min": [15.0],
            "precipitation_sum": [0.0],
            "wind_speed_10m_max": [8.0],
            "relative_humidity_2m_mean": [38.0],
        },
    }


class RiskPredictorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model_bundle = risk._load_model_bundle()

    def test_actual_saved_model_and_metadata_load(self):
        self.assertTrue(risk.MODEL_PATH.is_file())
        self.assertTrue(risk.METADATA_PATH.is_file())
        self.assertTrue(callable(self.model_bundle.model.predict_proba))
        self.assertEqual(
            self.model_bundle.feature_names,
            risk.EXPECTED_INPUT_FEATURES,
        )
        self.assertGreaterEqual(self.model_bundle.threshold, 0)
        self.assertLessEqual(self.model_bundle.threshold, 1)

    def test_valid_prediction_with_mocked_weather(self):
        requested = date(2030, 1, 15)
        with patch.object(risk, "_MODEL_BUNDLE", self.model_bundle), patch.object(
            risk,
            "_fetch_weather_json",
            return_value=weather_payload(requested),
        ) as fetch:
            result = risk.predict_fire_risk(30.9, 75.85, requested.isoformat())

        fetch.assert_called_once()
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["prediction_date"], requested.isoformat())
        self.assertIn("weather_parameters", result)
        self.assertGreaterEqual(result["fire_risk_probability"], 0)
        self.assertLessEqual(result["fire_risk_probability"], 1)
        json.dumps(result, allow_nan=False)

    def test_invalid_coordinates_and_date_fail_before_weather(self):
        invalid_calls = (
            (91, 75.85, "2030-01-15"),
            (30.9, 181, "2030-01-15"),
            (30.9, 75.85, "2030-02-30"),
        )
        for latitude, longitude, prediction_date in invalid_calls:
            with self.subTest(
                latitude=latitude,
                longitude=longitude,
                prediction_date=prediction_date,
            ):
                with patch.object(risk, "_get_model_bundle") as get_model:
                    with self.assertRaises(ValueError):
                        risk.predict_fire_risk(latitude, longitude, prediction_date)
                get_model.assert_not_called()

    def test_http_400_is_an_unsupported_prediction_date(self):
        error = HTTPError("https://example.invalid", 400, "bad date", {}, None)
        with patch.object(risk, "urlopen", side_effect=error):
            with self.assertRaises(risk.UnsupportedPredictionDateError):
                risk._fetch_weather_json(30.9, 75.85, date(2030, 1, 15))

    def test_api_error_payload_is_an_unsupported_prediction_date(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"error": true}'
        with patch.object(risk, "urlopen", return_value=response):
            with self.assertRaises(risk.UnsupportedPredictionDateError):
                risk._fetch_weather_json(30.9, 75.85, date(2030, 1, 15))

    def test_missing_model_artifact_raises_typed_error(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            missing_model = Path(temporary_directory) / "missing-model.pkl"
            with patch.object(risk, "MODEL_PATH", missing_model):
                with self.assertRaises(risk.ModelArtifactError):
                    risk._load_model_bundle()

    def test_missing_metadata_artifact_raises_typed_error(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            missing_metadata = Path(temporary_directory) / "missing-metadata.json"
            with patch.object(risk, "METADATA_PATH", missing_metadata):
                with self.assertRaises(risk.ModelArtifactError):
                    risk._load_model_bundle()

    def test_model_version_mismatch_raises_compatibility_error(self):
        metadata = risk._read_metadata()
        metadata["software_versions"] = dict(metadata["software_versions"])
        metadata["software_versions"]["scikit_learn"] = "0.0-test"
        with patch.object(risk, "_read_metadata", return_value=metadata):
            with self.assertRaises(risk.ModelCompatibilityError):
                risk._load_model_bundle()

    def test_network_timeout_is_a_typed_weather_error(self):
        with patch.object(risk, "urlopen", side_effect=TimeoutError("synthetic timeout")):
            with self.assertRaisesRegex(risk.WeatherServiceError, "timed out"):
                risk._fetch_weather_json(30.9, 75.85, date(2030, 1, 15))

    def test_upstream_http_failure_is_a_typed_weather_error(self):
        error = HTTPError("https://example.invalid", 503, "synthetic failure", {}, None)
        with patch.object(risk, "urlopen", side_effect=error):
            with self.assertRaisesRegex(risk.WeatherServiceError, "HTTP 503"):
                risk._fetch_weather_json(30.9, 75.85, date(2030, 1, 15))

    def test_unreachable_upstream_is_a_typed_weather_error(self):
        with patch.object(
            risk,
            "urlopen",
            side_effect=URLError("synthetic connection failure"),
        ):
            with self.assertRaisesRegex(risk.WeatherServiceError, "could not be reached"):
                risk._fetch_weather_json(30.9, 75.85, date(2030, 1, 15))

    def test_malformed_weather_json_is_a_typed_weather_error(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b"{not-json"
        with patch.object(risk, "urlopen", return_value=response):
            with self.assertRaisesRegex(risk.WeatherServiceError, "invalid JSON"):
                risk._fetch_weather_json(30.9, 75.85, date(2030, 1, 15))

    def test_missing_weather_field_or_value_is_rejected(self):
        requested = date(2030, 1, 15)
        missing_field = weather_payload(requested)
        del missing_field["daily"]["precipitation_sum"]
        with self.assertRaises(risk.WeatherServiceError):
            risk._extract_weather_parameters(missing_field, requested)

        missing_value = weather_payload(requested)
        missing_value["daily"]["precipitation_sum"] = [None]
        with self.assertRaises(risk.WeatherServiceError):
            risk._extract_weather_parameters(missing_value, requested)

    def test_weather_for_a_different_date_is_rejected(self):
        requested = date(2030, 1, 15)
        payload = weather_payload(requested)
        payload["daily"]["time"] = ["2030-01-14"]
        with self.assertRaises(risk.UnsupportedPredictionDateError):
            risk._extract_weather_parameters(payload, requested)

    def test_fresh_process_loads_model_without_training_from_other_cwd(self):
        project_root = str(Path(__file__).resolve().parents[2])
        script = """
import sys
sys.path.insert(0, {project_root!r})
import ml.train
def fail_if_training_runs():
    raise AssertionError("Training must not run while loading the saved model")
ml.train.prepare_and_train = fail_if_training_runs
from backend.services import risk_predictor
bundle = risk_predictor._load_model_bundle()
assert callable(bundle.model.predict_proba)
print(bundle.metadata["selected_model_name"])
""".format(project_root=project_root)
        environment = os.environ.copy()
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        with tempfile.TemporaryDirectory() as temporary_directory:
            completed = subprocess.run(
                [sys.executable, "-c", script],
                cwd=temporary_directory,
                env=environment,
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertTrue(completed.stdout.strip())


if __name__ == "__main__":
    unittest.main()
