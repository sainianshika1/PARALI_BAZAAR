"""Merge local-date VIIRS active-fire counts with multi-location weather."""

from __future__ import annotations

import argparse
import json
import math
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


START_YEAR = 2021
END_YEAR = 2025
DEFAULT_RADIUS_KM = 25.0
DEFAULT_CHUNK_SIZE = 150_000
EARTH_RADIUS_KM = 6371.0088
LOCAL_TIMEZONE = "Asia/Kolkata"

WEATHER_FILE = Path("data") / "raw" / "weather_multi_location.csv"
OUTPUT_FILE = Path("data") / "fire_risk_training_multi_location.csv"
METADATA_FILE = Path("data") / "fire_risk_training_multi_location_metadata.json"

VIIRS_COLUMNS = [
    "latitude",
    "longitude",
    "bright_ti4",
    "scan",
    "track",
    "acq_date",
    "acq_time",
    "satellite",
    "instrument",
    "confidence",
    "version",
    "bright_ti5",
    "frp",
    "daynight",
    "type",
]
REQUIRED_WEATHER_COLUMNS = [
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
]
LOCATION_KEY_COLUMNS = ["state", "district", "date"]
TIME_REFERENCE_URL = "https://go.nasa.gov/3sf3ALb"
FIRMS_API_DOCUMENTATION_URL = "https://firms.modaps.eosdis.nasa.gov/api/area/"


class DatasetValidationError(ValueError):
    """Raised when an input dataset cannot safely be used for the merge."""


def project_root() -> Path:
    """Resolve paths from this script, not from the shell's working directory."""
    return Path(__file__).resolve().parents[1]


def haversine_matrix_km(
    latitude: np.ndarray,
    longitude: np.ndarray,
    reference_coordinates: np.ndarray,
) -> np.ndarray:
    """Return exact great-circle distances from each point to each reference."""
    latitude_radians = np.radians(np.asarray(latitude, dtype=float))[:, None]
    longitude_radians = np.radians(np.asarray(longitude, dtype=float))[:, None]
    reference_latitude = np.radians(reference_coordinates[:, 0])[None, :]
    reference_longitude = np.radians(reference_coordinates[:, 1])[None, :]

    delta_latitude = reference_latitude - latitude_radians
    delta_longitude = reference_longitude - longitude_radians
    haversine = (
        np.sin(delta_latitude / 2.0) ** 2
        + np.cos(latitude_radians)
        * np.cos(reference_latitude)
        * np.sin(delta_longitude / 2.0) ** 2
    )
    central_angle = 2.0 * np.arcsin(np.sqrt(np.clip(haversine, 0.0, 1.0)))
    return EARTH_RADIUS_KM * central_angle


