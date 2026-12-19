"""Impact summaries based on delivery-confirmed residue transactions."""

import math
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from .earnings_calculator import (
    calculate_earnings,
    calculate_transaction_commission,
)


SUPPORTED_CROP_TYPES = ("Rice", "Wheat", "Maize", "Barley")
SUPPORTED_TRANSACTION_STATUSES = ("completed", "pending", "cancelled", "rejected")
_TRANSACTION_REQUIRED_FIELDS = (
    "transaction_id",
    "status",
    "crop_type",
    "delivery_confirmed",
)
_ITEMIZED_EXPENSE_FIELDS = (
    "actual_transportation_cost_inr",
    "actual_handling_cost_inr",
    "actual_other_expenses_inr",
)
_PAYMENT_REQUIRED_FIELDS = (
    "payment_id",
    "commission_side",
    "amount_inr",
    "status",
    "verified",
)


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


def _number(
    value: Any,
    name: str,
    *,
    allow_zero: bool = True,
    maximum: Optional[float] = None,
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number.")
    try:
        number = float(value)
    except OverflowError as error:
        raise ValueError(f"{name} must be a finite number.") from error
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number.")
    if number < 0 or (not allow_zero and number == 0):
        qualifier = "positive" if not allow_zero else "non-negative"
        raise ValueError(f"{name} must be {qualifier}.")
    if maximum is not None and number > maximum:
        raise ValueError(f"{name} must not exceed {maximum}.")
    return number


def _optional_number(record: Dict[str, Any], key: str, name: str) -> Optional[float]:
    value = record.get(key)
    if value is None:
        return None
    return _number(value, name)


def _optional_text(record: Dict[str, Any], key: str, name: str) -> Optional[str]:
    value = record.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string when supplied.")
    return value.strip()


def _timestamp(value: Any, name: str) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        raise ValueError(f"{name} must include a time, not only a calendar date.")
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be an ISO 8601 timestamp.")
    text = value.strip()
    if not any(separator in text for separator in ("T", "t", " ")):
        raise ValueError(f"{name} must include a time, not only a calendar date.")
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00").replace("z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"{name} must be a valid ISO 8601 timestamp.") from error


def _required_fields(
    record: Any,
    required: Tuple[str, ...],
    name: str,
) -> Dict[str, Any]:
    if not isinstance(record, dict):
        raise TypeError(f"{name} must be a dictionary.")
    missing = [field for field in required if field not in record]
    if missing:
        raise ValueError(f"{name} is missing required field(s): {', '.join(missing)}.")
    return record


def _expense_details(
    record: Dict[str, Any],
    name: str,
) -> Tuple[Optional[float], Optional[Tuple[float, float, float]]]:
    aggregate = _optional_number(record, "actual_expenses_inr", f"{name}.actual_expenses_inr")
    itemized = tuple(
        _optional_number(record, field, f"{name}.{field}")
        for field in _ITEMIZED_EXPENSE_FIELDS
    )
    has_all_itemized = all(value is not None for value in itemized)

    if aggregate is not None and has_all_itemized:
        itemized_total = _sum(
            [value for value in itemized if value is not None],
            f"{name} itemized expenses",
        )
        if not math.isclose(aggregate, itemized_total, rel_tol=1e-9, abs_tol=0.01):
            raise ValueError(
                f"{name}.actual_expenses_inr conflicts with the itemized expenses."
            )
    if aggregate is not None:
        return aggregate, (0.0, 0.0, aggregate)
    if has_all_itemized:
        values = tuple(value for value in itemized if value is not None)
        return math.fsum(values), values
    return None, None


def _payment_records(value: Any, name: str) -> Optional[List[Dict[str, Any]]]:
    if value is None:
        return None
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise TypeError(f"{name} must be a list or tuple of payment dictionaries.")

    payments = []
    seen: Dict[Tuple[type, Union[str, int]], Dict[str, Any]] = {}
    for index, record in enumerate(value):
        payment_name = f"{name}[{index}]"
        raw = _required_fields(record, _PAYMENT_REQUIRED_FIELDS, payment_name)
        payment_id = _required_id(raw["payment_id"], f"{payment_name}.payment_id")
        side_value = raw["commission_side"]
        if not isinstance(side_value, str) or not side_value.strip():
            raise ValueError(f"{payment_name}.commission_side must be a non-empty string.")
        side = side_value.strip().casefold()
        if side not in ("farmer", "buyer"):
            raise ValueError(f"{payment_name}.commission_side must be 'farmer' or 'buyer'.")

        status_value = raw["status"]
        if not isinstance(status_value, str) or not status_value.strip():
            raise ValueError(f"{payment_name}.status must be a non-empty string.")
        status = status_value.strip().casefold()
        if status not in ("collected", "paid", "completed", "pending", "failed", "cancelled"):
            raise ValueError(
                f"{payment_name}.status must indicate collected, paid, completed, "
                "pending, failed, or cancelled."
            )
        if not isinstance(raw["verified"], bool):
            raise ValueError(f"{payment_name}.verified must be a boolean.")

        payment = {
            "payment_id": payment_id,
            "commission_side": side,
            "amount_inr": _number(raw["amount_inr"], f"{payment_name}.amount_inr"),
            "status": status,
            "verified": raw["verified"],
        }
        key = (type(payment_id), payment_id)
        previous = seen.get(key)
        if previous is not None and previous != payment:
            raise ValueError(
                f"Conflicting duplicate commission payment ID {payment_id!r}."
            )
        if previous is None:
            seen[key] = payment
            payments.append(payment)
    return payments


