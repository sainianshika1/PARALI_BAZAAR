# PARALI_BAZAAR: Frontend Team Completion Request

**To:** Frontend team
**From:** Backend
**Purpose:** Please finish the items below so backend integration and an end-to-end demo can proceed. The backend supports profiles, listings, buyer requirements, demo OTP, and order states. ML routes are not connected yet.

Please send a PR (or agreed branch update) with tests and request/response examples. Confirm any proposed endpoint or field changes with backend before relying on them.

## 1. Match the forms to the backend

- Send `crop_type` as `Rice`, `Wheat`, `Maize`, or `Barley` (`Paddy` must be sent as `Rice`).
- Send the required listing fields: `farmer_id`, `state`, `district`, `available_quantity_t`, `asking_price_per_tonne_inr`, `harvest_date`, `field_clearing_deadline`, and `storage_conditions`.
- Keep farmer-confirmed sale quantity separate from an ML residue estimate. Convert acres to hectares (`land_area_ha`) for estimation; remove manual yield and residue-ratio inputs once the estimator is connected.
- Add the farmer's asking price. A market-price recommendation must remain optional and editable; it must not overwrite the farmer's price.
- Collect buyer coordinates when available. Use device geolocation with manual entry as a fallback for farmers and industries. Coordinates are optional: do not block saving without them, but explain that risk and distance-based matching may be unavailable.
- Keep state and district input usable if the location dataset/API is temporarily unavailable.

## 2. Match API calls and screens to the current backend

- Create an order offer with `owner_id`, `residue_id`, `requirement_id`, `offered_quantity_t`, and `offered_price_per_tonne_inr`. Do not send `status: "pending"`; the backend creates it as `offered`.
- Order lists return `{"items": [...]}`. Update the API client to accept that shape and the backend's UUID IDs.
- Status changes currently require `status`, `actor_role`, and `actor_id`. Farmers accept/reject; the offer-sending owner can cancel an unanswered offer; the owner completes an accepted order.
- Completion must collect and send `actual_quantity_delivered_t`; it may also send `verified_quality_notes`. Short delivery is allowed; excess over the accepted amount is not.
- Actor fields are temporary demo checks, not secure identity. Backend will provide the production authentication contract; do not treat client-supplied actor IDs as authorization.
- Map listing form fields to the API schema. It expects `available_quantity_t`, `land_area_ha`, and `asking_price_per_tonne_inr`. Risk and visual-analysis snapshots are not accepted by listing creation yet; keep them UI-only or agree a separate backend write contract before sending them.
- Render the actual risk response (`Lower`/`Elevated` labels) and visual-analysis response. Photo analysis is preliminary image measurement only; do not show a residue grade, moisture/mould result, or compatible-industry claim unless a future service explicitly provides it.
- Render loading, empty, validation, and unavailable states. Never display demo/fallback calculations as real ML results.

## 3. Finish the real-API journey

- Connect screens to implemented endpoints first. Connect ML-dependent screens after backend publishes the final route contract.
- Test registration/login, listing and requirement creation, order offer, farmer response, owner cancellation/completion, and refresh/reload from the API.
- Confirm each request/response shape with backend before depending on it. The current UI expects ML-backed features at `/predict/residue`, `/predict/risk`, `/quality/analyze`, `/matches/{role}/{id}`, `/agent/recommend`, and `/impact`; those routes are not implemented yet.
- Ask backend to confirm whether a match route ID means a profile, listing, or requirement before wiring it.

Please include changed files, known limitations, test commands/results, and any remaining blockers in your PR/update.
