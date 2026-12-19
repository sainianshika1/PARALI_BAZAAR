# PARALI_BAZAAR — ML Service Handoff for Member 3

**Audience:** Member 3 (AI agent development and integration)
**Status:** Source-checked service reference, 19 December 2026
**Scope:** The nine existing ML/marketplace functions below in `backend/services/`, plus the standalone local S3 image-storage service. The six ML service modules remain unchanged. The latest source-verified backend is `origin/feature-backend` at `bfffa26f58568b44c22489d310a4a85342036d47`; it integrates matching, earnings/pricing/commission, impact, residue, fire-risk, and multipart image-analysis routes. The six modules `buyer_matcher.py`, `earnings_calculator.py`, `impact_calculator.py`, `quality_analyzer.py`, `residue_estimator.py`, and `risk_predictor.py`, plus the risk model and metadata, `ml/train.py`, `ml/preprocessing.py`, and `requirements-ml.txt`, are byte-identical between the two branches. Commit `bfffa26` itself lacks the local S3 service, backend S3 routes/session tracking, and agent API integration.

This handoff documents callable ML service contracts and integration safeguards for Member 3. Agent code, prompts, tools, coordinator, model selection, credentials, and agent-specific request/response behavior remain Member 3's responsibility. Member 3 reports that all nine ML contracts are sufficient and wrapped as agent tools on `feature/ai-ml-aws`; this report is distinct from the absence of an agent API integration on backend commit `bfffa26`. Live Bedrock execution and full agent API integration remain unverified. This is source verification only; backend API tests and runtime integration have not been executed. See [ML_BACKEND_RESPONSE.md](./ML_BACKEND_RESPONSE.md) for the current integration status and remaining work.

## Integration safeguards

- `estimates.generated_residue_t` is estimated gross dry residue. It is never confirmed saleable inventory. Preserve farmer-confirmed listing quantity independently; do not copy this estimate into available stock.
- Fire risk is a regional satellite-fire advisory, not a prediction that an individual farm or residue pile will ignite or burn.
- OpenCV reports image-pixel measurements and suitability heuristics only. It does not verify crop identity, moisture, contamination, or commercial residue quality.
- Matching results are recommendations only. They do not reserve inventory, create orders, reduce demand, confirm transactions, or mutate listing quantities.
- Dynamic price is advisory. Keep it separate from the farmer's editable asking price and agreed transaction price; do not change the asking price automatically.
- Commission is 2.5% from each party. Calculate using agreed transaction value, then reconcile using actual delivered tonnes and the final agreed INR/tonne price.
- Calculated commission is not collected revenue. Count commission as collected only from verified payment records.
- Environmental estimates require compatible verified emission factors and counterfactual evidence. Missing evidence means unavailable/null emissions with explicit reasons, never invented estimates. Preserve nulls and unavailable reasons in adapters and UI.
- `GET /matches/farmer/{farmer_id}` and `GET /matches/owner/{owner_id}` use farmer/owner profile UUIDs, not listing or purchasing-requirement UUIDs. The verified backend aggregates `match_buyers()` results across a farmer's active listings and `match_farmers()` results across an owner's active purchasing requirements. The existing services remain unchanged: `match_buyers()` takes one listing per call; `match_farmers()` takes one requirement per call; both return Python lists.
- At the API boundary, preserve the specific purchasing-requirement UUID on each result as both `buyer_requirement_id` and its `requirement_id` alias; `owner_id` remains the owner profile UUID. Preserve `listing_id`; the current backend also returns `residue_id` as an alias of that listing UUID. For matching calls, the requirement UUID is passed through the existing service-level `buyer_id`; profile UUIDs are API scope identifiers, not new ML function inputs.
- The confirmed API behavior constrains `top_k` to 1–20 and applies it separately to each listing/requirement service call. Results are appended without profile-wide ranking, deduplication, or a final global `top_k` cap; combined results may exceed `top_k`, and per-call scores are not globally comparable. Valid matching requests with no recommendations return HTTP 200 and `{"items": []}`.
- Buyer quality notes may be displayed but are not used for MVP matching filters or scoring. The dynamic-pricing endpoint takes a target `listing_id`; the backend passes each purchasing-requirement UUID as both `buyer_id` and `buyer_requirement_id`. It scopes market inputs by crop, state, and district and uses remaining supply and demand. Its recommendation is advisory only. With a valid target but no eligible comparable offers/market inputs, the route returns the service's `status: "unavailable"` result; missing/inactive targets or targets with no remaining stock use separate 404/409 route errors.
- Current route behavior distinguishes invalid request input (422), missing profiles (404), unavailable marketplace states (route-specific 409), and valid empty matches (200 with `{"items": []}`). Backend-owned invalid records that raise `TypeError`/`ValueError` in matching, pricing, or impact are logged and mapped to 500 rather than client 422 responses. Prediction routes have explicit 422/413/503 mappings, plus risk-weather 502/504 mappings; service exceptions are not universally translated. Unexpected server-side failures must remain explicit 5xx failures rather than success-shaped fallbacks.
- Source inspection verifies completed-order settlement snapshots use actual delivered tonnes × agreed offer price and 2.5% farmer-side plus 2.5% buyer-side commission. Verified payment ingestion, verification, and persistence are not implemented; calculated commission/snapshots are not collected revenue.
- Actual payment processing and a payment gateway are not implemented. Settlement snapshots and calculated commissions do not mean a payment was initiated, collected, or verified.
- The standalone private S3 service is implemented in this working tree; its exact signatures, input checks, return schemas, exception hierarchy, environment and workflow are in [ML_BACKEND_RESPONSE.md](./ML_BACKEND_RESPONSE.md) §7. Keep the bucket private. Create the listing first; authorize the upload, generate and record the service-issued key for the listing/session, then return the five-minute POST to the frontend. The frontend uploads with the returned fields and backend confirmation validates the previously issued key and S3 metadata before persisting only that opaque key. Metadata checks do not replace image-content validation. The caller must authorize before requesting a five-minute GET. S3-backed analysis retrieves the authorized listing's stored key and passes bytes to `analyze_quality()`; never accept an arbitrary client key. The backend commit `bfffa26` and current routes do not implement this S3 flow.
- Current backend authentication is demo-only and not production-grade. Production S3 upload, retrieval, and analysis are blocked until authentication and listing-ownership authorization are implemented. Member 2 owns backend routes, authorization, upload confirmation, and database persistence. Member 3 owns frontend and agent implementation. I own `s3_service.py`, AWS infrastructure, IAM configuration, combined Docker packaging, and deployment.
- `requirements-agents.txt` already declares `boto3>=1.35.0` for Bedrock; use this shared boto3 dependency for S3 as well. A combined deployment must include both `requirements-agents.txt` and `requirements-ml.txt`; this working tree has no combined requirements manifest or Dockerfile. The packaging defect previously source-verified at backend commit `bfffa26` is that its Dockerfile copied `backend/` but omitted `data/` and `ml/`, leaving required CSVs, model artifacts, and importable model classes out of that image. No combined image has been built or tested; Linux/runtime compatibility remains unverified.
- `predict_fire_risk()` makes a blocking weather request. The current API uses a synchronous endpoint with a 15-second weather timeout; image-processing work is offloaded to a worker thread. Do not call blocking work directly from an `async def` event loop.
- These services do not provide database access, authentication, authorization, order reservation, settlement persistence, or transaction persistence. Coordinate those with Member 2.