def _transaction(record: Any, index: int) -> Dict[str, Any]:
    name = f"completed_transactions[{index}]"
    raw = _required_fields(record, _TRANSACTION_REQUIRED_FIELDS, name)
    transaction_id = _required_id(raw["transaction_id"], f"{name}.transaction_id")
    status_value = raw["status"]
    if not isinstance(status_value, str) or not status_value.strip():
        raise ValueError(f"{name}.status must be a non-empty string.")
    status = status_value.strip().casefold()
    if status not in SUPPORTED_TRANSACTION_STATUSES:
        raise ValueError(
            f"{name}.status must be one of: "
            f"{', '.join(SUPPORTED_TRANSACTION_STATUSES)}."
        )
    delivery_confirmed = raw["delivery_confirmed"]
    if not isinstance(delivery_confirmed, bool):
        raise ValueError(f"{name}.delivery_confirmed must be a boolean.")

    crop = _crop_type(raw["crop_type"], f"{name}.crop_type")
    delivered_quantity = _optional_number(
        raw,
        "actual_quantity_delivered_t",
        f"{name}.actual_quantity_delivered_t",
    )
    completed_at = raw.get("completed_at")
    if completed_at is not None:
        completed_at = _timestamp(completed_at, f"{name}.completed_at")

    if "actual_price_per_tonne_inr" in raw and "agreed_price_per_tonne_inr" in raw:
        actual_price = _optional_number(
            raw, "actual_price_per_tonne_inr", f"{name}.actual_price_per_tonne_inr"
        )
        agreed_price = _optional_number(
            raw, "agreed_price_per_tonne_inr", f"{name}.agreed_price_per_tonne_inr"
        )
        if actual_price is not None and agreed_price is not None and actual_price != agreed_price:
            raise ValueError(
                f"{name} has conflicting actual and agreed prices."
            )
        price = actual_price if actual_price is not None else agreed_price
    elif "actual_price_per_tonne_inr" in raw:
        price = _optional_number(
            raw, "actual_price_per_tonne_inr", f"{name}.actual_price_per_tonne_inr"
        )
    else:
        price = _optional_number(
            raw, "agreed_price_per_tonne_inr", f"{name}.agreed_price_per_tonne_inr"
        )

    actual_expenses, expense_components = _expense_details(raw, name)
    farmer_rate = _optional_number(
        raw, "farmer_commission_rate_pct", f"{name}.farmer_commission_rate_pct"
    )
    buyer_rate = _optional_number(
        raw, "buyer_commission_rate_pct", f"{name}.buyer_commission_rate_pct"
    )
    if farmer_rate is not None and farmer_rate > 100:
        raise ValueError(f"{name}.farmer_commission_rate_pct must not exceed 100.")
    if buyer_rate is not None and buyer_rate > 100:
        raise ValueError(f"{name}.buyer_commission_rate_pct must not exceed 100.")
    farmer_commission = _optional_number(
        raw, "farmer_commission_inr", f"{name}.farmer_commission_inr"
    )
    buyer_commission = _optional_number(
        raw, "buyer_commission_inr", f"{name}.buyer_commission_inr"
    )
    platform_commission = _optional_number(
        raw, "total_platform_commission_inr", f"{name}.total_platform_commission_inr"
    )
    if (
        platform_commission is not None
        and farmer_commission is not None
        and buyer_commission is not None
        and round(platform_commission, 2)
        != round(farmer_commission + buyer_commission, 2)
    ):
        raise ValueError(
            f"{name}.total_platform_commission_inr conflicts with commission amounts."
        )
    commission_in_expenses = raw.get("farmer_commission_included_in_actual_expenses")
    if commission_in_expenses is not None and not isinstance(commission_in_expenses, bool):
        raise ValueError(
            f"{name}.farmer_commission_included_in_actual_expenses must be a boolean."
        )
    if (
        commission_in_expenses is True
        and actual_expenses is not None
        and farmer_commission is not None
        and round(actual_expenses, 2) < round(farmer_commission, 2)
    ):
        raise ValueError(
            f"{name}.actual_expenses_inr is less than the farmer commission "
            "marked as included."
        )
    payment_records = _payment_records(
        raw.get("commission_payment_records"),
        f"{name}.commission_payment_records",
    )
    mass_basis = _optional_text(raw, "delivered_mass_basis", f"{name}.delivered_mass_basis")

    is_eligible = status == "completed" and delivery_confirmed
    if is_eligible:
        if delivered_quantity is None:
            raise ValueError(
                f"{name}.actual_quantity_delivered_t is required for a "
                "completed delivery-confirmed transaction."
            )
        if completed_at is None:
            raise ValueError(
                f"{name}.completed_at is required for a completed "
                "delivery-confirmed transaction."
            )

    return {
        "transaction_id": transaction_id,
        "status": status,
        "crop_type": crop,
        "delivery_confirmed": delivery_confirmed,
        "actual_quantity_delivered_t": delivered_quantity,
        "completed_at": completed_at,
        "actual_price_per_tonne_inr": price,
        "actual_expenses_inr": actual_expenses,
        "expense_components": expense_components,
        "farmer_commission_rate_pct": farmer_rate,
        "buyer_commission_rate_pct": buyer_rate,
        "farmer_commission_inr": farmer_commission,
        "buyer_commission_inr": buyer_commission,
        "total_platform_commission_inr": platform_commission,
        "farmer_commission_included_in_actual_expenses": commission_in_expenses,
        "commission_payment_records": payment_records,
        "delivered_mass_basis": mass_basis,
        "is_eligible": is_eligible,
    }


