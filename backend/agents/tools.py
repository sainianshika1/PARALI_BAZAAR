"""AWS Strands SDK tool wrappers for PARALI_BAZAAR backend services."""

from __future__ import annotations

import base64
import binascii
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

try:
    from strands import tool
except ImportError:  # Allows importing/testing tool functions before strands-agents is installed.

    def tool(func: Callable[..., Any]) -> Callable[..., Any]:  # type: ignore[misc]
        """Fallback no-op decorator when strands-agents is not installed."""
        return func


from backend.services.buyer_matcher import (
    match_buyers as _service_match_buyers,
    match_farmers as _service_match_farmers,
)
from backend.services.earnings_calculator import (
    calculate_earnings as _service_calculate_earnings,
    calculate_transaction_commission as _service_calculate_transaction_commission,
    recommend_dynamic_price as _service_recommend_dynamic_price,
)
from backend.services.impact_calculator import (
    calculate_impact as _service_calculate_impact,
)
from backend.services.quality_analyzer import (
    MAX_IMAGE_BYTES,
    analyze_quality as _service_analyze_quality,
)
from backend.services.residue_estimator import (
    estimate_residue as _service_estimate_residue,
)
from backend.services.risk_predictor import (
    RiskPredictionError,
    predict_fire_risk as _service_predict_fire_risk,
)


def _error_response(
    tool_name: str,
    exc: Exception,
    *,
    status: str = "error",
) -> Dict[str, Any]:
    """Return a structured non-raising tool error payload for the agent."""
    return {
        "status": status,
        "tool": tool_name,
        "error_type": type(exc).__name__,
        "message": str(exc),
    }


def _run_tool(
    tool_name: str,
    func: Callable[..., Any],
    /,
    *args: Any,
    unavailable_errors: tuple[type[Exception], ...] = (),
    **kwargs: Any,
) -> Dict[str, Any]:
    """Execute a service function and normalize exceptions into JSON-safe dicts."""
    try:
        result = func(*args, **kwargs)
    except unavailable_errors as exc:
        return _error_response(tool_name, exc, status="unavailable")
    except (TypeError, ValueError, FileNotFoundError, ImportError, RuntimeError, OSError) as exc:
        return _error_response(tool_name, exc, status="error")

    if isinstance(result, dict):
        return result
    return {"status": "success", "result": result}


def _decode_image_input(
    image_base64: Optional[str],
    image_path: Optional[str],
) -> bytes:
    """Resolve uploaded JPEG/PNG bytes from base64 text or a validated file path."""
    if image_base64 is not None and image_base64.strip():
        encoded = image_base64.strip()
        if encoded.startswith("data:") and "," in encoded:
            encoded = encoded.split(",", 1)[1]
        try:
            image_bytes = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("image_base64 is not valid base64-encoded image data.") from exc
        if not image_bytes:
            raise ValueError("Decoded image_base64 payload is empty.")
        return image_bytes

    if image_path is not None and image_path.strip():
        resolved = Path(image_path.strip()).expanduser().resolve()
        if not resolved.is_file():
            raise FileNotFoundError("The supplied image_path does not exist or is not a file.")
        if resolved.stat().st_size > MAX_IMAGE_BYTES:
            raise ValueError(
                f"Image file exceeds the {MAX_IMAGE_BYTES // (1024 * 1024)} MiB size limit."
            )
        return resolved.read_bytes()

    raise ValueError("Provide either image_base64 or image_path to analyze an image.")