### S3 service contract (local helper; backend routes pending)

The local service exposes:

```python
generate_presigned_upload(listing_id: str, content_type: str, file_size_bytes: int) -> Dict[str, Any]
validate_uploaded_image(listing_id: str, object_key: str) -> Dict[str, Any]
generate_presigned_download(listing_id: str, object_key: str) -> Dict[str, Any]
get_image_bytes(listing_id: str, object_key: str) -> bytes
```

- Upload accepts a UUID listing, exact `image/jpeg` or `image/png`, and a non-boolean integer size from 1 through 10 MiB. The service generates `listings/<listing-uuid>/<uuid4>.jpg|.png`; object-key validation rejects malformed, traversal, and cross-listing keys. The five-minute POST policy locks the exact key and MIME type and constrains content length to 1 byte–10 MiB.
- Upload returns `upload_url`, `object_key`, `method`, `fields`, `expires_in`, `expires_at`; metadata validation returns `object_key`, `content_type`, `file_size_bytes`, `etag`; download returns `image_url`, `expires_in`, `expires_at`; byte retrieval returns raw bytes. Expiration values are 300 seconds with UTC ISO-8601 timestamps.
- Exceptions: `S3ServiceError` base; `S3ConfigurationError`, `S3ValidationError`, `S3ObjectNotFoundError`, `S3AccessError`, and `S3UnavailableError` derive from it; `S3ImageTooLargeError` derives from `S3ValidationError`. Suggested mappings: validation 400, too large 413, missing 404, access denied 403, unavailable 503, and configuration/base service errors 500. AWS 403 is access denied, not proof of missing object.
- `validate_uploaded_image()` checks S3 metadata, not content. `get_image_bytes()` limits reads to 10 MiB plus one byte and closes the stream; `quality_analyzer.py` remains responsible for decoding. The caller must authorize before download generation.
- Set `PARALI_S3_BUCKET` and `AWS_REGION`; boto3 uses the standard credential provider chain. `requirements-agents.txt` already declares `boto3>=1.35.0`; include it with `requirements-ml.txt` in the combined deployment. The local environment uses boto3 1.45.5; `pip check` is clean.
- Backend must authorize the session; call `generate_presigned_upload()`, record its exact returned key for the listing/session before revealing the form, confirm only that key, persist only its opaque key, and protect confirmed images against replacement. Presigned POSTs are reusable until expiry; listing-prefix validation alone is not authorization. Keep the bucket private and never persist/share a presigned URL as an object reference.

## Verified runtime

- **Python:** local environment is Python 3.13.9. The backend commit's Docker target is documented as `Python 3.13-slim`; Linux runtime compatibility has not been verified.
- **Exact ML pins** from `requirements-ml.txt`:

  ```text
  numpy==2.5.5
  pandas==3.1.2
  scikit-learn==1.10.0
  joblib==1.6.0
  opencv-python-headless==5.1.0.95
  ```

- **Runtime artifacts:**
  - Residue estimator: `data/crop_yield.csv` and `data/crop_coefficients.csv`.
  - Fire-risk predictor: `ml/risk_model.pkl`, `ml/risk_model_metadata.json`, and importable `ml/train.py` (the saved pickle references model/transformer classes from that module). Prediction does not need the training CSVs and does not train at startup.
  - Image analysis: OpenCV (`cv2`) and NumPy; no saved image model.
  - Matcher, earnings, pricing, commission, and impact: Python standard library, except impact's package-relative imports from `earnings_calculator.py`.
- ML services do not require AWS credentials or service environment variables. Fire-risk inference requires outbound Open-Meteo access but no API key. Live weather availability is not guaranteed.
- The current local S3-focused command `.\venv\Scripts\python.exe -m unittest tests.ml.test_s3_service -v` passed **21 tests** (`Ran 21 tests in 6.759s`, `OK`). The complete command `.\venv\Scripts\python.exe -m unittest discover -s tests -t . -v` passed **96 tests** (`Ran 96 tests in 34.797s`, `OK`): all 75 pre-existing ML tests and 21 new offline S3 tests. The S3 tests use dummy credentials, locally generated presigned policies, mocks, and Stubber; no live AWS requests were made. The `-t .` argument establishes the repository root for `tests.ml` package discovery. OpenCV warning/error log lines emitted by the intentionally corrupted PNG test are expected. Fixtures are synthetic, not marketplace, payment, forecast, or environmental evidence.

## 1. `estimate_residue()`

### Purpose and use

Estimate gross above-ground dry crop residue from historical location yield, crop coefficients, and field area. Use to inform an estimate only, not to assert an amount measured or available for sale.

### Import and exact signature

```python
from backend.services.residue_estimator import estimate_residue

estimate_residue(
    *,
    crop_type: str,
    state: str,
    district: str,
    area_ha: float,
    recoverable_fraction: Optional[float] = None,
    recovery_source: Optional[str] = None,
    reserved_or_committed_t: Optional[float] = None,
) -> Dict[str, Any]
```

### Inputs and validation

| Input | Required | Type / units | Rules |
|---|---:|---|---|
| `crop_type` | Yes | `str` | Must match a coefficient row, case-insensitively. Supported crops: Rice, Wheat, Maize, Barley. `Paddy` is not an alias. |
| `state`, `district` | Yes | `str` | Non-empty; must match usable crop-yield records, case-insensitively. |
| `area_ha` | Yes | `int` or `float` | Finite and greater than zero; boolean values are rejected. Units: hectares. |
| `recoverable_fraction` | No | `int`, `float`, or `None` | Unitless fraction in [0, 1]; requires `recovery_source`. |
| `recovery_source` | No | non-empty `str` or `None` | Invalid unless `recoverable_fraction` is supplied. |
| `reserved_or_committed_t` | No | `int`, `float`, or `None` | Finite, non-negative tonnes; cannot exceed generated residue or, if supplied, recoverable residue. |

Historical yields require calculated, valid tonne/hectare CSV rows. Seasonal records are combined by annual area and production when a Whole Year record is absent; the function uses the median annual yield. Coefficients must have dry-matter mass basis and valid numeric fields.

### Example call

```python
result = estimate_residue(
    crop_type="Rice",
    state="Punjab",
    district="Ludhiana",
    area_ha=1,
)
```

### Example JSON response

Example from the local crop CSVs (a test/demo lookup, not a farmer-confirmed quantity):