def _deduplicate_transactions(
    records: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    unique: List[Dict[str, Any]] = []
    seen: Dict[Tuple[type, Union[str, int]], Dict[str, Any]] = {}
    for record in records:
        transaction_id = record["transaction_id"]
        key = (type(transaction_id), transaction_id)
        previous = seen.get(key)
        if previous is None:
            seen[key] = record
            unique.append(record)
        elif previous != record:
            raise ValueError(
                f"Conflicting duplicate transaction ID {transaction_id!r} was supplied."
            )
    return unique


def _conditions(value: Any, name: str) -> Optional[Union[str, List[str]]]:
    if value is None:
        return None
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, (list, tuple)) and value:
        conditions = []
        for index, condition in enumerate(value):
            if not isinstance(condition, str) or not condition.strip():
                raise ValueError(f"{name}[{index}] must be a non-empty string.")
            conditions.append(condition.strip())
        return conditions
    raise ValueError(f"{name} must be a non-empty string or list of strings.")


def _factor_record(record: Any, crop: str) -> Dict[str, Any]:
    name = f"emission_factors_by_crop[{crop!r}]"
    if not isinstance(record, dict):
        raise TypeError(f"{name} must be a dictionary.")

    factor_value = record.get("emission_factor_kg_co2e_per_t")
    tonne_value = record.get("emission_factor_kg_co2e_per_tonne")
    if factor_value is not None and tonne_value is not None:
        first = _number(factor_value, f"{name}.emission_factor_kg_co2e_per_t")
        second = _number(tonne_value, f"{name}.emission_factor_kg_co2e_per_tonne")
        if first != second:
            raise ValueError(f"{name} contains conflicting emission factor values.")
        emission_factor = first
    elif factor_value is not None:
        emission_factor = _number(
            factor_value,
            f"{name}.emission_factor_kg_co2e_per_t",
        )
    elif tonne_value is not None:
        emission_factor = _number(
            tonne_value,
            f"{name}.emission_factor_kg_co2e_per_tonne",
        )
    else:
        emission_factor = None

    verified = record.get("verified")
    if verified is not None and not isinstance(verified, bool):
        raise ValueError(f"{name}.verified must be a boolean.")
    fraction_value = record.get("counterfactual_burning_fraction")
    fraction = (
        _number(
            fraction_value,
            f"{name}.counterfactual_burning_fraction",
            maximum=1.0,
        )
        if fraction_value is not None
        else None
    )

    return {
        "emission_factor_kg_co2e_per_t": emission_factor,
        "source": _optional_text(record, "source", f"{name}.source"),
        "version": _optional_text(record, "version", f"{name}.version"),
        "geography": _optional_text(record, "geography", f"{name}.geography"),
        "mass_basis": _optional_text(record, "mass_basis", f"{name}.mass_basis"),
        "applicable_conditions": _conditions(
            record.get("applicable_conditions"),
            f"{name}.applicable_conditions",
        ),
        "verified": verified,
        "counterfactual_burning_fraction": fraction,
        "counterfactual_source": _optional_text(
            record, "counterfactual_source", f"{name}.counterfactual_source"
        ),
        "counterfactual_evidence": _optional_text(
            record, "counterfactual_evidence", f"{name}.counterfactual_evidence"
        ),
    }


def _emission_factors(value: Any) -> Dict[str, Dict[str, Any]]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise TypeError("emission_factors_by_crop must be a dictionary or None.")

    normalized: Dict[str, Dict[str, Any]] = {}
    seen_crops = set()
    for raw_crop, factor in value.items():
        crop = _crop_type(raw_crop, "emission_factors_by_crop key")
        if crop in seen_crops:
            raise ValueError(
                f"Duplicate emission factor entries normalize to crop {crop!r}."
            )
        seen_crops.add(crop)
        if factor is None:
            continue
        normalized[crop] = _factor_record(factor, crop)
    return normalized


