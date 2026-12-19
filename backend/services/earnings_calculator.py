"""Gross and net earnings calculations for an agreed residue sale."""

import math
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union


SUPPORTED_CROP_TYPES = ("Rice", "Wheat", "Maize", "Barley")
_INDIA_TIMEZONE = timezone(timedelta(hours=5, minutes=30))

DEFAULT_DYNAMIC_PRICING_CONFIG = {
    "storage_ageing_factors": {
        "Dry and covered": 0.5,
        "Partially covered": 1.0,
        "Open field": 1.5,
    },
    "demand_ratio_thresholds": [0.5, 0.8, 1.2, 2.0],
    "demand_adjustments": [-0.15, -0.10, 0.0, 0.10, 0.20],
    "age_thresholds_days": [7, 15, 30, 60],
    "age_depreciation_rates": [0.0, 0.05, 0.10, 0.15, 0.20],
    "urgency_thresholds_days": [3, 7],
    "urgency_discounts": [0.10, 0.05, 0.0],
}


def _validated_amount(value: Any, name: str, *, allow_zero: bool) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite non-negative number.")
    try:
        amount = float(value)
    except OverflowError as error:
        raise ValueError(f"{name} must be a finite non-negative number.") from error
    if not math.isfinite(amount):
        raise ValueError(f"{name} must be a finite non-negative number.")
    if amount < 0 or (not allow_zero and amount == 0):
        comparison = "greater than zero" if not allow_zero else "non-negative"
        raise ValueError(f"{name} must be {comparison}.")
    return amount


def calculate_earnings(
    quantity_t: float,
    price_per_tonne_inr: float,
    transportation_cost_inr: float = 0.0,
    handling_cost_inr: float = 0.0,
    other_expenses_inr: float = 0.0,
) -> Dict[str, Any]:
    """Calculate estimated sale earnings and expenses in INR.

    Omitted expenses are assumed to be zero; they are not verified actual
    expenses. Negative net earnings are retained rather than clamped.
    """
    quantity = _validated_amount(quantity_t, "quantity_t", allow_zero=False)
    price = _validated_amount(
        price_per_tonne_inr,
        "price_per_tonne_inr",
        allow_zero=True,
    )
    transportation = _validated_amount(
        transportation_cost_inr,
        "transportation_cost_inr",
        allow_zero=True,
    )
    handling = _validated_amount(
        handling_cost_inr,
        "handling_cost_inr",
        allow_zero=True,
    )
    other = _validated_amount(
        other_expenses_inr,
        "other_expenses_inr",
        allow_zero=True,
    )

    gross = quantity * price
    total_expenses = transportation + handling + other
    net = gross - total_expenses
    if not all(math.isfinite(value) for value in (gross, total_expenses, net)):
        raise ValueError("The inputs produce an amount outside the supported numeric range.")

    return {
        "quantity_t": quantity,
        "price_per_tonne_inr": round(price, 2),
        "estimated_gross_earnings_inr": round(gross, 2),
        "transportation_cost_inr": round(transportation, 2),
        "handling_cost_inr": round(handling, 2),
        "other_expenses_inr": round(other, 2),
        "estimated_total_expenses_inr": round(total_expenses, 2),
        "estimated_net_earnings_inr": round(net, 2),
        "currency": "INR",
    }


