"""Collect daily ERA5 weather for representative agricultural locations in India."""

from __future__ import annotations

import argparse
import json
import os
import socket
import time
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd


START_DATE = date(2021, 1, 1)
END_DATE = date(2025, 12, 31)
MODEL = "era5"
TIMEZONE = "Asia/Kolkata"
API_URL = "https://archive-api.open-meteo.com/v1/archive"
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
USER_AGENT = "PARALI_BAZAAR-weather-collection/1.0"
REQUEST_DELAY_SECONDS = 1.0
MAX_ATTEMPTS = 5

DAILY_VARIABLES = (
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "wind_speed_10m_max",
    "relative_humidity_2m_mean",
)
EXPECTED_UNITS = {
    "temperature_2m_max": "°C",
    "temperature_2m_min": "°C",
    "precipitation_sum": "mm",
    "wind_speed_10m_max": "km/h",
    "relative_humidity_2m_mean": "%",
}
OUTPUT_COLUMNS = [
    "date",
    "state",
    "district",
    "latitude",
    "longitude",
    "temperature_max_c",
    "temperature_min_c",
    "rainfall_mm",
    "wind_speed_max_kmh",
    "humidity_mean_pct",
    "weather_grid_latitude",
    "weather_grid_longitude",
]
OUTPUT_VARIABLE_NAMES = {
    "temperature_2m_max": "temperature_max_c",
    "temperature_2m_min": "temperature_min_c",
    "precipitation_sum": "rainfall_mm",
    "wind_speed_10m_max": "wind_speed_max_kmh",
    "relative_humidity_2m_mean": "humidity_mean_pct",
}

