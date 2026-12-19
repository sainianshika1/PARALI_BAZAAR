"""Rule-based recommendations for matching farmer listings with buyers.

Inputs are plain dictionaries; this module has no database, API, or order
management dependencies. Scores are heuristic recommendations, not ML
predictions or absolute measures of buyer suitability. Distance and price
scores are normalized relative to the eligible buyer set. Haversine distance
is straight-line geographical distance, not road or transportation distance.
Estimated earnings are gross and exclude transportation and other expenses.
Recommendations do not create orders, reserve quantities, or change buyer
demand.

The default score weights are configurable through ``SCORING_WEIGHTS``.
Distance and price scores are min-max normalized within the eligible match
set. ``match_buyers`` quantity compatibility is matched quantity divided by
the farmer's available listing quantity; ``match_farmers`` quantity fulfillment
is matched quantity divided by the buyer's required quantity. If all eligible
distances or prices are identical, that factor scores 1.0.
"""

import math
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Sequence, Tuple


SUPPORTED_CROP_TYPES = ("Rice", "Wheat", "Maize", "Barley")
EARTH_RADIUS_KM = 6371.0088
_INDIA_TIMEZONE = timezone(timedelta(hours=5, minutes=30))

# Weights may be changed by the application before calling match_buyers().
# Values are normalized at runtime, so they need not add up to exactly 1.
SCORING_WEIGHTS = {
    "distance": 0.40,
    "quantity": 0.30,
    "price": 0.30,
}

_FARMER_FIELDS = (
    "listing_id",
    "crop_type",
    "available_quantity_t",
    "latitude",
    "longitude",
    "clearance_deadline",
)
_BUYER_FIELDS = (
    "buyer_id",
    "factory_name",
    "accepted_crop_types",
    "required_quantity_t",
    "latitude",
    "longitude",
    "offered_price_per_tonne",
    "collection_date",
    "is_active",
)
_REVERSE_BUYER_FIELDS = (
    "buyer_id",
    "accepted_crop_types",
    "required_quantity_t",
    "latitude",
    "longitude",
    "offered_price_per_tonne",
    "collection_date",
    "is_active",
)
_REVERSE_FARMER_FIELDS = (
    "listing_id",
    "farmer_id",
    "crop_type",
    "available_quantity_t",
    "latitude",
    "longitude",
    "clearance_deadline",
    "is_active",
    "asking_price_per_tonne",
)


def _required_id(value: Any, name: str) -> Any:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError(f"{name} must be a non-empty string or integer.")
    if isinstance(value, str) and not value.strip():
        raise ValueError(f"{name} must be a non-empty string or integer.")
    return value.strip() if isinstance(value, str) else value


def _required_text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string.")
    return value.strip()


def _finite_number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number.")
    try:
        number = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be a finite number.") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number.")
    return number


def _coordinate(value: Any, name: str, minimum: float, maximum: float) -> float:
    number = _finite_number(value, name)
    if not minimum <= number <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}.")
    return number


def _positive_quantity(value: Any, name: str) -> float:
    number = _finite_number(value, name)
    if number <= 0:
        raise ValueError(f"{name} must be greater than zero.")
    return number


def _nonnegative_quantity(value: Any, name: str) -> float:
    number = _finite_number(value, name)
    if number < 0:
        raise ValueError(f"{name} must not be negative.")
    return number


def _calendar_date(value: Any, name: str) -> date:
    if isinstance(value, datetime):
        raise ValueError(f"{name} must be a calendar date, not a datetime.")
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"{name} must use YYYY-MM-DD format.") from exc
        if parsed.isoformat() != value:
            raise ValueError(f"{name} must use YYYY-MM-DD format.")
        return parsed
    raise ValueError(f"{name} must be a date or YYYY-MM-DD string.")


def _crop_name(value: Any, name: str) -> str:
    crop = _required_text(value, name)
    supported = {item.casefold(): item for item in SUPPORTED_CROP_TYPES}
    normalized = supported.get(crop.casefold())
    if normalized is None:
        choices = ", ".join(SUPPORTED_CROP_TYPES)
        raise ValueError(f"{name} must be one of: {choices}.")
    return normalized