class GeographicMatcher:
    """Prefilter VIIRS points by bounding boxes, then apply Haversine distance."""

    def __init__(
        self,
        locations: list[dict[str, Any]],
        radius_km: float,
    ) -> None:
        self.locations = locations
        self.radius_km = radius_km
        self.coordinates = np.asarray(
            [[item["latitude"], item["longitude"]] for item in locations],
            dtype=float,
        )
        angular_radius = radius_km / EARTH_RADIUS_KM
        latitude_margin = math.degrees(angular_radius)
        self.bounding_boxes: list[tuple[float, float, float, float]] = []
        for latitude, longitude in self.coordinates:
            farthest_latitude = min(90.0, abs(latitude) + latitude_margin)
            cosine = max(math.cos(math.radians(farthest_latitude)), 1e-12)
            longitude_ratio = min(1.0, math.sin(angular_radius) / cosine)
            longitude_margin = math.degrees(math.asin(longitude_ratio))
            self.bounding_boxes.append(
                (
                    latitude - latitude_margin,
                    latitude + latitude_margin,
                    longitude - longitude_margin,
                    longitude + longitude_margin,
                )
            )

    def candidate_positions(
        self,
        latitude: np.ndarray,
        longitude: np.ndarray,
        valid_positions: np.ndarray,
    ) -> np.ndarray:
        """Find a small superset of possible matches without a full distance matrix."""
        candidate_mask = np.zeros(len(latitude), dtype=bool)
        for south, north, west, east in self.bounding_boxes:
            candidate_mask |= (
                (latitude >= south)
                & (latitude <= north)
                & (longitude >= west)
                & (longitude <= east)
            )
        return np.flatnonzero(candidate_mask & valid_positions)

    def matching_pairs(
        self,
        latitude: np.ndarray,
        longitude: np.ndarray,
        candidate_positions: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray]:
        """Return source-row and location indices for all in-radius pairs."""
        if candidate_positions.size == 0:
            empty = np.array([], dtype=np.int64)
            return empty, empty
        distances = haversine_matrix_km(
            latitude[candidate_positions],
            longitude[candidate_positions],
            self.coordinates,
        )
        row_offsets, location_indices = np.where(
            distances <= self.radius_km + 1e-9
        )
        return candidate_positions[row_offsets], location_indices

    def overlapping_location_pairs(self) -> list[dict[str, Any]]:
        """Report pairs whose 25 km-style circles intersect or touch."""
        distances = haversine_matrix_km(
            self.coordinates[:, 0],
            self.coordinates[:, 1],
            self.coordinates,
        )
        pairs = []
        for first in range(len(self.locations)):
            for second in range(first + 1, len(self.locations)):
                distance = float(distances[first, second])
                if distance <= 2.0 * self.radius_km:
                    pairs.append(
                        {
                            "state_a": self.locations[first]["state"],
                            "district_a": self.locations[first]["district"],
                            "state_b": self.locations[second]["state"],
                            "district_b": self.locations[second]["district"],
                            "center_distance_km": round(distance, 3),
                            "buffers_overlap_or_touch": True,
                        }
                    )
        return pairs


def parse_local_acquisition_dates(
    chunk: pd.DataFrame,
) -> tuple[np.ndarray, np.ndarray]:
    """Interpret FIRMS HHMM as UTC and return Asia/Kolkata calendar dates."""
    acquisition_time = pd.to_numeric(chunk["acq_time"], errors="coerce")
    is_integer = acquisition_time.notna() & (
        acquisition_time == np.floor(acquisition_time.fillna(0))
    )
    hours = np.floor(acquisition_time.fillna(0) / 100)
    minutes = acquisition_time.fillna(0) % 100
    valid_time = (
        is_integer
        & acquisition_time.between(0, 2359)
        & (hours < 24)
        & (minutes < 60)
    )

    padded_time = pd.Series(pd.NA, index=chunk.index, dtype="string")
    padded_time.loc[valid_time] = (
        acquisition_time.loc[valid_time]
        .astype("int64")
        .astype("string")
        .str.zfill(4)
    )
    acquisition_date = chunk["acq_date"].astype("string").str.strip()
    parsed_date = pd.to_datetime(
        acquisition_date,
        format="%Y-%m-%d",
        errors="coerce",
    )
    utc_timestamp = pd.to_datetime(
        acquisition_date + " " + padded_time,
        format="%Y-%m-%d %H%M",
        errors="coerce",
        utc=True,
    )
    valid_timestamp = valid_time & utc_timestamp.notna()
    local_dates = pd.Series(pd.NA, index=chunk.index, dtype="string")
    local_dates.loc[valid_timestamp] = (
        utc_timestamp.loc[valid_timestamp]
        .dt.tz_convert(LOCAL_TIMEZONE)
        .dt.strftime("%Y-%m-%d")
    )
    return (
        local_dates.to_numpy(dtype=object),
        valid_timestamp.to_numpy(dtype=bool),
    )


