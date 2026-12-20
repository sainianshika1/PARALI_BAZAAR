# PARALI_BAZAAR — FINAL AI/ML AND MARKETPLACE BACKEND HANDOFF

**Audience:** Member 2 (FastAPI/PostgreSQL)
**Status:** Source-checked integration handoff, updated 19 December 2026
**Scope:** Six implemented Python service modules, offline training code, current ML requirements, and saved model artifacts on the ML branch, plus the local S3 service and its tests. Read-only inspection verified that `origin/feature-backend` points to commit `bfffa26f58568b44c22489d310a4a85342036d47`. The six modules `buyer_matcher.py`, `earnings_calculator.py`, `impact_calculator.py`, `quality_analyzer.py`, `residue_estimator.py`, and `risk_predictor.py`, plus `ml/risk_model.pkl`, `ml/risk_model_metadata.json`, `ml/train.py`, `ml/preprocessing.py`, and `requirements-ml.txt`, are byte-identical between the ML branch and this backend commit. That backend commit adds residue-estimation, fire-risk, and multipart image-analysis routes; it does not contain the S3 service or S3/agent API integration. The working tree now contains a standalone S3 service, but no backend route, upload-session tracking, database integration, or live AWS integration. The Docker packaging defect previously source-verified at `bfffa26` remains: the image omits `data/` and `ml/` runtime assets. Database behavior, live AWS, Bedrock, Docker build, and deployment remain unverified. Ancillary ML-branch training assets, including `ml/collect_weather.py`, `ml/prepare_fire_dataset.py`, `ml/risk_model_evaluation.csv`, and training data, are not all present in the backend commit.

The function contracts below reflect the current source, not proposed service implementations. Examples identify synthetic/test data where applicable. The complete local suite, including S3 tests, was run on 19 December 2026; see §13. Tests use the actual local crop-yield/coefficient CSVs for residue estimation, synthetic marketplace/transaction records, mocked weather, generated in-memory images, and local presigned-policy generation with dummy credentials. No training, dataset preparation, live weather request, live AWS request, or database/API integration was performed.

## 1. Residue estimator — implemented

### Function and input contract

```python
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

Additional implemented helper signatures (the backend should normally call `estimate_residue`):

```python
get_crop_yield(crop_type: str, state: str, district: str) -> float
get_crop_coefficients(crop_type: str) -> Dict[str, Any]
```

`get_crop_yield` returns a finite median historical annual yield in tonnes/ha for a supported crop and matching state/district. It raises `ValueError` for unsupported/missing/invalid or conflicting records and `FileNotFoundError` if `data/crop_yield.csv` is absent. `get_crop_coefficients` returns a dictionary with `crop_type: str`, `dry_matter_fraction: float`, `slope: float`, `intercept_t_per_ha: float`, `mass_basis: str`, `source: str`, and `region: str`; it raises `ValueError` for unsupported, duplicate or invalid coefficient rows and `FileNotFoundError` if `data/crop_coefficients.csv` is absent. Both use pandas imported lazily and raise `ImportError` if it is unavailable; `pandas.errors.ParserError` may propagate for unparseable CSVs. Returned values are ordinary Python values suitable for JSON encoding.

For the example crop above, `get_crop_yield("Rice", "Punjab", "Ludhiana")` returns `4.349241971680901` tonnes/ha. `get_crop_coefficients("Rice")` returns the JSON object `{"crop_type":"Rice","dry_matter_fraction":0.89,"slope":0.95,"intercept_t_per_ha":2.46,"mass_basis":"dry matter","source":"IPCC 2006 Guidelines Volume 4 Chapter 11 Table 11.2 p. 11.17","region":"Global default"}`.

| Input | Type | Required | Units / rules |
|---|---|---:|---|
| `crop_type` | `str` | Yes | Must match a crop in `data/crop_coefficients.csv`, case-insensitively. Current supported entries are Rice, Wheat, Maize, and Barley. Send `Rice` for paddy; `Paddy` is not an alias. |
| `state` | `str` | Yes | Must match a state in `data/crop_yield.csv`, case-insensitively. |
| `district` | `str` | Yes | Must match a district in `data/crop_yield.csv`, case-insensitively. |
| `area_ha` | `int` or `float` | Yes | Hectares; finite and greater than zero. Booleans are rejected. |
| `recoverable_fraction` | `int`, `float`, or `None` | No | Fraction from 0 to 1 inclusive. Requires `recovery_source`. |
| `recovery_source` | `str` or `None` | No | Non-empty source/provenance string; invalid unless `recoverable_fraction` is supplied. |
| `reserved_or_committed_t` | `int`, `float`, or `None` | No | Tonnes; finite, non-negative, and no greater than generated residue (or recoverable residue when supplied). |

The function reads `data/crop_yield.csv` and `data/crop_coefficients.csv`. Yield lookup requires valid calculated hectare/tonne records, combines seasonal yield by annual area and production when a Whole Year record is absent, then takes the median annual yield. Coefficients and yield are resolved from files; the function does not call an external service or access the database.

### Output schema

The returned dictionary has these exact top-level fields:

- `crop`: `type`, `state`, `district`, `region`
- `inputs`: `area_ha`, `yield_t_per_ha`, `dry_yield_t_per_ha`
- `coefficient`: `dry_matter_fraction`, `slope`, `intercept_t_per_ha`, `mass_basis`, `source`, `region`
- `assumptions`: `yield_mass_basis`, `regression_provenance`
- `recovery`: `recoverable_fraction`, `source`, `reserved_or_committed_t`
- `estimates`: `harvested_product_t`, `residue_per_hectare_t`, `generated_residue_t`, `recoverable_residue_t`, `available_for_sale_t`
- `status`: one of `gross_estimate_only`, `recoverable_estimate_only`, or `complete`

All numeric result fields are JSON numbers; `get_crop_yield` returns a JSON number and `get_crop_coefficients` returns the dictionary shape above. Optional recovery and sale-availability values are JSON `null` until their required inputs are supplied. The gross estimate is not a farmer-confirmed sale quantity. The backend must keep the listing’s farmer-confirmed available quantity separate.

The estimator's crop/type/location/source/status fields are strings; area/yield/coefficient/quantity values are JSON numbers; optional recovery and sale-availability values may be `null`; `assumptions` values are strings. All tonne fields are tonnes unless named `*_t_per_ha`; area is hectares and recovery fraction is unitless.

### Successful JSON example (actual local service output)

The following call used the current CSV data: Rice, Punjab, Ludhiana, one hectare, with no recovery inputs.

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
  "coefficient": {
    "dry_matter_fraction": 0.89,
    "slope": 0.95,
    "intercept_t_per_ha": 2.46,
    "mass_basis": "dry matter",
    "source": "IPCC 2006 Guidelines Volume 4 Chapter 11 Table 11.2 p. 11.17",
    "region": "Global default"
  },
  "assumptions": {
    "yield_mass_basis": "Unverified: historical yield is assumed to need conversion to dry matter using dry_matter_fraction.",
    "regression_provenance": "IPCC 2006 Guidelines Volume 4 Chapter 11 Equation 11.7 (page 11.15) documents dry-matter conversion. Table 11.2 (page 11.17) provides AGDM = (Crop / 1000) * slope + intercept, with Crop in kg dry matter per hectare. The verified Rice, Wheat, Maize, and Barley coefficients are used with yield in tonnes dry matter per hectare, so the kilogram conversion and division by 1000 cancel. This is estimated gross above-ground dry residue, not measured or guaranteed saleable residue."
  },
  "recovery": {
    "recoverable_fraction": null,
    "source": null,
    "reserved_or_committed_t": null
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

### Failure, execution, and integration

- Example: `estimate_residue(crop_type="Paddy", state="Punjab", district="Ludhiana", area_ha=1)` raises `ValueError: Unsupported crop type: 'Paddy'.`
- Invalid inputs, unsupported crops, missing matching yield data, inconsistent/invalid parsed CSV data, and invalid coefficients raise `ValueError`. Missing required CSV files raise `FileNotFoundError`; unparseable CSVs may raise `pandas.errors.ParserError`. Pandas is imported lazily; missing pandas raises `ImportError`.
- The implemented `POST /predict/residue` route returns the standard `{"detail": ...}` body: invalid inputs and unsupported/missing crop-location data map to 422, while missing server-side files or dependencies map to 503. The ML service itself continues to raise Python exceptions; backend-owned invalid records are treated as server failures, not client validation errors. Do not expose filesystem paths in API responses. This mapping does not change matching behavior: a valid query with no matches returns HTTP 200 and `{"items": []}`.
- Synchronous; reads both CSV files during each estimator call. No network request, timeout, retry, model, environment variable, or database access.
- Dependency: pandas. Required runtime files: both CSVs at the repository-relative `data/` paths.
- Route integration: validate `crop_type`, `state`, `district`, `area_ha` and optional recovery fields; call using keyword arguments. Frontend crop label `Paddy` must be mapped to `Rice` by an agreed API/UI mapping, not assumed by this service.
- Recovery inputs are implemented but optional. For an MVP the backend may omit them. Only accept a recoverability fraction with a documented source. `available_for_sale_t` is populated only when both recoverable fraction and reserved/committed quantity are supplied; it should not silently replace the farmer-confirmed listing quantity.
- Persistence recommendation: retain the user-confirmed listing quantity independently. If auditability is needed, persist the estimate snapshot and coefficient/source provenance, or a JSON snapshot; storing every intermediate is not required.

## 2. Fire risk predictor — implemented

### Function and input contract

```python
predict_fire_risk(
    latitude: float,
    longitude: float,
    prediction_date: Optional[Union[date, datetime, str]] = None,
) -> Dict[str, Any]
```

| Input | Type | Required | Rules |
|---|---|---:|---|
| `latitude` | real number | Yes | Decimal degrees, inclusive range -90 to 90; booleans and non-finite values rejected. |
| `longitude` | real number | Yes | Decimal degrees, inclusive range -180 to 180; booleans and non-finite values rejected. |
| `prediction_date` | `date`, `datetime`, ISO date `str`, or `None` | No | Defaults to today in Asia/Kolkata. A naive datetime uses its date component; an aware datetime is converted to Asia/Kolkata. String must be `YYYY-MM-DD`. |

The caller supplies coordinates only; it must not ask the farmer to enter weather. The service obtains daily max/min temperature, precipitation total, max wind speed, and mean relative humidity from Open-Meteo in Asia/Kolkata. It constructs the eight original model inputs in saved order; the saved pipeline performs its feature engineering.

### Output schema

The success dictionary contains:

| Field | Type / contents |
|---|---|
| `status` | String, currently `success`. |
| `prediction_date` | Local ISO calendar date string. |
| `latitude`, `longitude` | Validated decimal-degree numbers. |
| `weather_parameters` | Object with `temperature_max_c`, `temperature_min_c`, `rainfall_mm`, `wind_speed_max_kmh`, `humidity_mean_pct`. |
| `fire_risk_probability` | Positive-class probability, number from 0 to 1. |
| `fire_risk_percentage` | Probability × 100, rounded to two decimal places. |
| `fire_detected_prediction` | Integer class 0 or 1 using the artifact’s saved threshold. |
| `risk_level` | `Lower` for class 0 or `Elevated` for class 1. Prototype advisory labels. |
| `classification_threshold` | Threshold read from and cross-checked against the saved artifact/metadata. |
| `model_name` | Saved model name. |
| `weather_source` | Open-Meteo source description. |
| `advisory_message` | General storage/fire-safety advice, explicitly not a farm-level guarantee. |
| `limitations` | List of scientific and operational caveats. |

### Successful JSON example (mock weather; saved model was loaded)

The response below was produced by the real saved model while the internal Open-Meteo fetch was replaced with a local mock. The weather numbers are a test fixture, **not an observed forecast**; there was no network request. This is a shape/model smoke example, not a prediction to act on.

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
  "weather_source": "Open-Meteo Forecast API (daily data, automatic model selection, Asia/Kolkata timezone)",
  "advisory_message": "The model indicates an elevated regional satellite-fire signal, not that this farm or its residue will catch fire. Keep crop residue dry, away from heat, flames, and electrical sources; maintain safe storage separation and follow local fire-safety guidance.",
  "limitations": [
    "The model estimates regional satellite-detected active-fire occurrence, not verified crop-residue fires or accidental ignition at an individual farm.",
    "Performance on unseen locations was lower than the overall chronological test; predictions far from represented locations are less certain.",
    "Historical ERA5 weather estimates used for training can differ from live Open-Meteo forecast weather.",
    "No satellite detection does not guarantee that no fire occurred.",
    "This is an advisory estimate and is not a guaranteed outcome or replacement for local fire-safety guidance."
  ]
}
```

### Failure, execution, and integration

- Example: latitude `91` raises `ValueError: latitude must be between -90 and 90 degrees.` No network request is made for invalid coordinates.
- `ValueError` covers invalid coordinates/dates. `UnsupportedPredictionDateError` is raised when the requested date is outside returned/API weather coverage. `WeatherServiceError` covers upstream HTTP/network/timeout/invalid weather responses. `ModelArtifactError` and `ModelCompatibilityError` cover missing/invalid model files and incompatible runtime/model state. These error classes derive from `RiskPredictionError` (`RuntimeError`).
- The implemented risk route returns FastAPI's standard `{"detail": ...}` error body: invalid inputs and unsupported prediction dates map to 422, weather failures to 502, chained weather timeouts to 504, and missing/incompatible model artifacts or prediction failures to 503. The service continues to raise `ValueError` or typed `RiskPredictionError` exceptions; do not return stale or fabricated weather/predictions on failure.
- Synchronous. Makes one Open-Meteo request using `urllib`; timeout is 15 seconds and the service does not retry. No API key or environment variable is used. It validates response timezone, units, dates and values.
- Lazy-loads and caches the model on the first prediction under a lock; importing the module does not load it, call the network, or train.
- Required files: `ml/risk_model.pkl`, `ml/risk_model_metadata.json`, and importable `ml/train.py` (the pickle references classes defined there). Prediction does not read the training CSVs.
- Dependencies: pandas, NumPy, scikit-learn, joblib; `urllib` and other HTTP components are standard library. The service checks that the installed scikit-learn version exactly matches the metadata version.
- No database access. Persisting a prediction is a product choice; if saved, retain timestamp/date, coordinates, model name, threshold, weather snapshot/source, probability and class for traceability. Avoid treating the result as a durable fact about a listing.
- FastAPI must not call this blocking function directly inside an `async def` event loop. Use a normal `def` route (FastAPI threadpool) or explicitly offload to a worker thread.
- Scientific limit: the target is regional satellite-detected active-fire occurrence, not a verified crop-residue fire or individual-farm ignition. No satellite detection does not prove no fire; the unseen-location score is lower; ERA5 history and Open-Meteo forecast weather can differ.

## 3. Visual image analyzer — implemented

### Function and input contract