def _check_fields(record: Dict[str, Any], fields: Tuple[str, ...], name: str) -> None:
    missing = [field for field in fields if field not in record]
    if missing:
        raise ValueError(f"{name} is missing required field(s): {', '.join(missing)}.")


def _haversine_km(
    latitude_a: float,
    longitude_a: float,
    latitude_b: float,
    longitude_b: float,
) -> float:
    lat_a = math.radians(latitude_a)
    lat_b = math.radians(latitude_b)
    delta_lat = lat_b - lat_a
    delta_lon = math.radians(longitude_b - longitude_a)
    haversine = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat_a) * math.cos(lat_b) * math.sin(delta_lon / 2) ** 2
    )
    central_angle = 2 * math.asin(math.sqrt(min(1.0, haversine)))
    return EARTH_RADIUS_KM * central_angle


def _normalized_range_scores(
    values: List[float],
    higher_is_better: bool,
) -> List[float]:
    minimum = min(values)
    maximum = max(values)
    if minimum == maximum:
        return [1.0] * len(values)
    if higher_is_better:
        return [(value - minimum) / (maximum - minimum) for value in values]
    return [(maximum - value) / (maximum - minimum) for value in values]


def _normalized_weights() -> Dict[str, float]:
    expected = {"distance", "quantity", "price"}
    if not isinstance(SCORING_WEIGHTS, dict) or set(SCORING_WEIGHTS) != expected:
        raise ValueError(
            "SCORING_WEIGHTS must contain exactly distance, quantity, and price."
        )
    weights = {
        name: _finite_number(value, f"SCORING_WEIGHTS[{name!r}]")
        for name, value in SCORING_WEIGHTS.items()
    }
    if any(value < 0 for value in weights.values()):
        raise ValueError("SCORING_WEIGHTS values must not be negative.")
    total = sum(weights.values())
    if total <= 0 or not math.isfinite(total):
        raise ValueError("SCORING_WEIGHTS must have a finite positive total.")
    return {name: value / total for name, value in weights.items()}


def _buyer_record(record: Any, index: int) -> Dict[str, Any]:
    label = f"buyers[{index}]"
    if not isinstance(record, dict):
        raise TypeError(f"{label} must be a dictionary.")
    _check_fields(record, _BUYER_FIELDS, label)

    buyer_id = _required_id(record["buyer_id"], f"{label}.buyer_id")
    factory_name = _required_text(record["factory_name"], f"{label}.factory_name")
    accepted_value = record["accepted_crop_types"]
    if not isinstance(accepted_value, (list, tuple)) or not accepted_value:
        raise ValueError(
            f"{label}.accepted_crop_types must be a non-empty list or tuple."
        )
    accepted_crops = {
        _crop_name(crop, f"{label}.accepted_crop_types[{crop_index}]")
        for crop_index, crop in enumerate(accepted_value)
    }
    demand = _positive_quantity(
        record["required_quantity_t"],
        f"{label}.required_quantity_t",
    )
    latitude = _coordinate(record["latitude"], f"{label}.latitude", -90, 90)
    longitude = _coordinate(record["longitude"], f"{label}.longitude", -180, 180)
    price = _finite_number(
        record["offered_price_per_tonne"],
        f"{label}.offered_price_per_tonne",
    )
    if price < 0:
        raise ValueError(f"{label}.offered_price_per_tonne must not be negative.")
    collection_date = _calendar_date(
        record["collection_date"],
        f"{label}.collection_date",
    )
    if not isinstance(record["is_active"], bool):
        raise ValueError(f"{label}.is_active must be a boolean.")

    return {
        "buyer_id": buyer_id,
        "factory_name": factory_name,
        "accepted_crop_types": accepted_crops,
        "required_quantity_t": demand,
        "latitude": latitude,
        "longitude": longitude,
        "offered_price_per_tonne": price,
        "collection_date": collection_date,
        "is_active": record["is_active"],
    }