def new_file_audit(path: Path, columns: list[str]) -> dict[str, Any]:
    return {
        "file": path.name,
        "columns": columns,
        "row_count": 0,
        "dtypes": {},
        "missing_values": {column: 0 for column in columns},
        "latitude_min": None,
        "latitude_max": None,
        "longitude_min": None,
        "longitude_max": None,
        "acq_date_min": None,
        "acq_date_max": None,
        "invalid_acq_date_rows": 0,
        "invalid_acq_time_rows": 0,
        "acq_time_min": None,
        "acq_time_max": None,
        "acq_time_digit_counts": {},
        "acq_time_samples": [],
        "acq_date_samples": [],
        "timezone_date_shift_rows": 0,
        "confidence_counts": {},
        "metadata_values": {
            column: set()
            for column in ["satellite", "instrument", "version", "daynight", "type"]
        },
        "matched_source_rows": 0,
        "exact_duplicate_matched_rows_removed": 0,
    }


def update_file_audit(
    audit: dict[str, Any],
    chunk: pd.DataFrame,
    local_dates: np.ndarray,
) -> None:
    audit["row_count"] += int(len(chunk))
    for column in chunk.columns:
        audit["missing_values"][column] += int(chunk[column].isna().sum())
        audit["dtypes"].setdefault(column, str(chunk[column].dtype))

    latitude = pd.to_numeric(chunk["latitude"], errors="coerce")
    longitude = pd.to_numeric(chunk["longitude"], errors="coerce")
    for column, values in [
        ("latitude", latitude),
        ("longitude", longitude),
    ]:
        if values.notna().any():
            minimum_key = f"{column}_min"
            maximum_key = f"{column}_max"
            minimum = float(values.min())
            maximum = float(values.max())
            audit[minimum_key] = (
                minimum
                if audit[minimum_key] is None
                else min(audit[minimum_key], minimum)
            )
            audit[maximum_key] = (
                maximum
                if audit[maximum_key] is None
                else max(audit[maximum_key], maximum)
            )

    parsed_dates = pd.to_datetime(
        chunk["acq_date"],
        format="%Y-%m-%d",
        errors="coerce",
    )
    valid_dates = parsed_dates.dropna()
    if not valid_dates.empty:
        minimum_date = valid_dates.min().date().isoformat()
        maximum_date = valid_dates.max().date().isoformat()
        audit["acq_date_min"] = (
            minimum_date
            if audit["acq_date_min"] is None
            else min(audit["acq_date_min"], minimum_date)
        )
        audit["acq_date_max"] = (
            maximum_date
            if audit["acq_date_max"] is None
            else max(audit["acq_date_max"], maximum_date)
        )
    audit["invalid_acq_date_rows"] += int(parsed_dates.isna().sum())

    acquisition_time = pd.to_numeric(chunk["acq_time"], errors="coerce")
    valid_times = acquisition_time.dropna()
    if not valid_times.empty:
        minimum_time = int(valid_times.min())
        maximum_time = int(valid_times.max())
        audit["acq_time_min"] = (
            minimum_time
            if audit["acq_time_min"] is None
            else min(audit["acq_time_min"], minimum_time)
        )
        audit["acq_time_max"] = (
            maximum_time
            if audit["acq_time_max"] is None
            else max(audit["acq_time_max"], maximum_time)
        )
    digit_counts = acquisition_time.dropna().astype("int64").astype("string").str.len()
    for digits, count in digit_counts.value_counts().items():
        key = str(int(digits))
        audit["acq_time_digit_counts"][key] = (
            audit["acq_time_digit_counts"].get(key, 0) + int(count)
        )

    audit["invalid_acq_time_rows"] += int(
        (
            acquisition_time.isna()
            | (acquisition_time != np.floor(acquisition_time.fillna(0)))
            | (acquisition_time < 0)
            | (acquisition_time > 2359)
            | ((acquisition_time.fillna(0) % 100) >= 60)
            | (np.floor(acquisition_time.fillna(0) / 100) >= 24)
        ).sum()
    )
    if not audit["acq_time_samples"]:
        audit["acq_time_samples"] = (
            acquisition_time.dropna().astype("int64").head(12).tolist()
        )
    if not audit["acq_date_samples"]:
        audit["acq_date_samples"] = chunk["acq_date"].astype(str).head(5).tolist()

    original_dates = chunk["acq_date"].astype(str).to_numpy()
    valid_local_dates = pd.notna(local_dates)
    audit["timezone_date_shift_rows"] += int(
        np.sum(
            valid_local_dates
            & (local_dates.astype(str) != original_dates)
        )
    )

    confidence = chunk["confidence"].astype("string").fillna("<missing>")
    for value, count in confidence.value_counts(dropna=False).items():
        key = str(value)
        audit["confidence_counts"][key] = (
            audit["confidence_counts"].get(key, 0) + int(count)
        )
    for column, values in audit["metadata_values"].items():
        values.update(chunk[column].dropna().astype(str).unique().tolist())