# Coordinates are Open-Meteo Geocoding API results. The returned place and
# administrative-area names and GeoNames IDs are retained for provenance.
LOCATIONS = [
    {"state": "Punjab", "district": "Ludhiana", "place": "Ludhiana", "admin2": "Ludhiana district", "id": 1264728, "latitude": 30.91204, "longitude": 75.85379},
    {"state": "Punjab", "district": "Patiala", "place": "Patiala", "admin2": "Patiala district", "id": 1260107, "latitude": 30.33625, "longitude": 76.39220},
    {"state": "Punjab", "district": "Bathinda", "place": "Bathinda", "admin2": "Bathinda", "id": 1276070, "latitude": 30.20747, "longitude": 74.93893},
    {"state": "Punjab", "district": "Sangrur", "place": "Sangrur", "admin2": "Sangrur District", "id": 1257402, "latitude": 30.24506, "longitude": 75.84488},
    {"state": "Punjab", "district": "Amritsar", "place": "Amritsar", "admin2": "Amritsar", "id": 1278710, "latitude": 31.62234, "longitude": 74.87534},
    {"state": "Haryana", "district": "Karnal", "place": "Karnal", "admin2": "Karnal District", "id": 1267708, "latitude": 29.69197, "longitude": 76.98448},
    {"state": "Haryana", "district": "Hisar", "place": "Hisar", "admin2": "Hissar District", "id": 1270022, "latitude": 29.15394, "longitude": 75.72294},
    {"state": "Haryana", "district": "Sirsa", "place": "Sirsa", "admin2": "Sirsa", "id": 1256052, "latitude": 29.53489, "longitude": 75.02898},
    {"state": "Haryana", "district": "Kurukshetra", "place": "Kurukshetra", "admin2": "Kurukshetra", "id": 8986322, "latitude": 29.96570, "longitude": 76.83700},
    {"state": "Haryana", "district": "Fatehabad", "place": "Fatehabad", "admin2": "Fatehabad", "id": 1271934, "latitude": 29.51525, "longitude": 75.45554},
    {"state": "Uttar Pradesh", "district": "Meerut", "place": "Meerut", "admin2": "Meerut", "id": 1263214, "latitude": 28.98002, "longitude": 77.70636},
    {"state": "Uttar Pradesh", "district": "Bareilly", "place": "Bareilly", "admin2": "Bareilly district", "id": 1277013, "latitude": 28.36678, "longitude": 79.43167},
    {"state": "Uttar Pradesh", "district": "Lucknow", "place": "Lucknow", "admin2": "Lucknow", "id": 1264733, "latitude": 26.83928, "longitude": 80.92313},
    {"state": "Uttar Pradesh", "district": "Shahjahanpur", "place": "Shahjahanpur", "admin2": "Shahjahanpur District", "id": 1256728, "latitude": 27.88165, "longitude": 79.90918},
    {"state": "Uttar Pradesh", "district": "Gorakhpur", "place": "Gorakhpur", "admin2": "Gorakhpur District", "id": 1270927, "latitude": 26.76628, "longitude": 83.36889},
    {"state": "Rajasthan", "district": "Kota", "place": "Kota", "admin2": "Kota District", "id": 1266049, "latitude": 25.18254, "longitude": 75.83907},
    {"state": "Rajasthan", "district": "Sri Ganganagar", "place": "Sri Ganganagar", "admin2": "Ganganagar", "id": 1271685, "latitude": 29.92009, "longitude": 73.87496},
    {"state": "Rajasthan", "district": "Hanumangarh", "place": "Hanumangarh", "admin2": "Hanumangarh", "id": 1270407, "latitude": 29.58182, "longitude": 74.32938},
    {"state": "Rajasthan", "district": "Bharatpur", "place": "Bharatpur", "admin2": "Bharatpur", "id": 1276128, "latitude": 27.21731, "longitude": 77.49009},
    {"state": "Madhya Pradesh", "district": "Indore", "place": "Indore", "admin2": "Indore district", "id": 1269743, "latitude": 22.71792, "longitude": 75.83330},
    {"state": "Madhya Pradesh", "district": "Ujjain", "place": "Ujjain", "admin2": "Ujjain district", "id": 1253914, "latitude": 23.18239, "longitude": 75.77643},
    {"state": "Madhya Pradesh", "district": "Sehore", "place": "Sehore", "admin2": "Sehore", "id": 1256913, "latitude": 23.20000, "longitude": 77.08333},
    {"state": "Madhya Pradesh", "district": "Vidisha", "place": "Vidisha", "admin2": "Vidisha", "id": 1253200, "latitude": 23.52604, "longitude": 77.81092},
    {"state": "Maharashtra", "district": "Nashik", "place": "Nashik", "admin2": "Nashik", "id": 1261731, "latitude": 19.99727, "longitude": 73.79096},
    {"state": "Maharashtra", "district": "Nagpur", "place": "Nagpur", "admin2": "Nagpur", "id": 1262180, "latitude": 21.14631, "longitude": 79.08491},
    {"state": "Maharashtra", "district": "Jalgaon", "place": "Jalgaon", "admin2": "Jalgaon", "id": 1269407, "latitude": 21.00292, "longitude": 75.56602},
    {"state": "Maharashtra", "district": "Akola", "place": "Akola", "admin2": "Akola district", "id": 1279105, "latitude": 20.70957, "longitude": 76.99810},
    {"state": "Bihar", "district": "Patna", "place": "Patna", "admin2": "Patna district", "id": 1260086, "latitude": 25.59408, "longitude": 85.13563},
    {"state": "Bihar", "district": "Purnea", "place": "Purnea", "admin2": "Purnia", "id": 9072875, "latitude": 25.78000, "longitude": 87.47000},
    {"state": "Bihar", "district": "Rohtas", "place": "Sasaram", "admin2": "Rohtas District", "id": 1257086, "latitude": 24.94942, "longitude": 84.01645},
    {"state": "Bihar", "district": "Gaya", "place": "Gaya", "admin2": "Gaya District", "id": 1271439, "latitude": 24.79686, "longitude": 85.00385},
    {"state": "West Bengal", "district": "Bardhaman", "place": "Bardhaman", "admin2": "Purba Bardhaman", "id": 1277029, "latitude": 23.25572, "longitude": 87.85691},
    {"state": "West Bengal", "district": "Birbhum", "place": "Siuri", "admin2": "Birbhum District", "id": 1255955, "latitude": 23.90806, "longitude": 87.52773},
    {"state": "West Bengal", "district": "Murshidabad", "place": "Murshidabad", "admin2": "Murshidabad District", "id": 1262412, "latitude": 24.18390, "longitude": 88.27171},
    {"state": "Telangana", "district": "Warangal", "place": "Warangal", "admin2": "Hanamkonda", "id": 1252948, "latitude": 18.00000, "longitude": 79.58333},
    {"state": "Telangana", "district": "Nizamabad", "place": "Nizamabad", "admin2": "Nizamabad District", "id": 1261258, "latitude": 18.67154, "longitude": 78.09880},
    {"state": "Telangana", "district": "Karimnagar", "place": "Karimnagar", "admin2": "Karimngar District", "id": 1267755, "latitude": 18.43915, "longitude": 79.12856},
    {"state": "Andhra Pradesh", "district": "Guntur", "place": "Guntur", "admin2": "Guntur District", "id": 1270668, "latitude": 16.29974, "longitude": 80.45729},
    {"state": "Andhra Pradesh", "district": "Kurnool", "place": "Kurnool", "admin2": "Kurnool district", "id": 1265491, "latitude": 15.82887, "longitude": 78.03602},
    {"state": "Andhra Pradesh", "district": "Nellore", "place": "Nellore", "admin2": "Nellore District", "id": 1261529, "latitude": 14.44992, "longitude": 79.98697},
    {"state": "Karnataka", "district": "Raichur", "place": "Raichur", "admin2": "Raichur district", "id": 1259012, "latitude": 16.20546, "longitude": 77.35567},
    {"state": "Karnataka", "district": "Mandya", "place": "Mandya", "admin2": "Mandya", "id": 1263814, "latitude": 12.52230, "longitude": 76.89746},
    {"state": "Karnataka", "district": "Davanagere", "place": "Davangere", "admin2": "Davangere", "id": 1273368, "latitude": 14.46693, "longitude": 75.92694},
    {"state": "Tamil Nadu", "district": "Thanjavur", "place": "Thanjavur", "admin2": "Thanjavur", "id": 1254649, "latitude": 10.78523, "longitude": 79.13909},
    {"state": "Tamil Nadu", "district": "Tiruchirappalli", "place": "Tiruchirappalli", "admin2": "Trichinopoly District", "id": 1254388, "latitude": 10.81550, "longitude": 78.69651},
    {"state": "Tamil Nadu", "district": "Erode", "place": "Erode", "admin2": "Erode", "id": 1272013, "latitude": 11.34280, "longitude": 77.72741},
    {"state": "Odisha", "district": "Bargarh", "place": "Bargarh", "admin2": "Bargarh", "id": 1276988, "latitude": 21.33348, "longitude": 83.61905},
    {"state": "Odisha", "district": "Sambalpur", "place": "Sambalpur", "admin2": "Sambalpur District", "id": 1257542, "latitude": 21.46527, "longitude": 83.97573},
    {"state": "Chhattisgarh", "district": "Raipur", "place": "Raipur", "admin2": "Raipur district", "id": 1258980, "latitude": 21.23333, "longitude": 81.63333},
    {"state": "Chhattisgarh", "district": "Dhamtari", "place": "Dhamtari", "admin2": "Dhamtari", "id": 1272997, "latitude": 20.70718, "longitude": 81.54874},
]


