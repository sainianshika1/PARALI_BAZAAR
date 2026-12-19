# ML ↔ Backend: Service Contracts Needed

This note is for the ML/service teammate. The backend needs stable function inputs, outputs, errors, and runtime requirements before it can connect routes. Please confirm or correct the contracts below.

## Current status

The backend now includes and has API tests for the ML branch's matching, dynamic-pricing, commission-calculation, and impact services:

- `GET /matches/farmer/{farmer_id}` and `GET /matches/owner/{owner_id}` call `buyer_matcher.py`.
- `POST /pricing/recommendation` calls `earnings_calculator.py` and returns a suggestion only; it does not change the listing price.
- `PATCH /orders/{order_id}/pickup` completes an order only after inspection, simulated funds, mutual weight confirmation, and pickup OTP verification; it saves the existing 2.5% farmer + 2.5% owner commission snapshot. No real payment is processed.
- `GET /impact` calls `impact_calculator.py`, using confirmed actual deliveries and keeping calculated commissions separate from verified payments.
- `data/crop_yield.csv` and `data/crop_coefficients.csv` are included for location selectors and future residue-estimator work.

The residue estimator, fire-risk predictor, and visual image analyzer are now connected at the API layer. The backend imports their service modules, risk model artifacts, and pinned runtime dependencies from the ML branch. S3 persistence, agent APIs, and verified payment ingestion remain unconnected. The intended runtime is Python 3.13.9 with the exact pins in `requirements-ml.txt`; deployments must install the combined requirements and include the model/data files.

## 1. Residue estimation — implementation present

The current service is:

```python
estimate_residue(
    *,
    crop_type: str,
    state: str,
    district: str,
    area_ha: float,
    recoverable_fraction: float | None = None,
    recovery_source: str | None = None,
    reserved_or_committed_t: float | None = None,
)
```

Required runtime datasets:

```text
data/crop_yield.csv
data/crop_coefficients.csv
```

The returned dictionary contains:

```text
crop
inputs
coefficient
assumptions
recovery
estimates
status
```

The `estimates` object includes `generated_residue_t`, `recoverable_residue_t`, and `available_for_sale_t`. Some values can be `None` when the related recovery inputs are not supplied.

The backend will call this function; it will not copy its formula into routes. The gross estimate must remain separate from the farmer-confirmed quantity available for sale.

Please confirm:

- Is this signature and return shape final?
- Which crop strings are supported? Are frontend labels such as `Paddy` accepted, or should the frontend send `Rice`?
- What should the API do when a crop/state/district has no matching data?
- Are the recovery-related optional arguments intended for the first MVP?
- Should the backend persist the complete result, selected fields, or both?

## 2. Fire risk — implementation present

The current service is:

```python
predict_fire_risk(
    latitude: float,
    longitude: float,
    prediction_date: date | datetime | str | None = None,
)
```

If the date is omitted, the service uses today's date in Asia/Kolkata. It retrieves weather itself; the frontend must not provide weather parameters.

Current response keys include:

```text
status
prediction_date
latitude
longitude
weather_parameters
fire_risk_probability
fire_risk_percentage
fire_detected_prediction
risk_level
classification_threshold
model_name
weather_source
advisory_message
limitations
```

Current risk labels are `Lower` and `Elevated`. The backend/frontend must not independently change the threshold or relabel the model output. The result estimates regional satellite-detected active-fire occurrence; it does not guarantee fire at a specific farm.

The function is synchronous and makes an external weather request. The API route must run it without blocking FastAPI's asynchronous event loop.

The service raises `ValueError` for invalid caller input and `RiskPredictionError` subclasses for model/weather failures. Please confirm this error contract and recommend which failures the route should map to HTTP 4xx versus 5xx responses.

Please confirm:

- Is this signature and response shape final?
- What weather-service timeout/retry behavior should the API expect?
- Should the backend persist risk results on residue listings, or return them only?
- Can a prediction fail for unsupported dates or unavailable forecast data, and what should the frontend show?

## 3. Runtime model and import requirements

The current risk implementation expects:

```text
ml/risk_model.pkl
ml/risk_model_metadata.json
ml/train.py
```

The model references preprocessing classes in `ml/train.py`, so that module must remain importable. Its training routine must not run when imported for inference. Do not run training, weather collection, or dataset preparation during app startup or API calls.

The model metadata currently records:

| Package/runtime | Recorded version |
|---|---:|
| Python | 3.13.9 |
| scikit-learn | 1.10.0 |
| pandas | 3.1.2 |
| NumPy | 2.5.5 |
| joblib | 1.6.0 |

The risk service checks the scikit-learn version exactly. Please confirm the supported runtime and dependency pins for deployment. We should combine these with the backend dependencies in one coordinated requirements file.

The estimator and risk service resolve datasets/artifacts relative to the repository root. Please confirm the deployed layout will keep `backend/services/`, `data/`, and `ml/` in those expected locations.

## 4. Remaining service contracts

Please provide exact signatures, input types, output schemas, and examples for:

| Module | Questions the backend needs answered |
|---|---|
| `quality_analyzer.py` | Function name; image input format; harvest/storage inputs; response fields; confidence/limitations; errors |
| `buyer_matcher.py` | Integrated; please confirm ranking/filtering assumptions and whether quality or additional constraints should be applied |
| `earnings_calculator.py` | Commission and dynamic-price functions integrated; please confirm calculation rules remain 2.5% per side and identify any approved additional expense inputs |
| `impact_calculator.py` | Integrated for confirmed completed deliveries; please provide approved emission-factor source and counterfactual assumptions before adding emissions estimates |
| `s3_service.py` | Confirm ownership; upload/download function signatures; private/public access; returned object reference |
| `agents/tools.py` | Tool names and signatures; whether tools are read-only; allowed side effects |
| `agents/coordinator.py` | Agent call signature; request/response shape; timeout/error behavior |
| `agents/prompts.py` | Expected input context and recommendation response fields |

For each module, also specify:

- Whether the function is synchronous or asynchronous.
- Whether it performs network I/O.
- Expected exceptions and how callers should handle them.
- Required packages, environment variables, model IDs, and files.
- Whether it reads/writes the database or accepts plain input data.
- One successful JSON example and one failure example.

Please avoid making service modules depend on backend route code. The intended direction is: routes validate input and handle HTTP/database work; service functions perform their domain processing and return documented results.

## 5. Route connection status

| Backend route | Service |
|---|---|
| `POST /predict/residue` | Integrated: `estimate_residue()`; recovery inputs optional; results not persisted |
| `POST /predict/risk` | Integrated: `predict_fire_risk()`; blocking call runs in worker pool |
| `POST /quality/analyze` | Integrated: `analyze_quality()`; multipart `file`, bounded to 10 MiB, no S3 persistence |
| `GET /matches/farmer/{id}` and `GET /matches/owner/{id}` | Integrated: `buyer_matcher.py` |
| `POST /pricing/recommendation` and order completion settlement | Integrated: `earnings_calculator.py` |
| `GET /impact` | Integrated: `impact_calculator.py` |
| `POST /agent/recommend` | Pending: `agents/coordinator.py` |

S3 ownership and the photo-upload flow must be agreed before the quality route is finalized.

## Reply requested

Please reply with:

1. Confirmed or corrected signatures for residue and risk.
2. Confirmed response schemas and error behavior.
3. The signatures and sample JSON for every service listed as upcoming.
4. Exact deployment dependency pins and runtime files.
5. Confirmation of S3 ownership and the expected image reference.
6. Any changes needed to the proposed route connections.

We can use those answers to define Pydantic schemas and route contracts now, then do final integration together on December 19.