```json
{
  "crop": {
    "type": "Rice",
    "state": "Punjab",
    "district": "Ludhiana",
    "region": "Global default"
  },
  "inputs": {
    "area_ha": 1.0,
    "yield_t_per_ha": 4.349241971680901,
    "dry_yield_t_per_ha": 3.8708253547960023
  },
  "estimates": {
    "harvested_product_t": 4.349241971680901,
    "residue_per_hectare_t": 6.1372840870562015,
    "generated_residue_t": 6.1372840870562015,
    "recoverable_residue_t": null,
    "available_for_sale_t": null
  },
  "status": "gross_estimate_only"
}
```

The full response also contains coefficient provenance, assumptions, and recovery details.

### Output interpretation

- `estimates.generated_residue_t` is gross estimated residue in tonnes. It is not measured, recoverable, or saleable stock.
- `recoverable_residue_t` is populated only when a recoverability fraction and source are supplied. `available_for_sale_t` is populated only when both recovery and reserved/committed quantity are supplied.
- Formula: `dry_yield_t_per_ha = historical_yield_t_per_ha * dry_matter_fraction`; `residue_per_hectare_t = dry_yield_t_per_ha * slope + intercept_t_per_ha`; generated residue is area × residue per hectare.
- Output also has `crop`, `inputs`, `coefficient`, `assumptions`, `recovery`, `estimates`, and `status`.

### Failures, runtime, and limitations

- Raises `ValueError` for invalid input, unsupported crop, no valid location yield, invalid/conflicting data, or invalid coefficients.
- Raises `FileNotFoundError` when either required CSV is absent. Pandas is imported lazily (`ImportError` if absent); pandas CSV parser errors can propagate.
- Requires pandas and both `data/` CSV files. Paths resolve relative to the project root, not the current working directory. Reads both CSVs synchronously during the call; no network, model, database, or API dependency.
- Yield mass basis is not documented by the yield dataset and is assumed to require dry-matter conversion. Estimates depend on historical records and coefficients; they do not prove actual production, residue recovery, or farmer sale intent.

## 2. `predict_fire_risk()`

### Purpose and use

Predict a regional satellite-detected active-fire signal from coordinates, date, and Open-Meteo daily weather. Present only as a regional advisory, never as individual-farm ignition or residue-burning confirmation.

### Import and exact signature

```python
from backend.services.risk_predictor import predict_fire_risk

predict_fire_risk(
    latitude: float,
    longitude: float,
    prediction_date: Optional[Union[date, datetime, str]] = None,
) -> Dict[str, Any]
```

### Inputs and validation

| Input | Required | Type / units | Rules |
|---|---:|---|---|
| `latitude` | Yes | finite real number, decimal degrees | Inclusive range -90 to 90; booleans rejected. |
| `longitude` | Yes | finite real number, decimal degrees | Inclusive range -180 to 180; booleans rejected. |
| `prediction_date` | No | `date`, `datetime`, strict ISO date string, or `None` | String must be `YYYY-MM-DD`. Defaults to today's Asia/Kolkata date. Naive datetime uses its date component; aware datetime is converted to Asia/Kolkata first. |

The service fetches daily max/min temperature (°C), precipitation sum (mm), max wind (km/h), and mean relative humidity (%) in Asia/Kolkata. It appends coordinates and month to the saved model's original input feature set; the serialized pipeline performs feature engineering.

### Example call

```python
result = predict_fire_risk(
    30.9,
    75.85,
    "2026-12-18",
)
```

### Example JSON response

Synthetic/mock weather fixture with the actual saved model; not a live forecast:

```json
{
  "status": "success",
  "prediction_date": "2026-12-18",
  "latitude": 30.9,
  "longitude": 75.85,
  "weather_parameters": {
    "temperature_max_c": 27.5,
    "temperature_min_c": 15.0,
    "rainfall_mm": 0.0,
    "wind_speed_max_kmh": 8.0,
    "humidity_mean_pct": 38.0
  },
  "fire_risk_probability": 0.48764695282561676,
  "fire_risk_percentage": 48.76,
  "fire_detected_prediction": 1,
  "risk_level": "Elevated",
  "classification_threshold": 0.45268747679367394,
  "model_name": "Random Forest Classifier",
  "weather_source": "Open-Meteo Forecast API (daily data, automatic model selection, Asia/Kolkata timezone)"
}
```

The full response also contains an advisory message and limitations.

### Output interpretation

- `fire_risk_probability` is the positive-class model probability, 0–1; `fire_risk_percentage` is that probability × 100, rounded to two decimals.
- `fire_detected_prediction` is class 0 or 1 using the artifact's saved threshold. `risk_level` is `Lower` for 0 and `Elevated` for 1; these are prototype advisory labels, not validated severity levels.
- Response also includes the local prediction date, coordinates, weather snapshot/source, model name, threshold, advisory, and limitations.

### Failures, runtime, and limitations

- Invalid coordinates/date raise `ValueError`.
- `RiskPredictionError` is the runtime base. `UnsupportedPredictionDateError` is for unavailable date coverage; `WeatherServiceError` covers upstream/network/timeout/malformed or missing weather; `ModelArtifactError` covers missing/invalid model metadata or model inference; `ModelCompatibilityError` covers incompatible runtime/model state.
- Synchronous blocking `urllib` request, 15-second timeout, no retry. Handle outside the async event loop. Open-Meteo requires outbound network, but no API key or service environment variable. The model is lazy-loaded/cached under a lock; no training occurs at import or request time.
- Requires `ml/risk_model.pkl`, `ml/risk_model_metadata.json`, importable `ml/train.py`, NumPy, pandas, scikit-learn exactly 1.10.0, and joblib. Do not retrain during service startup.
- The model target is regional satellite fire occurrence, not verified crop-residue fires. Historical ERA5 weather can differ from live forecast weather; performance on held-out geography is weaker. No satellite detection does not prove no fire. Never substitute stale/fabricated weather or prediction on failure.

## 3. `analyze_quality()`

### Purpose and use

Calculate visual pixel measurements and provisional image-suitability warnings for an uploaded JPEG/PNG. It does not classify the crop or residue quality.

### Import and exact signature

```python
from backend.services.quality_analyzer import analyze_quality

analyze_quality(image_bytes: bytes) -> Dict[str, Any]
```

### Inputs and validation

| Input | Required | Type / units | Rules |
|---|---:|---|---|
| `image_bytes` | Yes | non-empty `bytes` | JPEG or PNG only; at most 10 MiB; valid, decodable 8-bit image; both dimensions at least 64 px; no more than 20,000,000 pixels. Transparent PNG is rejected unless every alpha value is opaque. |

Images are proportionally resized so the longest processed side is at most 1,024 px. If resizing leaves a side below 64 px, analysis is rejected. Backend must enforce upload limits before reading excessively large multipart content into memory.

### Example call

