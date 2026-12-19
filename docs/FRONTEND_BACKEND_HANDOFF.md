thi# Frontend ↔ Backend: Integration Status and Remaining Items

This note summarizes the current frontend/backend contract and lists integration work that remains.

## Current status

The backend contract is implemented for profiles, listings, requirements, offers/orders, location selectors, matching, pricing recommendations, and delivery impact. See `BACKEND_API_CONTRACT.md` for exact current payloads.

The frontend still needs to connect or verify these contracts. Residue estimation, fire-risk, image analysis, agent recommendations, secure sessions, and S3 upload are not implemented on the backend yet.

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

Please confirm:

- Should the UI ask for land area in hectares, or keep acres and send the unit for conversion?
- Can the estimate form stop asking users for crop yield and residue ratio? The estimator gets historical yield and crop coefficients from its datasets.
- How will the UI provide the required state and district?
- Should crop choices use names compatible with the estimator (for example, `Rice` rather than `Paddy`)? Please confirm crop labels and values.
- After seeing an estimate, will the farmer separately enter/confirm the actual quantity available to sell?
- Can the estimate and farmer-confirmed quantity be sent as separate values? Suggested names for discussion: `estimated_generated_residue_t` and `available_quantity_t`. Please propose preferred names rather than assuming these.
- Should a residue listing be allowed if the farmer has not confirmed an actual available quantity?

Important: the estimator reports gross estimated residue. It must not silently become the listing's saleable quantity.

## 3. Burning-risk request and display

The risk service accepts:

```json
{
  "latitude": 30.9,
  "longitude": 75.8,
  "prediction_date": "2026-12-19"
}
```

`prediction_date` is optional. If omitted, the service uses today's date in Asia/Kolkata. The current frontend risk request does not include coordinates, and its demo uses `High`/`Medium`/`Low` labels.

Please confirm:

- Can the frontend send latitude and longitude to the risk endpoint?
- Should the frontend display the service's exact labels, `Lower` and `Elevated`? The backend must not redefine the model's classifications.
- Can the UI display the service's `advisory_message` and explain that this is a regional satellite-fire estimate, not a guarantee about an individual farm?
- Should the risk result be requested separately, or only as part of the residue workflow?

The service response includes `risk_level`, `fire_risk_probability`, `fire_risk_percentage`, `prediction_date`, `advisory_message`, and limitations.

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
| Estimate residue | `POST /predict/residue` | Pending |
| Predict risk | `POST /predict/risk` | Pending |
| Analyze a photo | `POST /quality/analyze` | Pending |
| Get matches | `GET /matches/farmer/{id}`, `GET /matches/owner/{id}` | Available; IDs are farmer/owner profile UUIDs |
| Get price suggestion | `POST /pricing/recommendation` | Available; suggestion only |
| Create offer | `POST /orders` | Available |
| Update order status | `PATCH /orders/{id}/status` | Available |
| List orders | `GET /orders?farmer_id=...` or `GET /orders?owner_id=...` | Available |
| Get impact / recommendation | `GET /impact`, `POST /agent/recommend` | Impact available; agent pending |

List routes return `{"items": [...]}`. Use `buyer_requirement_id` for the purchasing requirement and `owner_id` for the owner profile. Price requests use `listing_id`, not `land_area_ha`. Demo impact should use `actual_quantity_delivered_t` from completed orders rather than accepted quantity.

## 6. Offers and order statuses

The backend creates new offers with status `offered`; `pending` is not a stored status. Only a farmer can accept/reject an offer, an owner can cancel an unanswered offer, and an owner completes an accepted order with the actual delivered quantity.

Suggested statuses for discussion:

```text
offered -> accepted -> completed
offered -> rejected
offered -> cancelled
```

Please confirm:

- Is `pending` needed, or should new offers use `offered`?
- Who can accept, reject, cancel, and complete an order?
- What status should the UI show while an owner verifies actual quantity and quality?
- Which response fields are needed after an offer or status update?

## 7. Photo upload and quality response

The current frontend sends a multipart request containing:

```text
file
harvest_date
storage_conditions
```

Please confirm this upload flow and whether the frontend expects the quality response to include:

```text
grade
observations
compatible_industries
image_reference
```

These are current frontend expectations, not yet a confirmed ML service contract.

## Reply requested

Please reply with:

1. Confirmed fields and units for profile, residue, and requirement forms.
2. How state, district, latitude, and longitude will be collected.
3. Whether estimate and actual available quantity will remain separate in the UI.
4. Confirmed API paths and response shapes.
5. Confirmed order statuses and who performs each action.
6. Any frontend changes needed before backend schemas are finalized.