def exact_row_key(chunk: pd.DataFrame, row_position: int) -> tuple[Any, ...]:
    """Build a full-record key only for detections in a location's radius."""
    values = chunk.iloc[row_position].tolist()
    return tuple(None if pd.isna(value) else value for value in values)


def inspect_and_match_viirs(
    root: Path,
    weather: pd.DataFrame,
    matcher: GeographicMatcher,
    radius_km: float,
    chunk_size: int,
    weather_dates: set[str],
) -> tuple[Counter[tuple[str, str, str]], dict[str, Any]]:
    raw_dir = root / "data" / "raw"
    input_files = [
        raw_dir / f"viirs-snpp_{year}_India.csv"
        for year in range(START_YEAR, END_YEAR + 1)
    ]
    missing_files = [path.name for path in input_files if not path.is_file()]
    if missing_files:
        raise FileNotFoundError(f"Missing VIIRS files: {missing_files}")

    weather_locations = weather[
        ["state", "district", "latitude", "longitude"]
    ].drop_duplicates()
    locations = weather_locations.to_dict(orient="records")
    location_index = {
        (item["state"], item["district"]): index
        for index, item in enumerate(locations)
    }

    fire_counts: Counter[tuple[str, str, str]] = Counter()
    seen_matched_rows: set[tuple[Any, ...]] = set()
    file_audits: list[dict[str, Any]] = []
    total_source_rows = 0
    valid_detection_rows = 0
    invalid_coordinate_rows = 0
    matched_source_rows = 0
    exact_duplicate_rows_removed = 0
    unique_matched_detections = 0
    unique_matched_in_weather_period = 0
    unique_matched_outside_weather_period = 0
    unique_location_assignments = 0
    in_period_location_assignments = 0
    detections_in_multiple_buffers = 0
    additional_overlap_assignments = 0
    matched_confidence_counts: Counter[str] = Counter()

    expected_columns: list[str] | None = None
    for path in input_files:
        header = list(pd.read_csv(path, nrows=0).columns)
        if expected_columns is None:
            expected_columns = header
        elif header != expected_columns:
            raise DatasetValidationError(
                f"VIIRS columns/order differ in {path.name}."
            )
        missing_columns = [column for column in VIIRS_COLUMNS if column not in header]
        if missing_columns:
            raise DatasetValidationError(
                f"{path.name} is missing required columns: {missing_columns}"
            )
        audit = new_file_audit(path, header)

        for chunk in pd.read_csv(path, chunksize=chunk_size, low_memory=False):
            total_source_rows += len(chunk)
            local_dates, valid_timestamps = parse_local_acquisition_dates(chunk)
            update_file_audit(audit, chunk, local_dates)

            latitude = pd.to_numeric(
                chunk["latitude"], errors="coerce"
            ).to_numpy(dtype=float)
            longitude = pd.to_numeric(
                chunk["longitude"], errors="coerce"
            ).to_numpy(dtype=float)
            valid_coordinates = (
                np.isfinite(latitude)
                & np.isfinite(longitude)
                & (latitude >= -90.0)
                & (latitude <= 90.0)
                & (longitude >= -180.0)
                & (longitude <= 180.0)
            )
            invalid_coordinate_rows += int((~valid_coordinates).sum())
            valid_rows = valid_coordinates & valid_timestamps
            valid_detection_rows += int(valid_rows.sum())

            candidate_positions = matcher.candidate_positions(
                latitude,
                longitude,
                valid_rows,
            )
            matched_rows, matched_location_indices = matcher.matching_pairs(
                latitude,
                longitude,
                candidate_positions,
            )
            if matched_rows.size == 0:
                continue

            unique_row_positions, inverse_indices = np.unique(
                matched_rows,
                return_inverse=True,
            )
            locations_by_row: list[list[int]] = [
                [] for _ in range(len(unique_row_positions))
            ]
            for inverse_index, location_number in zip(
                inverse_indices,
                matched_location_indices,
            ):
                locations_by_row[int(inverse_index)].append(int(location_number))

            matched_source_rows += len(unique_row_positions)
            audit["matched_source_rows"] += len(unique_row_positions)
            for row_number, row_position in enumerate(unique_row_positions):
                matched_locations = sorted(set(locations_by_row[row_number]))
                key = exact_row_key(chunk, int(row_position))
                if key in seen_matched_rows:
                    exact_duplicate_rows_removed += 1
                    audit["exact_duplicate_matched_rows_removed"] += 1
                    continue
                seen_matched_rows.add(key)
                unique_matched_detections += 1
                unique_location_assignments += len(matched_locations)
                if len(matched_locations) > 1:
                    detections_in_multiple_buffers += 1
                    additional_overlap_assignments += len(matched_locations) - 1

                local_date = local_dates[int(row_position)]
                if local_date not in weather_dates:
                    unique_matched_outside_weather_period += 1
                    continue

                unique_matched_in_weather_period += 1
                in_period_location_assignments += len(matched_locations)
                confidence = str(chunk.iloc[int(row_position)]["confidence"])
                matched_confidence_counts[confidence] += 1
                for location_number in matched_locations:
                    location = locations[location_number]
                    fire_counts[
                        (
                            str(location["state"]),
                            str(location["district"]),
                            str(local_date),
                        )
                    ] += 1

        audit["metadata_values"] = {
            column: sorted(values)
            for column, values in audit["metadata_values"].items()
        }
        file_audits.append(audit)

    unmatched_valid_source_rows = valid_detection_rows - matched_source_rows
    summary = {
        "input_files": file_audits,
        "input_columns": expected_columns or [],
        "total_source_rows": total_source_rows,
        "valid_rows_with_coordinates_and_acquisition_time": valid_detection_rows,
        "invalid_coordinate_rows_skipped": invalid_coordinate_rows,
        "unmatched_valid_source_rows_outside_all_location_buffers": unmatched_valid_source_rows,
        "matched_source_rows_before_exact_duplicate_suppression": matched_source_rows,
        "exact_duplicate_matched_rows_removed": exact_duplicate_rows_removed,
        "unique_detections_within_any_location_buffer": unique_matched_detections,
        "unique_matched_detections_with_local_dates_in_weather_period": unique_matched_in_weather_period,
        "unique_matched_detections_outside_weather_date_period": unique_matched_outside_weather_period,
        "unique_location_assignments_all_dates": unique_location_assignments,
        "unique_location_assignments_in_weather_period": in_period_location_assignments,
        "detections_assigned_to_multiple_location_buffers": detections_in_multiple_buffers,
        "additional_assignments_due_to_overlapping_buffers": additional_overlap_assignments,
        "matched_confidence_counts_no_filter": dict(matched_confidence_counts),
        "confidence_filtering": "None; all VIIRS confidence categories are retained.",
        "duplicate_handling": (
            "Exact full-row duplicates that fall within at least one matching radius "
            "are counted once globally. Non-identical records remain separate."
        ),
        "radius_km": radius_km,
    }
    return fire_counts, summary