def _reverse_buyer_record(record: Any) -> Dict[str, Any]:
    name = "buyer_requirement"
    if not isinstance(record, dict):
        raise TypeError(f"{name} must be a dictionary.")
    _check_fields(record, _REVERSE_BUYER_FIELDS, name)

    accepted_value = record["accepted_crop_types"]
    if not isinstance(accepted_value, (list, tuple)) or not accepted_value:
        raise ValueError(
            f"{name}.accepted_crop_types must be a non-empty list or tuple."
        )
    accepted_crops = {
        _crop_name(crop, f"{name}.accepted_crop_types[{index}]")
        for index, crop in enumerate(accepted_value)
    }
    if not isinstance(record["is_active"], bool):
        raise ValueError(f"{name}.is_active must be a boolean.")

    offered_price = _finite_number(
        record["offered_price_per_tonne"],
        f"{name}.offered_price_per_tonne",
    )
    if offered_price < 0:
        raise ValueError(
            f"{name}.offered_price_per_tonne must not be negative."
        )
    return {
        "buyer_id": _required_id(record["buyer_id"], f"{name}.buyer_id"),
        "accepted_crop_types": accepted_crops,
        "required_quantity_t": _positive_quantity(
            record["required_quantity_t"],
            f"{name}.required_quantity_t",
        ),
        "latitude": _coordinate(record["latitude"], f"{name}.latitude", -90, 90),
        "longitude": _coordinate(
            record["longitude"],
            f"{name}.longitude",
            -180,
            180,
        ),
        "offered_price_per_tonne": offered_price,
        "collection_date": _calendar_date(
            record["collection_date"],
            f"{name}.collection_date",
        ),
        "is_active": record["is_active"],
    }


def _farmer_listing_record(record: Any, index: int) -> Dict[str, Any]:
    name = f"farmer_listings[{index}]"
    if not isinstance(record, dict):
        raise TypeError(f"{name} must be a dictionary.")
    _check_fields(record, _REVERSE_FARMER_FIELDS, name)
    if not isinstance(record["is_active"], bool):
        raise ValueError(f"{name}.is_active must be a boolean.")

    asking_price = _finite_number(
        record["asking_price_per_tonne"],
        f"{name}.asking_price_per_tonne",
    )
    if asking_price < 0:
        raise ValueError(f"{name}.asking_price_per_tonne must not be negative.")
    return {
        "listing_id": _required_id(record["listing_id"], f"{name}.listing_id"),
        "farmer_id": _required_id(record["farmer_id"], f"{name}.farmer_id"),
        "crop_type": _crop_name(record["crop_type"], f"{name}.crop_type"),
        "available_quantity_t": _nonnegative_quantity(
            record["available_quantity_t"],
            f"{name}.available_quantity_t",
        ),
        "latitude": _coordinate(record["latitude"], f"{name}.latitude", -90, 90),
        "longitude": _coordinate(
            record["longitude"],
            f"{name}.longitude",
            -180,
            180,
        ),
        "clearance_deadline": _calendar_date(
            record["clearance_deadline"],
            f"{name}.clearance_deadline",
        ),
        "is_active": record["is_active"],
        "asking_price_per_tonne": asking_price,
    }