```python
analyze_quality(image_bytes: bytes) -> Dict[str, Any]
```

`image_bytes` is required. Only JPEG/PNG are accepted; the image must be decodable, 8-bit, at most 10 MiB, at most 20,000,000 pixels, and at least 64 pixels on each side. PNG transparency is rejected unless all alpha values are opaque. Images are proportionally resized to a 1024-pixel longest side; a resized short side below 64 pixels is rejected.

### Complete output schema

- `status`: `visual_metrics_only`
- `image`: `format`, `width_px`, `height_px`, `processed_width_px`, `processed_height_px`, `resized`, `metrics_calculated_on`
- `color_analysis`:
  - `color_space`
  - `hue_histogram`: `basis`, `chromatic_pixel_percentage`, `bins[]`; each bin has `hue_range_opencv[]` and `pixel_percentage_of_chromatic_pixels`
  - `saturation_histogram`: `bin_ranges_0_255`, `pixel_percentages`
  - `value_histogram`: `bin_ranges_0_255`, `pixel_percentages`
  - `mean_saturation_0_255`
- `focus_analysis`: `laplacian_variance`, `possibly_blurry`
- `exposure_analysis`: `mean_brightness_0_255`, `dark_region_percentage`, `clipped_highlight_percentage`, `status`
- `image_suitability`: `status`, `warnings[]`
- `visual_observations[]`
- `heuristic_thresholds`: `all_thresholds_are_provisional`, `laplacian_variance_blurry_below`, `dark_pixel_value_below_0_255`, `dark_region_warning_above_percent`, `underexposed_mean_value_below_0_255`, `overexposed_mean_value_above_0_255`, `clipped_highlight_value_at_least_0_255`, `hue_histogram_saturation_at_least_0_255`, `low_chromatic_pixel_warning_below_percent`
- `limitations[]`

Dimensions and bin indexes are integers; visual measurements, thresholds and percentages are JSON numbers; `resized`, `possibly_blurry`, and `all_thresholds_are_provisional` are booleans; labels, format and warning/observation/limitation entries are strings. Nested histogram/analysis values are JSON objects and arrays; no output field is a crop-quality grade.

The hue histogram is OpenCV HSV hue (0–179), and its percentages use pixels with saturation at least 32. Saturation/value bins are `[0–63, 64–127, 128–191, 192–255]`. Laplacian variance below 100, dark value below 50, dark area above 30%, mean value below 60/above 220, clipped highlight at least 250, and chromatic-pixel share below 5% are provisional image-suitability heuristics—not residue standards.

### Successful JSON example (synthetic image)

This actual analyzer response came from a locally generated red-gradient PNG used only as a technical smoke input. It is **not** evidence about residue quality.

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
  "color_analysis": {
    "color_space": "OpenCV HSV (H: 0-179, S/V: 0-255)",
    "hue_histogram": {
      "basis": "Percentages are relative to pixels with saturation at least 32.",
      "chromatic_pixel_percentage": 99.219,
      "bins": [
        {"hue_range_opencv": [0.0, 22.5], "pixel_percentage_of_chromatic_pixels": 100.0},
        {"hue_range_opencv": [22.5, 45.0], "pixel_percentage_of_chromatic_pixels": 0.0},
        {"hue_range_opencv": [45.0, 67.5], "pixel_percentage_of_chromatic_pixels": 0.0},
        {"hue_range_opencv": [67.5, 90.0], "pixel_percentage_of_chromatic_pixels": 0.0},
        {"hue_range_opencv": [90.0, 112.5], "pixel_percentage_of_chromatic_pixels": 0.0},
        {"hue_range_opencv": [112.5, 135.0], "pixel_percentage_of_chromatic_pixels": 0.0},
        {"hue_range_opencv": [135.0, 157.5], "pixel_percentage_of_chromatic_pixels": 0.0},
        {"hue_range_opencv": [157.5, 180.0], "pixel_percentage_of_chromatic_pixels": 0.0}
      ]
    },
    "saturation_histogram": {
      "bin_ranges_0_255": [[0, 63], [64, 127], [128, 191], [192, 255]],
      "pixel_percentages": [0.781, 0.0, 0.0, 99.219]
    },
    "value_histogram": {
      "bin_ranges_0_255": [[0, 63], [64, 127], [128, 191], [192, 255]],
      "pixel_percentages": [50.0, 50.0, 0.0, 0.0]
    },
    "mean_saturation_0_255": 253.008
  },
  "focus_analysis": {"laplacian_variance": 0.594, "possibly_blurry": true},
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
  },
  "visual_observations": [
    "Low Laplacian variance indicates possible blur or limited image detail.",
    "More than the provisional dark-area limit is very dark.",
    "HSV values describe image pixels only and are not interpreted as crop or residue properties."
  ],
  "heuristic_thresholds": {
    "all_thresholds_are_provisional": true,
    "laplacian_variance_blurry_below": 100.0,
    "dark_pixel_value_below_0_255": 50,
    "dark_region_warning_above_percent": 30.0,
    "underexposed_mean_value_below_0_255": 60.0,
    "overexposed_mean_value_above_0_255": 220.0,
    "clipped_highlight_value_at_least_0_255": 250,
    "hue_histogram_saturation_at_least_0_255": 32,
    "low_chromatic_pixel_warning_below_percent": 5.0
  },
  "limitations": [
    "Thresholds are provisional image-suitability heuristics, not scientifically validated residue-quality standards.",
    "Lighting, camera settings, white balance, background, and viewpoint can change these visual measurements.",
    "This service does not classify crop type or estimate moisture, mould, contamination, chemical composition, or residue grade."
  ]
}
```

### Failure, execution, and integration

- `analyze_quality(b"")` raises `InvalidImageError: The uploaded image is empty.` `InvalidImageError` derives from `ValueError`; `ImageAnalysisError` derives from `RuntimeError` and represents missing OpenCV/NumPy or processing failure.
- The implemented `POST /quality/analyze` route accepts multipart field `file`, reads at most 10 MiB plus one byte, and returns 413 when the upload exceeds 10 MiB. Invalid format, decoding, or dimensions map to 422; missing server dependencies or internal analyzer failures map to 503. The analyzer continues to raise Python exceptions and does not return an error dictionary.
- Synchronous CPU work; no network request, timeout, retry, model, environment variable, or database access.
- Dependencies: `opencv-python-headless` (imported as `cv2`) and NumPy. No CNN or training artifact.
- The analyzer itself does not store the image. The local S3 service can retrieve bytes for `analyze_quality`, but authorized listing lookup, upload confirmation, persistence, and route integration remain backend work.
- Results are visual measurements only. The analyzer does not determine crop type, moisture, mould, chemical composition, contamination, or a validated quality grade.

## 4. Bidirectional buyer/farmer matcher — implemented

### Function

```python
match_buyers(
    farmer_listing: Dict[str, Any],
    buyers: Sequence[Dict[str, Any]],
    top_k: int = 5,
) -> List[Dict[str, Any]]
```

No database connection exists. The backend must query PostgreSQL and map records into the plain-dictionary contract below.

### Farmer listing dictionary

All six fields are required; there are no optional listing fields in this contract.

| Field | Accepted type | Rules |
|---|---|---|
| `listing_id` | non-empty `str` or `int` | Booleans rejected. |
| `crop_type` | `str` | Rice, Wheat, Maize, or Barley, case-insensitive. |
| `available_quantity_t` | `int` or `float` | Finite and > 0 tonnes; must be farmer-confirmed saleable quantity, not generated-residue estimate. |
| `latitude` | `int` or `float` | Finite decimal degrees, -90 through 90. |
| `longitude` | `int` or `float` | Finite decimal degrees, -180 through 180. |
| `clearance_deadline` | `datetime.date` or strict `YYYY-MM-DD` string | Date-only; datetime objects rejected. |

### Buyer dictionary

Every listed field is required, including for inactive or otherwise ineligible records. Malformed records raise an error instead of being silently skipped.

| Field | Accepted type | Rules |
|---|---|---|
| `buyer_id` | non-empty `str` or `int` | Booleans rejected. This is the service's sole buyer identifier and is copied into each `match_buyers()` result. For backend matching, map it to the purchasing-requirement UUID; the API adapter separately exposes `buyer_requirement_id` and its `requirement_id` alias, while `owner_id` remains the owner profile UUID. |
| `factory_name` | non-empty `str` | Usually mapped from factory-owner profile. |
| `accepted_crop_types` | non-empty `list` or `tuple` of strings | Every value must be Rice, Wheat, Maize, or Barley, case-insensitive. |
| `required_quantity_t` | `int` or `float` | Finite and > 0 tonnes. Pass remaining buyer demand if earlier purchases should reduce it. The function does not reduce demand. |
| `latitude`, `longitude` | `int` or `float` | Decimal degrees; same bounds as farmer coordinates. |
| `offered_price_per_tonne` | `int` or `float` | Finite, non-negative INR per tonne. |
| `collection_date` | `datetime.date` or strict `YYYY-MM-DD` string | Past dates in Asia/Kolkata are excluded. |
| `is_active` | `bool` | Must be an actual boolean. |

`top_k` is an optional non-negative integer (default 5; zero returns an empty list). Extra dictionary fields are ignored. Numeric booleans, NaN and infinity are rejected. If PostgreSQL/SQLAlchemy returns `Decimal` or UUID values, the backend adapter must convert numeric inputs to `int`/`float` and IDs to `str`/`int` before calling this function.

### Eligibility, distances, and scoring

1. Crop names are case-insensitive, then normalized to the supported spelling. No aliases such as `Paddy` are implemented.
2. Buyer must be active and accept the listing crop.
3. Collection date must be today or later in Asia/Kolkata and on or before `clearance_deadline`. The deadline date is inclusive. Current code uses the fixed UTC+05:30 offset.
4. Distance is Haversine great-circle distance using Earth radius `6371.0088 km`. It is straight-line geographical distance—not driving distance, road distance, transport time, or transport cost. No maximum-distance cutoff is applied.
5. Matched quantity is `min(available_quantity_t, required_quantity_t)`.
6. **Updated farmer-side quantity compatibility:** `matched_quantity_t / available_quantity_t`. This is the fraction of the farmer’s listing that this one buyer can take.
7. Price score is min-max normalized among eligible buyers: `(price - eligible_min_price) / (eligible_max_price - eligible_min_price)`.
8. Distance score is min-max normalized among eligible buyers, with nearer being better: `(eligible_max_distance - distance) / (eligible_max_distance - eligible_min_distance)`.
9. If every eligible price or distance is identical, that factor scores 1.0 for every eligible buyer. These relative scores are not absolute suitability measures and can change when the eligible buyer set changes.
10. Overall score is `100 * (0.40 * distance_score + 0.30 * quantity_score + 0.30 * price_score)`. Defaults live in `SCORING_WEIGHTS`; code normalizes configured weights to sum to 1.
11. Estimated gross earnings are `matched_quantity_t * offered_price_per_tonne`. They exclude transportation, handling, taxes, and all other costs.
12. Ranking is deterministic: unrounded overall score descending, distance ascending, offered price descending, then buyer ID type/name tie-breaks.

Partial fulfillment is only a recommendation and estimated amount. The function does **not** create an order, reserve residue, decrement buyer demand, modify a listing, or commit a transaction. The database/order layer must enforce inventory and demand consistency when orders are actually created.

### Output schema

The function returns a list (possibly empty) of recommendation objects with:

- `listing_id`
- `buyer_id`
- `factory_name`
- `distance_km`
- `matched_quantity_t`
- `offered_price_per_tonne_inr`
- `estimated_gross_earnings_inr`
- `compatibility_scores`: `distance`, `quantity`, `offered_price` (each 0–1)
- `overall_match_score` (0–100)
- `collection_date` (ISO string)
- `matching_reasons` (list of strings)

IDs retain the accepted string/integer type; names, dates and reasons are strings; distances and quantities are numeric in km and tonnes; prices and estimated earnings are INR numbers; compatibility scores are numbers from 0 to 1 and overall score is 0–100.

Output distances and quantities are rounded to 3 decimals; price and gross earnings to 2; factor scores to 4; overall score to 2. Empty input or no eligible buyers returns `[]`.

### Successful JSON example (synthetic records)

These are explicitly synthetic buyer/listing records used for a smoke example, not production marketplace data.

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
  },
  {
    "listing_id": "demo-listing-1",
    "buyer_id": "demo-buyer-B",
    "factory_name": "Synthetic Mill B",
    "distance_km": 2.93,
    "matched_quantity_t": 10.0,
    "offered_price_per_tonne_inr": 1100.0,
    "estimated_gross_earnings_inr": 11000.0,
    "compatibility_scores": {
      "distance": 0.0,
      "quantity": 1.0,
      "offered_price": 0.0
    },
    "overall_match_score": 30.0,
    "collection_date": "2026-12-28",
    "matching_reasons": [
      "Accepts the listed crop (Rice).",
      "Can collect on 2026-12-28, by the 2026-12-28 clearance deadline.",
      "Can take 10.000 t, which matches the listing and buyer demand.",
      "Straight-line distance is 2.930 km.",
      "Offered price is INR 1100.00 per tonne."
    ]
  }
]
```

### Errors and HTTP integration

- Non-dictionary listing/buyer collection entries or wrong `buyers` container / `top_k` type → `TypeError`.
- Missing required fields, invalid crop, IDs, numeric values, date format, coordinate bounds, negative price, zero/negative quantities, invalid scoring configuration, or overflow earnings → `ValueError`.
- Any malformed buyer fails the entire call, even if it would otherwise be inactive/ineligible. This is intentional visibility, not partial-result behavior.
- Example failure: `match_buyers(valid_listing, [{"buyer_id": "bad"}])` raises `ValueError` naming the missing required buyer fields.
- The service continues to raise Python `TypeError`/`ValueError`; it does not define HTTP mappings. In the source-verified profile routes, request validation errors use FastAPI's `{"detail": ...}` 422 response, missing profiles use 404, unavailable marketplace states use the route's 409 responses, and valid calls with no eligible recommendations return HTTP 200 and `{"items": []}`. Invalid server-side `SCORING_WEIGHTS` is a server error, not a client error. Do not claim that every service exception is currently caught or translated.
- Synchronous, lightweight CPU only; no network, timeout, retry, model, environment variable, or database access.
- `GET /matches/farmer/{farmer_id}` uses the farmer profile UUID. The backend aggregates results across that farmer's active listings, calling `match_buyers()` once per listing with its existing service-level `listing_id`; `farmer_id` is not an ML function argument. For each requirement, pass its UUID through the existing service-level `buyer_id`. `match_buyers()` returns a Python list internally; the API wraps the combined results as `{"items": [...]}` and exposes `buyer_requirement_id` plus the `requirement_id` alias, with `owner_id` set to the separate owner profile UUID. Use the intended eligible comparison set for each call because scores are set-relative.