```python
with open("sample.png", "rb") as image_file:
    result = analyze_quality(image_file.read())
```

### Example JSON response

Example from a locally generated synthetic PNG, not agricultural evidence:

```json
{
  "status": "visual_metrics_only",
  "image": {
    "format": "png",
    "width_px": 128,
    "height_px": 128,
    "processed_width_px": 128,
    "processed_height_px": 128,
    "resized": false,
    "metrics_calculated_on": "decoded uploaded image after safe resizing"
  },
  "focus_analysis": {
    "laplacian_variance": 0.594,
    "possibly_blurry": true
  },
  "exposure_analysis": {
    "mean_brightness_0_255": 63.5,
    "dark_region_percentage": 39.062,
    "clipped_highlight_percentage": 0.0,
    "status": "within_provisional_range"
  },
  "image_suitability": {
    "status": "review_recommended",
    "warnings": [
      "The image may be blurry or lack fine detail; the Laplacian score is below the provisional cutoff.",
      "A large share of pixels are dark; visual detail may be obscured."
    ]
  }
}
```

The complete result also includes HSV color histograms, observations, heuristic thresholds, and limitations.

### Output interpretation

- `status` is `visual_metrics_only`; suitability is `review_recommended` or `no_heuristic_warning`.
- `focus_analysis`, `exposure_analysis`, and `color_analysis` contain measurements of decoded pixels. Hue is OpenCV HSV hue 0–179; hue histogram percentages are relative to pixels with saturation ≥32. Saturation/value bins are `[0–63, 64–127, 128–191, 192–255]`.
- Thresholds such as Laplacian variance <100, dark value <50, underexposed mean <60, overexposed mean >220, and dark area >30% are provisional suitability heuristics, not agricultural standards.

### Failures, runtime, and limitations

- `InvalidImageError` (`ValueError`) for empty/non-byte, oversized, unsupported, corrupt, invalid-dimension, non-8-bit, transparent, or unsupported-channel images.
- `ImageAnalysisError` (`RuntimeError`) for missing OpenCV/NumPy or processing failure. Errors are raised, not returned as success-shaped JSON.
- Requires NumPy and `opencv-python-headless` (`cv2`). Synchronous decode/CPU work; no model, database, external service, or environment configuration. The local S3 service can provide image bytes, but authorized route/session integration remains pending; see `ML_BACKEND_RESPONSE.md` §7.
- Lighting, camera, white balance, background, and viewpoint affect pixel values. The function does not verify crop identity, moisture, mould, contamination, chemical composition, or commercial grade.

## 4. `match_buyers()`

### Purpose and use

Rank eligible purchasing requirements for one farmer listing. Use for recommendation only; it does not reserve stock, create orders, decrease buyer demand, or confirm a transaction.

### Import and exact signature

```python
from backend.services.buyer_matcher import match_buyers

match_buyers(
    farmer_listing: Dict[str, Any],
    buyers: Sequence[Dict[str, Any]],
    top_k: int = 5,
) -> List[Dict[str, Any]]
```

### Inputs and validation

Required `farmer_listing` fields:

| Field | Type / units | Rules |
|---|---|---|
| `listing_id` | non-empty `str` or `int` | Boolean rejected. |
| `crop_type` | `str` | Rice, Wheat, Maize, or Barley, case-insensitive. |
| `available_quantity_t` | finite `int`/`float`, tonnes | >0; must be farmer-confirmed saleable quantity. |
| `latitude`, `longitude` | finite `int`/`float`, decimal degrees | Latitude -90..90; longitude -180..180. |
| `clearance_deadline` | `date` or strict `YYYY-MM-DD` | Date-only; datetime objects rejected. |

Every `buyers` record requires:

| Field | Type / units | Rules |
|---|---|---|
| `buyer_id` | non-empty `str` or `int` | Sole buyer identifier in this service; returned unchanged. |
| `factory_name` | non-empty `str` | Usually joined from owner profile. |
| `accepted_crop_types` | non-empty `list`/`tuple` of strings | Each supported crop name. |
| `required_quantity_t` | finite `int`/`float`, tonnes | >0; pass remaining demand. Service does not reduce it. |
| `latitude`, `longitude` | finite `int`/`float`, decimal degrees | Same coordinate bounds as listing. |
| `offered_price_per_tonne` | finite `int`/`float`, INR/t | ≥0. |
| `collection_date` | `date` or strict `YYYY-MM-DD` | Past dates in Asia/Kolkata are ineligible. |
| `is_active` | `bool` | Actual boolean required. |

`top_k` is a non-negative integer, default 5. Booleans are not accepted as numeric IDs/quantities/coordinates. Convert UUIDs to `str`/`int` IDs and `Decimal` inputs to finite `int`/`float`. Both listing and buyer coordinates are needed for distance scoring.

### Example call

```python
results = match_buyers(farmer_listing, buyer_requirements, top_k=5)
```

### Example JSON response

Synthetic listing and buyer requirement; excerpt shows one result from the returned Python list:

```json
[
  {
    "listing_id": "demo-listing-1",
    "buyer_id": "demo-buyer-A",
    "factory_name": "Synthetic Mill A",
    "distance_km": 1.465,
    "matched_quantity_t": 5.0,
    "offered_price_per_tonne_inr": 1200.0,
    "estimated_gross_earnings_inr": 6000.0,
    "compatibility_scores": {
      "distance": 1.0,
      "quantity": 0.5,
      "offered_price": 1.0
    },
    "overall_match_score": 85.0,
    "collection_date": "2026-12-18",
    "matching_reasons": [
      "Accepts the listed crop (Rice).",
      "Can collect on 2026-12-18, by the 2026-12-28 clearance deadline.",
      "Can take 5.000 t, which would partially fulfil the farmer's listing.",
      "Straight-line distance is 1.465 km.",
      "Offered price is INR 1200.00 per tonne."
    ]
  }
]
```

### Output interpretation

The function returns a Python `list`, possibly empty. Each item contains `listing_id`, `buyer_id`, `factory_name`, `distance_km`, `matched_quantity_t`, `offered_price_per_tonne_inr`, `estimated_gross_earnings_inr`, `compatibility_scores` (`distance`, `quantity`, `offered_price`), `overall_match_score`, `collection_date`, and `matching_reasons`.

Distance is Haversine straight-line distance (Earth radius 6371.0088 km), not road distance. Eligibility requires an active buyer accepting the crop with collection date today or later and no later than the inclusive clearance deadline. Quantity is `min(listing quantity, buyer demand)`. Compatibility is relative to the eligible buyer set; overall defaults are 40% distance, 30% quantity, 30% offered price. Ties are deterministic. `match_buyers()` does not deduplicate buyer records.