def _factor_issues(
    crop: str,
    factor: Optional[Dict[str, Any]],
    crop_transactions: Sequence[Dict[str, Any]],
) -> List[str]:
    if factor is None:
        return [f"No emission factor was supplied for {crop}."]

    issues = []
    if factor["emission_factor_kg_co2e_per_t"] is None:
        issues.append(f"No emission factor value was supplied for {crop}.")
    if factor["verified"] is not True:
        issues.append(f"The emission factor for {crop} is not marked verified.")
    for key, label in (
        ("source", "source"),
        ("version", "version"),
        ("geography", "geography"),
        ("mass_basis", "mass basis"),
        ("applicable_conditions", "applicable conditions"),
        ("counterfactual_burning_fraction", "counterfactual burning fraction"),
        ("counterfactual_source", "counterfactual source"),
        ("counterfactual_evidence", "counterfactual evidence"),
    ):
        if factor[key] is None:
            issues.append(f"The {label} for {crop} is unavailable.")

    factor_basis = factor["mass_basis"]
    if factor_basis is not None:
        for transaction in crop_transactions:
            delivered_basis = transaction["delivered_mass_basis"]
            if delivered_basis is None:
                issues.append(
                    f"Delivered mass basis is unavailable for a {crop} transaction."
                )
            elif delivered_basis.casefold() != factor_basis.casefold():
                issues.append(
                    f"The {crop} emission factor mass basis does not match "
                    "the delivered quantity mass basis."
                )
    return issues


def _sum(values: Sequence[float], name: str) -> float:
    try:
        total = math.fsum(values)
    except OverflowError as error:
        raise ValueError(f"{name} exceeds the supported numeric range.") from error
    if not math.isfinite(total):
        raise ValueError(f"{name} must be finite.")
    return total


