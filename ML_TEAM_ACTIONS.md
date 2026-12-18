# PARALI_BAZAAR: ML Team Completion Request

**To:** ML team
**From:** Backend
**Purpose:** Please finish and verify the ML service contracts and integration assets so backend can connect the services and the frontend can rely on stable responses.

The service modules exist on the ML branch, but their routes, data/runtime integration, and end-to-end behavior are not connected to the current backend branch. Backend will wire the FastAPI routes and database; please provide importable services, required data/model files, stable input/output examples, and focused tests.

## 1. Verify the service functions

- **Residue estimate:** Verify `estimate_residue(crop_type, state, district, area_ha, ...)` with the crop-yield and crop-coefficient data. Preserve `estimates.generated_residue_t`; it is not the farmer-confirmed quantity available to sell.
- **Fire risk:** Verify `predict_fire_risk` with coordinates and optional date. Document response fields and typed errors for invalid dates, missing weather, and upstream failures. Do not return stale or fabricated predictions. This service performs blocking weather work; flag that backend must run it outside the async event loop.
- **Photo analysis:** Verify `analyze_quality(image_bytes)` and provide a response example. It reports visual measurements/suitability, not crop identity or a residue-quality grade. S3 upload and access are handled separately by backend.
- **Matching:** Verify `match_buyers` and `match_farmers`; provide examples and document the identifiers and fields each expects. Both coordinates are needed for distance scoring. Matching recommends only; it must not reserve stock or confirm an order.
- **Price recommendation:** Provide a tested example for `recommend_dynamic_price`. It is only a suggestion; the farmer's asking price must remain separate and editable.
- **Impact:** Provide a tested example using completed, delivery-confirmed transactions. Report economic totals from verified data; return emissions as unavailable with a reason unless the required evidence is supplied. Platform commissions are outside this MVP.
- **Agent recommendation:** Document the callable entry point, input/output shape, required configuration/secrets, and failure behavior for the recommendation feature. If it is not ready for the MVP, say so explicitly rather than returning a placeholder success.

## 2. Integrate and verify runtime files

- Bring required ML service files, CSV datasets, model artifacts, and metadata into the shared integration branch. The current backend branch does not contain `data/crop_yield.csv`, so location selectors cannot work until the data is included.
- Provide exact Python/dependency pins needed to load the saved model and run the services alongside FastAPI. Confirm the saved model loads in a fresh process; do not retrain during API startup.
- Add focused tests for valid output, invalid input, missing data/model, and external-service failure. Mock weather/network calls; tests should not require live credentials.
- Document optional packages, environment variables, and safe setup instructions. Never commit API keys, AWS credentials, or other secrets.

## 3. Agree the route contract with backend

The frontend currently expects `/predict/residue`, `/predict/risk`, `/quality/analyze`, `/matches/{role}/{id}`, `/agent/recommend`, and `/impact`. These routes are not implemented in the backend yet. Please confirm final paths, whether each ID means a profile/listing/requirement, and response shapes with backend before the frontend depends on them.

Suggested route mapping, subject to agreement:

- `POST /predict/residue`
- `POST /predict/risk`
- `POST /quality/analyze` (multipart image)
- `GET /matches/farmer/{listing_id}`
- `GET /matches/owner/{requirement_id}`
- `POST /pricing/recommendation`
- `POST /agent/recommend`
- `GET /impact`

For each service/endpoint, include one request and response example, test commands/results, required datasets/model files, dependency pins, known limitations, and remaining integration questions.