The matching functions can return an empty list for valid inputs with no eligible recommendations. In the source-verified profile routes, that empty result is returned as HTTP 200 with `{"items": []}`. This is distinct from invalid request input (422), a missing profile (404), unavailable marketplace states (route-specific 409), and server-side failures. The service functions still raise Python exceptions, and the routes do not establish a universal exception-to-HTTP mapping.

### Owner-side reverse matching: `match_farmers()`

```python
match_farmers(
    buyer_requirement: Dict[str, Any],
    farmer_listings: Sequence[Dict[str, Any]],
    top_k: int = 5,
) -> List[Dict[str, Any]]
```

`buyer_requirement` requires `buyer_id` (non-empty `str`/`int`), `accepted_crop_types` (non-empty list/tuple of Rice, Wheat, Maize and/or Barley), `required_quantity_t` (>0 tonnes), `latitude`/`longitude` (finite decimal degrees within -90..90/-180..180), `offered_price_per_tonne` (finite, non-negative INR/t), `collection_date` (date or strict `YYYY-MM-DD`), and actual boolean `is_active`.

Each `farmer_listings` record requires `listing_id`, `farmer_id` (non-empty `str`/`int` IDs), `crop_type`, `available_quantity_t` (finite, non-negative tonnes; zero is ineligible), coordinates, `clearance_deadline` (date or strict ISO date), actual boolean `is_active`, and `asking_price_per_tonne` (finite, non-negative INR/t). Crop matching is case-insensitive; only the four supported crops are accepted. `top_k` defaults to 5 and must be a non-negative integer.

The buyer must be active, its collection date must not be in the past in Asia/Kolkata, the listing must be active with positive remaining supply and the accepted crop, and its clearance deadline must be on or after both today and the buyer's collection date. Dates are inclusive at the deadline. The matcher validates input records before eligibility filtering. Identical duplicate listing IDs are counted once; conflicting duplicate IDs raise `ValueError`.

It reuses the same straight-line Haversine distance and normalized weights as `match_buyers()`. For eligible listings, shorter distance and lower asking price score higher under min-max normalization; equal values all score 1.0. Quantity fulfillment is `min(required_quantity_t, available_quantity_t) / required_quantity_t`. The normalized weights are distance 0.40, quantity 0.30 and asking price 0.30:

```text
overall_match_score =
  100 * (0.40 * distance_score
       + 0.30 * quantity_fulfillment
       + 0.30 * asking_price_score)
```

The buyer's offer is a comparison reference, **not** a hard budget. A listing above the offer remains eligible and is flagged. Results are ordered by unrounded score descending, distance ascending, asking price ascending, then deterministic listing-ID tie-breaks.

Each result contains exactly: `buyer_id`, `listing_id`, `farmer_id`, `crop_type`, `distance_km`, `matched_quantity_t`, `demand_fulfillment_percentage`, `asking_price_per_tonne_inr`, `estimated_purchase_value_inr`, `compatibility_scores` (`distance`, `quantity`, `asking_price`), `overall_match_score`, `clearance_deadline`, `collection_date`, `matching_reasons`, and `price_compatibility` (`buyer_offer_per_tonne_inr`, `asking_price_exceeds_offer`, `difference_per_tonne_inr`). Purchase value is matched quantity × asking price; it excludes commission and transport, and an asking price is not an agreed price. Each listing is scored independently; recommendations do not reserve inventory or guarantee combined fulfillment.

IDs retain the accepted string/integer type; crop/date fields and reasons are strings; distances are km, quantities are tonnes, percentage/score/price/value/difference fields are JSON numbers; `asking_price_exceeds_offer` is boolean; `compatibility_scores` and `price_compatibility` are JSON objects.

Synthetic test example:

```json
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
  "compatibility_scores": {"distance": 1.0, "quantity": 0.8, "asking_price": 0.0},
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
```

Malformed input/container types raise `TypeError` or `ValueError`; invalid values are not silently skipped. Invalid `top_k` type raises `TypeError`; negative `top_k` raises `ValueError`. Inactive buyers and no eligible listings return `[]`. Convert DB `Decimal` to finite `int`/`float` values and UUIDs to `str` before calling either matching function.

## 5. Earnings, dynamic pricing and shared commission — implemented

All three functions in `backend/services/earnings_calculator.py` are synchronous, pure calculations over caller-supplied values. They do not connect to PostgreSQL, fetch market data, or incorporate commission into dynamic pricing.

### Earnings: exact signature and contract

```python
calculate_earnings(
    quantity_t: float,
    price_per_tonne_inr: float,
    transportation_cost_inr: float = 0.0,
    handling_cost_inr: float = 0.0,
    other_expenses_inr: float = 0.0,
) -> Dict[str, Any]
```

`quantity_t` is finite and >0 tonnes. Price and each INR expense are finite and non-negative. Boolean, string, NaN and infinite numeric inputs are rejected with `ValueError`. Omitted expenses mean assumed zero; they are not verified actual expenses.

```text
gross = quantity_t * price_per_tonne_inr
total_expenses = transportation + handling + other
net = gross - total_expenses
```

Net can be negative and is not clamped. Monetary fields are rounded to two decimals. The output fields are `quantity_t`, `price_per_tonne_inr`, `estimated_gross_earnings_inr`, `transportation_cost_inr`, `handling_cost_inr`, `other_expenses_inr`, `estimated_total_expenses_inr`, `estimated_net_earnings_inr`, and `currency` (`INR`).

All amount fields are JSON numbers in tonnes/INR as identified by their names; `currency` is the string `"INR"`.

Example (synthetic calculation, not an actual sale):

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

The backend supplies the agreed quantity and price for an estimate. Label estimated costs and earnings as estimates; only persist actual costs/settlement from verified transaction records. Errors raise `ValueError`; the function does not return error dictionaries.

### Dynamic price: exact signature and market input contract

```python
recommend_dynamic_price(
    farmer_listing: Dict[str, Any],
    buyers: Sequence[Dict[str, Any]],
    farmer_listings: Sequence[Dict[str, Any]],
    calculation_date: Optional[Union[date, datetime, str]] = None,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]
```

`farmer_listing` requires `listing_id`, `crop_type`, `available_quantity_t`, `clearance_deadline`, `harvest_date`, `storage_condition`, and boolean `is_active`. `available_quantity_t` must be the farmer-confirmed remaining saleable quantity (finite, non-negative tonnes), not an estimator output. Crop values are Rice, Wheat, Maize and Barley. Dates accept `date`, `datetime` (aware values converted to Asia/Kolkata; naive values use their date), or strict `YYYY-MM-DD` strings. `harvest_date` cannot be in the future or later than clearance.

Each buyer offer requires `buyer_id`, `accepted_crop_types` (non-empty supported-crop list/tuple), `required_quantity_t` (remaining demand, finite and non-negative tonnes), `offered_price_per_tonne` (finite non-negative INR/t), `collection_date`, and boolean `is_active`. `buyer_requirement_id` is optional, but if supplied it must be supplied on every buyer record; it is used to distinguish requirements. If omitted, buyer records deduplicate by `buyer_id`. Optional `expires_on` excludes expired offers. Identical duplicate requirement/listing IDs are counted once; conflicting duplicates raise `ValueError`.

Each `farmer_listings` supply record requires `listing_id`, `crop_type`, `available_quantity_t`, `clearance_deadline`, and boolean `is_active`. The backend must provide buyer and supply records from the same **local marketplace scope and relevant trading period**. The service cannot infer geography or verify scope/freshness. It counts active, same-crop, positive remaining supplies whose clearance deadline is today or later; the target listing is inserted if omitted and counted exactly once if included. Eligible demand is active, positive remaining demand for a buyer accepting this crop, with a collection date from calculation date through the target deadline and an unexpired offer. Multi-crop requirements contribute *potentially compatible* demand, not demand exclusively committed to the selected crop.

The reference price is the median of actual supplied buyer offers meeting those eligibility rules; no crop prices are invented. The total market quantities are eligible demand and farmer-confirmed remaining supply; the service computes `demand_supply_ratio = total_demand_t / total_supply_t` only when supply is positive. Zero supply yields a null ratio and an explicit no-supply reason. With positive supply but zero eligible demand, the ratio is 0 (the very-low-demand adjustment band), but there are no eligible offers to establish a reference price, so the recommendation is unavailable. If both demand and supply are zero, the ratio is null and the market condition is `No available supply or demand`. Missing comparable offers, inactive/expired target, or no available supply yields `status: "unavailable"` and a null recommended price with explicit reason. It never divides by zero or fabricates a price.

Default configurable demand adjustments:

| Demand/supply ratio | Price adjustment | Condition |
|---|---:|---|
| `< 0.5` | -15% | Very low demand |
| `0.5` to `< 0.8` | -10% | Low demand |
| `0.8` to `1.2` inclusive | 0% | Balanced |
| `> 1.2` to `2.0` inclusive | +10% | High demand |
| `> 2.0` | +20% | Very high demand |

Residue age is `(calculation_date - harvest_date).days`. Effective age is `residue_age_days * storage_ageing_factor`, with defaults: `Dry and covered` = 0.5, `Partially covered` = 1.0, `Open field` = 1.5. The configurable default age-depreciation bands are effective age `<=7/15/30/60/>60` days → `0/5/10/15/20%`. These are prototype heuristics, not measured shelf life or quality standards. Clearance urgency discounts are `<=3` days → 10%, `4–7` days → 5%, `>7` days → 0%. Expired clearance is unavailable.

When available, the calculation is:

```text
recommended_price_per_tonne_inr =
  median_eligible_offer
  * (1 + demand_adjustment)
  * (1 - age_storage_depreciation)
  * (1 - urgency_discount)
```

`config` may override `storage_ageing_factors`, `demand_ratio_thresholds`, `demand_adjustments`, `age_thresholds_days`, `age_depreciation_rates`, `urgency_thresholds_days`, and `urgency_discounts`; values are validated for length, finiteness, ordering and permitted ranges. Defaults are explicitly configuration, not measured agricultural coefficients. `calculation_date=None` defaults to the current date in Asia/Kolkata.

The complete output fields are `status`, `crop_type`, `calculation_date`, `reference_price_per_tonne_inr`, `total_demand_t`, `total_supply_t`, `demand_supply_ratio`, `market_condition`, `residue_age_days`, `effective_age_days`, `storage_condition`, `storage_ageing_factor`, `days_until_clearance`, `demand_adjustment_percentage`, `age_storage_depreciation_percentage`, `urgency_discount_percentage`, `recommended_price_per_tonne_inr`, `farmer_available_quantity_t`, `potential_gross_earnings_inr`, `eligible_buyer_count`, `eligible_listing_count`, `unavailable_reason`, `pricing_explanation`, `limitations`, and `currency`. Unavailable numeric recommendations/ratios are JSON `null`.

Status, crop, dates, storage label, market condition, unavailable reason, explanation and limitation entries are strings; quantities/prices/ratios/age/factors/percentage values are JSON numbers (or `null` when unavailable); eligibility counts and age/day counts are integers; limitations is a string array; currency is `"INR"`.

Actual service output from **synthetic test marketplace records** (not market data):

```json
{
  "status": "available",
  "crop_type": "Rice",
  "calculation_date": "2026-12-18",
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
  "pricing_explanation": "Median of 2 eligible supplied buyer offers is INR 2550.00/t. Demand is 14.000 t versus 15.000 t supply (ratio 0.9333; Balanced). Applied demand adjustment 0.00%, age/storage depreciation 0.00%, and urgency discount 5.00% using the configured formula.",
  "limitations": [
    "Demand, supply and buyer prices are based only on the records supplied by the backend; the service does not verify local scope or freshness.",
    "A buyer accepting multiple crop types contributes potentially compatible demand, not demand exclusively committed to this crop.",
    "Storage ageing, age depreciation, demand adjustments and urgency discounts are configurable prototype pricing heuristics, not scientifically validated deterioration, measured quality, or a guaranteed shelf life.",
    "The median is based on actual supplied offers only; it is not a market-wide price survey or a guaranteed transaction price.",
    "Potential gross earnings exclude transportation, handling, taxes, and other expenses."
  ],
  "currency": "INR"
}
```

`TypeError`/`ValueError` are raised for wrong containers, malformed fields, unsupported crops/storage labels, invalid dates/numbers/configuration, conflicting IDs or overflow. Dynamic pricing does not connect to the database. Its result is a recommendation, not a quote acceptance, agreed price, reservation or guaranteed earnings.

### Shared transaction commission

```python
calculate_transaction_commission(
    quantity_t: float,
    agreed_price_per_tonne_inr: float,
    farmer_commission_rate_pct: float = 2.5,
    buyer_commission_rate_pct: float = 2.5,
) -> Dict[str, Any]
```

Quantity must be finite and >0 tonnes; agreed price and both rates must be finite and non-negative; rates are limited to 0–100 inclusive. Boolean and non-finite values are rejected. Gross is rounded to cents first; each commission is `gross * rate / 100`, rounded to two decimals. Farmer proceeds are `gross - farmer_commission`; platform commission is the sum of both sides; buyer payable is set to `farmer_proceeds + total_platform_commission`, preserving that reconciliation. Output fields: `quantity_t`, `agreed_price_per_tonne_inr`, `gross_transaction_value_inr`, both rate fields, `farmer_commission_inr`, `buyer_commission_inr`, `farmer_proceeds_before_other_expenses_inr`, `buyer_total_payable_inr`, `total_platform_commission_inr`, and `currency`.

Quantity and monetary fields are JSON numbers (tonnes and INR); commission rates are JSON numbers in percent; `currency` is the string `"INR"`.

Verified arithmetic example:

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

This is a calculation only; it does not prove that a payment was made or collected. Pass explicit transaction-specific rates for every historical order; never apply present-day defaults retroactively.

## 6. Environmental, economic and commission impact — implemented

### Exact signature and transaction inputs

```python
calculate_impact(
    completed_transactions: Sequence[Dict[str, Any]],
    emission_factors_by_crop: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]
```

The input is a list/tuple of transaction dictionaries; no database access occurs. Each record requires `transaction_id` (non-empty `str`/`int`, bool rejected), `status` (`completed`, `pending`, `cancelled`, or `rejected`), supported `crop_type`, and actual boolean `delivery_confirmed`. Only `status == "completed"` **and** `delivery_confirmed is True` count. Each counted record must also contain `completed_at` (datetime or ISO-8601 timestamp string containing a time) and `actual_quantity_delivered_t` (finite, non-negative tonnes). Listed, matched, requested or estimated residue quantities are not used.

Optional transaction input fields:

