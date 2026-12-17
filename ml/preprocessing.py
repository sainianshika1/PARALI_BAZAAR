"""Clean crop production records and calculate yield only with verified units."""

import csv
import json
import math
from pathlib import Path
from typing import Dict, Mapping, Optional, Tuple


_OUTPUT_COLUMNS = [
    "State_Name",
    "District_Name",
    "Crop_Year",
    "Season",
    "Crop",
    "Area",
    "Area_Unit",
    "Production",
    "Production_Unit",
    "Unit_Source",
    "Yield_t_per_ha",
    "Yield_Status",
]


def _normalize_text(value: Optional[str]) -> str:
    return " ".join((value or "").split())


def _finite_nonnegative_number(value: str, column: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{column} must be numeric.") from exc

    if not math.isfinite(number):
        raise ValueError(f"{column} must be finite.")
    if number < 0:
        raise ValueError(f"{column} must not be negative.")
    return number


def _verified_unit_record(
    crop: str,
    units_by_crop: Mapping[str, Mapping[str, str]],
) -> Optional[Tuple[str, str, str]]:
    record = units_by_crop.get(crop.casefold())
    if record is None:
        return None

    area_unit = _normalize_text(record.get("area_unit"))
    production_unit = _normalize_text(record.get("production_unit"))
    source = _normalize_text(record.get("source"))
    if not area_unit or not production_unit or not source:
        raise ValueError(
            "Each unit record must include area_unit, production_unit, and source."
        )
    return area_unit, production_unit, source


def preprocess_crop_production(
    project_root: Optional[Path] = None,
    verified_units_by_crop: Optional[Mapping[str, Mapping[str, str]]] = None,
) -> Dict[str, object]:
    """Write a cleaned crop_yield.csv and return its validation report.

    Unit records are keyed by normalized crop name and must provide
    ``area_unit``, ``production_unit``, and a documentation ``source``.
    Yield is calculated only for records explicitly documented in hectares
    and tonnes. No unit conversions are applied.
    """
    root = Path(project_root) if project_root is not None else Path(__file__).resolve().parents[1]
    source_path = root / "data" / "crop_production.csv"
    coefficients_path = root / "data" / "crop_coefficients.csv"
    output_path = root / "data" / "crop_yield.csv"

    if not source_path.is_file():
        raise FileNotFoundError(f"Crop production CSV not found: {source_path}")
    if not coefficients_path.is_file():
        raise FileNotFoundError(f"Crop coefficients CSV not found: {coefficients_path}")

    normalized_units: Dict[str, Mapping[str, str]] = {}
    if verified_units_by_crop is not None:
        normalized_units = {
            _normalize_text(crop).casefold(): record
            for crop, record in verified_units_by_crop.items()
        }

    with coefficients_path.open("r", encoding="utf-8-sig", newline="") as file:
        coefficient_reader = csv.DictReader(file)
        if not coefficient_reader.fieldnames or "crop_type" not in coefficient_reader.fieldnames:
            raise ValueError("crop_coefficients.csv must contain a crop_type column.")
        supported_crops = {
            _normalize_text(row.get("crop_type")).casefold(): _normalize_text(
                row.get("crop_type")
            )
            for row in coefficient_reader
            if _normalize_text(row.get("crop_type"))
        }

    unknown_unit_crops = set(normalized_units) - set(supported_crops)
    if unknown_unit_crops:
        raise ValueError(
            "Unit metadata contains crops not present in crop_coefficients.csv: "
            + ", ".join(sorted(unknown_unit_crops))
        )

    required_columns = {
        "State_Name",
        "District_Name",
        "Crop_Year",
        "Season",
        "Crop",
        "Area",
        "Production",
    }
    cleaned_rows = []
    seen_keys: Dict[Tuple[str, str, int, str, str], Tuple[float, float]] = {}
    dropped_rows = {
        "unsupported_crop": 0,
        "missing_required_value": 0,
        "invalid_year": 0,
        "invalid_area": 0,
        "nonpositive_area": 0,
        "missing_or_invalid_production": 0,
        "negative_production": 0,
        "duplicate": 0,
    }

    with source_path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames or not required_columns.issubset(reader.fieldnames):
            missing = sorted(required_columns - set(reader.fieldnames or []))
            raise ValueError(
                "crop_production.csv is missing required columns: "
                + ", ".join(missing)
            )

        for source_row in reader:
            normalized_crop = _normalize_text(source_row.get("Crop"))
            crop = supported_crops.get(normalized_crop.casefold())
            if crop is None:
                dropped_rows["unsupported_crop"] += 1
                continue

            state = _normalize_text(source_row.get("State_Name"))
            district = _normalize_text(source_row.get("District_Name"))
            season = _normalize_text(source_row.get("Season"))
            year_text = _normalize_text(source_row.get("Crop_Year"))
            if not all((state, district, season, year_text, normalized_crop)):
                dropped_rows["missing_required_value"] += 1
                continue

            try:
                year_number = float(year_text)
                if not math.isfinite(year_number) or not year_number.is_integer():
                    raise ValueError
                year = int(year_number)
            except ValueError:
                dropped_rows["invalid_year"] += 1
                continue

            area_text = _normalize_text(source_row.get("Area"))
            try:
                area = _finite_nonnegative_number(area_text, "Area")
            except ValueError:
                dropped_rows["invalid_area"] += 1
                continue
            if area <= 0:
                dropped_rows["nonpositive_area"] += 1
                continue

            production_text = _normalize_text(source_row.get("Production"))
            if not production_text:
                dropped_rows["missing_or_invalid_production"] += 1
                continue
            try:
                production = _finite_nonnegative_number(production_text, "Production")
            except ValueError as exc:
                if "must not be negative" in str(exc):
                    dropped_rows["negative_production"] += 1
                else:
                    dropped_rows["missing_or_invalid_production"] += 1
                continue

            key = (state.casefold(), district.casefold(), year, season.casefold(), crop.casefold())
            measurements = (area, production)
            previous_measurements = seen_keys.get(key)
            if previous_measurements is not None:
                if previous_measurements != measurements:
                    raise ValueError(
                        "Conflicting duplicate crop records found for "
                        f"{state}, {district}, {year}, {season}, {crop}."
                    )
                dropped_rows["duplicate"] += 1
                continue
            seen_keys[key] = measurements

            unit_record = _verified_unit_record(crop.casefold(), normalized_units)
            area_unit = ""
            production_unit = ""
            unit_source = ""
            yield_value = ""
            yield_status = "units_unverified"

            if unit_record is not None:
                area_unit, production_unit, unit_source = unit_record
                area_is_hectares = area_unit.casefold() in {
                    "ha",
                    "hectare",
                    "hectares",
                }
                production_is_tonnes = production_unit.casefold() in {
                    "tonne",
                    "tonnes",
                }
                if area_is_hectares and production_is_tonnes:
                    yield_value = production / area
                    if not math.isfinite(yield_value):
                        raise ValueError("Yield calculation produced a non-finite value.")
                    yield_status = "calculated"
                else:
                    yield_status = "units_not_compatible"

            cleaned_rows.append(
                {
                    "State_Name": state,
                    "District_Name": district,
                    "Crop_Year": year,
                    "Season": season,
                    "Crop": crop,
                    "Area": area,
                    "Area_Unit": area_unit,
                    "Production": production,
                    "Production_Unit": production_unit,
                    "Unit_Source": unit_source,
                    "Yield_t_per_ha": yield_value,
                    "Yield_Status": yield_status,
                }
            )

    with output_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=_OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(cleaned_rows)

    with output_path.open("r", encoding="utf-8-sig", newline="") as file:
        output_reader = csv.DictReader(file)
        if output_reader.fieldnames != _OUTPUT_COLUMNS:
            raise ValueError("Generated crop_yield.csv has unexpected columns.")
        validated_rows = list(output_reader)

    if len(validated_rows) != len(cleaned_rows):
        raise ValueError("Generated crop_yield.csv row count does not match cleaned data.")
    for row in validated_rows:
        if row["Crop"].casefold() not in supported_crops:
            raise ValueError(f"Unsupported crop found in output: {row['Crop']}")
        if row["Yield_Status"] == "calculated":
            if not row["Area_Unit"] or not row["Production_Unit"] or not row["Unit_Source"]:
                raise ValueError("Calculated yield is missing unit provenance.")
            if row["Area_Unit"].casefold() not in {"ha", "hectare", "hectares"}:
                raise ValueError("Calculated yield does not use hectares.")
            if row["Production_Unit"].casefold() not in {"tonne", "tonnes"}:
                raise ValueError("Calculated yield does not use tonnes.")

    missing_values = {
        column: sum(1 for row in validated_rows if not row[column].strip())
        for column in _OUTPUT_COLUMNS
    }
    status_counts: Dict[str, int] = {}
    for row in validated_rows:
        status_counts[row["Yield_Status"]] = status_counts.get(row["Yield_Status"], 0) + 1

    return {
        "source": str(source_path.relative_to(root)),
        "output": str(output_path.relative_to(root)),
        "columns": _OUTPUT_COLUMNS,
        "row_count": len(validated_rows),
        "missing_values": missing_values,
        "yield_status_counts": status_counts,
        "dropped_rows": dropped_rows,
        "sample_records": validated_rows[:5],
    }


if __name__ == "__main__":
    print(json.dumps(preprocess_crop_production(), indent=2))