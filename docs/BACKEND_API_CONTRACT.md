# Backend API Contract

This document describes the current MVP backend endpoints. It is not a production security or deployment contract.

**Authorization warning:** The current API has no authenticated session or user authorization. These routes, including prediction and image analysis, are unauthenticated; `actor_role` and `actor_id` are demo checks only. Do not deploy with real user data until authentication and authorization are integrated.

## Rules used by the API

- Crop values are `Rice`, `Wheat`, `Maize`, or `Barley`. The UI may display “Paddy” but must send `Rice`.
- Quantities are in tonnes; prices are INR per tonne.
- Farmer-confirmed available quantity is separate from the optional residue estimate. The residue-estimation API is not connected yet.
- Farmer asking price is separate from any suggested market price.
- Coordinates are optional, but latitude and longitude must be sent together.
- Buyer quality requirements are stored for manual checking; matching does not evaluate them.
- Order states are `offered`, `accepted`, `rejected`, `cancelled`, and `completed`.
- Payment and payout statuses in the pickup flow are simulation labels only; no money moves.

## Profiles and demo sign-in

### `POST /farmers` and `POST /owners`

Create a profile and return `201` with the saved profile and its UUID. Duplicate contact details return `409`.

### `GET /farmers/{farmer_id}` and `GET /owners/{owner_id}`

Return the requested profile or `404`.

### `POST /auth/request-otp`

Request:

```json
{"role": "farmer", "phone": "9876543210"}
```

Returns the normalized phone number and the fixed demo OTP (`123456` by default). Unknown phone numbers return `404`.

### `POST /auth/verify-otp`

Request:

```json
{"role": "farmer", "phone": "9876543210", "otp": "123456"}
```

Returns the profile on success. A wrong code returns `401`. Demo OTP is disabled when `APP_ENVIRONMENT=production`. This endpoint does **not** issue a session or access token, so it does not secure the other APIs; the fixed code is for local/demo use only.

## Predictions and image analysis

These endpoints return `{"detail": ...}` for handled errors. They return results only and do not persist prediction or visual-analysis snapshots.

### `POST /predict/residue`

Request:

```json
{
  "crop_type": "Rice",
  "state": "Punjab",
  "district": "Ludhiana",
  "area_ha": 1.5
}
```

`recoverable_fraction`, `recovery_source`, and `reserved_or_committed_t` are optional. The result is the estimator's full nested response; estimated gross residue does not replace farmer-confirmed `available_quantity_t`. Invalid inputs or unavailable location/yield data return `422`. Missing estimator dependencies or dataset files return `503`.

### `POST /predict/risk`

Request:

```json
{"latitude": 30.9, "longitude": 75.85, "prediction_date": "2026-12-19"}
```

The date is optional and defaults according to the ML service's Asia/Kolkata rule. The endpoint returns the unmodified model response and runs the synchronous weather/model work in FastAPI's worker pool. Invalid inputs and unavailable forecast dates return `422`; weather timeouts return `504`; other weather-provider failures return `502`; missing or incompatible model artifacts return `503`. No stale or fabricated result is returned.

### `POST /quality/analyze`

Send a JPEG/PNG multipart upload using the field name `file`. Uploads are limited to 10 MiB. The response is the full visual-metrics result; it is not a crop identity or residue grade. Invalid images return `422`; unavailable OpenCV/image processing returns `503`; files over the limit return `413`. The image is analyzed in memory and is not stored in S3 or attached to the listing.

## Listings and buyer requirements

### `POST /farmers/residue`

Create a residue listing. Required fields include `farmer_id`, `crop_type`, location, confirmed quantity, asking price, harvest and clearing dates, and storage conditions. `land_area_ha`, coordinates, and `image_reference` are optional. The clearing deadline cannot be before harvest.

`GET /farmers/{farmer_id}/residue` returns that farmer’s listings as `{"items": [...]}`.

### `POST /owners/requirements`

Create a buyer requirement using `owner_id`, `crop_type`, `quantity`, `price`, `deadline`, and `quality_requirements`. Coordinates are optional and must be paired.

`GET /owners/{owner_id}/requirements` returns that owner's requirements as `{"items": [...]}`.

### Location selectors

`GET /locations/states` and `GET /locations/districts?state=Punjab` return `{"items": [...]}` from the bundled `data/crop_yield.csv`; when that dataset is absent or unreadable they return `503`.

## Orders

### `POST /orders`

An owner creates an offer against one of their requirements and a farmer’s listing:

```json
{
  "owner_id": "UUID",
  "residue_id": "UUID",
  "requirement_id": "UUID",
  "offered_quantity_t": 5,
  "offered_price_per_tonne_inr": 1750
}
```

For frontend compatibility, the quantity and price fields also accept `accepted_quantity` and `offered_price`. The response is `201`; the initial state is always `offered`. Creating an offer does not reserve stock.

### `GET /orders?farmer_id={UUID}` or `GET /orders?owner_id={UUID}`

Returns `{"items": [...]}` for exactly one farmer or owner. Supplying neither or both IDs returns `422`.

### `GET /orders/{order_id}`

Returns one order or `404`.

### `PATCH /orders/{order_id}/pickup`

Use this endpoint for the pickup transaction. Every request includes `actor_role`
and `actor_id`; these are demo checks, not secure authorization. The response
includes the order, current `pickup` state, and an append-only `pickup_events`
timeline.

The order must already be `accepted`. Actions move through these steps:

1. Buyer submits an inspection checklist. All four items must be `true`.
2. Buyer records simulated funds after the inspection:

   ```json
   {
     "action": "secure_funds_demo",
     "actor_role": "owner",
     "actor_id": "UUID",
     "payment_method": "upi"
   }
   ```

   This marks `funds_status` as `secured_simulated` and `payment_status` as
   `paid_simulated`. It is only a demo record; there is no bank/provider call.
   The amount is calculated by the server from the agreed quantity and price,
   including the existing 2.5% buyer commission.
3. Either party records `empty_weight_t` and `loaded_weight_t`. Net weight is
   calculated by the backend, must be positive, and cannot exceed the agreed
   quantity. The actor who records it confirms first; the other party must also
   confirm using `{"action":"confirm_weight", ...}`.
4. Once both confirm, the farmer requests an OTP with
   `{"action":"issue_pickup_otp", ...}`. The server creates a random six-digit
   code that expires after 30 minutes and returns it only in that response.
   The code is stored as a hash, is not returned in order reads, and must not
   be exposed to the buyer. If it expires, the farmer can request a replacement.
5. Buyer verifies the OTP with `{"action":"verify_pickup_otp", ...,
   "otp":"123456"}`. Successful verification completes the order, records the
   actual net weight and settlement, and marks payout `released_simulated`.
   Incorrect OTPs are limited to five attempts. A farmer can issue a replacement

Inspection actions use `action: "inspection_passed"` or
`"inspection_rejected"` and include the four-item `checklist`; rejection also
requires a `reason`. A rejected inspection cancels the accepted order and
releases its reserved supply and demand. Either party can report a dispute using
`{"action":"report_dispute", ...,"reason":"..."}`. A dispute pauses the
simulated payout and blocks completion.

The `pickup` object follows the frontend's existing fields, including
`stage`, `inspection_status`, `checklist`, `funds_status`, `payment_status`,
truck weights, confirmation flags, dispute fields, and payout status. The
one-time `pickup_otp` is present only in the farmer's successful
`issue_pickup_otp` response; it is hashed at rest and omitted from all reads.
`pickup_events` records each accepted action.

### `PATCH /orders/{order_id}/status`

All status changes need `status`, `actor_role`, and `actor_id`. These actor fields are demo checks only, not secure authentication.

- Farmer accepts or rejects an `offered` order.
- Owner may cancel an unanswered `offered` order.
- Direct completion of an accepted order is disabled; it returns `409`. Complete through the pickup OTP workflow instead.
- Invalid transitions return `409`; a wrong actor returns `403`.

Acceptance rechecks available farmer supply and buyer demand in a database transaction. An accepted order reserves its agreed quantity. A completed order counts only the actual delivered amount; if delivery is short, the unused quantity is made available again. `delivery_confirmed` is set when the owner completes the order.

The response includes the explicit fields `offered_quantity_t`, `accepted_quantity_t`, and `actual_quantity_delivered_t`. It also includes the legacy `accepted_quantity` and `offered_price` aliases for the current frontend.

Completing an order after OTP verification calculates a settlement from actual delivered tonnes multiplied by the accepted offer price. The saved settlement applies 2.5% commission to the farmer and 2.5% to the owner, rounded to INR cents. It is returned as `settlement` in the order response. These are calculated amounts only; the simulated payout does not mean a payment was made or verified.

## Matching, price, and impact

### `GET /matches/farmer/{farmer_id}` and `GET /matches/owner/{owner_id}`

Return `{"items": [...]}` of ranked matches. `farmer_id` and `owner_id` are profile UUIDs; each route aggregates independently over that profile's listings or requirements. The optional `top_k` query parameter can be from 1 to 20 (default 5) and applies separately per listing/requirement. No eligible matches returns HTTP 200 with `{"items":[]}`. Each recommendation includes `buyer_requirement_id` (also `requirement_id`) for the specific requirement and the separate `owner_id`, so one owner's requirements remain distinct. Matching requires coordinates on both records and filters inactive, exhausted, or already committed supply/demand. Buyer quality notes are included but are not matching constraints in the MVP.

## Service errors

Request validation and request-derived service input failures use HTTP 422. Invalid stored marketplace/transaction data is logged and returned as a generic HTTP 500, rather than blamed on the caller. Missing model/dataset dependencies use HTTP 503; weather upstream failures use 502 or 504. Handled error bodies use FastAPI's `{"detail": "..."}` shape. Internal asset paths and upstream error details are not returned to clients.

### `POST /pricing/recommendation`

Request:

```json
{"listing_id": "UUID", "calculation_date": "2026-12-19"}
```

`calculation_date` is optional. The recommendation uses active records for the same crop, state, and district, and excludes committed quantities. It does not change the listing's asking price. Stored listing storage conditions accept the canonical values `Dry and covered`, `Partially covered`, and `Open field`, as well as the legacy aliases `Covered`, `Indoors`, `In the field`, and `Uncovered pile` (case-insensitive with surrounding whitespace ignored). Unrecognized stored values return a generic `500` and are logged.

### `GET /impact`

Returns an impact summary based on completed orders with confirmed delivery and actual delivered quantity. Calculated commissions are reported separately from payments collected. No payment is considered collected without a verified payment record; verified payment ingestion is not connected. Emissions remain unavailable without approved emission factors and counterfactual data.

## Not connected yet

- Secure login/session tokens and authorization.
- Real payment-provider integration and trusted verification/persistence of payment records.
- ML residue estimation and fire-risk services.
- Image analysis and S3 photo upload, access control, and deletion.
- Buyer quality checking beyond the saved manual notes.
- Order amendments for quantities above the accepted amount.
- Agent recommendations.

Tables are currently created from SQLAlchemy metadata at application startup. `create_all()` does not migrate existing databases; use migrations before evolving a deployed schema.