@tool
def estimate_residue(
    crop_type: str,
    state: str,
    district: str,
    area_ha: float,
    recoverable_fraction: Optional[float] = None,
    recovery_source: Optional[str] = None,
    reserved_or_committed_t: Optional[float] = None,
) -> Dict[str, Any]:
    """Estimate gross above-ground dry crop residue in tonnes from location and area.

    Note: Returned estimates are gross generated residue, NOT farmer-confirmed
    saleable inventory. Only 'Rice', 'Wheat', 'Maize', and 'Barley' are supported
    (pass 'Rice' for paddy).

    Args:
        crop_type: Supported crop name ('Rice', 'Wheat', 'Maize', or 'Barley').
        state: Indian state name matching the crop yield dataset.
        district: District name within the state matching the crop yield dataset.
        area_ha: Cultivated land area in hectares (> 0).
        recoverable_fraction: Optional recovery fraction between 0 and 1 (requires recovery_source).
        recovery_source: Optional provenance string explaining recoverable_fraction.
        reserved_or_committed_t: Optional already-reserved residue in tonnes (>= 0).

    Returns:
        Dictionary with yield lookup, IPCC coefficients, assumptions, and residue estimates.
    """
    return _run_tool(
        "estimate_residue",
        _service_estimate_residue,
        crop_type=crop_type,
        state=state,
        district=district,
        area_ha=area_ha,
        recoverable_fraction=recoverable_fraction,
        recovery_source=recovery_source,
        reserved_or_committed_t=reserved_or_committed_t,
    )


