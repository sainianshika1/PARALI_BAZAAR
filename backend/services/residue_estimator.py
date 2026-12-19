"""Estimate crop residue from caller-supplied agronomic inputs."""

import math
from pathlib import Path
from typing import Any, Dict, Optional


def _finite_number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number.")

    try:
        number = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be a finite number.") from exc

    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number.")
    return number


def _required_text(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string.")
    return value.strip()


def estimate_residue(
    *,
    crop_type: str,
    state: str,
    district: str,
    area_ha: float,
    recoverable_fraction: Optional[float] = None,
    recovery_source: Optional[str] = None,
    reserved_or_committed_t: Optional[float] = None,
) -> Dict[str, Any]:
    """Estimate gross above-ground dry crop residue in tonnes.

    Crop yields in the input dataset have a documented tonne unit but no
    documented moisture basis. The coefficient file specifies dry matter, so
    this estimate assumes reported yield needs conversion by its dry matter
    fraction. Dry-matter conversion follows IPCC 2006 Volume 4, Chapter 11,
    Equation 11.7 (page 11.15). Above-ground dry residue follows Table 11.2
    (page 11.17): AGDM = (Crop / 1000) * slope + intercept, where Crop is
    kg dry matter per hectare. Since this function uses tonnes dry matter per
    hectare, the conversion to kilograms and division by 1000 cancel.

    The result is an estimate, not a measurement or a guarantee of residue
    recoverability or saleability.
    """
    crop_type = _required_text(crop_type, "crop_type")
    state = _required_text(state, "state")
    district = _required_text(district, "district")

    area = _finite_number(area_ha, "area_ha")
    if area <= 0:
        raise ValueError("area_ha must be greater than zero.")

    crop_coefficients = get_crop_coefficients(crop_type)
    crop_yield = _finite_number(
        get_crop_yield(crop_type, state, district),
        "yield_t_per_ha",
    )
    if crop_yield < 0:
        raise ValueError("yield_t_per_ha must not be negative.")
    if crop_yield == 0:
        raise ValueError(
            "Historical yield is zero; the regression intercept would estimate "
            "residue without positive crop yield, so no estimate was made."
        )

    dry_matter_fraction = _finite_number(
        crop_coefficients["dry_matter_fraction"],
        "dry_matter_fraction",
    )
    slope = _finite_number(crop_coefficients["slope"], "slope")
    intercept = _finite_number(
        crop_coefficients["intercept_t_per_ha"],
        "intercept_t_per_ha",
    )
    mass_basis = _required_text(crop_coefficients["mass_basis"], "mass_basis")
    if not 0 < dry_matter_fraction <= 1 or slope < 0 or intercept < 0:
        raise ValueError(f"Invalid scientific coefficients for crop {crop_type!r}.")
    if mass_basis.casefold() not in {"dry matter", "dry-matter"}:
        raise ValueError(
            f"Unsupported residue coefficient mass basis for crop {crop_type!r}: "
            f"{mass_basis!r}."
        )

    harvested_product_t = area * crop_yield
    dry_yield_t_per_ha = crop_yield * dry_matter_fraction
    residue_per_hectare_t = dry_yield_t_per_ha * slope + intercept
    generated_residue_t = area * residue_per_hectare_t

    if not all(
        math.isfinite(value)
        for value in (
            harvested_product_t,
            dry_yield_t_per_ha,
            residue_per_hectare_t,
            generated_residue_t,
        )
    ):
        raise ValueError("The inputs produce a non-finite residue estimate.")

    recovered_fraction_value = None
    recovery_source_value = None
    recoverable_residue_t = None
    if recoverable_fraction is None and recovery_source is not None:
        raise ValueError("recovery_source requires recoverable_fraction.")
    if recoverable_fraction is not None:
        recovered_fraction_value = _finite_number(
            recoverable_fraction,
            "recoverable_fraction",
        )
        if not 0 <= recovered_fraction_value <= 1:
            raise ValueError("recoverable_fraction must be between 0 and 1.")
        if recovery_source is None:
            raise ValueError("recovery_source is required with recoverable_fraction.")
        recovery_source_value = _required_text(recovery_source, "recovery_source")
        recoverable_residue_t = generated_residue_t * recovered_fraction_value

    reserved_t = None
    if reserved_or_committed_t is not None:
        reserved_t = _finite_number(
            reserved_or_committed_t,
            "reserved_or_committed_t",
        )
        if reserved_t < 0:
            raise ValueError("reserved_or_committed_t must not be negative.")
        if reserved_t > generated_residue_t:
            raise ValueError(
                "reserved_or_committed_t cannot exceed generated_residue_t."
            )
        if recoverable_residue_t is not None and reserved_t > recoverable_residue_t:
            raise ValueError(
                "reserved_or_committed_t cannot exceed recoverable_residue_t."
            )

    available_for_sale_t = None
    if recoverable_residue_t is not None and reserved_t is not None:
        available_for_sale_t = recoverable_residue_t - reserved_t

    if available_for_sale_t is not None:
        status = "complete"
    elif recoverable_residue_t is not None:
        status = "recoverable_estimate_only"
    else:
        status = "gross_estimate_only"

    return {
        "crop": {
            "type": crop_type,
            "state": state,
            "district": district,
            "region": crop_coefficients["region"],
        },
        "inputs": {
            "area_ha": area,
            "yield_t_per_ha": crop_yield,
            "dry_yield_t_per_ha": dry_yield_t_per_ha,
        },
        "coefficient": {
            "dry_matter_fraction": dry_matter_fraction,
            "slope": slope,
            "intercept_t_per_ha": intercept,
            "mass_basis": mass_basis,
            "source": crop_coefficients["source"],
            "region": crop_coefficients["region"],
        },
        "assumptions": {
            "yield_mass_basis": (
                "Unverified: historical yield is assumed to need conversion "
                "to dry matter using dry_matter_fraction."
            ),
            "regression_provenance": (
                "IPCC 2006 Guidelines Volume 4 Chapter 11 Equation 11.7 "
                "(page 11.15) documents dry-matter conversion. Table 11.2 "
                "(page 11.17) provides AGDM = (Crop / 1000) * slope + "
                "intercept, with Crop in kg dry matter per hectare. The "
                "verified Rice, Wheat, Maize, and Barley coefficients are "
                "used with yield in tonnes dry matter per hectare, so the "
                "kilogram conversion and division by 1000 cancel. This is "
                "estimated gross above-ground dry residue, not measured or "
                "guaranteed saleable residue."
            ),
        },
        "recovery": {
            "recoverable_fraction": recovered_fraction_value,
            "source": recovery_source_value,
            "reserved_or_committed_t": reserved_t,
        },
        "estimates": {
            "harvested_product_t": harvested_product_t,
            "residue_per_hectare_t": residue_per_hectare_t,
            "generated_residue_t": generated_residue_t,
            "recoverable_residue_t": recoverable_residue_t,
            "available_for_sale_t": available_for_sale_t,
        },
        "status": status,
    }


def get_crop_yield(crop_type: str, state: str, district: str) -> float:
    """Return the median annual historical yield in tonnes per hectare.

    The CSV is resolved relative to the project root, not the current working
    directory. Seasonal records are combined into one area-weighted annual
    yield; when a Whole Year record exists for a year, it takes precedence to
    avoid counting that crop year alongside its seasonal records.
    """
    import pandas as pd

    crop_type = _required_text(crop_type, "crop_type")
    state = _required_text(state, "state")
    district = _required_text(district, "district")
    csv_path = Path(__file__).resolve().parents[2] / "data" / "crop_yield.csv"
    if not csv_path.is_file():
        raise FileNotFoundError(f"Crop yield data not found: {csv_path}")

    data = pd.read_csv(csv_path)
    required_columns = {
        "State_Name",
        "District_Name",
        "Crop_Year",
        "Season",
        "Crop",
        "Area",
        "Area_Unit",
        "Production",
        "Production_Unit",
        "Yield_t_per_ha",
        "Yield_Status",
    }
    missing_columns = required_columns - set(data.columns)
    if missing_columns:
        raise ValueError(
            "Crop yield data is missing required columns: "
            + ", ".join(sorted(missing_columns))
        )

    def normalized(series: Any) -> Any:
        return series.astype("string").str.strip().str.casefold()

    matches = data.loc[
        normalized(data["Crop"]).eq(crop_type.casefold())
        & normalized(data["State_Name"]).eq(state.casefold())
        & normalized(data["District_Name"]).eq(district.casefold())
    ].copy()
    if matches.empty:
        raise ValueError(
            "No crop yield records found for "
            f"crop={crop_type!r}, state={state!r}, district={district!r}."
        )

    matches["_area"] = pd.to_numeric(matches["Area"], errors="coerce")
    matches["_production"] = pd.to_numeric(matches["Production"], errors="coerce")
    matches["_yield"] = pd.to_numeric(matches["Yield_t_per_ha"], errors="coerce")
    matches["_year"] = pd.to_numeric(matches["Crop_Year"], errors="coerce")
    matches["_season"] = matches["Season"].astype("string").str.strip()

    valid = (
        normalized(matches["Yield_Status"]).eq("calculated")
        & normalized(matches["Area_Unit"]).isin({"ha", "hectare", "hectares"})
        & normalized(matches["Production_Unit"]).isin({"tonne", "tonnes"})
        & matches["_area"].gt(0)
        & matches["_production"].ge(0)
        & matches["_yield"].ge(0)
        & matches["_year"].notna()
        & matches["_year"].mod(1).eq(0)
        & matches["_season"].notna()
        & matches["_season"].ne("")
    )
    valid &= matches[["_area", "_production", "_yield", "_year"]].apply(
        lambda column: column.map(
            lambda value: math.isfinite(float(value)) if pd.notna(value) else False
        )
    ).all(axis=1)
    valid &= matches.apply(
        lambda row: math.isclose(
            float(row["_yield"]),
            float(row["_production"]) / float(row["_area"]),
            rel_tol=1e-9,
            abs_tol=1e-12,
        )
        if pd.notna(row["_yield"])
        and pd.notna(row["_production"])
        and pd.notna(row["_area"])
        and row["_area"] > 0
        else False,
        axis=1,
    )
    matches = matches.loc[valid].copy()
    if matches.empty:
        raise ValueError(
            "No valid calculated yield records found for "
            f"crop={crop_type!r}, state={state!r}, district={district!r}."
        )

    matches["_year"] = matches["_year"].astype(int)
    matches["_season_key"] = matches["_season"].str.casefold()
    matches = matches.drop_duplicates(
        subset=["_year", "_season_key", "_area", "_production"]
    )
    season_counts = matches.groupby(["_year", "_season_key"]).size()
    conflicting_seasons = season_counts[season_counts > 1]
    if not conflicting_seasons.empty:
        year, season = conflicting_seasons.index[0]
        raise ValueError(
            "Multiple conflicting records found for "
            f"{crop_type!r}, {state!r}, {district!r}, "
            f"year={int(year)}, season={season!r}."
        )

    annual_yields = []
    for _, year_records in matches.groupby("_year", sort=True):
        whole_year_records = year_records.loc[
            year_records["_season_key"].eq("whole year")
        ]
        if not whole_year_records.empty:
            if len(whole_year_records) != 1:
                raise ValueError(
                    "Multiple conflicting Whole Year records found for "
                    f"{crop_type!r}, {state!r}, {district!r}, "
                    f"year={int(year_records['_year'].iloc[0])}."
                )
            annual_yields.append(float(whole_year_records["_yield"].iloc[0]))
            continue

        annual_area = float(year_records["_area"].sum())
        annual_production = float(year_records["_production"].sum())
        if annual_area > 0:
            annual_yield = annual_production / annual_area
            if math.isfinite(annual_yield):
                annual_yields.append(annual_yield)

    if not annual_yields:
        raise ValueError(
            "No valid annual yield records found for "
            f"crop={crop_type!r}, state={state!r}, district={district!r}."
        )

    return float(pd.Series(annual_yields, dtype="float64").median())


def get_crop_coefficients(crop_type: str) -> Dict[str, Any]:
    """Return validated residue coefficients for a crop from the project CSV."""
    import pandas as pd

    crop_type = _required_text(crop_type, "crop_type")
    csv_path = Path(__file__).resolve().parents[2] / "data" / "crop_coefficients.csv"
    if not csv_path.is_file():
        raise FileNotFoundError(f"Crop coefficients data not found: {csv_path}")

    data = pd.read_csv(csv_path)
    required_columns = {
        "crop_type",
        "dry_matter_fraction",
        "slope",
        "intercept_t_per_ha",
        "mass_basis",
        "source",
        "region",
    }
    missing_columns = required_columns - set(data.columns)
    if missing_columns:
        raise ValueError(
            "Crop coefficients data is missing required columns: "
            + ", ".join(sorted(missing_columns))
        )

    crop_names = data["crop_type"].astype("string").str.strip()
    matches = data.loc[crop_names.str.casefold().eq(crop_type.casefold())]
    if matches.empty:
        raise ValueError(f"Unsupported crop type: {crop_type!r}.")
    if len(matches) > 1:
        raise ValueError(f"Ambiguous coefficient records for crop type: {crop_type!r}.")

    row = matches.iloc[0]
    try:
        dry_matter_fraction = _finite_number(
            float(row["dry_matter_fraction"]),
            "dry_matter_fraction",
        )
        slope = _finite_number(float(row["slope"]), "slope")
        intercept = _finite_number(
            float(row["intercept_t_per_ha"]),
            "intercept_t_per_ha",
        )
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(
            f"Invalid numeric coefficient values for crop type {crop_type!r}."
        ) from exc

    if not 0 < dry_matter_fraction <= 1:
        raise ValueError(
            f"Invalid dry_matter_fraction for crop type {crop_type!r}; "
            "expected a value greater than 0 and at most 1."
        )
    if slope < 0:
        raise ValueError(f"Invalid negative slope for crop type {crop_type!r}.")
    if intercept < 0:
        raise ValueError(
            f"Invalid negative intercept_t_per_ha for crop type {crop_type!r}."
        )

    def coefficient_text(column: str) -> str:
        value = row[column]
        if pd.isna(value) or not str(value).strip():
            raise ValueError(
                f"Invalid empty {column} for crop type {crop_type!r}."
            )
        return str(value).strip()

    return {
        "crop_type": coefficient_text("crop_type"),
        "dry_matter_fraction": dry_matter_fraction,
        "slope": slope,
        "intercept_t_per_ha": intercept,
        "mass_basis": coefficient_text("mass_basis"),
        "source": coefficient_text("source"),
        "region": coefficient_text("region"),
    }