def validate_weather(weather: pd.DataFrame) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    missing_columns = [
        column for column in REQUIRED_WEATHER_COLUMNS if column not in weather.columns
    ]
    if missing_columns:
        raise DatasetValidationError(
            f"Weather dataset is missing required columns: {missing_columns}"
        )
    if weather.empty:
        raise DatasetValidationError("Weather dataset contains no rows.")
    if weather.isna().any().any():
        missing = weather.isna().sum()
        raise DatasetValidationError(
            "Weather dataset contains missing values: "
            f"{missing[missing > 0].to_dict()}"
        )

    parsed_dates = pd.to_datetime(
        weather["date"],
        format="%Y-%m-%d",
        errors="coerce",
    )
    if parsed_dates.isna().any():
        raise DatasetValidationError("Weather dataset contains invalid ISO dates.")
    weather = weather.copy()
    weather["date"] = parsed_dates.dt.strftime("%Y-%m-%d")

    if weather.duplicated(LOCATION_KEY_COLUMNS).any():
        raise DatasetValidationError(
            "Weather contains duplicate state/district/date rows."
        )
    locations_frame = weather[
        ["state", "district", "latitude", "longitude"]
    ].drop_duplicates()
    if locations_frame.duplicated(["state", "district"]).any():
        raise DatasetValidationError(
            "A weather location maps to multiple representative coordinates."
        )
    locations = locations_frame.to_dict(orient="records")
    if len(locations) != 50:
        raise DatasetValidationError(
            f"Expected 50 representative locations; found {len(locations)}."
        )
    if weather["state"].nunique() != 14:
        raise DatasetValidationError(
            f"Expected 14 states; found {weather['state'].nunique()}."
        )
    expected_dates = set(weather["date"].unique())
    if len(expected_dates) != 1826:
        raise DatasetValidationError(
            f"Expected 1,826 daily dates; found {len(expected_dates)}."
        )
    expected_rows = len(locations) * len(expected_dates)
    if len(weather) != expected_rows:
        raise DatasetValidationError(
            f"Expected {expected_rows} weather rows; found {len(weather)}."
        )
    per_location_days = weather.groupby(["state", "district"])["date"].nunique()
    if not (per_location_days == len(expected_dates)).all():
        raise DatasetValidationError(
            "At least one weather location has incomplete date coverage."
        )
    return weather, locations