def _commission_aggregation(
    transactions: Sequence[Dict[str, Any]],
    total_gross_transaction_value: Optional[float],
) -> Dict[str, Any]:
    calculated_results = []
    recorded_farmer_amounts = []
    recorded_buyer_amounts = []
    commission_rates_count = 0
    commission_amounts_count = 0
    priced_count = 0
    expenses_count = 0
    expense_treatment_count = 0
    farmer_net_values = []
    commission_reasons = []
    net_reasons = []

    for transaction in transactions:
        transaction_id = transaction["transaction_id"]
        quantity = transaction["actual_quantity_delivered_t"]
        price = transaction["actual_price_per_tonne_inr"]
        farmer_rate = transaction["farmer_commission_rate_pct"]
        buyer_rate = transaction["buyer_commission_rate_pct"]
        farmer_amount = transaction["farmer_commission_inr"]
        buyer_amount = transaction["buyer_commission_inr"]
        recorded_platform_amount = transaction["total_platform_commission_inr"]

        if price is not None:
            priced_count += 1
        if farmer_rate is not None and buyer_rate is not None:
            commission_rates_count += 1
        if farmer_amount is not None and buyer_amount is not None:
            commission_amounts_count += 1
            recorded_farmer_amounts.append(round(farmer_amount, 2))
            recorded_buyer_amounts.append(round(buyer_amount, 2))
            if recorded_platform_amount is not None and round(
                recorded_platform_amount, 2
            ) != round(farmer_amount + buyer_amount, 2):
                raise ValueError(
                    f"Transaction {transaction_id!r} has inconsistent total "
                    "platform commission."
                )

        calculated = None
        if price is not None and farmer_rate is not None and buyer_rate is not None:
            if quantity == 0:
                calculated = {
                    "gross_transaction_value_inr": 0.0,
                    "farmer_commission_inr": 0.0,
                    "buyer_commission_inr": 0.0,
                    "total_platform_commission_inr": 0.0,
                    "farmer_proceeds_before_other_expenses_inr": 0.0,
                    "buyer_total_payable_inr": 0.0,
                }
            else:
                calculated = calculate_transaction_commission(
                    quantity,
                    price,
                    farmer_rate,
                    buyer_rate,
                )
            calculated_results.append(calculated)

        if calculated is not None and farmer_amount is not None and buyer_amount is not None:
            if (
                round(farmer_amount, 2)
                != calculated["farmer_commission_inr"]
                or round(buyer_amount, 2)
                != calculated["buyer_commission_inr"]
            ):
                raise ValueError(
                    f"Transaction {transaction_id!r} recorded commissions do not "
                    "match its recorded rates and transaction price."
                )

        if transaction["actual_expenses_inr"] is not None:
            expenses_count += 1
        commission_in_expenses = transaction[
            "farmer_commission_included_in_actual_expenses"
        ]
        if commission_in_expenses is not None:
            expense_treatment_count += 1

        net_eligible = (
            calculated is not None
            and farmer_amount is not None
            and buyer_amount is not None
            and transaction["actual_expenses_inr"] is not None
            and commission_in_expenses is not None
        )
        if net_eligible:
            expense_components = transaction["expense_components"]
            if quantity == 0:
                net_before_commission = round(
                    -transaction["actual_expenses_inr"], 2
                )
            else:
                earnings_result = calculate_earnings(
                    quantity,
                    price,
                    transportation_cost_inr=expense_components[0],
                    handling_cost_inr=expense_components[1],
                    other_expenses_inr=expense_components[2],
                )
                net_before_commission = earnings_result["estimated_net_earnings_inr"]
            if commission_in_expenses:
                farmer_net_values.append(net_before_commission)
            else:
                farmer_net_values.append(
                    round(
                        net_before_commission
                        - calculated["farmer_commission_inr"],
                        2,
                    )
                )
        else:
            if price is None:
                net_reasons.append(
                    f"Actual transaction price is missing for transaction {transaction_id!r}."
                )
            if farmer_rate is None or buyer_rate is None:
                commission_reasons.append(
                    f"Transaction-specific commission rates are incomplete for "
                    f"transaction {transaction_id!r}."
                )
            if farmer_amount is None or buyer_amount is None:
                commission_reasons.append(
                    f"Recorded farmer and buyer commission amounts are required for "
                    f"transaction {transaction_id!r}."
                )
            if transaction["actual_expenses_inr"] is None:
                net_reasons.append(
                    f"Recorded actual expenses are missing for transaction {transaction_id!r}."
                )
            if commission_in_expenses is None:
                net_reasons.append(
                    "Whether farmer commission is included in actual expenses is "
                    f"unknown for transaction {transaction_id!r}."
                )

    calculated_complete = bool(transactions) and len(calculated_results) == len(transactions)
    commission_records_complete = (
        calculated_complete
        and commission_rates_count == len(transactions)
        and commission_amounts_count == len(transactions)
    )
    if not transactions:
        commission_reasons.append(
            "No completed delivery-confirmed transactions are available."
        )
        net_reasons.append(
            "No completed delivery-confirmed transactions are available."
        )
    elif not calculated_complete:
        commission_reasons.append(
            "Recorded transaction price and both transaction-specific commission "
            "rates are required to calculate commissions."
        )
    if transactions and commission_amounts_count != len(transactions):
        commission_reasons.append(
            "Recorded farmer and buyer commission amounts are required for every "
            "completed transaction."
        )

    def calculated_total(field: str) -> Optional[float]:
        if not calculated_complete:
            return None
        return round(
            _sum([result[field] for result in calculated_results], field),
            2,
        )

    recorded_farmer_total = (
        round(_sum(recorded_farmer_amounts, "Recorded farmer commissions"), 2)
        if commission_records_complete
        else None
    )
    recorded_buyer_total = (
        round(_sum(recorded_buyer_amounts, "Recorded buyer commissions"), 2)
        if commission_records_complete
        else None
    )
    recorded_platform_total = (
        round(recorded_farmer_total + recorded_buyer_total, 2)
        if commission_records_complete
        else None
    )
    farmer_proceeds_total = (
        calculated_total("farmer_proceeds_before_other_expenses_inr")
        if commission_records_complete
        else None
    )
    buyer_payable_total = (
        calculated_total("buyer_total_payable_inr")
        if commission_records_complete
        else None
    )

    farmer_net_complete = (
        commission_records_complete
        and expenses_count == len(transactions)
        and expense_treatment_count == len(transactions)
        and len(farmer_net_values) == len(transactions)
    )
    if not farmer_net_complete:
        if expenses_count != len(transactions):
            net_reasons.append(
                "Actual expenses must be recorded for every completed transaction."
            )
        if expense_treatment_count != len(transactions):
            net_reasons.append(
                "Farmer commission inclusion in actual expenses must be explicitly "
                "recorded for every completed transaction."
            )
        if not commission_records_complete and not commission_reasons:
            net_reasons.append(
                "Complete recorded commission data is required for farmer net earnings."
            )

    calculated_farmer = calculated_total("farmer_commission_inr")
    calculated_buyer = calculated_total("buyer_commission_inr")
    calculated_platform = calculated_total("total_platform_commission_inr")
    known_farmer_subtotal = (
        round(_sum(recorded_farmer_amounts, "Known farmer commission subtotal"), 2)
        if recorded_farmer_amounts
        else None
    )
    known_buyer_subtotal = (
        round(_sum(recorded_buyer_amounts, "Known buyer commission subtotal"), 2)
        if recorded_buyer_amounts
        else None
    )

    return {
        "currency": "INR",
        "total_gross_transaction_value_inr": (
            round(total_gross_transaction_value, 2)
            if total_gross_transaction_value is not None
            else None
        ),
        "total_farmer_commission_inr": recorded_farmer_total,
        "total_buyer_commission_inr": recorded_buyer_total,
        "total_platform_commission_inr": recorded_platform_total,
        "total_farmer_proceeds_after_commission_inr": farmer_proceeds_total,
        "total_buyer_payable_amount_inr": buyer_payable_total,
        "calculated_farmer_commission_inr": calculated_farmer,
        "calculated_buyer_commission_inr": calculated_buyer,
        "calculated_platform_commission_inr": calculated_platform,
        "known_recorded_farmer_commission_subtotal_inr": known_farmer_subtotal,
        "known_recorded_buyer_commission_subtotal_inr": known_buyer_subtotal,
        "total_farmer_net_earnings_after_commission_and_other_expenses_inr": (
            round(_sum(farmer_net_values, "Farmer net earnings after commission"), 2)
            if farmer_net_complete
            else None
        ),
        "actual_collected_farmer_commission_inr": None,
        "actual_collected_buyer_commission_inr": None,
        "actual_collected_platform_commission_revenue_inr": None,
        "verified_collected_platform_commission_subtotal_inr": None,
        "commission_data_coverage": {
            "eligible_transaction_count": len(transactions),
            "transactions_with_actual_prices": priced_count,
            "transactions_with_both_commission_rates": commission_rates_count,
            "transactions_with_both_recorded_commission_amounts": commission_amounts_count,
            "commission_calculation_complete": calculated_complete,
            "commission_records_complete": commission_records_complete,
            "transactions_with_recorded_expenses": expenses_count,
            "transactions_with_expense_composition": expense_treatment_count,
            "farmer_net_earnings_complete": farmer_net_complete,
        },
        "commission_unavailable_reasons": list(dict.fromkeys(commission_reasons)),
        "farmer_net_earnings_unavailable_reasons": list(dict.fromkeys(net_reasons)),
    }