| Field | Type / units | Behavior |
|---|---|---|
| `actual_price_per_tonne_inr` | finite non-negative INR/t | Actual transaction price; may be supplied instead of `agreed_price_per_tonne_inr`. |
| `agreed_price_per_tonne_inr` | finite non-negative INR/t | Accepted if actual price is absent; if both are supplied they must agree. |
| `actual_expenses_inr` | finite non-negative INR | Recorded aggregate actual expenses. |
| `actual_transportation_cost_inr`, `actual_handling_cost_inr`, `actual_other_expenses_inr` | finite non-negative INR | Supply all three to use itemized expenses. If aggregate and all components are supplied, totals must reconcile. Partial itemization alone is not sufficient. |
| `farmer_commission_rate_pct`, `buyer_commission_rate_pct` | finite percentages, 0–100 | Historical transaction-specific rates; no defaults are applied here. |
| `farmer_commission_inr`, `buyer_commission_inr` | finite non-negative INR | Recorded transaction commission amounts; must agree with transaction price/rates when both are available. |
| `total_platform_commission_inr` | finite non-negative INR | Optional recorded total; when supplied with both sides, must equal their sum. |
| `farmer_commission_included_in_actual_expenses` | bool | Required for complete farmer net earnings; true means commission is already in recorded expenses. |
| `commission_payment_records` | list/tuple of payment dictionaries or omitted | Required for complete collected-revenue coverage. See payment contract below. |
| `delivered_mass_basis` | non-empty string | Required to match an emission factor’s mass basis before emissions can be reported. |

Exact duplicate transaction IDs are counted once; conflicting duplicate records raise `ValueError`. Invalid transaction dictionaries or collection types raise `TypeError`/`ValueError`. Numeric booleans, negatives and non-finite values are rejected. Unsupported status/crop, date, delivery, price, expense, rate or reconciliation errors raise `ValueError`.

### Environmental outputs and scientific evidence

For each positive delivered crop quantity, avoided open-burning emissions are computed only when its supplied factor record is complete:

```text
estimated_avoided_emissions_kg_co2e =
  actual_quantity_delivered_t
  * counterfactual_burning_fraction
  * emission_factor_kg_co2e_per_t
```

Each `emission_factors_by_crop` entry accepts `emission_factor_kg_co2e_per_t` or `emission_factor_kg_co2e_per_tonne`; if both are present they must agree. It must include `verified: true`, non-empty `source`, `version`, `geography`, `mass_basis`, and `applicable_conditions`, plus `counterfactual_burning_fraction` in [0,1], `counterfactual_source`, and `counterfactual_evidence`. The matching transaction must provide `delivered_mass_basis` equal to factor `mass_basis` (case-insensitive). The service checks that these values exist and are structurally valid but cannot independently verify their truth.

If any positive delivered crop lacks a valid compatible factor or evidenced counterfactual, aggregate avoided emissions and estimated otherwise-burned quantity are `null`, with reasons and missing-crop coverage. No factor or burning fraction is fabricated. Delivered tonnes are reported separately; `actual_residue_diverted_t` is always null here because delivery alone does not establish that the material would otherwise have been burned. Any emissions output is an estimate of avoided open-burning emissions only, **not net lifecycle emissions**.

### Economic and commission outputs

`economic_impact` uses actual delivered quantities and actual/agreed transaction prices. It returns `currency`, `actual_gross_earnings_inr`, `known_actual_gross_earnings_subtotal_inr`, `actual_net_earnings_inr`, `transactions_with_actual_prices`, `transactions_with_recorded_expenses`, `gross_earnings_complete`, `net_earnings_complete`, and `net_earnings_unavailable_reason`. `actual_net_earnings_inr` is gross earnings minus recorded actual expenses, and is null unless actual expenses are recorded for every counted transaction. Those recorded expenses may already include farmer commission, so this field is not universally “before commission.” Commission-adjusted farmer net is reported separately.

The service validates supplied values and arithmetic but does not independently verify transaction-price or expense provenance. The backend must select verified completed-transaction and settlement records before calling it; only the separate commission payment records have an explicit `verified` input that the service checks.

`commission_impact` returns exactly: `currency`, `total_gross_transaction_value_inr`, `total_farmer_commission_inr`, `total_buyer_commission_inr`, `total_platform_commission_inr`, `total_farmer_proceeds_after_commission_inr`, `total_buyer_payable_amount_inr`, `calculated_farmer_commission_inr`, `calculated_buyer_commission_inr`, `calculated_platform_commission_inr`, `known_recorded_farmer_commission_subtotal_inr`, `known_recorded_buyer_commission_subtotal_inr`, `total_farmer_net_earnings_after_commission_and_other_expenses_inr`, `actual_collected_farmer_commission_inr`, `actual_collected_buyer_commission_inr`, `actual_collected_platform_commission_revenue_inr`, `verified_collected_platform_commission_subtotal_inr`, `commission_data_coverage`, `commission_unavailable_reasons`, `farmer_net_earnings_unavailable_reasons`, `payment_data_coverage`, and `payment_unavailable_reasons`. Monetary values are INR numbers rounded to two decimals or `null`; reason fields are string arrays; coverage is an object containing the exact counts/booleans listed below. Missing required historical rates, amounts or prices produce null aggregate values and coverage reasons; current default rates are never substituted. Recorded side amounts are checked against the calculation from transaction-specific rates and price.

The farmer-net calculation requires actual expenses, both recorded side commission amounts, transaction-specific rates/price and an explicit inclusion boolean for every counted transaction. If the flag is true, the commission already included in expenses is **not deducted again**. If false, farmer commission is deducted once. If expense composition or inclusion is unknown, farmer net is null with an explanation.

Each payment dictionary requires `payment_id` (non-empty string/integer), `commission_side` (`farmer` or `buyer`), `amount_inr` (finite, non-negative), `status` (`collected`, `paid`, `completed`, `pending`, `failed`, or `cancelled`), and boolean `verified`. Only verified payments with status collected/paid/completed contribute to collected revenue. Missing payment records on any counted transaction or any unverified payment makes the complete collected-revenue total null. Identical duplicate payment IDs within the same transaction count once; conflicting duplicate IDs or an ID reused across different transactions raises `ValueError`. A calculated commission is not collected revenue.

The full top-level output schema is:

- `completed_transaction_count`, `actual_residue_delivered_t`, `actual_residue_diverted_t`
- `by_crop[]`: `crop_type`, `completed_transaction_count`, `actual_residue_delivered_t`, `actual_residue_diverted_t`, `estimated_residue_otherwise_burned_t`, `estimated_avoided_emissions_kg_co2e`, `emission_factor_source`, `counterfactual_burning_fraction`, `emissions_unavailable_reasons`
- `estimated_residue_otherwise_burned_t`, `estimated_avoided_emissions_kg_co2e`, `emissions_scope`, `emission_factor_source`, `emission_factor_metadata_by_crop`, `counterfactual_assumption`, `emissions_unavailable_reasons`
- `economic_impact` (fields listed above)
- `commission_impact` (fields listed above)
- `data_coverage`: `input_transaction_count`, `unique_transaction_count`, `completed_delivery_confirmed_transaction_count`, `excluded_incomplete_transaction_count`, `transactions_with_actual_prices`, `transactions_with_recorded_expenses`, `emission_factor_coverage_complete`, `emission_factor_coverage_crops`, `emission_factor_missing_or_incompatible_crops`
- `limitations`

All tonnage and emissions values are JSON numbers or `null` when unavailable; counts are integers; completeness/verification flags are booleans; reasons and crop lists are arrays of strings. `emission_factor_metadata_by_crop` maps crop names to the supplied factor fields `emission_factor_kg_co2e_per_t`, `source`, `version`, `geography`, `mass_basis`, `applicable_conditions`, `verified`, `counterfactual_burning_fraction`, `counterfactual_source`, and `counterfactual_evidence`. Each `commission_data_coverage` contains integer counts `eligible_transaction_count`, `transactions_with_actual_prices`, `transactions_with_both_commission_rates`, `transactions_with_both_recorded_commission_amounts`, `transactions_with_recorded_expenses`, `transactions_with_expense_composition`, plus boolean flags `commission_calculation_complete`, `commission_records_complete`, and `farmer_net_earnings_complete`. Each `payment_data_coverage` contains integer counts `eligible_transaction_count`, `transactions_with_payment_records`, `transactions_missing_payment_records`, `payment_record_count`, `verified_payment_record_count`, `unverified_payment_record_count`, plus boolean `payment_records_complete`. Monetary impact values are INR numbers rounded to two decimals, or `null` when complete source records are unavailable. `limitations` is a list of strings.

Example excerpt from a **synthetic completed delivery** with no supplied emission evidence, price, expenses, commission or payment records (other crops and detailed coverage omitted from this excerpt):

```json
{
  "completed_transaction_count": 1,
  "actual_residue_delivered_t": 2.0,
  "actual_residue_diverted_t": null,
  "by_crop": [{
    "crop_type": "Rice",
    "completed_transaction_count": 1,
    "actual_residue_delivered_t": 2.0,
    "actual_residue_diverted_t": null,
    "estimated_residue_otherwise_burned_t": null,
    "estimated_avoided_emissions_kg_co2e": null,
    "emission_factor_source": null,
    "counterfactual_burning_fraction": null,
    "emissions_unavailable_reasons": ["No emission factor was supplied for Rice."]
  }],
  "estimated_avoided_emissions_kg_co2e": null,
  "emissions_scope": "estimated_avoided_open_burning_only",
  "emission_factor_source": null,
  "counterfactual_assumption": null,
  "economic_impact": {
    "currency": "INR",
    "actual_gross_earnings_inr": null,
    "known_actual_gross_earnings_subtotal_inr": null,
    "actual_net_earnings_inr": null,
    "transactions_with_actual_prices": 0,
    "transactions_with_recorded_expenses": 0,
    "gross_earnings_complete": false,
    "net_earnings_complete": false,
    "net_earnings_unavailable_reason": "Actual prices and recorded expenses are required for every counted transaction to calculate total net earnings."
  }
}
```

The service uses the Python standard library plus relative imports of `calculate_earnings()` and `calculate_transaction_commission()` from `earnings_calculator.py`. It has no database, network, model or external dataset dependency. Backend must query and scope completed transactions, map actual settlement/delivery fields, and retain payment and evidence provenance.

## 7. Private S3 image service — implemented locally; backend integration pending

`backend/services/s3_service.py` implements the local S3 storage client helpers. It is not part of backend commit `bfffa26`, and it is not wired to a route, database, upload-session store, or a deployed bucket. The public bucket must remain private with S3 Block Public Access enabled. No AWS resources or live AWS operations were created for this implementation.

### Public functions and validation

```python
generate_presigned_upload(
    listing_id: str,
    content_type: str,
    file_size_bytes: int,
) -> Dict[str, Any]

validate_uploaded_image(
    listing_id: str,
    object_key: str,
) -> Dict[str, Any]

generate_presigned_download(
    listing_id: str,
    object_key: str,
) -> Dict[str, Any]

get_image_bytes(listing_id: str, object_key: str) -> bytes
```

- Every `listing_id` must parse as a UUID. The service canonicalizes it for the key prefix.
- Upload content type must be exactly `image/jpeg` or `image/png`. `file_size_bytes` must be a non-boolean integer from 1 through 10,485,760 inclusive; empty and oversized files are rejected.
- Upload keys are generated by the service as `listings/<canonical-listing-uuid>/<random-uuid4>.jpg` or `.png`; client filenames are never used. Validation accepts only that canonical structure, matching listing prefix and allowed extension; traversal, malformed UUIDs, and cross-listing keys are rejected.
- The presigned POST policy constrains the exact object key, exact `Content-Type`, and content length from 1 byte through 10 MiB. It expires in 300 seconds, does not set a public ACL, and remains reusable until expiry.
- `validate_uploaded_image()` uses `head_object` and checks `ContentLength`, `ContentType`, extension agreement, supported format, non-empty size, and the 10 MiB cap. This is metadata validation only; it does not decode or inspect image contents.
- `generate_presigned_download()` returns a private `get_object` URL expiring in 300 seconds. Its caller must authorize access before invocation.
- `get_image_bytes()` uses `get_object`, verifies metadata, reads no more than 10 MiB plus one byte, rejects empty/oversized/inconsistent responses, and closes the response body. It returns raw bytes for `analyze_quality(image_bytes)`; visual decoding remains the analyzer's responsibility.

### Return schemas

| Function | Exact returned fields |
|---|---|
| `generate_presigned_upload()` | `upload_url: str`, `object_key: str`, `method: "POST"`, `fields: Dict[str, Any]`, `expires_in: 300`, `expires_at: str` (UTC ISO 8601). A generated POST is not proof of upload. |
| `validate_uploaded_image()` | `object_key: str`, `content_type: str`, `file_size_bytes: int`, `etag: str`. |
| `generate_presigned_download()` | `image_url: str`, `expires_in: 300`, `expires_at: str` (UTC ISO 8601). |
| `get_image_bytes()` | Raw `bytes`. |

### Exceptions and configuration

All service exceptions inherit from `S3ServiceError`: `S3ConfigurationError`, `S3ValidationError`, `S3ObjectNotFoundError`, `S3ImageTooLargeError`, `S3AccessError`, and `S3UnavailableError`. `S3ImageTooLargeError` is a subclass of `S3ValidationError`. Suggested HTTP mapping is validation 400, too large 413, confirmed missing object 404, access denied 403, unavailable 503, and configuration/service failure 500. AWS 403 is an access error, not a missing object; S3 can return 403 for a nonexistent key when `ListBucket` permission is absent. Public exception messages do not include AWS response detail or credentials.

Required service configuration is `PARALI_S3_BUCKET` and `AWS_REGION`. Boto3 uses the standard AWS credential provider chain; credentials are not embedded in source. The client is initialized lazily with SigV4, bounded timeouts, and limited retries. The service does not discover credentials or make network calls at module import.

### Required integration workflow and security boundary

1. Create the listing and obtain its UUID.
2. The backend authorizes the upload session.
3. Call `generate_presigned_upload()`, record its exact returned server-generated key for that listing/session, and only then return the five-minute POST and form fields to the frontend.
4. The frontend uploads directly to S3 with that URL and fields.
5. The backend confirms only the exact key previously issued for the authorized listing/session; it calls `validate_uploaded_image()` and persists the opaque key only after checks pass.
6. To display the image, the backend authorizes access first, then calls `generate_presigned_download()`.
7. For image analysis, the backend loads the authorized listing's stored key, obtains bytes with `get_image_bytes()`, and passes them to `analyze_quality()`.

The backend must implement authorization, upload-session tracking, persistence, confirmation routes, and protection against object replacement after confirmation. A listing-prefix check does not authorize a user, and metadata checks do not prove actual image content. Presigned URLs are temporary bearer credentials. The existing multipart `POST /quality/analyze` remains a separate API and is not an S3 flow. The listing API accepts `image_reference` without enforcing this opaque-key workflow. Production upload/retrieval/analysis remains blocked until backend authentication and listing-ownership authorization are ready.

## 8. Agent recommendation — integration context only

Member 3 has confirmed that the nine ML contracts in this handoff are sufficient and are wrapped as agent tools on `feature/ai-ml-aws`. This is a report of the ML-branch agent integration, not evidence that the agent is integrated into the verified backend branch: `bfffa26` contains no agent API route or implementation. Live Bedrock execution and full agent API integration remain unverified. Do not return a placeholder success.