def target_distribution_report(dataframe: pd.DataFrame) -> dict[str, Any]:
    overall_counts = (
        dataframe["fire_detected"]
        .value_counts()
        .reindex([0, 1], fill_value=0)
    )
    per_location = []
    for (state, district), group in dataframe.groupby(["state", "district"]):
        counts = group["fire_detected"].value_counts().reindex([0, 1], fill_value=0)
        per_location.append(
            {
                "state": state,
                "district": district,
                "zero": int(counts.loc[0]),
                "one": int(counts.loc[1]),
                "locations_with_only_one_class": int(group["fire_detected"].nunique() == 1),
            }
        )

    dated = dataframe.assign(year=pd.to_datetime(dataframe["date"]).dt.year)
    by_location_year = []
    for (state, district, year), group in dated.groupby(
        ["state", "district", "year"]
    ):
        counts = group["fire_detected"].value_counts().reindex([0, 1], fill_value=0)
        by_location_year.append(
            {
                "state": state,
                "district": district,
                "year": int(year),
                "zero": int(counts.loc[0]),
                "one": int(counts.loc[1]),
                "rows": int(len(group)),
            }
        )
    by_year = []
    for year, group in dated.groupby("year"):
        counts = group["fire_detected"].value_counts().reindex([0, 1], fill_value=0)
        by_year.append(
            {
                "year": int(year),
                "zero": int(counts.loc[0]),
                "one": int(counts.loc[1]),
                "rows": int(len(group)),
            }
        )
    locations_with_only_one_class = [
        {
            "state": row["state"],
            "district": row["district"],
            "only_class": 0 if row["zero"] else 1,
        }
        for row in per_location
        if row["locations_with_only_one_class"]
    ]
    return {
        "overall": {
            "zero": int(overall_counts.loc[0]),
            "one": int(overall_counts.loc[1]),
        },
        "by_location": per_location,
        "by_year": by_year,
        "by_location_and_year": by_location_year,
        "locations_with_only_one_target_class": locations_with_only_one_class,
    }