def _payment_aggregation(
    transactions: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    totals = {"farmer": [], "buyer": []}
    seen: Dict[Tuple[type, Union[str, int]], Tuple[Union[str, int], Dict[str, Any]]] = {}
    transaction_records_count = 0
    verified_count = 0
    unverified_count = 0
    payment_count = 0
    missing_count = 0

    for transaction in transactions:
        records = transaction["commission_payment_records"]
        if records is None:
            missing_count += 1
            continue
        transaction_records_count += 1
        for payment in records:
            payment_count += 1
            payment_id = payment["payment_id"]
            key = (type(payment_id), payment_id)
            previous = seen.get(key)
            transaction_id = transaction["transaction_id"]
            if previous is not None:
                previous_transaction_id, previous_payment = previous
                if previous_transaction_id != transaction_id or previous_payment != payment:
                    raise ValueError(
                        f"Conflicting duplicate commission payment ID {payment_id!r}."
                    )
                payment_count -= 1
                continue
            seen[key] = (transaction_id, payment)
            if payment["verified"]:
                verified_count += 1
                if payment["status"] in ("collected", "paid", "completed"):
                    totals[payment["commission_side"]].append(payment["amount_inr"])
            else:
                unverified_count += 1

    payment_records_complete = (
        bool(transactions)
        and missing_count == 0
        and unverified_count == 0
    )
    known_farmer = _sum(totals["farmer"], "Known collected farmer commissions")
    known_buyer = _sum(totals["buyer"], "Known collected buyer commissions")
    known_total = _sum([known_farmer, known_buyer], "Known collected platform commissions")
    payment_reasons = []
    if not transactions:
        payment_reasons.append(
            "No completed delivery-confirmed transactions are available."
        )
    if missing_count:
        payment_reasons.append(
            f"Commission payment records are missing for {missing_count} "
            "completed transaction(s)."
        )
    if unverified_count:
        payment_reasons.append(
            f"{unverified_count} commission payment record(s) are unverified."
        )
    return {
        "actual_collected_farmer_commission_inr": (
            round(known_farmer, 2) if payment_records_complete else None
        ),
        "actual_collected_buyer_commission_inr": (
            round(known_buyer, 2) if payment_records_complete else None
        ),
        "actual_collected_platform_commission_revenue_inr": (
            round(known_total, 2) if payment_records_complete else None
        ),
        "verified_collected_platform_commission_subtotal_inr": (
            round(known_total, 2) if verified_count > 0 else None
        ),
        "payment_data_coverage": {
            "eligible_transaction_count": len(transactions),
            "transactions_with_payment_records": transaction_records_count,
            "transactions_missing_payment_records": missing_count,
            "payment_record_count": payment_count,
            "verified_payment_record_count": verified_count,
            "unverified_payment_record_count": unverified_count,
            "payment_records_complete": payment_records_complete,
        },
        "payment_unavailable_reasons": payment_reasons,
    }


def calculate_impact(
    completed_transactions: Sequence[Dict[str, Any]],
    emission_factors_by_crop: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Summarize delivery-confirmed tonnage, evidenced emissions, and earnings.

    A transaction is counted only when ``status`` is ``"completed"`` and
    ``delivery_confirmed`` is true. It must include ``completed_at`` and
    ``actual_quantity_delivered_t``. Other non-empty statuses are excluded.
    Economic inputs are optional ``actual_price_per_tonne_inr`` (or
    ``agreed_price_per_tonne_inr``), ``actual_expenses_inr`` as a recorded
    aggregate, or all three ``actual_transportation_cost_inr``,
    ``actual_handling_cost_inr`` and ``actual_other_expenses_inr`` fields.
    Commission aggregation uses recorded ``farmer_commission_rate_pct``,
    ``buyer_commission_rate_pct``, ``farmer_commission_inr`` and
    ``buyer_commission_inr``. Farmer net earnings additionally require a
    boolean ``farmer_commission_included_in_actual_expenses``. Optional
    ``commission_payment_records`` must contain verified payment status,
    amount, side and ID.

    Emission factors are caller-supplied and require a verified factor, source,
    version, geography, mass basis, applicable conditions, and an evidenced
    counterfactual burning fraction. Emissions are unavailable unless every
    positive delivered crop quantity has a complete factor and matching
    ``delivered_mass_basis``. This function cannot independently verify source
    truth, counterfactual evidence, or net lifecycle effects.
    """
    if not isinstance(completed_transactions, Sequence) or isinstance(
        completed_transactions, (str, bytes)
    ):
        raise TypeError("completed_transactions must be a list or tuple of dictionaries.")

    normalized_transactions = _deduplicate_transactions(
        [
            _transaction(record, index)
            for index, record in enumerate(completed_transactions)
        ]
    )
    factors = _emission_factors(emission_factors_by_crop)
    eligible = [
        transaction
        for transaction in normalized_transactions
        if transaction["is_eligible"]
    ]

    by_crop: List[Dict[str, Any]] = []
    crop_emission_values: List[float] = []
    crop_otherwise_burned_values: List[float] = []
    emission_reasons: List[str] = []
    required_emission_crops = []
    emission_issues_by_crop = {}
    delivered_by_crop = {}

    for crop in SUPPORTED_CROP_TYPES:
        crop_transactions = [
            transaction
            for transaction in eligible
            if transaction["crop_type"] == crop
        ]
        delivered_quantity = _sum(
            [
                transaction["actual_quantity_delivered_t"]
                for transaction in crop_transactions
            ],
            f"Delivered {crop} quantity",
        )
        delivered_by_crop[crop] = delivered_quantity
        factor = factors.get(crop)
        crop_issues = (
            _factor_issues(crop, factor, crop_transactions)
            if delivered_quantity > 0
            else []
        )
        emission_issues_by_crop[crop] = crop_issues
        estimated_burned = None
        crop_emissions = None
        if delivered_quantity > 0:
            required_emission_crops.append(crop)
            emission_reasons.extend(crop_issues)
            if not crop_issues and factor is not None:
                fraction = factor["counterfactual_burning_fraction"]
                emission_factor = factor["emission_factor_kg_co2e_per_t"]
                estimated_burned = delivered_quantity * fraction
                crop_emissions = estimated_burned * emission_factor
                if not math.isfinite(estimated_burned) or not math.isfinite(crop_emissions):
                    raise ValueError(
                        f"Estimated {crop} emissions exceed the supported numeric range."
                    )
                crop_otherwise_burned_values.append(estimated_burned)
                crop_emission_values.append(crop_emissions)

        by_crop.append(
            {
                "crop_type": crop,
                "completed_transaction_count": len(crop_transactions),
                "actual_residue_delivered_t": round(delivered_quantity, 3),
                "actual_residue_diverted_t": None,
                "estimated_residue_otherwise_burned_t": (
                    round(estimated_burned, 3)
                    if estimated_burned is not None
                    else None
                ),
                "estimated_avoided_emissions_kg_co2e": (
                    round(crop_emissions, 3) if crop_emissions is not None else None
                ),
                "emission_factor_source": factor["source"] if factor else None,
                "counterfactual_burning_fraction": (
                    factor["counterfactual_burning_fraction"] if factor else None
                ),
                "emissions_unavailable_reasons": crop_issues,
            }
        )

    total_delivered = _sum(
        [delivered_by_crop[crop] for crop in SUPPORTED_CROP_TYPES],
        "Total delivered residue quantity",
    )
    total_emissions_available = (
        bool(required_emission_crops)
        and len(crop_emission_values) == len(required_emission_crops)
        and not emission_reasons
    )
    estimated_avoided_emissions = (
        _sum(crop_emission_values, "Estimated avoided emissions")
        if total_emissions_available
        else None
    )
    estimated_otherwise_burned = (
        _sum(crop_otherwise_burned_values, "Estimated counterfactual burned quantity")
        if total_emissions_available
        else None
    )

    economic_results = []
    transactions_with_prices = 0
    transactions_with_expenses = 0
    transactions_with_complete_economics = 0
    for transaction in eligible:
        quantity = transaction["actual_quantity_delivered_t"]
        price = transaction["actual_price_per_tonne_inr"]
        expenses = transaction["actual_expenses_inr"]
        if price is None:
            continue
        transactions_with_prices += 1
        if expenses is not None:
            transactions_with_expenses += 1

        if quantity == 0:
            earning_result = {
                "estimated_gross_earnings_inr": 0.0,
                "estimated_net_earnings_inr": (
                    round(-expenses, 2) if expenses is not None else 0.0
                ),
            }
            if expenses is not None:
                transactions_with_complete_economics += 1
        elif expenses is not None:
            expense_components = transaction["expense_components"]
            earning_result = calculate_earnings(
                quantity,
                price,
                transportation_cost_inr=expense_components[0],
                handling_cost_inr=expense_components[1],
                other_expenses_inr=expense_components[2],
            )
            transactions_with_complete_economics += 1
        else:
            earning_result = calculate_earnings(quantity, price)
        economic_results.append(earning_result)

    gross_subtotal = (
        _sum(
            [
                result["estimated_gross_earnings_inr"]
                for result in economic_results
            ],
            "Known actual gross earnings subtotal",
        )
        if economic_results
        else None
    )
    all_transactions_priced = (
        len(eligible) > 0 and transactions_with_prices == len(eligible)
    )
    all_transactions_have_expenses = (
        all_transactions_priced
        and transactions_with_expenses == len(eligible)
        and transactions_with_complete_economics == len(eligible)
    )
    gross_total = gross_subtotal if all_transactions_priced else None
    net_total = (
        _sum(
            [
                result["estimated_net_earnings_inr"]
                for result in economic_results
            ],
            "Actual net earnings",
        )
        if all_transactions_have_expenses
        else None
    )
    economic_impact = {
        "currency": "INR",
        "actual_gross_earnings_inr": (
            round(gross_total, 2) if gross_total is not None else None
        ),
        "known_actual_gross_earnings_subtotal_inr": (
            round(gross_subtotal, 2) if gross_subtotal is not None else None
        ),
        "actual_net_earnings_inr": round(net_total, 2) if net_total is not None else None,
        "transactions_with_actual_prices": transactions_with_prices,
        "transactions_with_recorded_expenses": transactions_with_expenses,
        "gross_earnings_complete": all_transactions_priced,
        "net_earnings_complete": all_transactions_have_expenses,
        "net_earnings_unavailable_reason": (
            None
            if net_total is not None
            else (
                "No completed delivery-confirmed transactions are available."
                if not eligible
                else "Actual prices and recorded expenses are required for every "
                "counted transaction to calculate total net earnings."
            )
        ),
    }
    commission_impact = _commission_aggregation(eligible, gross_total)
    commission_impact.update(_payment_aggregation(eligible))

    if not eligible:
        emission_reasons.append(
            "No completed delivery-confirmed transactions have delivered tonnage."
        )
    elif not required_emission_crops:
        emission_reasons.append(
            "No positive delivered tonnage is available for an emissions estimate."
        )

    factor_metadata_by_crop = {
        crop: {
            key: factor[key]
            for key in (
                "emission_factor_kg_co2e_per_t",
                "source",
                "version",
                "geography",
                "mass_basis",
                "applicable_conditions",
                "verified",
                "counterfactual_burning_fraction",
                "counterfactual_source",
                "counterfactual_evidence",
            )
        }
        for crop, factor in factors.items()
    }
    if total_emissions_available:
        emission_factor_source = "; ".join(
            f"{crop}: {factors[crop]['source']} (version {factors[crop]['version']})"
            for crop in required_emission_crops
        )
        counterfactual_assumption = "; ".join(
            f"{crop}: fraction {factors[crop]['counterfactual_burning_fraction']:.6g} "
            f"otherwise burned, supported by {factors[crop]['counterfactual_source']} "
            f"({factors[crop]['counterfactual_evidence']})"
            for crop in required_emission_crops
        )
    else:
        emission_factor_source = None
        counterfactual_assumption = None

    missing_emission_crops = [
        crop
        for crop in required_emission_crops
        if emission_issues_by_crop[crop]
    ]
    unique_emission_reasons = list(dict.fromkeys(emission_reasons))
    return {
        "completed_transaction_count": len(eligible),
        "actual_residue_delivered_t": round(total_delivered, 3),
        "actual_residue_diverted_t": None,
        "by_crop": by_crop,
        "estimated_residue_otherwise_burned_t": (
            round(estimated_otherwise_burned, 3)
            if estimated_otherwise_burned is not None
            else None
        ),
        "estimated_avoided_emissions_kg_co2e": (
            round(estimated_avoided_emissions, 3)
            if estimated_avoided_emissions is not None
            else None
        ),
        "emissions_scope": "estimated_avoided_open_burning_only",
        "emission_factor_source": emission_factor_source,
        "emission_factor_metadata_by_crop": factor_metadata_by_crop,
        "counterfactual_assumption": counterfactual_assumption,
        "emissions_unavailable_reasons": unique_emission_reasons,
        "economic_impact": economic_impact,
        "commission_impact": commission_impact,
        "data_coverage": {
            "input_transaction_count": len(completed_transactions),
            "unique_transaction_count": len(normalized_transactions),
            "completed_delivery_confirmed_transaction_count": len(eligible),
            "excluded_incomplete_transaction_count": (
                len(normalized_transactions) - len(eligible)
            ),
            "transactions_with_actual_prices": transactions_with_prices,
            "transactions_with_recorded_expenses": transactions_with_expenses,
            "emission_factor_coverage_complete": total_emissions_available,
            "emission_factor_coverage_crops": required_emission_crops,
            "emission_factor_missing_or_incompatible_crops": missing_emission_crops,
        },
        "limitations": [
            (
                "Delivery confirms actual delivered tonnes only. It does not prove "
                "that the residue would otherwise have been burned; actual_residue_"
                "diverted_t remains null without separate diversion evidence."
            ),
            (
                "Avoided open-burning emissions are estimates from supplied factors "
                "and evidenced counterfactual fractions, not net lifecycle emissions."
            ),
            (
                "The service validates metadata structure but cannot independently "
                "verify factor sources, counterfactual evidence, geographic scope, "
                "or applicable conditions."
            ),
            (
                "Economic totals use only actual transaction prices and recorded "
                "expenses. Net earnings are null unless price and expenses are "
                "recorded for every counted transaction."
            ),
            (
                "Commission totals use historical transaction-specific rates and "
                "recorded commission amounts; current default rates are never "
                "applied to missing historical records."
            ),
            (
                "Calculated commissions are not collected revenue. Collection "
                "totals require verified payment records for every counted transaction."
            ),
        ],
    }