## 9. Training pipeline and saved model metadata — implemented offline artifacts

### Training entry points and behavior

`ml/train.py` is an offline synchronous CLI pipeline, not a request-time predictor:

```python
prepare_and_train() -> int
main() -> int
validate_dataset(path: Path) -> tuple[pd.DataFrame, dict[str, Any]]
```

`prepare_and_train()` resolves the repository root from its own file, reads `data/fire_risk_training_multi_location.csv`, validates the fixed dataset contract, performs candidate search and chronological/spatial evaluation, then writes `ml/risk_model.pkl`, `ml/risk_model_metadata.json`, and `ml/risk_model_evaluation.csv`. It returns 0 on success and prints a JSON summary. `main()` parses CLI arguments and calls it. Training is protected by `if __name__ == "__main__"`; importing `ml.train` defines its transformer/model classes but does not train.

The printed summary keys are `dataset_inspection`, `selected_model`, `selected_variant`, `feature_configuration`, `selected_threshold`, `full_2024_validation`, `untouched_2025_test`, `geographical_generalization`, `separate_process_smoke_test`, `model_path`, `evaluation_path`, and `metadata_path`. `validate_dataset(path)` returns `(dataframe, inspection)`; inspection contains shape, columns, dtypes, per-column missing values, duplicate-location-date count, location/state counts, target distribution, date range, and leakage-column exclusion status.

`LiveFeatureEngineer(engineered=False, include_coordinates=True)` is a pickleable sklearn transformer. `ThresholdedRiskModel(pipeline, threshold=0.5)` wraps the fitted pipeline and threshold. The saved pickle refers to classes under `ml.train`; keep that module importable at inference. The service loads it lazily and does not invoke `prepare_and_train()`.

`main()` catches `DatasetValidationError`, `FileNotFoundError`, and pandas `ParserError` and exits with status 1; other unexpected exceptions can propagate. `DatasetValidationError` is a `ValueError`. This CLI has no stable HTTP error contract and must not run at app startup or from API calls.

### Training data, features, outputs, and results

- Dataset: `data/fire_risk_training_multi_location.csv`, 91,300 rows, 15 columns, 50 locations in 14 states, 2021–2025. It checks missing values, location/date duplicates, binary target consistency, expected row/label counts and date parsing.
- Training split: 2021–2023. Model-selection validation: 2024 on non-held-out location groups. Full 2024 report: all locations. Untouched chronological test: 2025.
- Original inference inputs, in exact order: `temperature_max_c` (°C), `temperature_min_c` (°C), `rainfall_mm` (mm/day), `wind_speed_max_kmh` (km/h), `humidity_mean_pct` (%), `latitude` (decimal degrees north), `longitude` (decimal degrees east), `month` (integer 1–12).
- Saved feature configuration: `engineered_with_geo`. It adds mean/range temperature, zero-rainfall indicator, and sine/cosine month. `fire_detection_count`, `state`, `district`, `date`, and `fire_detected` are excluded from model input. The original eight values are accepted by the pipeline; caller code must not duplicate feature engineering.
- Class-weight handling is used; logistic regression scales features, trees do not. F1 threshold chosen on 2024 validation is `0.45268747679367394`. No post-fit probability calibration is reported.
- Actual untouched 2025 test metrics in metadata: accuracy 0.7984, precision 0.5782, recall 0.7847, F1 0.6658, balanced accuracy 0.7939, ROC-AUC 0.8794, average precision 0.7106, Brier 0.1292; confusion matrix `[[10904, 2674], [1006, 3666]]`.
- Held-out geography test: 11 locations, 4,015 rows in 2025; accuracy 0.7788, precision 0.5267, recall 0.6135, F1 0.5668, balanced accuracy 0.7217, ROC-AUC 0.8215, average precision 0.5350, Brier 0.1443. The lower performance should be disclosed; nationwide generalization is not established.
- Metadata records VIIRS `acq_time` as `HHMM UTC`; it combines this with `acq_date`, converts to Asia/Kolkata, then uses local calendar date. The metadata cites NASA's [VIIRS I-Band 375 m Active Fire Data](https://www.earthdata.nasa.gov/data/instruments/viirs/viirs-i-band-375-m-active-fire-data) reference.
- Target is local-date regional VIIRS active-fire detections matched within a prototype 25 km radius, not confirmed crop-residue fires. Detection absence is not proof of no fire. Nearby location buffers can overlap. VIIRS file download provenance remains unresolved (original query/download URL/date/checksum absent). ERA5 training weather can differ from Open-Meteo forecast data.

### Metadata artifact

`ml/risk_model_metadata.json` is a JSON artifact, not a service function. Its top-level sections are:

`created_at_utc`, `acquisition_time_convention`, `selected_model_name`, `selected_model_variant`, `selected_hyperparameters`, `selected_feature_configuration`, `required_original_input_features`, `selected_model_feature_order`, `engineered_feature_definitions`, `coordinates_used_as_model_features`, `excluded_from_model_inputs`, `target`, `threshold`, `split_periods`, `dataset`, `model_selection`, `final_evaluation`, `artifacts`, `separate_process_smoke_test`, `software_versions`, `minimum_runtime_versions`, and `scientific_limitations`.

`ml/risk_model_evaluation.csv` records candidate/training/validation/test evaluation rows. Existing metadata records a separate-process smoke result with prediction 1 and probabilities `[0.5285320721693444, 0.47146792783065566]`. These are stored historical training-verification results, not a new training run in this task.

Training is synchronous CPU/disk work, with no external network call or database access. Dependencies imported by training are pandas, NumPy, scikit-learn, joblib, plus scikit-learn’s transitive dependencies. Required training-time inputs are the multi-location CSV; a weather metadata file under `data/raw/` is optional (missing/unreadable metadata is recorded as unavailable).

Excerpt from the **existing** metadata artifact (not generated by running training for this handoff):

```json
{
  "selected_model_name": "Random Forest Classifier",
  "selected_model_variant": "max_depth=20",
  "selected_feature_configuration": "engineered_with_geo",
  "threshold": {
    "value": 0.45268747679367394,
    "selection": "Maximize F1 on the 2024 chronological validation rows from non-held-out location groups; ties favor recall, then higher threshold."
  },
  "artifacts": {
    "model": "ml\\risk_model.pkl",
    "evaluation_csv": "ml\\risk_model_evaluation.csv",
    "metadata_json": "ml\\risk_model_metadata.json"
  },
  "separate_process_smoke_test": {
    "prediction": 1,
    "probabilities": [0.5285320721693444, 0.47146792783065566]
  }
}
```

Failure example: calling `validate_dataset(Path("missing-training.csv"))` raises `FileNotFoundError`. When that reaches `main()`, it exits with status 1 and prints a training-failed message to stderr. This is CLI behavior, not an HTTP response.

## 10. ML runtime, dependency and artifact requirements

### Verified runtime and pins

The current project virtualenv is Python **3.13.9**. Installed distributions were rechecked against [`requirements-ml.txt`](requirements-ml.txt) and the model metadata:

| Requirement | Verified installed version | Model metadata version | Role |
|---|---:|---:|---|
| `numpy` | 2.5.5 | 2.5.5 | Image arrays, training and ML pipeline. |
| `pandas` | 3.1.2 | 3.1.2 | Residue CSVs, model dataframes and inference input. |
| `scikit-learn` | 1.10.0 | 1.10.0 | Saved classifier/pipeline; runtime version is enforced exactly. |
| `joblib` | 1.6.0 | 1.6.0 | Model artifact serialization/loading. |
| `opencv-python-headless` | 5.1.0.95 (`cv2` reports 5.1.0) | Not model metadata | JPEG/PNG image decoding and visual measurements. |

`requirements-ml.txt` contains exactly these five pins. It intentionally excludes standard-library modules, FastAPI/database packages, AWS/agent packages, and transitive dependencies supplied by the package installers. The model metadata's lower minimum-version declarations (`Python >=3.10`, NumPy >=1.26, pandas >=2.0, scikit-learn >=1.4, joblib >=1.3) do **not** certify the pickle across those ranges: `risk_predictor.py` rejects a scikit-learn version different from 1.10.0.

**Member 2 environment integration:** Member 2's Dockerfile uses Python `3.13-slim`; the verified local Python version and combined environment target are Python 3.13.9. Linux runtime compatibility remains unverified. The repository virtual environment was verified as Python 3.13.9; `pip check` reported no broken requirements. The backend constraints used for the recorded combined resolution were `fastapi>=0.115,<1.0`, `uvicorn[standard]>=0.34,<1.0`, `SQLAlchemy>=2.0,<3.0`, `psycopg[binary]>=3.2,<4.0`, and `pydantic-settings>=2.0,<3.0`. A combined dependency-resolution dry run using those constraints and the unchanged ML pins resolved successfully to FastAPI 0.168.3, Uvicorn 0.58.0, SQLAlchemy 2.1.10, Psycopg 3.3.10, and Pydantic-settings 2.16.4. No packages were installed or upgraded. The dry run does not establish combined runtime compatibility. Keep Python 3.13.9 for the verified model environment, do not silently change the ML pins or retrain/replace the artifact, and finalize a combined lock before deployment.

The local working tree has separate `requirements-ml.txt` and `requirements-agents.txt`, but no combined `requirements.txt` or Dockerfile. `requirements-agents.txt` already declares `boto3>=1.35.0` for Bedrock; this same dependency provides the S3 SDK. The verified environment has boto3 1.45.5. No `requirements-aws.txt` is needed: the combined deployment must install both existing manifests (or carry their declarations into one combined manifest), preserving the existing ML pins and the single shared boto3 declaration. Do not modify Member 3's requirements file or add a conflicting pin. `requirements-ml.txt` intentionally excludes AWS/agent packages.

At backend commit `bfffa26`, the combined backend requirements included `requirements-ml.txt` and `python-multipart`, but the Dockerfile copied `backend/` without `data/` or `ml/`. Thus the CSVs, model artifacts, and importable `ml.train` classes were absent from that image. This packaging defect is source-verified, not runtime-tested. The local checkout does not contain that combined requirements file or Dockerfile, and no combined image was built or tested; Linux runtime compatibility remains unverified. `python-multipart` supports the separate `POST /quality/analyze` route, not S3 upload confirmation or display.

### Required files and import behavior

| Service/workflow | Required files or packages |
|---|---|
| Residue estimation | `data/crop_yield.csv`, `data/crop_coefficients.csv`; pandas. Both CSV paths resolve from the repository root relative to the source file. |
| Fire-risk inference | `ml/risk_model.pkl`, `ml/risk_model_metadata.json`, importable `ml/train.py`; NumPy, pandas, scikit-learn 1.10.0, joblib. The request-time predictor does not read training CSVs. |
| Image analysis | OpenCV (`cv2`) from `opencv-python-headless`, NumPy. |
| S3 image storage | boto3 (declared by `requirements-agents.txt`); botocore is installed transitively. Requires `PARALI_S3_BUCKET`, `AWS_REGION`, and credentials from the standard AWS provider chain. |
| Matching and earnings | Python standard library only. |
| Impact | Python standard library and package-relative imports of `calculate_earnings`/`calculate_transaction_commission` from `earnings_calculator.py`. |
| Offline training | `data/fire_risk_training_multi_location.csv`; NumPy, pandas, scikit-learn, joblib. It writes the model, metadata and evaluation CSV when explicitly run. `data/raw/weather_multi_location_metadata.json` is optional training metadata; training is not a request path. |

The saved pickle references custom transformer/model classes defined in `ml.train` (including `LiveFeatureEngineer` and `ThresholdedRiskModel`). Keep that module importable at inference, preserve its class/module path, and deploy the model and metadata together. The predictor lazily loads/caches the model on the first prediction under a lock; importing service modules does not train or call weather.

Current required/available artifacts include `ml/risk_model.pkl`, `ml/risk_model_metadata.json`, `ml/risk_model_evaluation.csv`, `data/crop_yield.csv`, `data/crop_coefficients.csv`, and `data/fire_risk_training_multi_location.csv`. There are no verified crop-specific open-burning emission factors in this dependency/artifact set. Do not make an emissions claim from the fire-risk model or training data.

Open-Meteo access uses standard-library `urllib`, requires outbound network access, and does not require an API key. Live weather availability was not tested during final verification. No service accesses PostgreSQL or writes results. S3 bucket/IAM provisioning and deployment remain pending; the local service reads `PARALI_S3_BUCKET` and `AWS_REGION` when first invoked.

Risk prediction performs blocking network I/O followed by synchronous CPU inference; its implemented route is a synchronous `def` endpoint, with a 15-second weather timeout. Image analysis is offloaded from its `async def` endpoint to a worker thread. Residue estimation is also called from a synchronous `def` endpoint. Matching, price, earnings and impact calculations are synchronous local work. No live weather or runtime responsiveness was verified.

## 11. FastAPI route contracts and verified backend source status

Read-only inspection verified `origin/feature-backend` at commit `bfffa26f58568b44c22489d310a4a85342036d47`. Its source contains the profile-scoped matching routes, dynamic-pricing route, completed-order settlement snapshot logic, impact route, and the three prediction routes below. All six ML service modules, the saved risk model and metadata, `ml/train.py`, `ml/preprocessing.py`, and `requirements-ml.txt` are byte-identical to their counterparts on `feature/ai-ml-aws`. Ancillary data-collection/dataset-preparation scripts and training data are not all present in the backend tree. This verifies source presence and mappings, not execution: backend tests, Docker/runtime behavior, live Bedrock execution, and full application integration have not been tested.

The backend commit does **not** contain the local S3 service or an agent API integration. Member 3 reports that the nine ML contracts are sufficient and wrapped as agent tools on `feature/ai-ml-aws`; that reported implementation is distinct from the absent backend agent route. Live Bedrock execution and full agent API integration remain unverified.

The API request fields and profile identifiers are distinct from the existing ML function arguments and service-level identifiers. Examples use synthetic records.

