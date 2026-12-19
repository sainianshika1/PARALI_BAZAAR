thi# Frontend ↔ Backend: Integration Status and Remaining Items

This note summarizes the current frontend/backend contract and lists integration work that remains.

## Current status

The backend contract is implemented for profiles, listings, requirements, offers/orders, location selectors, matching, pricing recommendations, and delivery impact. See `BACKEND_API_CONTRACT.md` for exact current payloads.

The frontend still needs to connect or verify these contracts. Agent recommendations, secure sessions, and S3 upload are not implemented on the backend yet.

## 1. Farmer profile and location

The current profile form sends:

```text
name
contact
location       (free-text village/city/district)
```

The risk service needs latitude and longitude. The residue estimator needs state and district.

Please confirm:

- Should the farmer profile collect `state` and `district` as separate fields?
- How should the app get latitude and longitude: a map pin, device location, or a geocoded address?
- Should coordinates belong to the farmer profile, each residue listing, or both?
- Can the farmer review and correct the location?
- If location is not available, should residue listing continue while risk prediction is unavailable?

Do not ask farmers to enter weather values; the risk service retrieves weather itself.

## 2. Residue estimate versus saleable quantity

The current residue form collects:

```text
crop_type
quantity                 (available quantity in tonnes)
harvest_date
field_clearing_deadline
storage_conditions
optional photograph
```

Its optional estimate form currently collects land area in acres, crop yield, and a residue-to-crop ratio. The ML estimator instead requires crop type, state, district, and land area in hectares.

The available API is `POST /predict/residue` with `crop_type`, `state`, `district`, and `area_ha` (hectares). `recoverable_fraction`, `recovery_source`, and `reserved_or_committed_t` are optional; leave them out unless there is an evidence-backed recovery value. Crop values are `Rice`, `Wheat`, `Maize`, or `Barley` (`Paddy` must be sent as `Rice`). The nested response estimate is informational and must not silently become the farmer-confirmed `available_quantity_t`.

## 3. Burning-risk request and display

The risk service accepts:

```json
{
  "latitude": 30.9,
  "longitude": 75.8,
  "prediction_date": "2026-12-19"
}
```

`prediction_date` is optional. If omitted, the service uses today's date in Asia/Kolkata. The available API is `POST /predict/risk`; send `latitude`, `longitude`, and optionally `prediction_date`. The API returns the service response unchanged, including its exact `Lower`/`Elevated` labels, probability, advisory, and limitations. Display it as a regional satellite-fire estimate, not a guarantee about an individual farm. Unsupported forecast dates return `422`, provider failures `502`, and provider timeouts `504`.

## 4. Owner profile and requirements

The current owner form sends:

```text
industry_name
industry_type
location
```

The current requirement form sends:

```text
owner_id
crop_type
quantity                 (tonnes needed)
price                    (INR per tonne)
deadline
quality_requirements
```

Please confirm that these fields and units should remain. Does an owner also need a separate district/state or coordinates for matching?

## 5. API paths and response shapes

The frontend calls or expects these paths; the status column shows backend availability:

| Action | Path | Status |
|---|---|---|
| Register farmer / owner | `POST /farmers`, `POST /owners` | Available |
| Create residue / requirement | `POST /farmers/residue`, `POST /owners/requirements` | Available |
| Estimate residue | `POST /predict/residue` | Available; estimate does not change sale quantity |
| Predict risk | `POST /predict/risk` | Available; requires coordinates; exact ML labels retained |
| Analyze a photo | `POST /quality/analyze` | Available; multipart field `file`, 10 MiB max, no S3 persistence |
| Get matches | `GET /matches/farmer/{id}`, `GET /matches/owner/{id}` | Available; IDs are farmer/owner profile UUIDs |
| Get price suggestion | `POST /pricing/recommendation` | Available; suggestion only |
| Create offer | `POST /orders` | Available |
| Update order status | `PATCH /orders/{id}/status` | Available |
| List orders | `GET /orders?farmer_id=...` or `GET /orders?owner_id=...` | Available |
| Get impact / recommendation | `GET /impact`, `POST /agent/recommend` | Impact available; agent pending |

List routes return `{"items": [...]}`. Match route IDs are farmer/owner profile UUIDs; matches aggregate per listing/requirement and return HTTP 200 with an empty `items` list when none qualify. Use `buyer_requirement_id` for each purchasing requirement and `owner_id` for the owner profile. Price requests use `listing_id`, not `land_area_ha`. Demo impact should use `actual_quantity_delivered_t` from completed orders rather than accepted quantity.

These APIs currently have no authenticated session or authorization. Treat `actor_role`/`actor_id` as demo-only and do not send real user data until auth is integrated. Handled errors use FastAPI's `{"detail": ...}` response shape.

## 6. Offers and order statuses

The backend creates new offers with status `offered`; `pending` is not a stored status. Only a farmer can accept/reject an offer, an owner can cancel an unanswered offer, and an owner completes an accepted order with the actual delivered quantity.

```text
offered -> accepted -> completed
offered -> rejected
offered -> cancelled
```

## 7. Photo upload and quality response

Send the image to the backend using multipart field:

```text
file
```

The available endpoint is `POST /quality/analyze` with one multipart JPEG/PNG field named `file`, up to 10 MiB. The response is the full visual-metrics payload; it does not contain a commercial grade or compatible industries. The image is analyzed in memory and is not stored; S3 upload and authorized access are pending coordination.

## Production warning

Before production use, authentication/authorization must be integrated; current routes and the `actor_role`/`actor_id` checks are not secure authorization.