The source-verified API endpoint `GET /matches/farmer/{farmer_id}` is scoped by the farmer profile UUID and aggregates results across that profile's active listings. Each `match_buyers()` call still receives one listing and returns a Python list; the API wraps the combined results as `{"items": [...]}`. For each service result, the backend passes the purchasing-requirement UUID through the existing `buyer_id` input and exposes that same UUID as both `buyer_requirement_id` and `requirement_id`; the associated `owner_id` is the owner profile UUID. The API preserves `listing_id` and also returns `residue_id` as an alias of that listing UUID. These are API adapter fields, not changes to the service output schema or signature. Multiple requirements belonging to one owner remain distinct.

The ML service `top_k` parameter remains unchanged. The confirmed backend behavior constrains API `top_k` to 1–20 and applies it to each listing call separately. It appends each returned list without profile-wide ranking, deduplication, or a final global cap, so combined results can exceed `top_k`. Scores are set-relative, so do not treat scores from separate listings as globally comparable. An empty aggregate returns HTTP 200 with `{"items": []}`.

### Failures, runtime, and limitations

- `TypeError` for wrong containers/types; `ValueError` for missing fields, invalid IDs/crop/quantities/coordinates/dates, malformed records, invalid weights, or non-finite calculation.
- All buyer rows are validated before eligibility filtering; one malformed row fails the call rather than being skipped.
- Python standard library only; synchronous lightweight CPU work. No model, dataset, network, database, or environment variables.
- Scores are heuristic and set-relative. Gross earnings exclude transport, handling, taxes, and other costs. No maximum distance cutoff exists; distance is not logistics cost.

## 5. `match_farmers()`

### Purpose and use

Rank eligible farmer listings for a single purchasing requirement. Each listing is scored independently. This is a recommendation, not an inventory reservation or order.

### Import and exact signature

```python
from backend.services.buyer_matcher import match_farmers

match_farmers(
    buyer_requirement: Dict[str, Any],
    farmer_listings: Sequence[Dict[str, Any]],
    top_k: int = 5,
) -> List[Dict[str, Any]]
```

### Inputs and validation

`buyer_requirement` requires:

| Field | Type / units | Rules |
|---|---|---|
| `buyer_id` | non-empty `str` or `int` | For the confirmed owner-match adapter, backend passes the purchasing-requirement UUID here. |
| `accepted_crop_types` | non-empty `list`/`tuple` of strings | Rice, Wheat, Maize, and/or Barley. |
| `required_quantity_t` | finite `int`/`float`, tonnes | >0. |
| `latitude`, `longitude` | finite `int`/`float`, decimal degrees | Latitude -90..90; longitude -180..180. |
| `offered_price_per_tonne` | finite `int`/`float`, INR/t | ≥0; comparison reference, not a hard budget. |
| `collection_date` | `date` or strict `YYYY-MM-DD` | Past dates in Asia/Kolkata are ineligible. |
| `is_active` | `bool` | Actual boolean required. |

Every `farmer_listings` record requires `listing_id`, `farmer_id` (non-empty `str`/`int` IDs), `crop_type`, `available_quantity_t` (finite, non-negative tonnes; zero is ineligible), coordinates, `clearance_deadline` (`date` or strict ISO date), `is_active` (`bool`), and `asking_price_per_tonne` (finite non-negative INR/t). Both coordinates are required for distance scoring. `top_k` is a non-negative integer, default 5.

### Example call

```python
results = match_farmers(buyer_requirement, eligible_farmer_listings, top_k=5)
```

### Example JSON response

Synthetic purchasing requirement and listings; this is one service result (no API adapter-added identifiers):

```json
[
  {
    "buyer_id": "synthetic-buyer-01",
    "listing_id": "synthetic-listing-01",
    "farmer_id": "synthetic-farmer-01",
    "crop_type": "Rice",
    "distance_km": 1.465,
    "matched_quantity_t": 8.0,
    "demand_fulfillment_percentage": 80.0,
    "asking_price_per_tonne_inr": 2500.0,
    "estimated_purchase_value_inr": 20000.0,
    "compatibility_scores": {
      "distance": 1.0,
      "quantity": 0.8,
      "asking_price": 0.0
    },
    "overall_match_score": 64.0,
    "clearance_deadline": "2026-12-25",
    "collection_date": "2026-12-20",
    "matching_reasons": [
      "Buyer accepts the listed crop (Rice).",
      "The 2026-12-25 clearance deadline is on or after the 2026-12-20 collection date.",
      "Can supply 8.000 t, fulfilling 80.00% of the buyer's demand.",
      "Straight-line distance is 1.465 km.",
      "Asking price is INR 2500.00/t; the buyer offer reference is INR 2600.00/t.",
      "Asking price is at or below the buyer's offer reference.",
      "Estimated purchase value excludes commission and transportation expenses; the asking price is not an agreed price.",
      "This listing is assessed independently; recommendations do not reserve inventory or guarantee combined fulfillment."
    ],
    "price_compatibility": {
      "buyer_offer_per_tonne_inr": 2600.0,
      "asking_price_exceeds_offer": false,
      "difference_per_tonne_inr": -100.0
    }
  }
]
```

### Output interpretation

The service returns a Python `list`, possibly empty. Each item has `buyer_id`, `listing_id`, `farmer_id`, `crop_type`, `distance_km`, `matched_quantity_t`, `demand_fulfillment_percentage`, `asking_price_per_tonne_inr`, `estimated_purchase_value_inr`, `compatibility_scores`, `overall_match_score`, `clearance_deadline`, `collection_date`, `matching_reasons`, and `price_compatibility`.

The source-verified API endpoint `GET /matches/owner/{owner_id}` is scoped by the owner profile UUID and aggregates results across that profile's active purchasing requirements. The backend calls `match_farmers()` once per requirement, passing that requirement UUID through the existing service-level `buyer_id`; the service signature and output remain unchanged. The API preserves this UUID as both `buyer_requirement_id` and `requirement_id`, while `owner_id` remains the owner profile UUID; it preserves `listing_id` and returns `residue_id` as its alias. Each service result ranks listings for one requirement only. API `top_k` is 1–20 per requirement call; returned lists are appended without global ranking, deduplication, or a final global cap. Buyer quality notes may be displayed but are not used for MVP matching filters or scoring.

Eligibility requires an active buyer, valid future/today collection date, active listing, positive supply, accepted crop, and a clearance deadline on/after both today and collection date. Distance and asking-price scores are normalized over eligible listings; quantity fulfillment is `min(demand, supply) / demand`. Weights default to 40% distance, 30% quantity, and 30% asking price. A listing above the buyer offer remains eligible and is flagged. Duplicate identical listing IDs are counted once; conflicting duplicates fail.

### Failures, runtime, and limitations

- `TypeError` for wrong containers/types; `ValueError` for invalid fields/values, malformed records, invalid top_k, or conflicting duplicate listing IDs.
- Records are validated before eligibility filtering. No eligible listings or inactive/expired buyer returns `[]`.
- Python standard library only; synchronous lightweight CPU work. No model, dataset, network, database, or environment variables.
- No stock reservation or guarantee of combined fulfillment. Purchase value excludes commission and transport; asking price is not an agreed transaction price. Match scores are heuristic, not absolute suitability.