| API endpoint | API request / backend adapter | ML service mapping and response |
|---|---|---|
| `POST /predict/residue` *(source-verified)* | JSON: `crop_type` (`Rice`, `Wheat`, `Maize`, or `Barley`), nonempty `state`/`district` (max 100 chars), finite `area_ha > 0`; optional finite `recoverable_fraction` (0–1), nonempty `recovery_source` (max 500 chars), and finite `reserved_or_committed_t >= 0`. | Calls the unchanged `estimate_residue()` signature and returns its `crop`, `inputs`, `coefficient`, `assumptions`, `recovery`, `estimates`, and `status` dictionary. Estimated residue remains separate from farmer-confirmed saleable quantity. |
| `POST /predict/risk` *(source-verified)* | JSON: finite `latitude` in [-90, 90], finite `longitude` in [-180, 180], optional `prediction_date`. | Calls unchanged `predict_fire_risk()` and returns `status`, date/location, weather parameters, probabilities/classification, model, advisory, and limitations. The route is synchronous; the weather request has a 15-second timeout. |
| `POST /quality/analyze` *(source-verified)* | Required multipart field `file` containing a JPEG/PNG image. The route reads no more than 10 MiB plus one byte; oversize uploads return HTTP 413. | Calls unchanged `analyze_quality(image_bytes)` in a worker thread. Success returns visual-only image/color/focus/exposure/suitability metrics and limitations; it does not classify crop or residue quality. This endpoint is not the agreed S3 flow. |
| `GET /matches/farmer/{farmer_id}` *(source-verified)* | `farmer_id` is the farmer profile UUID. The backend aggregates results across that profile's active listings and eligible purchasing requirements. | Calls `match_buyers()` once per listing and appends the Python lists. The API preserves `listing_id`, adds `residue_id` as an alias of that same listing UUID, preserves the purchasing-requirement UUID as `buyer_requirement_id` and `requirement_id`, and keeps `owner_id` as the owner profile UUID. |
| `GET /matches/owner/{owner_id}` *(source-verified)* | `owner_id` is the owner profile UUID. The backend aggregates across that profile's active purchasing requirements and eligible farmer listings. | Calls `match_farmers()` once per requirement, passing the requirement UUID through service-level `buyer_id`. The API returns both `buyer_requirement_id` and `requirement_id` for that requirement, preserves profile `owner_id`, and includes `residue_id` as an alias of `listing_id`. |
| `POST /pricing/recommendation` *(source-verified)* | JSON uses target `listing_id` and optional `calculation_date`. Backend scopes market records by crop, state, and district and supplies remaining demand and supply. | For each buyer requirement, the backend passes its UUID as both `buyer_id` and `buyer_requirement_id`. The response is advisory and does not change asking price or agreed transaction price. |
| `GET /impact` *(source-verified)* | No request body. The backend supplies completed, delivery-confirmed transaction records. | Calls `calculate_impact()` and returns the service result. Missing environmental evidence remains unavailable/null; a delivery does not prove burning was prevented. |
| `POST /agent/recommend` *(not in remote commit)* | No backend agent API contract is verified. | Member 3 reports the nine ML contracts are wrapped as agent tools on `feature/ai-ml-aws`; no agent API integration is present in `bfffa26`. Live Bedrock execution and full API integration remain unverified. |

For both matching routes, the confirmed API behavior constrains `top_k` to 1–20 and applies it separately to each listing/requirement service call. Results are appended without profile-wide ranking, deduplication, or a final global `top_k` cap, so the combined response may contain more than `top_k` items. Service scores are relative to each call's candidate set and must not be silently compared across calls. A valid query with no matches returns HTTP 200 and `{"items": []}`. Buyer quality notes are not used for MVP scoring or filtering.

### Request and response examples

#### `POST /predict/residue`

```json
{
  "crop_type": "Rice",
  "state": "Punjab",
  "district": "Ludhiana",
  "area_ha": 1
}
```

Response excerpt from the actual local CSV-backed service output (full object in §1):

```json
{
  "crop": {"type": "Rice", "state": "Punjab", "district": "Ludhiana", "region": "Global default"},
  "estimates": {
    "generated_residue_t": 6.1372840870562015,
    "recoverable_residue_t": null,
    "available_for_sale_t": null
  },
  "status": "gross_estimate_only"
}
```

`area_ha` is hectares; output `*_t` values are tonnes. Do not write the generated estimate into farmer-confirmed listing inventory.

#### `POST /predict/risk`

```json
{"latitude": 30.9, "longitude": 75.85, "prediction_date": "2026-12-18"}
```

Response excerpt from the saved model with mocked weather (not a live forecast; full object in §2):

```json
{
  "status": "success",
  "prediction_date": "2026-12-18",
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
  "risk_level": "Elevated"
}
```

The probability is the saved model's positive-class probability in `[0, 1]`; the class uses its saved threshold. It is a regional satellite-fire advisory, not confirmation of individual-farm ignition or residue burning. Invalid coordinates/date raise `ValueError`; unsupported weather dates raise `UnsupportedPredictionDateError`; missing/malformed weather or upstream failures raise the documented `WeatherServiceError`; missing or incompatible artifacts raise `ModelArtifactError` / `ModelCompatibilityError`. Never fall back to stale or fabricated predictions.

#### `POST /quality/analyze`

The implemented analysis request is one JPEG/PNG multipart file part named `file`. It is separate from the S3 flow, whose local helper exists but whose backend upload/confirmation integration is not implemented:

```text
POST /quality/analyze
Content-Type: multipart/form-data
file part name: file
filename: sample.png
part Content-Type: image/png
body: <binary image bytes>
```

Enforce the 10 MiB limit before buffering; service validates JPEG/PNG signature, decoded 8-bit image, each dimension at least 64 px, no more than 20,000,000 pixels, and opaque PNG alpha only. Processing scales the longest side to at most 1,024 px and rejects a resulting short side below 64 px.

Response excerpt from the synthetic generated PNG in §3:

```json
{
  "status": "visual_metrics_only",
  "image": {
    "format": "png",
    "width_px": 128,
    "height_px": 128,
    "processed_width_px": 128,
    "processed_height_px": 128,
    "resized": false
  },
  "focus_analysis": {"laplacian_variance": 0.594, "possibly_blurry": true},
  "image_suitability": {"status": "review_recommended"}
}
```

The result reports pixel measurements/suitability, not verified crop identity, moisture, contamination, or a commercial quality grade. `InvalidImageError` (a `ValueError`) identifies invalid/unsupported uploads; `ImageAnalysisError` identifies missing image dependencies or processing failure. S3 upload and access are separate.

#### `GET /matches/farmer/{farmer_id}`

```text
GET /matches/farmer/farmer-demo-01
```

Response item excerpt (synthetic records; the profile route aggregates results across active listings):

```json
{
  "items": [{
    "listing_id": "demo-listing-1",
    "residue_id": "demo-listing-1",
    "buyer_id": "req-demo-01",
    "buyer_requirement_id": "req-demo-01",
    "requirement_id": "req-demo-01",
    "owner_id": "owner-demo-01",
    "factory_name": "Synthetic Mill A",
    "distance_km": 1.465,
    "matched_quantity_t": 5.0,
    "offered_price_per_tonne_inr": 1200.0,
    "estimated_gross_earnings_inr": 6000.0,
    "overall_match_score": 85.0
  }]
}
```

The `farmer_id` path value is a farmer profile UUID, not a listing UUID. The backend queries that farmer's active listings and calls `match_buyers()` once per listing; each service call still receives one listing and its eligible requirements. The listing and every buyer requirement must provide valid coordinates for distance scoring. `match_buyers()` requires buyer `buyer_id`, `factory_name`, `accepted_crop_types`, `required_quantity_t`, `latitude`, `longitude`, `offered_price_per_tonne`, `collection_date`, and `is_active`. It validates all records, filters inactive/crop/date-ineligible requirements, ranks by relative distance/quantity/offer-price scores, and does not deduplicate buyer records. Pass distinct purchasing requirements as distinct records with distinct service identifiers; duplicate rows may produce duplicate recommendations.

`match_buyers()` only exposes its input `buyer_id` and has no separate requirement-ID or owner-ID field. For the API adapter, pass the purchasing-requirement UUID as the service-level `buyer_id`, preserve it as both `buyer_requirement_id` and `requirement_id`, and keep `owner_id` as the distinct owner profile UUID. These API fields are added by the backend; they do not change the ML function signature or output contract. Buyer quality notes may be displayed but are not used to filter or score MVP matches.

#### `GET /matches/owner/{owner_id}`

```text
GET /matches/owner/owner-demo-01
```

Response item excerpt (synthetic adapter example; the profile route aggregates results across active purchasing requirements):

```json
{
  "items": [{
    "buyer_id": "req-demo-01",
    "buyer_requirement_id": "req-demo-01",
    "requirement_id": "req-demo-01",
    "owner_id": "owner-demo-01",
    "listing_id": "synthetic-listing-01",
    "residue_id": "synthetic-listing-01",
    "farmer_id": "synthetic-farmer-01",
    "distance_km": 1.465,
    "matched_quantity_t": 8.0,
    "demand_fulfillment_percentage": 80.0,
    "asking_price_per_tonne_inr": 2500.0,
    "estimated_purchase_value_inr": 20000.0,
    "overall_match_score": 64.0
  }]
}
```

The `owner_id` path value is the owner profile UUID, not a purchasing-requirement UUID. The backend calls `match_farmers()` once for each active requirement belonging to that owner, passing that requirement UUID through the unchanged service-level `buyer_id`, and aggregates the lists. In every API result, preserve the service `buyer_id` and expose its UUID as both `buyer_requirement_id` and `requirement_id`; `owner_id` remains the separate owner profile UUID. The API fields `buyer_requirement_id`, `requirement_id`, and `owner_id` are adapter fields, not additional ML service outputs. Service matching still requires valid coordinates on both the requirement and each listing; both are needed for distance scoring. These results recommend listings only and do not reserve inventory or create orders. Buyer quality notes may be displayed but do not filter or score MVP matches.

#### `POST /pricing/recommendation`

```json
{"listing_id": "target", "calculation_date": "2030-01-01"}
```