def validation_report(
    dataframe: pd.DataFrame,
    fire_summary: dict[str, Any],
    matcher: GeographicMatcher,
) -> dict[str, Any]:
    overlaps = matcher.overlapping_location_pairs()
    parsed_dates = pd.to_datetime(dataframe["date"], errors="coerce")
    targets = target_distribution_report(dataframe)
    location_duplicates = int(
        dataframe.duplicated(LOCATION_KEY_COLUMNS).sum()
    )
    return {
        "shape": [int(dataframe.shape[0]), int(dataframe.shape[1])],
        "columns": list(dataframe.columns),
        "dtypes": {key: str(value) for key, value in dataframe.dtypes.items()},
        "locations": int(
            dataframe[["state", "district"]].drop_duplicates().shape[0]
        ),
        "states": int(dataframe["state"].nunique()),
        "missing_values_per_column": {
            column: int(count)
            for column, count in dataframe.isna().sum().items()
        },
        "duplicate_location_date_rows": location_duplicates,
        "date_coverage": {
            "earliest": None if parsed_dates.empty else parsed_dates.min().date().isoformat(),
            "latest": None if parsed_dates.empty else parsed_dates.max().date().isoformat(),
            "unique_dates": int(dataframe["date"].nunique()),
        },
        "target_distribution": targets,
        "fire_detection_matching": fire_summary,
        "geography": {
            "method": (
                "Chunked vectorized bounding-box prefilter followed by exact "
                "great-circle Haversine distance."
            ),
            "distance_reference": (
                "Representative latitude/longitude in the weather CSV; ERA5 grid "
                "coordinates are retained but are not used as matching centers."
            ),
            "radius_km": matcher.radius_km,
            "buffer_overlap_definition": (
                "Two circular buffers overlap or touch when their center distance "
                "is no greater than twice the configured radius."
            ),
            "overlapping_location_pair_count": len(overlaps),
            "overlapping_location_pairs": overlaps,
        },
        "target_semantics": (
            "Regional VIIRS satellite active-fire detection occurrence within the "
            "configured radius; detections are not verified crop-residue fires. "
            "No satellite detection does not prove that no fire occurred."
        ),
    }


def write_json_atomically(path: Path, value: dict[str, Any]) -> None:
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary_path, path)


def write_csv_atomically(dataframe: pd.DataFrame, path: Path) -> None:
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    dataframe.to_csv(temporary_path, index=False)
    os.replace(temporary_path, path)