## 6. `recommend_dynamic_price()`

### Purpose and use

Suggest a local-market residue price from a target listing and backend-supplied demand/supply snapshot. Use only as advisory input; never automatically overwrite asking price or treat the result as an accepted/agreed price.

### Import and exact signature

```python
from backend.services.earnings_calculator import recommend_dynamic_price

recommend_dynamic_price(
    farmer_listing: Dict[str, Any],
    buyers: Sequence[Dict[str, Any]],
    farmer_listings: Sequence[Dict[str, Any]],
    calculation_date: Optional[Union[date, datetime, str]] = None,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]
```

### Inputs and validation

- Target `farmer_listing` requires `listing_id`, `crop_type`, `available_quantity_t` (farmer-confirmed remaining tonnes, non-negative), `clearance_deadline`, `harvest_date`, `storage_condition`, and boolean `is_active`.
- Each buyer requires `buyer_id`, `accepted_crop_types`, `required_quantity_t` (remaining demand, non-negative tonnes), `offered_price_per_tonne` (non-negative INR/t), `collection_date`, and boolean `is_active`. `buyer_requirement_id` is optional but must appear on every buyer row or none. Optional `expires_on` can mark an offer expired.
- Each supply listing requires `listing_id`, `crop_type`, `available_quantity_t`, `clearance_deadline`, and `is_active`.
- Dates accept `date`, `datetime` (aware values converted to Asia/Kolkata; naive values use their date), or strict `YYYY-MM-DD`. Target harvest cannot be in the future or later than its clearance deadline.
- Buyer and supply records must be scoped by backend to the same local marketplace and relevant period. The service does not access a database, infer geography, or check record freshness.
- IDs are non-empty strings/integers (booleans rejected); crop and storage values are strings; numeric fields must be finite real numbers (booleans rejected); `is_active` must be a boolean; sequences must be lists/tuples of dictionaries. Supported storage labels are `Dry and covered`, `Partially covered`, and `Open field`.
- Optional `config` overrides are `storage_ageing_factors`, `demand_ratio_thresholds`, `demand_adjustments`, `age_thresholds_days`, `age_depreciation_rates`, `urgency_thresholds_days`, and `urgency_discounts`; values are checked for length, finiteness, ordering, and permitted ranges. `calculation_date=None` defaults to today in Asia/Kolkata.

### Example call

```python
result = recommend_dynamic_price(
    farmer_listing=target_listing,
    buyers=local_buyer_requirements,
    farmer_listings=local_supply_snapshot,
    calculation_date="2030-01-01",
)
```

### Example JSON response

Synthetic test-market records; not observed market prices:

```json
{
  "status": "available",
  "crop_type": "Rice",
  "calculation_date": "2030-01-01",
  "reference_price_per_tonne_inr": 2550.0,
  "total_demand_t": 14.0,
  "total_supply_t": 15.0,
  "demand_supply_ratio": 0.9333,
  "market_condition": "Balanced",
  "residue_age_days": 8,
  "effective_age_days": 4.0,
  "storage_condition": "Dry and covered",
  "storage_ageing_factor": 0.5,
  "days_until_clearance": 7,
  "demand_adjustment_percentage": 0.0,
  "age_storage_depreciation_percentage": 0.0,
  "urgency_discount_percentage": 5.0,
  "recommended_price_per_tonne_inr": 2422.5,
  "farmer_available_quantity_t": 8.0,
  "potential_gross_earnings_inr": 19380.0,
  "eligible_buyer_count": 2,
  "eligible_listing_count": 2,
  "unavailable_reason": null,
  "currency": "INR"
}
```

### Output interpretation

The complete output also includes `pricing_explanation` and `limitations`. Important fields are `reference_price_per_tonne_inr` (median eligible supplied offer), demand/supply totals and ratio, adjustment percentages, `recommended_price_per_tonne_inr`, eligibility counts, and `unavailable_reason`. Unavailable prices/ratios remain `null`; preserve the reason.

Default demand adjustments by demand/supply ratio are: `<0.5`: -15%; `0.5–<0.8`: -10%; `0.8–1.2`: 0%; `>1.2–2.0`: +10%; `>2.0`: +20%. Price formula:

```text
median eligible offer
* (1 + demand adjustment)
* (1 - age/storage depreciation)
* (1 - urgency discount)
```

Storage ageing factors default to dry/covered 0.5, partially covered 1.0, open field 1.5. Effective age depreciation defaults to 0/5/10/15/20% at effective-age bands ≤7/≤15/≤30/≤60/>60 days. Clearance urgency defaults to 10% at ≤3 days, 5% at 4–7 days, 0% after 7 days.

Requirement-level deduplication: if `buyer_requirement_id` is supplied it must be present for every buyer row; identical requirement IDs count once and conflicting duplicates fail. If absent on all rows, records deduplicate by `buyer_id`; mixed presence fails. Multiple requirements belonging to one owner need distinct `buyer_requirement_id` values to remain distinct. The source-verified backend passes each purchasing-requirement UUID as both `buyer_id` and `buyer_requirement_id`; do not substitute the shared owner profile UUID. The endpoint uses the target `listing_id` and supplies buyer/supply records scoped to crop, state, and district with remaining demand/supply.

### Failures, runtime, and limitations

- `TypeError`/`ValueError` for wrong containers, missing/invalid inputs, unsupported crops/storage, invalid dates/config, conflicting IDs, mixed requirement-ID presence, or non-finite calculations.
- Python standard library only; synchronous local calculation. No external market API, model, dataset, database, or environment variables.
- No eligible offers, inactive/expired target, or no remaining supply returns `status="unavailable"`, null recommendation and explicit reason. It never invents prices.
- Demand/supply scope and freshness are only as good as backend inputs. Multi-crop requirements count as potentially compatible demand. Storage/age/demand/urgency values are configurable prototype heuristics, not measured shelf life or quality standards. Potential gross earnings exclude costs.

## 7. `calculate_earnings()`

### Purpose and use

Calculate estimated gross and net earnings from a supplied quantity, unit price, and expense values. Use for estimates; omission of expenses means assumed zero, not verified actual expenses.

### Import and exact signature

```python
from backend.services.earnings_calculator import calculate_earnings

calculate_earnings(
    quantity_t: float,
    price_per_tonne_inr: float,
    transportation_cost_inr: float = 0.0,
    handling_cost_inr: float = 0.0,
    other_expenses_inr: float = 0.0,
) -> Dict[str, Any]
```

### Inputs and validation

`quantity_t` must be finite and >0 tonnes. Price and each INR expense must be finite and non-negative. Boolean, string, NaN and infinity values are rejected with `ValueError`.

### Example call

```python
result = calculate_earnings(
    quantity_t=10,
    price_per_tonne_inr=2500,
    transportation_cost_inr=100,
    handling_cost_inr=50,
    other_expenses_inr=25,
)
```