The endpoint accepts only the listing ID and optional calculation date; the adapter retrieves the listing, buyer records, and local supplies before calling the service. Example response excerpt from the synthetic test market in §5:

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
  "recommended_price_per_tonne_inr": 2422.5,
  "unavailable_reason": null,
  "currency": "INR"
}
```

This is not a market quote or transaction price. In the source-verified backend adapter, each purchasing-requirement UUID is passed as both `buyer_id` and `buyer_requirement_id`. Distinct requirements belonging to one owner therefore remain distinct under the service's requirement-level deduplication. The backend scopes target listing, buyer requirements, and supply to the same crop, state, and district, using remaining demand and farmer-confirmed remaining supply. When a valid target listing has no eligible comparable offers or market supply, the route returns the service's explicit `status: "unavailable"` result rather than an invented price. Missing, inactive, or target listings without remaining stock follow the route's separate 404/409 error behavior.

The reference price is the median of eligible supplied offers, adjusted by eligible demand/supply, configured age/storage depreciation and clearance urgency as detailed in §5. No eligible offers, inactive/expired target, or no remaining supply makes the recommendation unavailable rather than fabricated. Keep it separate from the farmer's editable asking price and any agreed transaction price.

#### `GET /impact`

```text
GET /impact
```

The backend supplies only completed, delivery-confirmed transaction records. Response excerpt for one synthetic delivery with no price, expenses, commission/payment records, or emission evidence (the full service schemas are in §6):

```json
{
  "completed_transaction_count": 1,
  "actual_residue_delivered_t": 2.0,
  "actual_residue_diverted_t": null,
  "estimated_avoided_emissions_kg_co2e": null,
  "emissions_unavailable_reasons": ["No emission factor was supplied for Rice."],
  "economic_impact": {
    "actual_gross_earnings_inr": null,
    "actual_net_earnings_inr": null
  },
  "commission_impact": {
    "total_farmer_commission_inr": null,
    "total_buyer_commission_inr": null,
    "total_platform_commission_inr": null,
    "actual_collected_platform_commission_revenue_inr": null
  }
}
```

Gross earnings require an actual/agreed transaction price for every counted delivery; net earnings additionally require recorded expenses. Commission totals use transaction-specific rates and recorded amounts; actual collected commission requires verified payment records for every counted transaction, with duplicate payment IDs handled/rejected as documented in §6. Source inspection at `bfffa26` verifies that order completion calculates and persists a settlement snapshot from actual delivered tonnes multiplied by the agreed offer price, with 2.5% farmer-side and 2.5% buyer-side commission. Backend tests/runtime were not run. Verified payment ingestion, verification, and persistence are not implemented. A calculated or saved settlement snapshot is not proof of collection. No Razorpay or other payment gateway is implemented. Delivery confirmation alone does not establish that residue burning was prevented.

### Errors, blocking work, and integration boundaries

ML services return their documented dictionaries/lists or raise typed Python exceptions; they do not define HTTP error envelopes. The inspected FastAPI routes use the standard `{"detail": ...}` body for explicit HTTP errors. Prediction route mappings are: residue `ValueError` 422 and missing files/dependencies 503; risk invalid values/unsupported dates 422, model or prediction failures 503, weather failures 502, and chained weather timeouts 504; quality invalid images 422, uploads over 10 MiB 413, and analyzer failures 503. Matching/pricing/impact service `TypeError` or `ValueError` caused by backend-owned records is logged and returned as 500, not 422. Missing profiles map to 404; inactive/unavailable marketplace states use route-specific 409 responses. Valid matching requests with no recommendations return HTTP 200 and `{"items": []}`. Dynamic pricing can return HTTP 200 with its explicit `status: "unavailable"` result when eligible comparable market inputs are absent; a missing/inactive target or target with no remaining stock follows separate route errors. Do not generalize these cases into one 422 rule. Service exceptions are not all caught or translated by the routes; do not claim a universal service-exception mapping. Unexpected server-side failures must remain explicit 5xx failures rather than success-shaped fallbacks, without exposing internal paths or provider details.

The implemented `POST /quality/analyze` uses multipart field `file` and the `python-multipart` dependency. It reads no more than 10 MiB plus one byte, returns 413 for an oversized upload, 422 for invalid image data/dimensions, and 503 for analyzer failures. The separate S3-backed analysis route is not implemented: when added, it must authorize the listing, load its saved object key, retrieve bytes through the local S3 service, and invoke `analyze_quality()`.

Use a synchronous route or offload risk prediction to a worker thread: it makes a blocking Open-Meteo request with a 15-second timeout and no retry. Do not call it directly from an `async def` event loop. The service lazily loads the model and never trains at startup or per request. No API credentials/environment variables are required by the ML services; Open-Meteo requires outbound network access. The S3 workflow in §7 is a proposal only; no bucket, credentials, service implementation, or storage configuration is deployed or verified.

Only completed transactions with `delivery_confirmed=True` count toward impact. Continue to distinguish estimated residue, farmer-confirmed saleable quantity, match recommendation quantity, agreed transaction price, final delivered quantity and verified payment. Matching does not reserve stock, create orders or confirm transactions. Pricing is a suggestion only.

The following settlement agreement supersedes the older MVP-exclusion wording in `ML_TEAM_ACTIONS.md`: farmer commission is 2.5% and buyer/factory-owner commission is 2.5%. Source inspection at `bfffa26` verifies that final settlement uses **actual delivered tonnes × agreed offer price per tonne** and saves a settlement snapshot with each side's commission calculated from that value. Backend runtime/tests were not executed. Reconcile when delivered quantity differs from the originally requested or matched quantity. Verified payment ingestion, verification, and persistence are not implemented; calculated commission/snapshots must not be described as collected revenue. No Razorpay or other payment gateway is implemented. The ML commission function and impact safeguards are implemented and must be preserved.

Use `def` routes or a worker thread for synchronous image/dataframe work as appropriate. Database transactions must enforce inventory/demand locking and idempotency; recommendations do not mutate records. Never expose stack traces, filesystem paths, credentials or provider internals in API errors.

## 12. Consolidated database requirements (proposed PostgreSQL columns)

These are database field-mapping recommendations, **not verified Member 2 schema, ORM code, or required migrations**. Service input names are shown separately from suggested PostgreSQL names. The backend may use different columns and adapt values at the service boundary. “Required for call” means that operation needs the mapped value; it does not mean the column must be globally non-null. Route behavior described in §11 is source-verified at `bfffa26`; this proposed schema table should not be read as proof of combined runtime behavior.

### Farmer profiles

| Proposed PostgreSQL column | Type | Unit | Required? | Service mapping / status |
|---|---|---|---|---|
| `farmer_id` | UUID primary key (or project-standard integer) | — | DB-required | Maps to reverse matcher `farmer_id`; convert UUID to `str` for service IDs. Forward matching uses the listing ID. |
| `display_name` | text | — | Provisional | UI/profile field; no current ML service consumes it. |
| `phone` | text | — | Provisional | Contact/auth domain; no current service consumes it. |
| `email` | text, nullable/unique as policy permits | — | Optional/provisional | No current service consumes it. |
| `state` | text or normalized FK | — | Required for residue lookup per listing | Maps to `state`; spelling must match yield CSV values, case-insensitive. |
| `district` | text or normalized FK | — | Required for residue lookup per listing | Maps to `district`; spelling must match yield CSV values, case-insensitive. |
| `village` | text | — | Optional/provisional | No current service consumes it. |
| `latitude` | double precision | Decimal degrees | Recommended if farmer-level risk route uses saved home/farm coordinates | Maps to risk `latitude`; may instead come from listing/farm location. |
| `longitude` | double precision | Decimal degrees | Recommended if farmer-level risk route uses saved home/farm coordinates | Maps to risk `longitude`; may instead come from listing/farm location. |
| `created_at`, `updated_at` | timestamptz | — | Provisional | Marketplace audit fields; not service inputs. |

### Farmer residue listings

| Proposed PostgreSQL column | Type | Unit | Required? | Service mapping / status |
|---|---|---|---|---|
| `listing_id` | UUID primary key | — | DB-required | Maps to matcher `listing_id`; convert to string before passing. |
| `farmer_id` | UUID foreign key | — | DB-required | Maps to `match_farmers()` listing input/output `farmer_id`; `match_buyers()` uses `listing_id` instead. Stringify UUID before service call. |
| `crop_type` | text or crop enum/FK | — | Service-required | Maps to estimator/matcher `crop_type`; use Rice, Wheat, Maize or Barley. |
| `state`, `district` | text or normalized FKs | — | Service-required for residue estimator | Exact geography lookup in crop-yield dataset. |
| `area_ha` | numeric/double precision | ha | Service-required for residue estimator | Maps to `area_ha`. |
| `latitude`, `longitude` | double precision | Decimal degrees | Service-required for matcher listing; required if risk is listing-location based | Maps to listing/risk coordinates. Confirm whether these are farm, storage or pickup coordinates. |
| `clearance_deadline` | date | Local calendar date | Service-required for matcher | Maps to `clearance_deadline`; collection on this date is eligible. |
| `estimated_generated_residue_t` | numeric | tonnes | Optional estimate snapshot | Maps to estimator output `estimates.generated_residue_t`; not farmer-confirmed inventory. |
| `recoverable_fraction` | numeric, nullable | 0–1 | Optional | Estimator input; source must be recorded. |
| `recovery_source` | text, nullable | — | Optional | Estimator input; required if `recoverable_fraction` is provided. |
| `reserved_or_committed_t` | numeric, nullable | tonnes | Optional estimate input | Estimator input only; matcher does not reserve quantity or change it. |
| `available_quantity_t` | numeric | tonnes | Required for matcher listings | Farmer-confirmed saleable quantity. **Keep separate from `estimated_generated_residue_t` and estimator `available_for_sale_t`.** |
| `harvest_date` | date | Local calendar date | Required for dynamic pricing | Maps to `harvest_date`; cannot be later than calculation date or clearance deadline. |
| `storage_condition` | text or project enum | — | Required for dynamic pricing | Map explicitly to `Dry and covered`, `Partially covered`, or `Open field`; these select configurable prototype age factors. |
| `asking_price_per_tonne_inr` | numeric | INR/t | Required for owner-side `match_farmers` | Adapter maps to service field `asking_price_per_tonne`; asking price is not an agreed price. |
| `is_active` | boolean | — | Required for owner-side matching and dynamic pricing | Actual bool maps to service `is_active`. `match_buyers` does not accept a listing active flag. |
| `status` | project enum/text | — | Proposed lifecycle field | Backend may derive `is_active`; matcher receives the service bool, not this schema-specific field. |
| `residue_estimate_snapshot` | JSONB, nullable | — | Optional audit recommendation | Store full output only if useful; no need to persist every intermediate. |
| `created_at`, `updated_at` | timestamptz | — | Provisional | Marketplace audit fields. |

### Factory owner profiles

| Proposed PostgreSQL column | Type | Unit | Required? | Service mapping / status |
|---|---|---|---|---|
| `owner_id` | UUID primary key | — | DB-required | Owner identity; may own several purchasing requirements. |
| `factory_name` | text | — | Required for matcher response | Maps to buyer requirement dictionary `factory_name`. |
| `phone`, `email` | text | — | Provisional | Contact/auth fields, not service inputs. |
| `state`, `district`, `address` | text/FK | — | Provisional | Marketplace profile; not direct matcher inputs except coordinates/crop records. |
| `latitude`, `longitude` | double precision | Decimal degrees | Required if used as buyer pickup/factory coordinates | Map into buyer requirement matcher dictionary; confirm pickup-vs-factory point. |
| `is_active` | boolean | — | Required through buyer requirement input | The current matcher requires `is_active` on each buyer dictionary; whether sourced from owner or requirement is a product rule. |
| `created_at`, `updated_at` | timestamptz | — | Provisional | Audit. |

### Buyer purchasing requirements

| Proposed PostgreSQL column | Type | Unit | Required? | Service mapping / status |
|---|---|---|---|---|
| `buyer_requirement_id` | UUID primary key | — | DB-required | Purchasing-requirement identity, distinct from `owner_id`. `GET /matches/owner/{owner_id}` scopes by owner profile and aggregates calls to `match_farmers()` across that owner's active requirements; pass each requirement UUID through service-level `buyer_id`. In API results, expose it as both `buyer_requirement_id` and `requirement_id`, while `owner_id` remains the profile UUID. The source-verified dynamic-pricing adapter passes the requirement UUID as both `buyer_id` and `buyer_requirement_id`. |
| `owner_id` | UUID foreign key | — | DB-required | Links requirement to owner/factory profile. |
| `accepted_crop_types` | JSONB array or normalized child table | — | Service-required | Convert to Python `list[str]` of supported crop names. |
| `remaining_quantity_t` (or derived value) | numeric/double precision | tonnes | Service-required | Map current uncommitted buyer demand to service `required_quantity_t`; backend computes from requirement minus committed/reserved order quantities under transaction rules. |
| `latitude`, `longitude` | double precision | Decimal degrees | Service-required | Maps to buyer coordinates; agree pickup location. |
| `offered_price_per_tonne` | numeric/double precision | INR/tonne | Service-required | Convert `Decimal` to float/int; finite and >=0. |
| `collection_date` | date | Local calendar date | Service-required | Convert to `date` or `YYYY-MM-DD`; past date excluded in Kolkata. |
| `expires_on` | date, nullable | Local calendar date | Optional for dynamic pricing | Maps to optional `expires_on`; expired offers are excluded. |
| `is_active` | boolean | — | Service-required | Actual boolean required. |
| `created_at`, `updated_at` | timestamptz | — | Provisional | Audit. |

`match_buyers()` additionally requires `factory_name` in each buyer record; join it from the owner profile. `match_farmers()` does not require `factory_name`. A purchasing requirement is its own record, separate from the owner profile. For both matching APIs, the service-level `buyer_id` identifies the individual requirement; the API exposes that UUID as `buyer_requirement_id` and `requirement_id`, with `owner_id` separately identifying the profile. Matching results preserve `listing_id`; the API also emits `residue_id` as an alias of the same listing UUID. `match_buyers()` has no deduplication and no separate requirement-ID field, so pass distinct requirement UUIDs as its `buyer_id` values. Buyer quality notes may be displayed but are not consumed by matching filters or scores for the MVP. The dynamic-pricing adapter passes each requirement UUID as both `buyer_id` and `buyer_requirement_id`; distinct requirements therefore remain distinct under the service's requirement-level deduplication. At API level, `top_k` is 1–20 and applies per service call; the current profile aggregation does not globally rank, deduplicate, or cap the combined list. Any global policy remains a product decision.

### Orders and completed transactions

| Proposed PostgreSQL column | Type | Unit | Required? | Service mapping / status |
|---|---|---|---|---|
| `order_id` | UUID primary key | — | DB-required | Can map to impact `transaction_id` if each order is the unique completed transaction; otherwise persist a separate unique transaction ID. Stringify before passing. |
| `listing_id` | UUID foreign key | — | DB-required | Links sale to farmer listing. |
| `buyer_requirement_id` | UUID foreign key | — | DB-required | Links to purchase requirement. |
| `status` | enum/text | — | DB-required | Maps to impact `status`; supported service values are `completed`, `pending`, `cancelled`, and `rejected`. Only `completed` plus `delivery_confirmed=true` counts. |
| `matched_quantity_t` | numeric | tonnes | Required for accepted order | Recommendation quantity is not a reservation; actual order transaction must lock/recheck inventory and demand. |
| `estimated_gross_earnings_inr`, `estimated_net_earnings_inr` | numeric, nullable | INR | Optional estimates | Snapshot `calculate_earnings()` outputs separately from settlement. Omitted expense inputs to that function mean assumed zero, not verified costs. |
| `agreed_price_per_tonne_inr` | numeric | INR/t | Required for complete commission calculation | Persist final agreed price; distinguish buyer offer, farmer ask, dynamic recommendation and any later actual settlement price. Impact accepts it as the price fallback when `actual_price_per_tonne_inr` is absent. |
| `farmer_commission_rate_pct`, `buyer_commission_rate_pct` | numeric | percent, 0–100 | Required for historical commission calculation | Persist transaction-specific rates at agreement time; do not recalculate history with changed defaults. |
| `farmer_commission_inr`, `buyer_commission_inr`, `total_platform_commission_inr` | numeric | INR | Required for complete recorded commission totals | Persist both side amounts and reconciled platform sum; calculated amounts are not proof of collection. |
| `actual_quantity_delivered_t` | numeric, nullable until delivery | tonnes | Required for completed delivery-confirmed impact input | Actual weighing/delivery quantity; never substitute matched/listed/estimated quantity. |
| `delivery_confirmed` | boolean | — | Required for impact eligibility | Must be true along with `status="completed"` for the transaction to count. |
| `actual_price_per_tonne_inr` | numeric, nullable | INR/t | Optional until settlement | Maps to impact actual price; if both actual and agreed prices are supplied, they must agree. |
| `actual_expenses_inr` or all three actual cost components | numeric, nullable | INR | Required for complete net calculations | Use `actual_transportation_cost_inr`, `actual_handling_cost_inr`, `actual_other_expenses_inr`; keep estimated expenses distinct. |
| `farmer_commission_included_in_actual_expenses` | boolean, nullable until recorded | — | Required for commission-adjusted farmer net | True if actual expense total already includes farmer commission; prevents double deduction. Unknown means farmer net is null. |
| `delivered_mass_basis` | text, nullable | Factor-compatible mass basis | Required only when estimating emissions | Must match a verified crop-factor `mass_basis`. |
| `completed_at` | timestamptz, nullable | — | Required for completed delivery-confirmed input | Must include a time; maps to impact `completed_at`. |
| `created_at`, `updated_at` | timestamptz | — | Provisional | Audit. |

### Commission payment records (suggested separate table)

The service receives these records nested under each transaction in `commission_payment_records`. A separate table with a globally unique payment ID supports deduplication and traceability:

| Suggested field | Type / values | Service mapping |
|---|---|---|
| `payment_id` | UUID/string/integer ID | Required non-empty service ID. Do not reuse across transactions. |
| `transaction_id` | FK | Groups payment record under the transaction supplied to impact. |
| `commission_side` | enum/text: `farmer` or `buyer` | Required. |
| `amount_inr` | numeric, non-negative INR | Required. |
| `status` | enum/text: `collected`, `paid`, `completed`, `pending`, `failed`, `cancelled` | Required; only collected/paid/completed can contribute. |
| `verified` | boolean | Required; actual collection totals require verified records. |

Missing payment records or any unverified record make the complete actual-collected-revenue total null. Commission calculations do not substitute for payment records.

### Emission evidence (only if an emissions estimate is approved)

No verified factors are currently configured. A factor data source/table would need crop, `emission_factor_kg_co2e_per_t` (or accepted per-tonne alias), `verified`, `source`, `version`, `geography`, `mass_basis`, `applicable_conditions`, `counterfactual_burning_fraction`, `counterfactual_source`, and `counterfactual_evidence`. The factor mass basis must match delivered mass basis. This is a data-governance requirement, not an existing project dataset.

### Prediction and image-analysis history (optional persistence)

| Proposed PostgreSQL column | Type | Unit | Required? | Service mapping / status |
|---|---|---|---|---|
| `prediction_id` / `analysis_id` | UUID primary key | — | Optional | Application-owned history record. |
| `farmer_id`, `listing_id` | nullable UUID foreign keys | — | Optional | Link result to the relevant actor/listing; current functions do not query or write these IDs. |
| `prediction_date`, `created_at` | date / timestamptz | — | Recommended for retained risk snapshot | Risk service output date and record timestamp. |
| `latitude`, `longitude` | double precision | Decimal degrees | Recommended for risk snapshot | Reproduce location context. |
| `model_name`, `classification_threshold` | text / double precision | — / 0–1 | Recommended | Risk output traceability. |
| `fire_risk_probability`, `fire_detected_prediction`, `risk_level` | double precision / smallint / text | 0–1 / class / label | Optional snapshot | Snapshot only; not a verified fire fact. |
| `weather_parameters` | JSONB | Mixed units in service schema | Optional snapshot | Weather payload used for prediction; include weather source. |
| `risk_response_snapshot` | JSONB | — | Optional | Full result snapshot if an audit/history requirement exists; not required for serving the API. |
| `image_reference` | text, nullable | Opaque object key | Backend persistence pending | Store only the server-issued listing-owned S3 object key, never a public URL or presigned URL. Persist only after the backend confirmation endpoint validates the key, listing association, and S3 metadata. |
| `quality_result` | JSONB, nullable | — | Optional | Stores analyzer’s visual measurements; do not treat as grade. |
| `analyzer_version`, `analyzed_at` | text / timestamptz | — | Optional | Helpful if result history is retained. |

Use retention/consent policy for coordinates, images and prediction history. Service calls themselves do not persist any of these results.

## 13. Final verification, limitations and readiness

### Service readiness

All six core service modules are **implemented** and their permanent automated tests pass:

1. `residue_estimator.py` — actual bundled yield/coefficient CSV lookup and gross residue estimate.
2. `risk_predictor.py` — saved Random Forest load, weather-schema parsing and inference; final weather was mocked.
3. `quality_analyzer.py` — OpenCV in-memory image validation and JSON response.
4. `buyer_matcher.py` — farmer-side and owner-side matching.
5. `earnings_calculator.py` — earnings, configured dynamic pricing and shared commission.
6. `impact_calculator.py` — delivered transaction, environmental evidence coverage, economic impact, commission and payment aggregation.

### Automated test and runtime verification (19 December 2026)

From the repository root, the permanent suite was run with:

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -t . -v
```