def prepare_dataset(radius_km: float, chunk_size: int) -> int:
    root = project_root()
    weather_path = root / WEATHER_FILE
    output_path = root / OUTPUT_FILE
    metadata_path = root / METADATA_FILE
    if not weather_path.is_file():
        raise FileNotFoundError(f"Weather dataset not found: {weather_path}")

    weather_started_at = datetime.now(timezone.utc).isoformat()
    weather, locations = validate_weather(pd.read_csv(weather_path))
    weather_dates = set(weather["date"].unique())
    matcher = GeographicMatcher(locations, radius_km)
    fire_counts, fire_summary = inspect_and_match_viirs(
        root,
        weather,
        matcher,
        radius_km,
        chunk_size,
        weather_dates,
    )

    counts = pd.DataFrame(
        [
            {
                "state": state,
                "district": district,
                "date": date,
                "fire_detection_count": count,
            }
            for (state, district, date), count in fire_counts.items()
        ],
        columns=LOCATION_KEY_COLUMNS + ["fire_detection_count"],
    )
    merged = weather.merge(
        counts,
        on=LOCATION_KEY_COLUMNS,
        how="left",
        validate="one_to_one",
    )
    merged["fire_detection_count"] = (
        merged["fire_detection_count"].fillna(0).astype("int64")
    )
    merged["fire_detected"] = (merged["fire_detection_count"] > 0).astype("int8")
    merged["month"] = pd.to_datetime(merged["date"]).dt.month.astype("int8")

    ordered_columns = list(weather.columns) + [
        "month",
        "fire_detection_count",
        "fire_detected",
    ]
    merged = merged[ordered_columns]
    if len(merged) != len(weather):
        raise DatasetValidationError(
            "The left merge changed the number of weather location-date rows."
        )
    if merged["fire_detected"].ne(
        (merged["fire_detection_count"] > 0).astype("int8")
    ).any():
        raise DatasetValidationError("Binary labels do not match fire counts.")

    write_csv_atomically(merged, output_path)
    validated_csv = pd.read_csv(output_path)
    report = validation_report(validated_csv, fire_summary, matcher)
    output_valid = (
        report["shape"][0] == len(weather)
        and report["locations"] == len(locations)
        and report["states"] == 14
        and report["duplicate_location_date_rows"] == 0
        and not any(report["missing_values_per_column"].values())
        and report["date_coverage"]["earliest"] == weather["date"].min()
        and report["date_coverage"]["latest"] == weather["date"].max()
        and validated_csv["fire_detection_count"].ge(0).all()
        and validated_csv["fire_detected"].isin([0, 1]).all()
    )

    metadata = {
        "run": {
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "weather_input": str(weather_path.relative_to(root)),
            "weather_loaded_at_utc": weather_started_at,
            "output_csv": str(output_path.relative_to(root)),
            "radius_km": radius_km,
            "chunk_size": chunk_size,
        },
        "acquisition_time": {
            "source_field": "acq_time",
            "format": "HHMM UTC; short numeric values are left-padded to four digits.",
            "conversion": (
                "Combine acq_date and acq_time as UTC, convert the timestamp to "
                "Asia/Kolkata, then use the local calendar date for matching."
            ),
            "reference": TIME_REFERENCE_URL,
            "firms_api_documentation": FIRMS_API_DOCUMENTATION_URL,
        },
        "confidence_filtering": (
            "No confidence categories were filtered; l, n, and h detections are retained."
        ),
        "location_coordinate_note": (
            "Matches use the representative latitude/longitude in the weather CSV. "
            "Returned ERA5 grid coordinates remain in the output as separate columns."
        ),
        "radius_reasoning_and_limitations": (
            "The initial 25 km radius is a prototype scale comparable to the nominal "
            "ERA5 0.25-degree grid spacing, not a fire-perimeter estimate. It can "
            "include unrelated regional activity, and overlapping circles can count "
            "one satellite detection for more than one location."
        ),
        "validation": report,
        "output_valid": bool(output_valid),
    }
    write_json_atomically(metadata_path, metadata)

    print(json.dumps(metadata, indent=2, default=str))
    print(f"\nDataset saved to: {output_path}")
    print(f"Metadata saved to: {metadata_path}")
    if not output_valid:
        print("Dataset validation failed; inspect the report before using the file.")
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--radius-km",
        type=float,
        default=DEFAULT_RADIUS_KM,
        help="Great-circle fire matching radius in kilometres (default: 25).",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=DEFAULT_CHUNK_SIZE,
        help="Number of VIIRS rows read at a time (default: 150000).",
    )
    args = parser.parse_args()
    if not math.isfinite(args.radius_km) or args.radius_km <= 0:
        parser.error("--radius-km must be a positive finite number.")
    if args.chunk_size <= 0:
        parser.error("--chunk-size must be a positive integer.")
    try:
        return prepare_dataset(args.radius_km, args.chunk_size)
    except (DatasetValidationError, FileNotFoundError, pd.errors.ParserError) as error:
        parser.exit(1, f"Dataset preparation failed: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())