def _deduplicate_farmer_listings(
    listings: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    unique = []
    seen = {}
    for listing in listings:
        listing_id = listing["listing_id"]
        key = (type(listing_id), listing_id)
        previous = seen.get(key)
        if previous is None:
            seen[key] = listing
            unique.append(listing)
        elif previous != listing:
            raise ValueError(
                f"Conflicting duplicate listing ID {listing_id!r} was supplied."
            )
    return unique


def match_buyers(
    farmer_listing: Dict[str, Any],
    buyers: Sequence[Dict[str, Any]],
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    """Return up to ``top_k`` eligible buyer recommendations, best first.

    ``farmer_listing`` requires ``listing_id``, ``crop_type``,
    ``available_quantity_t`` (tonnes), ``latitude``, ``longitude``, and
    ``clearance_deadline``. Each buyer requires ``buyer_id``, ``factory_name``,
    ``accepted_crop_types`` (a non-empty list/tuple), ``required_quantity_t``,
    coordinates, ``offered_price_per_tonne`` (INR), ``collection_date``, and
    boolean ``is_active``. Dates may be ``datetime.date`` objects or strict
    ``YYYY-MM-DD`` strings. Coordinates are decimal degrees.

    Collection dates must be today or later in Asia/Kolkata, and a collection
    date on the clearance deadline is eligible. Malformed records raise
    ``TypeError`` or ``ValueError`` with the record and field identified; they
    are not silently skipped. Crop matching is case-insensitive.

    Distance and price scores are relative to the eligible buyer set, not
    absolute suitability measures. Partial fulfillment only affects the
    recommendation; this function never creates orders, reserves quantities,
    or changes buyer demand. Estimated earnings are gross and exclude
    transportation and other expenses.
    """
    if not isinstance(farmer_listing, dict):
        raise TypeError("farmer_listing must be a dictionary.")
    _check_fields(farmer_listing, _FARMER_FIELDS, "farmer_listing")
    if isinstance(top_k, bool) or not isinstance(top_k, int):
        raise TypeError("top_k must be a non-negative integer.")
    if top_k < 0:
        raise ValueError("top_k must be a non-negative integer.")
    if not isinstance(buyers, Sequence) or isinstance(buyers, (str, bytes)):
        raise TypeError("buyers must be a list or tuple of buyer dictionaries.")

    listing_id = _required_id(farmer_listing["listing_id"], "listing_id")
    crop_type = _crop_name(farmer_listing["crop_type"], "crop_type")
    available_quantity = _positive_quantity(
        farmer_listing["available_quantity_t"],
        "available_quantity_t",
    )
    farmer_latitude = _coordinate(farmer_listing["latitude"], "latitude", -90, 90)
    farmer_longitude = _coordinate(
        farmer_listing["longitude"],
        "longitude",
        -180,
        180,
    )
    clearance_deadline = _calendar_date(
        farmer_listing["clearance_deadline"],
        "clearance_deadline",
    )

    # Validate all records before filtering so malformed data is visible to the
    # caller even when the record would otherwise be ineligible.
    validated_buyers = [
        _buyer_record(record, index) for index, record in enumerate(buyers)
    ]
    today_kolkata = datetime.now(_INDIA_TIMEZONE).date()
    eligible = [
        buyer
        for buyer in validated_buyers
        if buyer["is_active"]
        and crop_type in buyer["accepted_crop_types"]
        and buyer["collection_date"] >= today_kolkata
        and buyer["collection_date"] <= clearance_deadline
    ]
    weights = _normalized_weights()
    if not eligible or top_k == 0:
        return []

    distances = [
        _haversine_km(
            farmer_latitude,
            farmer_longitude,
            buyer["latitude"],
            buyer["longitude"],
        )
        for buyer in eligible
    ]
    prices = [buyer["offered_price_per_tonne"] for buyer in eligible]
    distance_scores = _normalized_range_scores(distances, higher_is_better=False)
    price_scores = _normalized_range_scores(prices, higher_is_better=True)

    ranked_recommendations = []
    for buyer, distance, distance_score, price_score in zip(
        eligible,
        distances,
        distance_scores,
        price_scores,
    ):
        matched_quantity = min(
            available_quantity,
            buyer["required_quantity_t"],
        )
        quantity_score = matched_quantity / available_quantity
        overall_score = 100 * (
            weights["distance"] * distance_score
            + weights["quantity"] * quantity_score
            + weights["price"] * price_score
        )
        gross_earnings = matched_quantity * buyer["offered_price_per_tonne"]
        if not math.isfinite(gross_earnings):
            raise ValueError(
                f"Estimated gross earnings for buyer "
                f"{buyer['buyer_id']!r} are outside the supported numeric range."
            )

        if buyer["required_quantity_t"] < available_quantity:
            fulfilment_note = "would partially fulfil the farmer's listing"
        elif buyer["required_quantity_t"] > available_quantity:
            fulfilment_note = "would partially fulfil the buyer's demand"
        else:
            fulfilment_note = "matches the listing and buyer demand"

        recommendation = {
            "listing_id": listing_id,
            "buyer_id": buyer["buyer_id"],
            "factory_name": buyer["factory_name"],
            "distance_km": round(distance, 3),
            "matched_quantity_t": round(matched_quantity, 3),
            "offered_price_per_tonne_inr": round(
                buyer["offered_price_per_tonne"],
                2,
            ),
            "estimated_gross_earnings_inr": round(gross_earnings, 2),
            "compatibility_scores": {
                "distance": round(distance_score, 4),
                "quantity": round(quantity_score, 4),
                "offered_price": round(price_score, 4),
            },
            "overall_match_score": round(overall_score, 2),
            "collection_date": buyer["collection_date"].isoformat(),
            "matching_reasons": [
                f"Accepts the listed crop ({crop_type}).",
                (
                    f"Can collect on {buyer['collection_date'].isoformat()}, "
                    f"by the {clearance_deadline.isoformat()} clearance deadline."
                ),
                (
                    f"Can take {matched_quantity:.3f} t, which {fulfilment_note}."
                ),
                f"Straight-line distance is {distance:.3f} km.",
                (
                    "Offered price is INR "
                    f"{buyer['offered_price_per_tonne']:.2f} per tonne."
                ),
            ],
        }
        ranked_recommendations.append(
            (
                (
                    -overall_score,
                    distance,
                    -buyer["offered_price_per_tonne"],
                    type(buyer["buyer_id"]).__name__,
                    str(buyer["buyer_id"]).casefold(),
                    str(buyer["buyer_id"]),
                ),
                recommendation,
            )
        )
    ranked_recommendations.sort(key=lambda item: item[0])
    return [item[1] for item in ranked_recommendations[:top_k]]


def match_farmers(
    buyer_requirement: Dict[str, Any],
    farmer_listings: Sequence[Dict[str, Any]],
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    """Recommend farmer listings for one buyer requirement, best first.

    The buyer requirement uses ``buyer_id``, ``accepted_crop_types``,
    ``required_quantity_t`` (tonnes), coordinates, ``offered_price_per_tonne``
    (INR), ``collection_date`` and boolean ``is_active``. Each farmer listing
    uses ``listing_id``, ``farmer_id``, ``crop_type``,
    ``available_quantity_t`` (tonnes), coordinates, ``clearance_deadline``,
    boolean ``is_active`` and ``asking_price_per_tonne`` (INR).

    Collection and clearance dates may be ``datetime.date`` objects or strict
    ``YYYY-MM-DD`` strings. Past collection dates and expired listings are
    ineligible; a clearance deadline on the collection date is eligible.
    ``offered_price_per_tonne`` is a comparison reference, not a budget cap.

    Distance and asking-price scores are min-max normalized over the eligible
    listing set, with shorter distance and lower asking price scoring higher.
    Equal values score 1.0. Quantity fulfillment is
    ``min(required_quantity_t, available_quantity_t) / required_quantity_t``.
    Configured weights are normalized using ``SCORING_WEIGHTS``. Scores are
    heuristic, relative compatibility measures; distance is straight-line
    Haversine distance, not road distance. Each listing is scored
    independently; recommendations do not reserve inventory or guarantee
    combined fulfillment. Purchase value excludes commission and transport,
    and an asking price is not an agreed transaction price.
    """
    buyer = _reverse_buyer_record(buyer_requirement)
    if isinstance(top_k, bool) or not isinstance(top_k, int):
        raise TypeError("top_k must be a non-negative integer.")
    if top_k < 0:
        raise ValueError("top_k must be a non-negative integer.")
    if not isinstance(farmer_listings, Sequence) or isinstance(
        farmer_listings, (str, bytes)
    ):
        raise TypeError("farmer_listings must be a list or tuple of listing dictionaries.")

    validated_listings = _deduplicate_farmer_listings(
        [
            _farmer_listing_record(record, index)
            for index, record in enumerate(farmer_listings)
        ]
    )
    today_kolkata = datetime.now(_INDIA_TIMEZONE).date()
    if (
        not buyer["is_active"]
        or buyer["collection_date"] < today_kolkata
        or top_k == 0
    ):
        return []

    eligible = [
        listing
        for listing in validated_listings
        if listing["is_active"]
        and listing["available_quantity_t"] > 0
        and listing["crop_type"] in buyer["accepted_crop_types"]
        and listing["clearance_deadline"] >= today_kolkata
        and listing["clearance_deadline"] >= buyer["collection_date"]
    ]
    if not eligible:
        return []

    weights = _normalized_weights()
    distances = [
        _haversine_km(
            buyer["latitude"],
            buyer["longitude"],
            listing["latitude"],
            listing["longitude"],
        )
        for listing in eligible
    ]
    asking_prices = [
        listing["asking_price_per_tonne"]
        for listing in eligible
    ]
    distance_scores = _normalized_range_scores(
        distances,
        higher_is_better=False,
    )
    price_scores = _normalized_range_scores(
        asking_prices,
        higher_is_better=False,
    )

    recommendations = []
    for listing, distance, distance_score, price_score in zip(
        eligible,
        distances,
        distance_scores,
        price_scores,
    ):
        matched_quantity = min(
            buyer["required_quantity_t"],
            listing["available_quantity_t"],
        )
        quantity_score = matched_quantity / buyer["required_quantity_t"]
        overall_score = 100 * (
            weights["distance"] * distance_score
            + weights["quantity"] * quantity_score
            + weights["price"] * price_score
        )
        purchase_value = matched_quantity * listing["asking_price_per_tonne"]
        if not math.isfinite(purchase_value) or not math.isfinite(overall_score):
            raise ValueError(
                f"Estimated purchase value or match score for listing "
                f"{listing['listing_id']!r} is outside the supported numeric range."
            )

        exceeds_offer = (
            listing["asking_price_per_tonne"] > buyer["offered_price_per_tonne"]
        )
        price_difference = (
            listing["asking_price_per_tonne"] - buyer["offered_price_per_tonne"]
        )
        fulfillment_percentage = quantity_score * 100
        recommendation = {
            "buyer_id": buyer["buyer_id"],
            "listing_id": listing["listing_id"],
            "farmer_id": listing["farmer_id"],
            "crop_type": listing["crop_type"],
            "distance_km": round(distance, 3),
            "matched_quantity_t": round(matched_quantity, 3),
            "demand_fulfillment_percentage": round(fulfillment_percentage, 2),
            "asking_price_per_tonne_inr": round(
                listing["asking_price_per_tonne"],
                2,
            ),
            "estimated_purchase_value_inr": round(purchase_value, 2),
            "compatibility_scores": {
                "distance": round(distance_score, 4),
                "quantity": round(quantity_score, 4),
                "asking_price": round(price_score, 4),
            },
            "overall_match_score": round(overall_score, 2),
            "clearance_deadline": listing["clearance_deadline"].isoformat(),
            "collection_date": buyer["collection_date"].isoformat(),
            "matching_reasons": [
                f"Buyer accepts the listed crop ({listing['crop_type']}).",
                (
                    f"The {listing['clearance_deadline'].isoformat()} clearance "
                    f"deadline is on or after the "
                    f"{buyer['collection_date'].isoformat()} collection date."
                ),
                (
                    f"Can supply {matched_quantity:.3f} t, fulfilling "
                    f"{fulfillment_percentage:.2f}% of the buyer's demand."
                ),
                    f"Straight-line distance is {distance:.3f} km.",
                (
                    f"Asking price is INR {listing['asking_price_per_tonne']:.2f}/t; "
                    f"the buyer offer reference is "
                    f"INR {buyer['offered_price_per_tonne']:.2f}/t."
                ),
                (
                    "Asking price exceeds the buyer's offer reference."
                    if exceeds_offer
                    else "Asking price is at or below the buyer's offer reference."
                ),
                (
                    "Estimated purchase value excludes commission and "
                    "transportation expenses; the asking price is not an agreed price."
                ),
                (
                    "This listing is assessed independently; recommendations do "
                    "not reserve inventory or guarantee combined fulfillment."
                ),
            ],
            "price_compatibility": {
                "buyer_offer_per_tonne_inr": round(
                    buyer["offered_price_per_tonne"],
                    2,
                ),
                "asking_price_exceeds_offer": exceeds_offer,
                "difference_per_tonne_inr": round(price_difference, 2),
            },
        }
        listing_id = listing["listing_id"]
        recommendations.append(
            (
                (
                    -overall_score,
                    distance,
                    listing["asking_price_per_tonne"],
                    type(listing_id).__name__,
                    str(listing_id).casefold(),
                    str(listing_id),
                ),
                recommendation,
            )
        )

    recommendations.sort(key=lambda item: item[0])
    return [item[1] for item in recommendations[:top_k]]