The previous ML-only suite result was **75 tests passed**. For this task, the focused S3 command `.\venv\Scripts\python.exe -m unittest tests.ml.test_s3_service -v` passed **21 tests** (`Ran 21 tests in 6.759s`, `OK`), and the complete command above passed **96 tests** (`Ran 96 tests in 34.797s`, `OK`): all 75 pre-existing ML tests and all 21 new S3 tests. The `-t .` argument sets the repository root as the top-level package directory so `tests.ml` is discovered/imported correctly. Existing coverage includes valid/invalid inputs; unsupported crops and locations; missing residue CSVs; gross residue versus confirmed sale quantity; model loading and mocked weather; image validation/heuristics; both matching directions; earnings/pricing/commission; payment and emissions evidence; and strict JSON serialization. New S3 tests verify local SigV4 policy generation with dummy credentials, exact policy conditions, validation, error classification, signing/configuration, and bounded byte-stream closure.

These are local service-level tests, not backend API or combined application tests; they must not be attributed to `origin/feature-backend`. No test made a live AWS request. Backend API routes, deployment runtime, and full application integration remain unverified.

OpenCV emits warning/error log lines while the intentionally corrupted PNG test runs; that test passes by asserting the invalid image is rejected. Test fixtures are synthetic and are not marketplace, payment, forecast or environmental evidence.

The existing ML test modules contain 75 tests: residue 10, risk 15, image analysis 8, matcher 12, earnings/pricing/commission 14, and impact 16. The S3 module adds 21, for 96 total. The project virtual environment is Python 3.13.9; `.\venv\Scripts\python.exe -m pip check` returned `No broken requirements found`. The previously recorded combined backend/ML dependency dry run resolved its declared backend packages while retaining all five exact ML pins, but did not install packages. This is resolver evidence only, not a combined runtime or Linux container test.

### Additional local smoke examples

- Residue test used Rice/Punjab/Ludhiana from the bundled CSVs, returned a positive gross estimate and serialized; without recovery inputs it correctly left estimated `available_for_sale_t` null. Marketplace availability remains a separate farmer-confirmed value.
- Risk test loaded and ran the saved model against the declared input-feature path using local synthetic mocked weather. It serialized successfully; **this mock is not an observed forecast** and no live weather request was made.
- Quality test analyzed an in-memory generated PNG, serialized the visual-only response, and confirmed empty input raises `InvalidImageError`. The test image was not agricultural evidence.
- Both match directions passed with clearly synthetic listings/requirements. The reverse result exposed the above-offer comparison and deterministic compatibility output.
- Dynamic-pricing test with synthetic records counted the target supply once: demand 14 t, supply 15 t, ratio 0.9333, median supplied offer INR 2,550/t, residue age 8 days, effective age 4 days, 5% clearance urgency discount and recommended INR 2,422.50/t. This is a fixture result, not a market price.
- End-to-end synthetic flow continued from matching to an explicitly negotiated test price, commission and a completed delivery. For 7.5 t at test price INR 2,450/t, gross was INR 18,375; each 2.5% side commission rounded to INR 459.38, platform commission to INR 918.76; after INR 85 test expenses and one farmer-side commission deduction, farmer net was INR 17,830.62. Two synthetic verified/collected payment records produced a test-only collected total of INR 918.76; this is not evidence of a real payment.
- Impact tests passed for delivered-versus-listed quantity, pending/empty inputs, exact/conflicting duplicate transactions, duplicate payment IDs, missing commission/payment records, monetary reconciliation and both commission-in-expenses cases. Without sourced emissions factors and counterfactual evidence, emissions and actual diversion correctly remained null.
- Service outputs used in these checks passed `json.dumps(..., allow_nan=False)`. The 10 t × INR 2,500 commission example also reconciled to INR 25,000 gross, INR 625 per side, INR 24,375 farmer proceeds, INR 25,625 buyer payable and INR 1,250 total commission.
- Two earlier test-fixture assertions were corrected: one mocked weather unit string did not match the service's exact unit contract; another expected farmer net used incorrect arithmetic. The corrected permanent suite passes; these were test-fixture errors, not source defects.
- Runtime dependencies matched `requirements-ml.txt` and model metadata. Pylance found no errors; it reported low-severity unused-symbol warnings in `quality_analyzer.py`, `risk_predictor.py` and `ml/train.py`.

### Explicit limitations and pending work

- **S3 service implementation:** the local `s3_service.py` signatures, validation, return fields, and exception hierarchy are specified in §7 and covered by 21 passing focused tests. The private-bucket backend flow is not integrated: authentication, listing authorization, upload-session tracking, confirmation routes, persistence, object replacement protection, AWS infrastructure/IAM, and deployment remain pending. The current listing API accepts `image_reference` without enforcing this contract. Member 2 owns routes, authorization, confirmation, and persistence; Member 3 owns frontend/agents; I own the service, AWS infrastructure/IAM, packaging, and deployment.
- **Backend integration status:** `origin/feature-backend` is source-verified at `bfffa26f58568b44c22489d310a4a85342036d47`. Matching, dynamic pricing, settlement snapshots, impact, residue estimation, fire-risk, and image-analysis routes are present. All six ML services, the risk model and metadata, `ml/train.py`, `ml/preprocessing.py`, and `requirements-ml.txt` are byte-identical to the ML branch. Backend API tests and runtime integration have not been executed. S3 and backend agent API integration are absent; database/runtime behavior is not established by source inspection.
- **Docker/runtime gap:** the packaging defect source-verified at backend commit `bfffa26` is that its Dockerfile copied `backend/` but not `data/` or `ml/`, leaving CSVs, model artifacts, and importable model classes out of the image. That image was not built or tested. The local checkout has no combined requirements manifest or Dockerfile; deployment must include both `requirements-ml.txt` and `requirements-agents.txt`, plus the required data/model assets. Dataset/artifact packaging and Linux runtime integration remain pending and unverified.
- **Live weather availability was not tested during final verification.** The risk prediction makes blocking Open-Meteo I/O and can raise typed service errors.
- **CNN is outside the current scope.** Image analysis is visual OpenCV metrics only, not crop/residue identification or quality grading.
- **Real avoided emissions require verified scientific evidence** for crop factors and the counterfactual fraction of delivered residue that would otherwise have been burned. The service will otherwise return null emissions.
- **Actual collected commission requires verified payment records** for every counted transaction; computed commission is not evidence of collection.
- **Settlement and payment status:** source inspection at `bfffa26` verifies settlement snapshots are calculated and saved at order completion using actual delivered tonnes × agreed offer price, with 2.5% farmer-side and 2.5% buyer-side rates. Backend tests/runtime were not executed. Actual payment processing, verified payment ingestion, verification, and persistence remain unimplemented; calculated commission is not collected revenue. No Razorpay or other payment gateway is implemented.
- Model target is regional satellite-detected active fire, not verified stubble burning or individual-farm fire probability. Generalization to unseen locations is weaker than overall chronological performance; ERA5 training weather differs from live forecasts.
- Dynamic storage ageing, demand adjustments and urgency discounts are configurable prototype heuristics, not scientific quality or shelf-life estimates.
- Matching and dynamic-pricing identifiers are source-verified in §11. Farmer/owner profile routes aggregate across listings/requirements; `top_k` applies separately to each service call, and no eligible matches return HTTP 200 with `{"items": []}`. Preserve `buyer_requirement_id` separately from profile `owner_id`; quality notes do not constrain MVP matching. The routes do not establish a universal exception mapping. Backend-owned invalid records that raise `TypeError`/`ValueError` in matching, pricing, or impact are logged and mapped to 500 rather than client 422 responses. Prediction-route mappings are: residue `ValueError` 422 and missing files/dependencies 503; risk invalid inputs/unsupported dates 422, model/prediction failures 503, weather failures 502, chained timeouts 504; image invalid content/dimensions 422, oversize 413, analyzer failures 503. Backend route authorization and S3 upload-session/object-key persistence remain pending.
- The prediction API test file contains 11 tests for success, selected validation and failure mappings, and oversized uploads. They were not executed during this verification. There is no weather-failure HTTP 502 test. Do not treat test presence as runtime verification.
- Authentication is demo-only: the current OTP flow is not production-grade, prediction routes are unauthenticated, and listing-ownership authorization for S3 remains unimplemented. Production S3 upload, retrieval, and analysis must remain blocked until authentication and authorization are in place.
- No complete frontend/backend/ML/agent integration, live Open-Meteo availability, Linux Docker compatibility, AWS deployment, or end-to-end application runtime has been verified. Backend test files are present in the remote tree, but their tests were not run. The 75 passing tests in this report are ML-branch tests only.

### Ownership and remaining integration responsibilities

- **Git/integration state:** the ML branch history remains `eefdee2` — Testing files; `5d041a9` — Implement Strands AI agent tools, prompts, and Bedrock coordinator; `741fc4d` — Complete AI ML services, dynamic pricing, bidirectional matching, shared commission and impact calculation. Member 3's agent commit (`5d041a9`) remains preserved on the ML branch. The fetched `origin/feature-backend` is source-verified at `bfffa26f58568b44c22489d310a4a85342036d47`. Member 3 reports all nine ML contracts are sufficient and wrapped as agent tools on `feature/ai-ml-aws`; this does not establish backend agent API integration or live Bedrock execution.
- **ML team / ML-AWS team:** maintain the six existing service modules, runtime ML assets, permanent tests and this service-contract handoff; preserve current service signatures and commission/impact safeguards. AWS infrastructure and deployment are assigned to the ML/AWS team.
- **Member 2 (backend):** preserve profile aggregation and requirement/listing identifier mappings; implement authentication and listing-ownership authorization, backend S3 routes, upload confirmation, object-key/metadata validation, and database persistence; coordinate authorized retrieval with the ML/AWS owner; include required data and model assets in the combined runtime; retain the implemented multipart `file` contract and exception mappings; finalize the combined dependency lock and verify the combined/Linux runtime. Implement verified payment ingestion, verification, and persistence if/when agreed.
- **Member 3:** owns frontend and agent implementation. Member 3 reports all nine ML contracts are sufficient and wrapped as agent tools on `feature/ai-ml-aws`; backend agent API integration and live Bedrock execution remain unverified.
- **ML/AWS owner (me):** owns `s3_service.py`, AWS infrastructure, IAM configuration, combined Docker packaging, and deployment.
- **Shared remaining work:** integrate the implemented S3 service with authenticated backend routes, listing ownership, upload-session tracking, confirmation, persistence, and object-replacement protection; package `data/` and `ml/` runtime assets; verify combined Linux/Docker runtime and full end-to-end integration. No secrets are included or requested here.

## 14. Prioritized Member 2 integration checklist

1. **Adopt the runtime pins:** use Python 3.13.9 for the verified model environment and include the five exact entries in [`requirements-ml.txt`](requirements-ml.txt) in the combined backend dependency resolution. Preserve scikit-learn 1.10.0 unless the model is deliberately revalidated/retrained.
2. **Confirm actual DB schema mappings:** map crop/state/district/area, farmer-confirmed remaining supply, harvest date, storage label, deadlines, coordinates, buyer requirement identity, remaining demand, offers/asks and active/expiry state as specified in §12. Convert `Decimal`/UUID/date values to accepted Python types.
3. **Preserve the source-verified matching behavior in §11:** use profile UUID paths, aggregate across active listings/requirements, expose each purchasing-requirement UUID as both `buyer_requirement_id` and `requirement_id`, keep `owner_id` as the profile UUID, and retain `residue_id` as a listing alias. The confirmed `top_k` behavior is per service call with no profile-wide ranking, deduplication, or final global cap. Dynamic pricing uses the requirement UUID as both `buyer_id` and `buyer_requirement_id`.
4. **Protect inventory and financial correctness:** on order creation atomically recheck and reserve supply/demand. Preserve the source-verified completed-order settlement snapshot using actual delivered tonnes × agreed offer price and the 2.5%/2.5% rates. Preserve final agreed price, delivery confirmation, actual delivered quantity, actual expense composition, and the commission-in-expenses flag. Reconcile when delivered quantity differs from the original agreement. Payment verification and persistence remain unimplemented.
5. **Track payments separately:** persist unique payment IDs, side, amount, status and verification evidence. Only count verified collected payments; do not expose calculated commission as collected revenue.
6. **Keep environmental claims gated:** do not report avoided emissions until scientific factor provenance, compatible mass basis, geography/conditions and evidenced counterfactual burning data are approved and supplied.
7. **Finish operational integrations:** connect the implemented private S3 service to authenticated backend routes and upload-session tracking; persist only the expected opaque key after confirmation; protect against replacement; never expose AWS credentials or persist presigned URLs. Member 2 owns backend routes/confirmation/persistence; Member 3 owns frontend and agent implementation; I own S3 service, AWS/IAM, combined packaging, and deployment. Include both existing requirements manifests and package `data/` and `ml/` runtime assets; verify the combined Linux runtime and complete backend/agent end-to-end integration. Actual payment processing and a payment gateway are not implemented. Do not put credentials in source or this document.

**Backend integration status:** Source inspection verifies matching, dynamic-pricing, settlement-snapshot, impact, residue-estimation, fire-risk, and multipart image-analysis integration in `origin/feature-backend` at `bfffa26f58568b44c22489d310a4a85342036d47`. All six ML services and their contracts remain unchanged. The local working tree now has the S3 helper service and 21 offline tests, but no backend S3 route/session/database integration or backend agent API integration. The full local suite passed 96 tests (75 existing ML tests plus 21 S3 tests); the 11 backend API tests were not run. The previously source-verified Docker image omits `data/` and `ml/` runtime assets; no combined image or runtime was verified. Full application integration and deployment remain pending.
