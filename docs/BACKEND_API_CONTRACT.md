# Backend API Contract

This document describes the current MVP backend endpoints. It is not a production security or deployment contract.

## Rules used by the API

- Crop values are `Rice`, `Wheat`, `Maize`, or `Barley`. The UI may display “Paddy” but must send `Rice`.
- Quantities are in tonnes; prices are INR per tonne.
- Farmer-confirmed available quantity is separate from the optional residue estimate. The estimate is not calculated until the ML service is connected.
- Farmer asking price is separate from any suggested market price.
- Coordinates are optional, but latitude and longitude must be sent together.
- Buyer quality requirements are stored for manual checking; the current matcher does not evaluate them.
- Order states are `offered`, `accepted`, `rejected`, `cancelled`, and `completed`.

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

## Listings and buyer requirements

### `POST /farmers/residue`

Create a residue listing. Required fields include `farmer_id`, `crop_type`, location, confirmed quantity, asking price, harvest and clearing dates, and storage conditions. `land_area_ha`, coordinates, and `image_reference` are optional. The clearing deadline cannot be before harvest.

`GET /farmers/{farmer_id}/residue` returns that farmer’s listings as `{"items": [...]}`.

### `POST /owners/requirements`

Create a buyer requirement using `owner_id`, `crop_type`, `quantity`, `price`, `deadline`, and `quality_requirements`. Coordinates are optional and must be paired.

`GET /owners/{owner_id}/requirements` returns that owner's requirements as `{"items": [...]}`.

### Location selectors

`GET /locations/states` and `GET /locations/districts?state=Punjab` return `{"items": [...]}`. The endpoints need `data/crop_yield.csv`; when that dataset is absent or unreadable they return `503`.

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

### `PATCH /orders/{order_id}/status`

All status changes need `status`, `actor_role`, and `actor_id`. These actor fields are demo checks only, not secure authentication.

- Farmer accepts or rejects an `offered` order.
- Owner may cancel an unanswered `offered` order.
- Owner completes an `accepted` order by supplying `actual_quantity_delivered_t`. The delivered amount may be lower than agreed, but cannot exceed it; excess needs an agreed amendment first.
- Invalid transitions return `409`; a wrong actor returns `403`.

Acceptance rechecks available farmer supply and buyer demand in a database transaction. An accepted order reserves its agreed quantity. A completed order counts only the actual delivered amount; if delivery is short, the unused quantity is made available again. `delivery_confirmed` is set when the owner completes the order.

The response includes the explicit fields `offered_quantity_t`, `accepted_quantity_t`, and `actual_quantity_delivered_t`. It also includes the legacy `accepted_quantity` and `offered_price` aliases for the current frontend.

## Not connected yet

- Secure login/session tokens and authorization.
- ML residue estimation, fire-risk, visual-analysis, matching, market-price, and impact services.
- S3 photo upload, access control, and deletion.
- Buyer quality checking beyond the saved manual notes.
- Order amendments for quantities above the accepted amount.

Tables are currently created from SQLAlchemy metadata at application startup. `create_all()` does not migrate existing databases; use migrations before evolving a deployed schema.