### Example JSON response

Synthetic calculation; not a transaction:

```json
{
  "quantity_t": 10.0,
  "price_per_tonne_inr": 2500.0,
  "estimated_gross_earnings_inr": 25000.0,
  "transportation_cost_inr": 100.0,
  "handling_cost_inr": 50.0,
  "other_expenses_inr": 25.0,
  "estimated_total_expenses_inr": 175.0,
  "estimated_net_earnings_inr": 24825.0,
  "currency": "INR"
}
```

### Output interpretation

`estimated_gross_earnings_inr = quantity_t * price_per_tonne_inr`; `estimated_total_expenses_inr` is the sum of the three expenses; `estimated_net_earnings_inr = gross - expenses` and can be negative. Monetary fields are rounded to two decimals. All values are estimates until backed by verified transaction records.

### Failures, runtime, and limitations

- Invalid numbers or ranges raise `ValueError`; no error object is returned.
- Python standard library only; synchronous arithmetic with no model, data, network, database, or environment dependency.
- This calculation does not determine an agreed price, verify actual costs, or include commissions unless caller includes them in an expense value.

## 8. `calculate_transaction_commission()`

### Purpose and use

Calculate both parties' commissions and reconciled proceeds/payables using an agreed quantity and INR/tonne price. Commission rates default to 2.5% on each side; persist the transaction-specific rates and amounts. Final settlement must use actual delivered quantity and final agreed price.

### Import and exact signature

```python
from backend.services.earnings_calculator import calculate_transaction_commission

calculate_transaction_commission(
    quantity_t: float,
    agreed_price_per_tonne_inr: float,
    farmer_commission_rate_pct: float = 2.5,
    buyer_commission_rate_pct: float = 2.5,
) -> Dict[str, Any]
```

### Inputs and validation

`quantity_t` must be finite and >0 tonnes; agreed price and both rates finite and non-negative; rates are limited to 0–100 inclusive. Boolean and non-finite inputs are rejected.

### Example call

```python
result = calculate_transaction_commission(
    quantity_t=10,
    agreed_price_per_tonne_inr=2500,
    farmer_commission_rate_pct=2.5,
    buyer_commission_rate_pct=2.5,
)
```

### Example JSON response

Synthetic arithmetic example; no payment is implied:

```json
{
  "quantity_t": 10.0,
  "agreed_price_per_tonne_inr": 2500.0,
  "gross_transaction_value_inr": 25000.0,
  "farmer_commission_rate_pct": 2.5,
  "buyer_commission_rate_pct": 2.5,
  "farmer_commission_inr": 625.0,
  "buyer_commission_inr": 625.0,
  "farmer_proceeds_before_other_expenses_inr": 24375.0,
  "buyer_total_payable_inr": 25625.0,
  "total_platform_commission_inr": 1250.0,
  "currency": "INR"
}
```

### Output interpretation

Gross transaction value is `quantity_t * agreed_price_per_tonne_inr`, rounded to cents first. Each side's amount is `gross * rate / 100`, rounded to two decimals. Farmer proceeds are gross less farmer commission; total platform commission is both commissions; buyer payable is set to farmer proceeds plus total platform commission to preserve reconciliation.

### Failures, runtime, and limitations

- Invalid quantity, price, rates, boolean/non-finite values, or rates outside 0–100 raise `ValueError`.
- Python standard library only; synchronous arithmetic, no external artifacts, model, network, database, or environment variable.
- A calculated commission is not evidence that either party paid. Payment records must be persisted separately and verified before collection is reported. Use actual delivered quantity for final settlement; reconcile against original agreed quantity.

## 9. `calculate_impact()`

### Purpose and use

Aggregate completed, delivery-confirmed transaction quantities, economic values, commission and evidenced environmental estimates. Call with verified backend records; the service does not query a database or independently verify evidence provenance.

### Import and exact signature

```python
from backend.services.impact_calculator import calculate_impact

calculate_impact(
    completed_transactions: Sequence[Dict[str, Any]],
    emission_factors_by_crop: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]
```

### Inputs and validation

Each transaction requires `transaction_id` (non-empty `str`/`int`, booleans rejected), `status` (`completed`, `pending`, `cancelled`, or `rejected`), supported `crop_type`, and actual boolean `delivery_confirmed`. Only `status=="completed"` and `delivery confirmation is True` count. Counted rows also require `completed_at` (`datetime` or ISO-8601 timestamp string containing a time) and finite, non-negative `actual_quantity_delivered_t` in tonnes. Listed/matched/requested/estimated quantity is not substituted.

Optional economic inputs include `actual_price_per_tonne_inr` (or `agreed_price_per_tonne_inr`, finite non-negative INR/t), recorded `actual_expenses_inr` (finite non-negative INR) or all three finite non-negative INR actual expense components, historical `farmer_commission_rate_pct` and `buyer_commission_rate_pct` (finite 0–100%), recorded `farmer_commission_inr` and `buyer_commission_inr` (finite non-negative INR), optional `total_platform_commission_inr` (finite non-negative INR), and `farmer_commission_included_in_actual_expenses` (boolean). Actual and agreed prices must reconcile if both supplied; expense totals must reconcile if aggregate and itemized values are provided. No historical commission rates are inferred from defaults.

Optional `commission_payment_records` are a list/tuple of dictionaries requiring a unique non-empty string/integer `payment_id`, `commission_side` (`farmer`/`buyer`), finite non-negative `amount_inr`, status (`collected`, `paid`, `completed`, `pending`, `failed`, or `cancelled`), and boolean `verified`. Only verified records in `collected`, `paid`, or `completed` status count toward collection. Missing payment records on any counted transaction or any unverified record makes the complete collected-revenue total unavailable.

`emission_factors_by_crop` is optional and maps crop strings to factor dictionaries. Each factor requires a finite non-negative `emission_factor_kg_co2e_per_t` (or `emission_factor_kg_co2e_per_tonne`; if both are provided, they must agree), `verified: true`, non-empty `source`, `version`, `geography`, `mass_basis`, and `applicable_conditions`, plus an evidenced `counterfactual_burning_fraction` in [0,1] with non-empty `counterfactual_source` and `counterfactual_evidence`. Each positive delivered crop transaction must include `delivered_mass_basis` matching the factor's mass basis. The service checks structure and matching basis but cannot establish whether the supplied evidence is true.

### Example call

Synthetic completed delivery with no emission evidence:

```python
result = calculate_impact(
    [{
        "transaction_id": "synthetic-tx-1",
        "status": "completed",
        "crop_type": "Rice",
        "delivery_confirmed": True,
        "completed_at": "2030-01-15T10:00:00+05:30",
        "actual_quantity_delivered_t": 2.0,
    }]
)
```

### Example JSON response

Illustrative excerpt from a synthetic delivery with no price, expenses, commission/payment records, or emissions evidence:

```json
{
  "completed_transaction_count": 1,
  "actual_residue_delivered_t": 2.0,
  "actual_residue_diverted_t": null,
  "estimated_residue_otherwise_burned_t": null,
  "estimated_avoided_emissions_kg_co2e": null,
  "emissions_scope": "estimated_avoided_open_burning_only",
  "emissions_unavailable_reasons": [
    "No emission factor was supplied for Rice."
  ],
  "economic_impact": {
    "actual_gross_earnings_inr": null,
    "known_actual_gross_earnings_subtotal_inr": null,
    "actual_net_earnings_inr": null,
    "gross_earnings_complete": false,
    "net_earnings_complete": false
  },
  "commission_impact": {
    "total_farmer_commission_inr": null,
    "total_buyer_commission_inr": null,
    "total_platform_commission_inr": null,
    "actual_collected_platform_commission_revenue_inr": null
  }
}
```

### Output interpretation

- `actual_residue_delivered_t` uses counted actual delivered quantities. `actual_residue_diverted_t` remains null: delivery alone does not establish that material would otherwise have been burned.
- `economic_impact.actual_gross_earnings_inr` is complete only with prices for every counted delivery. `actual_net_earnings_inr` is gross earnings minus recorded actual expenses; those expenses may already include farmer commission. A separate commission-adjusted farmer-net field is reported only when expense composition, commission records/rates, and the inclusion boolean are complete. If commission is already in actual expenses, it is not deducted again; if excluded, it is deducted once.
- Commission output distinguishes calculated, recorded, and actually collected amounts. Missing historical rates/records make totals unavailable; verified payment records are required for actual collection. Identical duplicate payment IDs count once; conflicting IDs fail.
- Avoided emissions are computed only when all positive-delivery crops have compatible evidence: `quantity * counterfactual_burning_fraction * emission_factor_kg_co2e_per_t`. Missing evidence, mass mismatch, or incomplete crop coverage yields null estimates and explicit reasons. Do not infer avoided burning from delivery alone. Emissions are not net lifecycle emissions.
- Full response also includes `by_crop`, data coverage, commission/payment coverage, reasons, source metadata, and limitations. Preserve nulls and those reasons in API/agent-facing adapters.

### Failures, runtime, and limitations

- `TypeError`/`ValueError` for malformed container/records, unsupported status/crop, invalid values/timestamps, conflicting duplicate transaction/payment IDs, or reconciliation failures.
- Python standard library plus relative imports of `calculate_earnings()` and `calculate_transaction_commission()` from `earnings_calculator.py`. Synchronous local calculation; no database, network, model, or external dataset.
- Economic inputs are trusted caller-supplied values after structural/arithmetic validation; backend must select verified completed-transaction and settlement records. Only payment rows have an explicit `verified` field checked by the service.
- Do not fabricate emission factors, mass basis, counterfactual fractions, payments, or actual transaction values. Coordinate persistence and retrieval with Member 2.

## Shared integration boundary and ownership

- Service modules return JSON-safe dictionaries/lists or raise Python exceptions; they do not implement FastAPI routes or HTTP error envelopes. Do not turn failures into success-shaped placeholders.
- No function in this document implements database access, authentication, authorization, order creation, inventory locking, or settlement/payment persistence. Member 2 owns route/database integration and must coordinate those concerns with Member 3 before connecting agents.
- `GET /matches/farmer/{farmer_id}` and `GET /matches/owner/{owner_id}` are source-verified profile-scoped routes. The backend aggregates unchanged per-listing/per-requirement service calls and returns `{"items": [...]}`. API results preserve the purchasing-requirement UUID as `buyer_requirement_id` and `requirement_id`, keep `owner_id` as the owner profile UUID, and expose `residue_id` as an alias of `listing_id`.
- The ML functions do not receive the profile route UUIDs. `match_buyers()` receives one listing at a time; `match_farmers()` receives one requirement at a time and uses its existing `buyer_id` field for that requirement UUID. Dynamic pricing uses the target listing UUID and passes each requirement UUID as both `buyer_id` and `buyer_requirement_id`. API `top_k` is 1–20 per service call; current results are appended without global ranking, deduplication, or a final global cap. Any desired profile-wide behavior is a product decision.
- A valid profile match query with no eligible recommendations returns HTTP 200 and `{"items": []}`. Invalid input is a 422, missing profile is a 404, and unavailable marketplace states use route-specific 409 responses. The service functions still raise Python exceptions; the routes do not provide a universal exception-to-HTTP translation.
- Buyer quality notes are display-only for MVP; matching does not use them for filtering or scoring.
- The standalone private S3 service is implemented in this working tree, with exact signatures and schemas listed above and in `ML_BACKEND_RESPONSE.md` §7. Create the listing; authorize an upload session; call `generate_presigned_upload()`, record its exact returned key, then expose the POST; have the frontend upload and then confirm that exact key against the listing/session; validate metadata before persisting only the opaque key. Metadata validation does not replace content validation. Authorized five-minute GET URLs support display. Analysis loads the authorized listing's stored key and calls `get_image_bytes()` then `analyze_quality()`; never accept an arbitrary client key. The backend routes do not implement this flow.
- Production S3 upload, retrieval, and analysis are blocked until authentication and listing-ownership authorization are implemented. The current backend authentication is demo-only and not production-grade. Member 2 owns backend routes, authorization, upload confirmation, and database persistence. Member 3 owns frontend and agent implementation. I own `s3_service.py`, AWS infrastructure, IAM configuration, combined Docker packaging, and deployment.
- `origin/feature-backend` is source-verified at `bfffa26f58568b44c22489d310a4a85342036d47`. It implements `POST /predict/residue`, `POST /predict/risk`, and `POST /quality/analyze` with multipart field `file`; upload reads are bounded and oversized images return 413. Risk uses a synchronous endpoint with a 15-second weather timeout; image analysis is offloaded to a worker thread. Prediction API tests number 11, were not executed for this verification, and lack weather-failure HTTP 502 coverage. Backend S3 and agent API integrations are absent from this commit.
- The backend commit's Docker packaging defect is that its image copied `backend/` but not `data/` or `ml/`, omitting required datasets, model artifacts, and importable model classes. The current working tree has no combined requirements manifest or Dockerfile. Include `requirements-ml.txt` and `requirements-agents.txt` in combined deployment; no combined Docker image was built or tested, and Linux/runtime compatibility remains unverified.
- Member 3 reports all nine ML contracts are sufficient and wrapped as agent tools on `feature/ai-ml-aws`. This reported agent implementation is distinct from the absence of an agent API integration in `bfffa26`; live Bedrock execution and full agent API integration remain unverified. Preserve advisory-only safeguards for fire risk, matching, pricing, and image metrics.
- Do not treat this handoff as evidence of live weather availability, Linux/Docker compatibility, AWS readiness, or full frontend/backend/agent integration.
