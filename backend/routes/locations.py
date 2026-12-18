import csv
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, status


router = APIRouter(prefix="/locations", tags=["locations"])
CROP_YIELD_DATA_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "crop_yield.csv"
)


@lru_cache(maxsize=1)
def _read_location_data() -> dict[str, tuple[str, ...]]:
    try:
        with CROP_YIELD_DATA_PATH.open(
            "r",
            encoding="utf-8-sig",
            newline="",
        ) as data_file:
            reader = csv.DictReader(data_file)
            if not {"State_Name", "District_Name"}.issubset(reader.fieldnames or []):
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Location dataset has an unsupported format.",
                )
            locations: dict[str, set[str]] = {}
            for row in reader:
                state = (row.get("State_Name") or "").strip()
                district = (row.get("District_Name") or "").strip()
                if state and district:
                    locations.setdefault(state, set()).add(district)
    except FileNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Location data is not installed.",
        ) from error
    except (OSError, UnicodeError, csv.Error) as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Location data could not be read.",
        ) from error

    return {
        state: tuple(sorted(districts, key=str.casefold))
        for state, districts in locations.items()
    }


@router.get("/states")
def list_states() -> dict[str, list[str]]:
    locations = _read_location_data()
    return {"items": sorted(locations, key=str.casefold)}


@router.get("/districts")
def list_districts(state: str = Query(min_length=1)) -> dict[str, list[str]]:
    locations = _read_location_data()
    matching_state = next(
        (name for name in locations if name.casefold() == state.strip().casefold()),
        None,
    )
    if matching_state is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="State not found in the location dataset.",
        )
    return {"items": list(locations[matching_state])}