class WeatherCollectionError(RuntimeError):
    """Raised when an API response or cached location data cannot be trusted."""


def expected_dates(start: date = START_DATE, end: date = END_DATE) -> list[str]:
    """Return every ISO date in an inclusive range."""
    days = (end - start).days + 1
    return [(start + timedelta(days=offset)).isoformat() for offset in range(days)]


def project_root() -> Path:
    """Resolve the repository root independently of the current directory."""
    return Path(__file__).resolve().parents[1]


def location_key(location: dict[str, Any]) -> str:
    return f"{location['state']}__{location['district']}"


def cache_path(cache_dir: Path, location: dict[str, Any]) -> Path:
    safe_key = "".join(
        char.lower() if char.isalnum() else "_"
        for char in location_key(location)
    ).strip("_")
    return cache_dir / f"{safe_key}.json"


def build_api_url(
    latitude: float,
    longitude: float,
    start_date: date,
    end_date: date,
) -> str:
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "daily": ",".join(DAILY_VARIABLES),
        "timezone": TIMEZONE,
        "temperature_unit": "celsius",
        "wind_speed_unit": "kmh",
        "precipitation_unit": "mm",
        "models": MODEL,
    }
    return f"{API_URL}?{urlencode(params)}"


def retry_delay(error: HTTPError, attempt: int) -> float:
    retry_after = error.headers.get("Retry-After") if error.headers else None
    if retry_after:
        try:
            return max(0.0, float(retry_after))
        except ValueError:
            try:
                retry_time = parsedate_to_datetime(retry_after)
                return max(0.0, (retry_time - datetime.now(timezone.utc)).total_seconds())
            except (TypeError, ValueError, OverflowError):
                pass
    return min(60.0, 2.0 ** (attempt - 1))