def calculate_transaction_commission(
    quantity_t: float,
    agreed_price_per_tonne_inr: float,
    farmer_commission_rate_pct: float = 2.5,
    buyer_commission_rate_pct: float = 2.5,
) -> Dict[str, Any]:
    """Calculate the shared platform commission for an agreed transaction.

    Commission amounts are calculated from the rounded gross transaction
    value. This is a calculation only; it does not indicate that either
    commission has been paid or collected.
    """
    quantity = _validated_amount(quantity_t, "quantity_t", allow_zero=False)
    price = _validated_amount(
        agreed_price_per_tonne_inr,
        "agreed_price_per_tonne_inr",
        allow_zero=True,
    )
    farmer_rate = _validated_amount(
        farmer_commission_rate_pct,
        "farmer_commission_rate_pct",
        allow_zero=True,
    )
    buyer_rate = _validated_amount(
        buyer_commission_rate_pct,
        "buyer_commission_rate_pct",
        allow_zero=True,
    )
    if farmer_rate > 100:
        raise ValueError("farmer_commission_rate_pct must be between 0 and 100.")
    if buyer_rate > 100:
        raise ValueError("buyer_commission_rate_pct must be between 0 and 100.")

    gross = round(quantity * price, 2)
    if not math.isfinite(gross):
        raise ValueError("The inputs produce an amount outside the supported numeric range.")

    farmer_commission = round(gross * (farmer_rate / 100.0), 2)
    buyer_commission = round(gross * (buyer_rate / 100.0), 2)
    farmer_proceeds = round(gross - farmer_commission, 2)
    platform_commission = round(farmer_commission + buyer_commission, 2)
    buyer_payable = round(farmer_proceeds + platform_commission, 2)
    if not all(
        math.isfinite(value)
        for value in (
            farmer_commission,
            buyer_commission,
            farmer_proceeds,
            platform_commission,
            buyer_payable,
        )
    ):
        raise ValueError("The commission calculation exceeds the supported numeric range.")

    return {
        "quantity_t": quantity,
        "agreed_price_per_tonne_inr": round(price, 2),
        "gross_transaction_value_inr": gross,
        "farmer_commission_rate_pct": farmer_rate,
        "buyer_commission_rate_pct": buyer_rate,
        "farmer_commission_inr": farmer_commission,
        "buyer_commission_inr": buyer_commission,
        "farmer_proceeds_before_other_expenses_inr": farmer_proceeds,
        "buyer_total_payable_inr": buyer_payable,
        "total_platform_commission_inr": platform_commission,
        "currency": "INR",
    }


def _finite_number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number.")
    try:
        number = float(value)
    except OverflowError as error:
        raise ValueError(f"{name} must be a finite number.") from error
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number.")
    return number


def _required_id(value: Any, name: str) -> Union[str, int]:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError(f"{name} must be a non-empty string or integer.")
    if isinstance(value, str) and not value.strip():
        raise ValueError(f"{name} must be a non-empty string or integer.")
    return value.strip() if isinstance(value, str) else value