@tool
def predict_burning_risk(
    latitude: float,
    longitude: float,
    prediction_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Predict regional satellite-detected active-fire occurrence risk using weather and coordinates.

    Returns 'Lower' or 'Elevated' prototype risk labels, probability, weather
    parameters, and limitations. This is NOT a guaranteed individual farm-level
    fire or verified stubble-burning prediction.

    Args:
        latitude: Farm or regional latitude in decimal degrees (-90 to 90).
        longitude: Farm or regional longitude in decimal degrees (-180 to 180).
        prediction_date: Optional target date in 'YYYY-MM-DD' format (defaults to today IST).

    Returns:
        Dictionary containing regional fire risk probability, percentage, label, weather, and caveats.
    """
    return _run_tool(
        "predict_burning_risk",
        _service_predict_fire_risk,
        latitude=latitude,
        longitude=longitude,
        prediction_date=prediction_date,
        unavailable_errors=(RiskPredictionError,),
    )


@tool
def analyze_quality(
    image_base64: Optional[str] = None,
    image_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Analyze a JPEG or PNG crop-residue photograph for OpenCV visual image metrics.

    Reports focus/blur, brightness, exposure, HSV colour histograms, and image
    suitability warnings only. Does NOT grade residue quality or detect moisture,
    mould, contamination, crop type, or CNN predictions.

    Args:
        image_base64: Optional base64-encoded JPEG or PNG image string.
        image_path: Optional local file path to a JPEG or PNG image (<= 10 MiB).

    Returns:
        Dictionary containing visual measurements, provisional suitability warnings, and limitations.
    """
    try:
        image_bytes = _decode_image_input(image_base64, image_path)
    except (ValueError, FileNotFoundError, OSError) as exc:
        return _error_response("analyze_quality", exc, status="unavailable")

    return _run_tool(
        "analyze_quality",
        _service_analyze_quality,
        image_bytes,
    )


@tool
def find_suitable_buyers(
    farmer_listing: Dict[str, Any],
    buyers: List[Dict[str, Any]],
    top_k: int = 5,
) -> Dict[str, Any]:
    """Rank eligible factory buyers for a farmer's crop-residue listing.

    Recommendations are advisory only and do NOT reserve inventory, commit buyer
    demand, or confirm an order.

    Args:
        farmer_listing: Dict with listing_id, crop_type, available_quantity_t (farmer-confirmed),
            latitude, longitude, and clearance_deadline (YYYY-MM-DD).
        buyers: List of buyer requirement dicts with buyer_id, factory_name,
            accepted_crop_types, required_quantity_t, latitude, longitude,
            offered_price_per_tonne, collection_date, and is_active.
        top_k: Maximum number of top-ranked matches to return (default 5).

    Returns:
        Dictionary with match_count, ranked buyer match objects, and advisory disclaimer.
    """
    try:
        matches = _service_match_buyers(
            farmer_listing=farmer_listing,
            buyers=buyers,
            top_k=top_k,
        )
    except (TypeError, ValueError) as exc:
        return _error_response("find_suitable_buyers", exc, status="error")

    return {
        "status": "success",
        "match_count": len(matches),
        "matches": matches,
        "advisory_only": True,
        "advisory_note": (
            "Buyer matches are advisory recommendations only; they do not reserve "
            "inventory or confirm a purchase order."
        ),
    }


@tool
def find_suitable_farmers(
    buyer_requirement: Dict[str, Any],
    farmer_listings: List[Dict[str, Any]],
    top_k: int = 5,
) -> Dict[str, Any]:
    """Rank eligible farmer residue listings for a factory owner's requirement.

    Highlights whether the farmer's asking price exceeds the buyer's offer
    reference. Recommendations are advisory only and do NOT reserve inventory
    or confirm an order.

    Args:
        buyer_requirement: Dict with buyer_id, accepted_crop_types, required_quantity_t,
            latitude, longitude, offered_price_per_tonne, collection_date, and is_active.
        farmer_listings: List of listing dicts with listing_id, farmer_id, crop_type,
            available_quantity_t, latitude, longitude, clearance_deadline, is_active,
            and asking_price_per_tonne.
        top_k: Maximum number of top-ranked matches to return (default 5).

    Returns:
        Dictionary with match_count, ranked farmer matches, price compatibility flags, and disclaimer.
    """
    try:
        matches = _service_match_farmers(
            buyer_requirement=buyer_requirement,
            farmer_listings=farmer_listings,
            top_k=top_k,
        )
    except (TypeError, ValueError) as exc:
        return _error_response("find_suitable_farmers", exc, status="error")

    return {
        "status": "success",
        "match_count": len(matches),
        "matches": matches,
        "advisory_only": True,
        "advisory_note": (
            "Farmer listing matches are advisory only; each listing is scored "
            "independently without reserving inventory, and asking prices are not agreed prices."
        ),
    }


@tool
def recommend_dynamic_price(
    farmer_listing: Dict[str, Any],
    buyers: List[Dict[str, Any]],
    farmer_listings: List[Dict[str, Any]],
    calculation_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Compute an advisory dynamic price recommendation from market offers, storage, and urgency.

    Uses configurable prototype heuristics. Returns status='unavailable' when market
    offers or active supply are insufficient instead of fabricating a price. Farmers
    remain free to choose their final asking price.

    Args:
        farmer_listing: Dict with listing_id, crop_type, available_quantity_t,
            clearance_deadline, harvest_date, storage_condition ('Dry and covered',
            'Partially covered', or 'Open field'), and is_active.
        buyers: Local-scope buyer offer dicts for the relevant trading period.
        farmer_listings: Local-scope active farmer supply dicts for the same period.
        calculation_date: Optional ISO 'YYYY-MM-DD' calculation date (defaults to today IST).

    Returns:
        Dictionary with recommended_price_per_tonne_inr (or null), adjustments, and limitations.
    """
    return _run_tool(
        "recommend_dynamic_price",
        _service_recommend_dynamic_price,
        farmer_listing=farmer_listing,
        buyers=buyers,
        farmer_listings=farmer_listings,
        calculation_date=calculation_date,
    )


@tool
def calculate_earnings(
    quantity_t: float,
    price_per_tonne_inr: float,
    transportation_cost_inr: float = 0.0,
    handling_cost_inr: float = 0.0,
    other_expenses_inr: float = 0.0,
) -> Dict[str, Any]:
    """Calculate estimated gross and net earnings before platform commission.

    Omitted expenses are assumed to be zero; these are estimates, not settled payouts.

    Args:
        quantity_t: Residue quantity in tonnes (> 0).
        price_per_tonne_inr: Price per tonne in INR (>= 0).
        transportation_cost_inr: Estimated transportation cost in INR (>= 0).
        handling_cost_inr: Estimated handling cost in INR (>= 0).
        other_expenses_inr: Estimated other expenses in INR (>= 0).

    Returns:
        Dictionary with estimated gross earnings, itemized/total expenses, and net earnings in INR.
    """
    return _run_tool(
        "calculate_earnings",
        _service_calculate_earnings,
        quantity_t=quantity_t,
        price_per_tonne_inr=price_per_tonne_inr,
        transportation_cost_inr=transportation_cost_inr,
        handling_cost_inr=handling_cost_inr,
        other_expenses_inr=other_expenses_inr,
    )


@tool
def calculate_transaction_commission(
    quantity_t: float,
    agreed_price_per_tonne_inr: float,
    farmer_commission_rate_pct: float = 2.5,
    buyer_commission_rate_pct: float = 2.5,
) -> Dict[str, Any]:
    """Calculate transparent shared platform commission for an agreed transaction.

    Default split is 2.5% farmer + 2.5% factory owner (5% total). This computes
    commission amounts only; it does NOT indicate payment has been collected.

    Args:
        quantity_t: Agreed transaction quantity in tonnes (> 0).
        agreed_price_per_tonne_inr: Agreed price per tonne in INR (>= 0).
        farmer_commission_rate_pct: Farmer commission rate percentage (0-100, default 2.5).
        buyer_commission_rate_pct: Factory buyer commission rate percentage (0-100, default 2.5).

    Returns:
        Dictionary with gross value, side commissions, farmer proceeds, buyer payable, and total commission.
    """
    return _run_tool(
        "calculate_transaction_commission",
        _service_calculate_transaction_commission,
        quantity_t=quantity_t,
        agreed_price_per_tonne_inr=agreed_price_per_tonne_inr,
        farmer_commission_rate_pct=farmer_commission_rate_pct,
        buyer_commission_rate_pct=buyer_commission_rate_pct,
    )


@tool
def calculate_impact(
    completed_transactions: List[Dict[str, Any]],
    emission_factors_by_crop: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Aggregate environmental, economic, and commission impact across completed deliveries.

    Only transactions with status='completed' and delivery_confirmed=True are counted.
    Avoided emissions remain null unless verified crop emission factors and
    counterfactual burning evidence are provided.

    Args:
        completed_transactions: List of transaction dicts with actual delivery and settlement fields.
        emission_factors_by_crop: Optional verified crop emission and counterfactual evidence dict.

    Returns:
        Dictionary with delivered tonnes, by_crop breakdown, economic_impact, commission_impact, and coverage.
    """
    return _run_tool(
        "calculate_impact",
        _service_calculate_impact,
        completed_transactions=completed_transactions,
        emission_factors_by_crop=emission_factors_by_crop,
    )


FARMER_TOOLS = [
    estimate_residue,
    predict_burning_risk,
    analyze_quality,
    find_suitable_buyers,
    recommend_dynamic_price,
    calculate_earnings,
    calculate_transaction_commission,
    calculate_impact,
]

OWNER_TOOLS = [
    find_suitable_farmers,
    predict_burning_risk,
    analyze_quality,
    calculate_transaction_commission,
    calculate_impact,
]

ALL_TOOLS = [
    estimate_residue,
    predict_burning_risk,
    analyze_quality,
    find_suitable_buyers,
    find_suitable_farmers,
    recommend_dynamic_price,
    calculate_earnings,
    calculate_transaction_commission,
    calculate_impact,
]

__all__ = [
    "ALL_TOOLS",
    "FARMER_TOOLS",
    "OWNER_TOOLS",
    "analyze_quality",
    "calculate_earnings",
    "calculate_impact",
    "calculate_transaction_commission",
    "estimate_residue",
    "find_suitable_buyers",
    "find_suitable_farmers",
    "predict_burning_risk",
    "recommend_dynamic_price",
]