def request_json(url: str) -> dict[str, Any]:
    """Request JSON with bounded retries for transient network/API failures."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        request = Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(request, timeout=90) as response:
                try:
                    payload = json.loads(response.read().decode("utf-8"))
                except json.JSONDecodeError as error:
                    raise WeatherCollectionError(f"Open-Meteo returned invalid JSON: {error}") from error
                if not isinstance(payload, dict):
                    raise WeatherCollectionError("Open-Meteo returned a JSON value other than an object.")
                return payload
        except HTTPError as error:
            if error.code not in {429, 500, 502, 503, 504} or attempt == MAX_ATTEMPTS:
                raise WeatherCollectionError(
                    f"Open-Meteo HTTP {error.code} after {attempt} attempt(s): {error.reason}"
                ) from error
            delay = retry_delay(error, attempt)
        except (URLError, TimeoutError, socket.timeout) as error:
            if attempt == MAX_ATTEMPTS:
                raise WeatherCollectionError(
                    f"Open-Meteo request failed after {attempt} attempts: {error}"
                ) from error
            delay = min(60.0, 2.0 ** (attempt - 1))
        print(f"Transient API failure; retry {attempt + 1}/{MAX_ATTEMPTS} in {delay:.1f}s.")
        time.sleep(delay)
    raise WeatherCollectionError("Open-Meteo request exhausted its retries.")


def validate_api_response(
    payload: dict[str, Any],
    required_dates: list[str],
) -> None:
    """Check returned units, timezone, dates, and all requested variable arrays."""
    if payload.get("timezone") != TIMEZONE:
        raise WeatherCollectionError(
            f"Expected timezone {TIMEZONE!r}; received {payload.get('timezone')!r}."
        )
    units = payload.get("daily_units")
    daily = payload.get("daily")
    if not isinstance(units, dict) or not isinstance(daily, dict):
        raise WeatherCollectionError("Open-Meteo response is missing daily values or units.")
    for variable, expected_unit in EXPECTED_UNITS.items():
        if units.get(variable) != expected_unit:
            raise WeatherCollectionError(
                f"Unexpected unit for {variable}: expected {expected_unit!r}, "
                f"received {units.get(variable)!r}."
            )
    if daily.get("time") != required_dates:
        received = daily.get("time")
        raise WeatherCollectionError(
            f"Date coverage mismatch: expected {len(required_dates)} consecutive dates "
            f"from {required_dates[0]} to {required_dates[-1]}, received "
            f"{len(received) if isinstance(received, list) else 'no date list'}."
        )
    for variable in DAILY_VARIABLES:
        values = daily.get(variable)
        if not isinstance(values, list) or len(values) != len(required_dates):
            raise WeatherCollectionError(
                f"Missing or incomplete daily variable {variable!r}."
            )


def request_weather(
    latitude: float,
    longitude: float,
    start_date: date = START_DATE,
    end_date: date = END_DATE,
) -> dict[str, Any]:
    dates = expected_dates(start_date, end_date)
    payload = request_json(build_api_url(latitude, longitude, start_date, end_date))
    if "error" in payload:
        raise WeatherCollectionError(
            f"Open-Meteo API error: {payload.get('reason', payload.get('error'))}"
        )
    validate_api_response(payload, dates)
    return payload


def run_preflight() -> None:
    """Test the selected model, variables, units, and three-day date coverage."""
    test_location = LOCATIONS[0]
    test_start = date(2021, 1, 1)
    test_end = date(2021, 1, 3)
    payload = request_weather(
        test_location["latitude"],
        test_location["longitude"],
        test_start,
        test_end,
    )
    daily = payload["daily"]
    missing_values = {
        variable: sum(value is None for value in daily[variable])
        for variable in DAILY_VARIABLES
    }
    if any(missing_values.values()):
        raise WeatherCollectionError(
            f"Preflight returned missing test values: {missing_values}"
        )
    print(
        json.dumps(
            {
                "preflight": "passed",
                "model": MODEL,
                "location": location_key(test_location),
                "requested_coordinates": [
                    test_location["latitude"],
                    test_location["longitude"],
                ],
                "weather_grid_coordinates": [
                    payload.get("latitude"),
                    payload.get("longitude"),
                ],
                "timezone": payload["timezone"],
                "daily_units": payload["daily_units"],
                "date_count": len(daily["time"]),
                "date_start": daily["time"][0],
                "date_end": daily["time"][-1],
                "sample_values": {
                    variable: daily[variable][0] for variable in DAILY_VARIABLES
                },
            },
            indent=2,
        )
    )


def read_valid_cache(path: Path, location: dict[str, Any]) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        cached = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(f"Ignoring unreadable cache {path.name}: {error}")
        return None
    if (
        not isinstance(cached, dict)
        or cached.get("location_key") != location_key(location)
        or cached.get("latitude") != location["latitude"]
        or cached.get("longitude") != location["longitude"]
        or cached.get("model") != MODEL
        or cached.get("start_date") != START_DATE.isoformat()
        or cached.get("end_date") != END_DATE.isoformat()
    ):
        print(f"Ignoring cache with mismatched settings: {path.name}")
        return None
    payload = cached.get("response")
    if not isinstance(payload, dict):
        print(f"Ignoring cache with no API response: {path.name}")
        return None
    try:
        validate_api_response(payload, expected_dates())
    except WeatherCollectionError as error:
        print(f"Ignoring incomplete cache {path.name}: {error}")
        return None
    return cached


def write_json_atomically(path: Path, value: dict[str, Any]) -> None:
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary_path, path)


def collect_location(
    location: dict[str, Any],
    cache_dir: Path,
) -> dict[str, Any]:
    path = cache_path(cache_dir, location)
    cached = read_valid_cache(path, location)
    if cached is not None:
        print(f"Using cached weather for {location_key(location)}.")
        return cached

    payload = request_weather(location["latitude"], location["longitude"])
    cache = {
        "location_key": location_key(location),
        "state": location["state"],
        "district": location["district"],
        "place": location["place"],
        "latitude": location["latitude"],
        "longitude": location["longitude"],
        "model": MODEL,
        "start_date": START_DATE.isoformat(),
        "end_date": END_DATE.isoformat(),
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "grid_latitude": payload.get("latitude"),
        "grid_longitude": payload.get("longitude"),
        "grid_elevation_m": payload.get("elevation"),
        "timezone": payload.get("timezone"),
        "daily_units": payload.get("daily_units"),
        "response": payload,
    }
    time.sleep(REQUEST_DELAY_SECONDS)
    write_json_atomically(path, cache)
    return cache


def cache_to_rows(cache: dict[str, Any]) -> list[dict[str, Any]]:
    daily = cache["response"]["daily"]
    rows = []
    for index, day in enumerate(daily["time"]):
        row = {
            "date": day,
            "state": cache["state"],
            "district": cache["district"],
            "latitude": cache["latitude"],
            "longitude": cache["longitude"],
            "weather_grid_latitude": cache["grid_latitude"],
            "weather_grid_longitude": cache["grid_longitude"],
        }
        for source_name, output_name in OUTPUT_VARIABLE_NAMES.items():
            row[output_name] = daily[source_name][index]
        rows.append(row)
    return rows


def build_validation_report(
    dataframe: pd.DataFrame,
    failures: list[dict[str, str]],
) -> dict[str, Any]:
    expected_day_list = expected_dates()
    expected_day_set = set(expected_day_list)
    per_location: list[dict[str, Any]] = []
    for location in LOCATIONS:
        subset = dataframe[
            (dataframe["state"] == location["state"])
            & (dataframe["district"] == location["district"])
        ]
        observed_dates = set(subset["date"].astype(str))
        per_location.append(
            {
                "state": location["state"],
                "district": location["district"],
                "records": int(len(subset)),
                "missing_dates": len(expected_day_set - observed_dates),
                "unexpected_dates": len(observed_dates - expected_day_set),
            }
        )

    weather_columns = list(OUTPUT_VARIABLE_NAMES.values())
    missing_values = {
        column: int(dataframe[column].isna().sum())
        for column in dataframe.columns
    }
    duplicate_count = (
        int(dataframe.duplicated(subset=["state", "district", "date"]).sum())
        if not dataframe.empty
        else 0
    )
    parsed_dates = pd.to_datetime(dataframe["date"], errors="coerce")
    full_day_coverage = bool(
        len(per_location) == len(LOCATIONS)
        and all(
            item["records"] == len(expected_day_list)
            and item["missing_dates"] == 0
            and item["unexpected_dates"] == 0
            for item in per_location
        )
    )
    weather_values_complete = all(
        missing_values.get(column, 0) == 0 for column in weather_columns
    )
    successful = bool(
        not failures
        and len(dataframe) == len(LOCATIONS) * len(expected_day_list)
        and dataframe["district"].nunique() == len(LOCATIONS)
        and dataframe["state"].nunique() == 14
        and duplicate_count == 0
        and full_day_coverage
        and weather_values_complete
        and not parsed_dates.isna().any()
    )
    return {
        "shape": [int(dataframe.shape[0]), int(dataframe.shape[1])],
        "columns": list(dataframe.columns),
        "dtypes": {key: str(value) for key, value in dataframe.dtypes.items()},
        "unique_locations": int(dataframe[["state", "district"]].drop_duplicates().shape[0]),
        "unique_states": int(dataframe["state"].nunique()),
        "per_location_record_counts": per_location,
        "missing_values_per_column": missing_values,
        "duplicate_location_date_records": duplicate_count,
        "earliest_date": None if parsed_dates.empty else parsed_dates.min().date().isoformat(),
        "latest_date": None if parsed_dates.empty else parsed_dates.max().date().isoformat(),
        "all_locations_have_complete_date_coverage": full_day_coverage,
        "all_weather_values_present": weather_values_complete,
        "failed_locations": failures,
        "collection_success": successful,
    }


def write_csv_atomically(dataframe: pd.DataFrame, output_path: Path) -> None:
    temporary_path = output_path.with_suffix(output_path.suffix + ".tmp")
    dataframe.to_csv(temporary_path, index=False)
    os.replace(temporary_path, output_path)


def run_collection() -> int:
    root = project_root()
    raw_dir = root / "data" / "raw"
    cache_dir = raw_dir / "weather_collection_cache"
    output_path = raw_dir / "weather_multi_location.csv"
    metadata_path = raw_dir / "weather_multi_location_metadata.json"
    cache_dir.mkdir(parents=True, exist_ok=True)

    run_started = datetime.now(timezone.utc).isoformat()
    collected_rows: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    for index, location in enumerate(LOCATIONS, start=1):
        print(f"[{index}/{len(LOCATIONS)}] Collecting {location_key(location)}")
        try:
            cache = collect_location(location, cache_dir)
            collected_rows.extend(cache_to_rows(cache))
        except (WeatherCollectionError, OSError) as error:
            failures.append(
                {
                    "state": location["state"],
                    "district": location["district"],
                    "error": str(error),
                }
            )
            print(f"FAILED {location_key(location)}: {error}")

    dataframe = pd.DataFrame(collected_rows, columns=OUTPUT_COLUMNS)
    write_csv_atomically(dataframe, output_path)
    report = build_validation_report(dataframe, failures)
    metadata = {
        "collection": {
            "started_at_utc": run_started,
            "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            "start_date": START_DATE.isoformat(),
            "end_date": END_DATE.isoformat(),
            "expected_days_per_location": len(expected_dates()),
            "expected_total_rows": len(LOCATIONS) * len(expected_dates()),
            "model": MODEL,
            "model_selection_note": (
                "ERA5 was chosen for consistent historical coverage and returned all "
                "requested variables in preflight. ERA5-Land was also tested but "
                "returned null precipitation and wind values for the same test dates."
            ),
            "timezone": TIMEZONE,
            "archive_api": API_URL,
            "requested_daily_variables": list(DAILY_VARIABLES),
            "requested_units": {
                "temperature": "°C",
                "rainfall": "mm",
                "wind_speed": "km/h",
                "relative_humidity": "%",
            },
            "coordinate_source": {
                "api": GEOCODING_URL,
                "documentation": "https://open-meteo.com/en/docs/geocoding-api",
                "selection": (
                    "Open-Meteo Geocoding API result filtered to India and checked "
                    "against the requested state; result IDs are GeoNames IDs."
                ),
            },
            "weather_source_documentation": "https://open-meteo.com/en/docs/historical-weather-api",
            "output_csv": str(output_path.relative_to(root)),
            "cache_directory": str(cache_dir.relative_to(root)),
        },
        "locations": [
            {
                **location,
                "coordinate_query": location["place"],
                "coordinate_source_result_id": location["id"],
                "coordinate_source_record_url": (
                    f"https://www.geonames.org/{location['id']}/"
                ),
                "resolved_admin1": location["state"],
                "resolved_admin2": location["admin2"],
                "coordinate_reference": "geocoded populated-place point",
            }
            for location in LOCATIONS
        ],
        "validation": report,
    }
    write_json_atomically(metadata_path, metadata)

    print(f"\nValidation report:\n{json.dumps(report, indent=2)}")
    print(f"\nCSV written to: {output_path}")
    print(f"Metadata written to: {metadata_path}")
    return 0 if report["collection_success"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--preflight-only",
        action="store_true",
        help="Test one location and the requested variables without collecting the full dataset.",
    )
    args = parser.parse_args()

    try:
        run_preflight()
    except WeatherCollectionError as error:
        print(f"Preflight failed; full collection was not started: {error}")
        return 1

    if args.preflight_only:
        return 0
    return run_collection()


if __name__ == "__main__":
    raise SystemExit(main())