def _crop_type(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty crop name.")
    supported = {crop.casefold(): crop for crop in SUPPORTED_CROP_TYPES}
    crop = supported.get(value.strip().casefold())
    if crop is None:
        raise ValueError(
            f"{name} must be one of: {', '.join(SUPPORTED_CROP_TYPES)}."
        )
    return crop


def _calendar_date(value: Any, name: str) -> date:
    if isinstance(value, datetime):
        raise ValueError(f"{name} must be a calendar date, not a datetime.")
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            parsed = date.fromisoformat(value)
        except ValueError as error:
            raise ValueError(f"{name} must use YYYY-MM-DD format.") from error
        if parsed.isoformat() != value:
            raise ValueError(f"{name} must use YYYY-MM-DD format.")
        return parsed
    raise ValueError(f"{name} must be a date or YYYY-MM-DD string.")


def _calculation_date(value: Any) -> date:
    if value is None:
        return datetime.now(timezone.utc).astimezone(_INDIA_TIMEZONE).date()
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.date()
        return value.astimezone(_INDIA_TIMEZONE).date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return _calendar_date(value, "calculation_date")
    raise ValueError(
        "calculation_date must be a date, datetime, YYYY-MM-DD string, or None."
    )


def _required_fields(
    record: Any,
    required: Tuple[str, ...],
    name: str,
) -> Dict[str, Any]:
    if not isinstance(record, dict):
        raise TypeError(f"{name} must be a dictionary.")
    missing = [field for field in required if field not in record]
    if missing:
        raise ValueError(
            f"{name} is missing required field(s): {', '.join(missing)}."
        )
    return record


def _record_sequence(value: Any, name: str) -> Sequence[Dict[str, Any]]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise TypeError(f"{name} must be a list or tuple of dictionaries.")
    return value


def _config_number(value: Any, name: str) -> float:
    return _finite_number(value, name)


def _config_number_list(
    value: Any,
    name: str,
    expected_length: int,
) -> List[float]:
    if not isinstance(value, (list, tuple)) or len(value) != expected_length:
        raise ValueError(f"{name} must contain exactly {expected_length} numbers.")
    return [
        _config_number(item, f"{name}[{index}]")
        for index, item in enumerate(value)
    ]


def _strictly_increasing(values: List[float], name: str) -> None:
    if any(value < 0 for value in values):
        raise ValueError(f"{name} values must not be negative.")
    if any(left >= right for left, right in zip(values, values[1:])):
        raise ValueError(f"{name} values must be strictly increasing.")


def _validated_config(config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    defaults = {
        key: dict(value) if isinstance(value, dict) else list(value)
        for key, value in DEFAULT_DYNAMIC_PRICING_CONFIG.items()
    }
    if config is not None:
        if not isinstance(config, dict):
            raise TypeError("config must be a dictionary or None.")
        unknown = set(config) - set(defaults)
        if unknown:
            raise ValueError(f"Unknown dynamic-pricing config key(s): {sorted(unknown)}.")
        for key, value in config.items():
            if key == "storage_ageing_factors":
                if not isinstance(value, dict):
                    raise ValueError("storage_ageing_factors must be a dictionary.")
                unknown_storage = set(value) - set(defaults[key])
                if unknown_storage:
                    raise ValueError(
                        "Unsupported storage ageing factor label(s): "
                        f"{sorted(unknown_storage)}."
                    )
                defaults[key].update(value)
            else:
                defaults[key] = value

    demand_thresholds = _config_number_list(
        defaults["demand_ratio_thresholds"],
        "demand_ratio_thresholds",
        4,
    )
    _strictly_increasing(demand_thresholds, "demand_ratio_thresholds")
    demand_adjustments = _config_number_list(
        defaults["demand_adjustments"],
        "demand_adjustments",
        5,
    )
    if any(adjustment <= -1.0 for adjustment in demand_adjustments):
        raise ValueError("Demand adjustments must be greater than -1.")
    if any(
        lower > higher
        for lower, higher in zip(demand_adjustments, demand_adjustments[1:])
    ):
        raise ValueError("Demand adjustments must not decrease as demand increases.")

    age_thresholds = _config_number_list(
        defaults["age_thresholds_days"],
        "age_thresholds_days",
        4,
    )
    _strictly_increasing(age_thresholds, "age_thresholds_days")
    age_rates = _config_number_list(
        defaults["age_depreciation_rates"],
        "age_depreciation_rates",
        5,
    )
    if any(not 0.0 <= rate <= 1.0 for rate in age_rates):
        raise ValueError("Age depreciation rates must be between 0 and 1.")
    if any(lower > higher for lower, higher in zip(age_rates, age_rates[1:])):
        raise ValueError("Age depreciation rates must not decrease as residue ages.")

    urgency_thresholds = _config_number_list(
        defaults["urgency_thresholds_days"],
        "urgency_thresholds_days",
        2,
    )
    _strictly_increasing(urgency_thresholds, "urgency_thresholds_days")
    urgency_rates = _config_number_list(
        defaults["urgency_discounts"],
        "urgency_discounts",
        3,
    )
    if any(not 0.0 <= rate <= 1.0 for rate in urgency_rates):
        raise ValueError("Urgency discounts must be between 0 and 1.")
    if any(lower < higher for lower, higher in zip(urgency_rates, urgency_rates[1:])):
        raise ValueError("Urgency discounts must not increase as clearance approaches.")

    storage_factors = defaults["storage_ageing_factors"]
    expected_storage = set(DEFAULT_DYNAMIC_PRICING_CONFIG["storage_ageing_factors"])
    if not isinstance(storage_factors, dict) or set(storage_factors) != expected_storage:
        raise ValueError(
            "storage_ageing_factors must define all accepted storage labels."
        )
    normalized_storage = {
        name: _config_number(value, f"storage_ageing_factors[{name!r}]")
        for name, value in storage_factors.items()
    }
    if any(factor <= 0 for factor in normalized_storage.values()):
        raise ValueError("Storage ageing factors must be greater than zero.")
    storage_order = (
        normalized_storage["Dry and covered"],
        normalized_storage["Partially covered"],
        normalized_storage["Open field"],
    )
    if any(left > right for left, right in zip(storage_order, storage_order[1:])):
        raise ValueError("Storage ageing factors must reflect progressively poorer storage.")

    return {
        "storage_ageing_factors": normalized_storage,
        "demand_ratio_thresholds": demand_thresholds,
        "demand_adjustments": demand_adjustments,
        "age_thresholds_days": age_thresholds,
        "age_depreciation_rates": age_rates,
        "urgency_thresholds_days": urgency_thresholds,
        "urgency_discounts": urgency_rates,
    }


def _normalize_storage_condition(
    value: Any,
    factors: Dict[str, float],
) -> Tuple[str, float]:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("storage_condition must be a supported non-empty string.")
    labels = {label.casefold(): label for label in factors}
    label = labels.get(value.strip().casefold())
    if label is None:
        raise ValueError(
            "storage_condition must be one of: "
            + ", ".join(factors)
            + ". Map backend storage values explicitly to these labels."
        )
    return label, factors[label]


def _listing_record(record: Any, index: int) -> Dict[str, Any]:
    name = f"farmer_listings[{index}]"
    _required_fields(
        record,
        (
            "listing_id",
            "crop_type",
            "available_quantity_t",
            "clearance_deadline",
            "is_active",
        ),
        name,
    )
    if not isinstance(record["is_active"], bool):
        raise ValueError(f"{name}.is_active must be a boolean.")
    quantity = _finite_number(record["available_quantity_t"], f"{name}.available_quantity_t")
    if quantity < 0:
        raise ValueError(f"{name}.available_quantity_t must not be negative.")
    return {
        "listing_id": _required_id(record["listing_id"], f"{name}.listing_id"),
        "crop_type": _crop_type(record["crop_type"], f"{name}.crop_type"),
        "available_quantity_t": quantity,
        "clearance_deadline": _calendar_date(
            record["clearance_deadline"],
            f"{name}.clearance_deadline",
        ),
        "is_active": record["is_active"],
    }


def _buyer_requirement(record: Any, index: int) -> Dict[str, Any]:
    name = f"buyers[{index}]"
    _required_fields(
        record,
        (
            "buyer_id",
            "accepted_crop_types",
            "required_quantity_t",
            "offered_price_per_tonne",
            "collection_date",
            "is_active",
        ),
        name,
    )
    accepted_value = record["accepted_crop_types"]
    if not isinstance(accepted_value, (list, tuple)) or not accepted_value:
        raise ValueError(f"{name}.accepted_crop_types must be a non-empty list or tuple.")
    accepted_crops = tuple(
        sorted(
            {
                _crop_type(crop, f"{name}.accepted_crop_types[{crop_index}]")
                for crop_index, crop in enumerate(accepted_value)
            }
        )
    )
    demand = _finite_number(record["required_quantity_t"], f"{name}.required_quantity_t")
    if demand < 0:
        raise ValueError(f"{name}.required_quantity_t must not be negative.")
    price = _finite_number(
        record["offered_price_per_tonne"],
        f"{name}.offered_price_per_tonne",
    )
    if price < 0:
        raise ValueError(f"{name}.offered_price_per_tonne must not be negative.")
    if not isinstance(record["is_active"], bool):
        raise ValueError(f"{name}.is_active must be a boolean.")
    requirement_id = None
    if "buyer_requirement_id" in record:
        requirement_id = _required_id(
            record["buyer_requirement_id"],
            f"{name}.buyer_requirement_id",
        )
    expires_on = record.get("expires_on")
    if expires_on is not None:
        expires_on = _calendar_date(expires_on, f"{name}.expires_on")
    return {
        "buyer_id": _required_id(record["buyer_id"], f"{name}.buyer_id"),
        "buyer_requirement_id": requirement_id,
        "accepted_crop_types": accepted_crops,
        "required_quantity_t": demand,
        "offered_price_per_tonne": price,
        "collection_date": _calendar_date(
            record["collection_date"],
            f"{name}.collection_date",
        ),
        "is_active": record["is_active"],
        "expires_on": expires_on,
    }


def _deduplicate(
    records: Sequence[Dict[str, Any]],
    id_field: str,
    label: str,
) -> List[Dict[str, Any]]:
    unique: List[Dict[str, Any]] = []
    seen: Dict[Tuple[type, Any], Dict[str, Any]] = {}
    for record in records:
        identifier = record[id_field]
        key = (type(identifier), identifier)
        previous = seen.get(key)
        if previous is None:
            seen[key] = record
            unique.append(record)
        elif previous != record:
            raise ValueError(
                f"Conflicting duplicate {label} ID {identifier!r} was supplied."
            )
    return unique


def _deduplicate_buyer_requirements(
    records: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    has_requirement_id = [
        record["buyer_requirement_id"] is not None for record in records
    ]
    if any(has_requirement_id) and not all(has_requirement_id):
        raise ValueError(
            "Provide buyer_requirement_id for every buyer record, or omit it "
            "from every record."
        )

    if all(has_requirement_id):
        for record in records:
            record["_deduplication_id"] = (
                "buyer_requirement",
                type(record["buyer_requirement_id"]).__name__,
                record["buyer_requirement_id"],
            )
        return _deduplicate(
            records,
            "_deduplication_id",
            "buyer requirement",
        )

    for record in records:
        record["_deduplication_id"] = (
            "buyer",
            type(record["buyer_id"]).__name__,
            record["buyer_id"],
        )
    return _deduplicate(records, "_deduplication_id", "buyer")


def _demand_adjustment(
    ratio: float,
    thresholds: List[float],
    adjustments: List[float],
) -> Tuple[float, str]:
    conditions = (
        "Very low demand",
        "Low demand",
        "Balanced",
        "High demand",
        "Very high demand",
    )
    if ratio < thresholds[0]:
        index = 0
    elif ratio < thresholds[1]:
        index = 1
    elif ratio <= thresholds[2]:
        index = 2
    elif ratio <= thresholds[3]:
        index = 3
    else:
        index = 4
    return adjustments[index], conditions[index]


def _age_depreciation(
    effective_age_days: float,
    thresholds: List[float],
    rates: List[float],
) -> float:
    for threshold, rate in zip(thresholds, rates):
        if effective_age_days <= threshold:
            return rate
    return rates[-1]


def _urgency_discount(
    days_until_clearance: int,
    thresholds: List[float],
    discounts: List[float],
) -> float:
    if days_until_clearance <= thresholds[0]:
        return discounts[0]
    if days_until_clearance <= thresholds[1]:
        return discounts[1]
    return discounts[2]


def _median_nonnegative(values: Sequence[float]) -> float:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    lower = ordered[middle - 1]
    upper = ordered[middle]
    return lower + (upper - lower) / 2.0


def recommend_dynamic_price(
    farmer_listing: Dict[str, Any],
    buyers: Sequence[Dict[str, Any]],
    farmer_listings: Sequence[Dict[str, Any]],
    calculation_date: Optional[Union[date, datetime, str]] = None,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Recommend a local-market residue price using supplied marketplace records.

    ``farmer_listing`` extends the buyer-matcher listing with
    ``harvest_date``, ``storage_condition`` and ``is_active``. Each buyer uses
    the buyer-matcher names ``buyer_id``, ``accepted_crop_types``,
    ``required_quantity_t`` (the *remaining* demand),
    ``offered_price_per_tonne``, ``collection_date`` and ``is_active``;
    optional ``buyer_requirement_id`` identifies distinct purchasing
    requirements (provide it on every buyer record when used); without it,
    records are deduplicated by ``buyer_id`` and represent one requirement per
    buyer. Optional ``expires_on`` can mark an offer expired.
    ``farmer_listings`` is the backend-supplied local supply snapshot, with
    ``listing_id``, ``crop_type``, ``available_quantity_t`` (remaining
    farmer-confirmed quantity), ``clearance_deadline`` and ``is_active`` on
    each row.

    The backend must scope both record sequences to the same local market and
    relevant trading period. Buyer collection dates are further limited to
    calculation_date through the target listing's clearance deadline. Supply
    counts active same-crop listings that still have a future/inclusive
    clearance deadline. This function does not infer geography or access a
    database. ``config`` partially overrides the module defaults; all
    adjustments are prototype heuristics.
    """
    pricing_config = _validated_config(config)
    target = _required_fields(
        farmer_listing,
        (
            "listing_id",
            "crop_type",
            "available_quantity_t",
            "clearance_deadline",
            "harvest_date",
            "storage_condition",
            "is_active",
        ),
        "farmer_listing",
    )
    if not isinstance(target["is_active"], bool):
        raise ValueError("farmer_listing.is_active must be a boolean.")
    listing_id = _required_id(target["listing_id"], "farmer_listing.listing_id")
    crop = _crop_type(target["crop_type"], "farmer_listing.crop_type")
    farmer_quantity = _finite_number(
        target["available_quantity_t"],
        "farmer_listing.available_quantity_t",
    )
    if farmer_quantity < 0:
        raise ValueError("farmer_listing.available_quantity_t must not be negative.")
    harvest_date = _calendar_date(target["harvest_date"], "farmer_listing.harvest_date")
    clearance_deadline = _calendar_date(
        target["clearance_deadline"],
        "farmer_listing.clearance_deadline",
    )
    storage_condition, storage_factor = _normalize_storage_condition(
        target["storage_condition"],
        pricing_config["storage_ageing_factors"],
    )
    calculation_day = _calculation_date(calculation_date)
    if harvest_date > calculation_day:
        raise ValueError("harvest_date cannot be in the future of calculation_date.")
    if harvest_date > clearance_deadline:
        raise ValueError("harvest_date cannot be after clearance_deadline.")

    buyer_input = _record_sequence(buyers, "buyers")
    listing_input = _record_sequence(farmer_listings, "farmer_listings")
    normalized_buyers = _deduplicate_buyer_requirements(
        [
            _buyer_requirement(record, index)
            for index, record in enumerate(buyer_input)
        ]
    )
    normalized_listings = _deduplicate(
        [
            _listing_record(record, index)
            for index, record in enumerate(listing_input)
        ],
        "listing_id",
        "farmer listing",
    )

    target_supply_record = {
        "listing_id": listing_id,
        "crop_type": crop,
        "available_quantity_t": farmer_quantity,
        "clearance_deadline": clearance_deadline,
        "is_active": target["is_active"],
    }
    target_matches = [
        record
        for record in normalized_listings
        if record["listing_id"] == listing_id
        and type(record["listing_id"]) is type(listing_id)
    ]
    if target_matches:
        if target_matches[0] != target_supply_record:
            raise ValueError(
                "The target listing conflicts with its copy in farmer_listings."
            )
    else:
        normalized_listings.append(target_supply_record)

    days_until_clearance = (clearance_deadline - calculation_day).days
    residue_age_days = (calculation_day - harvest_date).days
    effective_age_days = residue_age_days * storage_factor
    if not math.isfinite(effective_age_days):
        raise ValueError("The storage configuration produces a non-finite effective age.")
    age_rate = _age_depreciation(
        effective_age_days,
        pricing_config["age_thresholds_days"],
        pricing_config["age_depreciation_rates"],
    )

    eligible_buyers = [
        buyer
        for buyer in normalized_buyers
        if buyer["is_active"]
        and buyer["required_quantity_t"] > 0
        and crop in buyer["accepted_crop_types"]
        and buyer["collection_date"] >= calculation_day
        and buyer["collection_date"] <= clearance_deadline
        and (
            buyer["expires_on"] is None
            or buyer["expires_on"] >= calculation_day
        )
    ]
    eligible_listings = [
        listing
        for listing in normalized_listings
        if listing["is_active"]
        and listing["crop_type"] == crop
        and listing["available_quantity_t"] > 0
        and listing["clearance_deadline"] >= calculation_day
    ]

    try:
        total_demand = math.fsum(
            buyer["required_quantity_t"] for buyer in eligible_buyers
        )
        total_supply = math.fsum(
            listing["available_quantity_t"] for listing in eligible_listings
        )
    except OverflowError as error:
        raise ValueError("Marketplace totals exceed the supported numeric range.") from error
    if not math.isfinite(total_demand) or not math.isfinite(total_supply):
        raise ValueError("Marketplace totals must be finite.")

    if total_supply > 0:
        demand_supply_ratio = total_demand / total_supply
        if not math.isfinite(demand_supply_ratio):
            raise ValueError("demand_supply_ratio is outside the supported numeric range.")
        demand_adjustment, market_condition = _demand_adjustment(
            demand_supply_ratio,
            pricing_config["demand_ratio_thresholds"],
            pricing_config["demand_adjustments"],
        )
    else:
        demand_supply_ratio = None
        demand_adjustment = None
        if total_demand > 0:
            market_condition = "No available supply"
        else:
            market_condition = "No available supply or demand"

    reference_price = (
        _median_nonnegative(
            [buyer["offered_price_per_tonne"] for buyer in eligible_buyers]
        )
        if eligible_buyers
        else None
    )
    if reference_price is not None and not math.isfinite(reference_price):
        raise ValueError("The comparable buyer prices produce a non-finite median.")
    if days_until_clearance < 0:
        urgency_rate = None
    else:
        urgency_rate = _urgency_discount(
            days_until_clearance,
            pricing_config["urgency_thresholds_days"],
            pricing_config["urgency_discounts"],
        )

    unavailable_reasons = []
    if days_until_clearance < 0:
        unavailable_reasons.append("The farmer's clearance deadline has expired.")
    if not target["is_active"]:
        unavailable_reasons.append("The target farmer listing is inactive.")
    if farmer_quantity <= 0:
        unavailable_reasons.append("The target listing has no remaining available quantity.")
    if total_supply <= 0:
        unavailable_reasons.append("There is no remaining available supply in this market scope.")
    if not eligible_buyers or reference_price is None:
        unavailable_reasons.append("No valid comparable buyer offers are available.")
    if demand_supply_ratio is None:
        unavailable_reasons.append("The demand-supply ratio is unavailable because supply is zero.")

    status = "unavailable" if unavailable_reasons else "available"
    recommended_price = None
    potential_gross_earnings = None
    if status == "available":
        recommended_price = (
            reference_price
            * (1.0 + demand_adjustment)
            * (1.0 - age_rate)
            * (1.0 - urgency_rate)
        )
        potential_gross_earnings = farmer_quantity * recommended_price
        if not math.isfinite(recommended_price) or not math.isfinite(
            potential_gross_earnings
        ):
            raise ValueError("The pricing configuration or inputs produce a non-finite result.")

    if status == "available":
        pricing_explanation = (
            f"Median of {len(eligible_buyers)} eligible supplied buyer offers is "
            f"INR {reference_price:.2f}/t. Demand is {total_demand:.3f} t versus "
            f"{total_supply:.3f} t supply (ratio {demand_supply_ratio:.4f}; "
            f"{market_condition}). Applied demand adjustment "
            f"{demand_adjustment * 100:.2f}%, age/storage depreciation "
            f"{age_rate * 100:.2f}%, and urgency discount "
            f"{urgency_rate * 100:.2f}% using the configured formula."
        )
    else:
        pricing_explanation = " ".join(unavailable_reasons)

    limitations = [
        (
            "Demand, supply and buyer prices are based only on the records supplied "
            "by the backend; the service does not verify local scope or freshness."
        ),
        (
            "A buyer accepting multiple crop types contributes potentially "
            "compatible demand, not demand exclusively committed to this crop."
        ),
        (
            "Storage ageing, age depreciation, demand adjustments and urgency "
            "discounts are configurable prototype pricing heuristics, not "
            "scientifically validated deterioration, measured quality, or a "
            "guaranteed shelf life."
        ),
        (
            "The median is based on actual supplied offers only; it is not a "
            "market-wide price survey or a guaranteed transaction price."
        ),
        (
            "Potential gross earnings exclude transportation, handling, taxes, "
            "and other expenses."
        ),
    ]

    return {
        "status": status,
        "crop_type": crop,
        "calculation_date": calculation_day.isoformat(),
        "reference_price_per_tonne_inr": (
            round(reference_price, 2) if reference_price is not None else None
        ),
        "total_demand_t": round(total_demand, 3),
        "total_supply_t": round(total_supply, 3),
        "demand_supply_ratio": (
            round(demand_supply_ratio, 4)
            if demand_supply_ratio is not None
            else None
        ),
        "market_condition": market_condition,
        "residue_age_days": residue_age_days,
        "effective_age_days": round(effective_age_days, 3),
        "storage_condition": storage_condition,
        "storage_ageing_factor": storage_factor,
        "days_until_clearance": days_until_clearance,
        "demand_adjustment_percentage": (
            round(demand_adjustment * 100, 2)
            if demand_adjustment is not None
            else None
        ),
        "age_storage_depreciation_percentage": round(age_rate * 100, 2),
        "urgency_discount_percentage": (
            round(urgency_rate * 100, 2) if urgency_rate is not None else None
        ),
        "recommended_price_per_tonne_inr": (
            round(recommended_price, 2)
            if recommended_price is not None
            else None
        ),
        "farmer_available_quantity_t": round(farmer_quantity, 3),
        "potential_gross_earnings_inr": (
            round(potential_gross_earnings, 2)
            if potential_gross_earnings is not None
            else None
        ),
        "eligible_buyer_count": len(eligible_buyers),
        "eligible_listing_count": len(eligible_listings),
        "unavailable_reason": (
            "; ".join(unavailable_reasons) if unavailable_reasons else None
        ),
        "pricing_explanation": pricing_explanation,
        "limitations": limitations,
        "currency": "INR",
    }