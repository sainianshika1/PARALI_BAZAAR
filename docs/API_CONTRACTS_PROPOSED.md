# Proposed API Contracts — S3 Presigned Uploads, Quality Analysis & AI Agent

> **Status:** Proposed contract for coordination with `feature-backend` (`b05193c`). Do **not** change existing live endpoints until both backend and frontend agree.

---

## 1. `POST /uploads/presign`
Generates a short-lived (300 s) presigned S3 **POST** policy for direct browser-to-S3 upload of JPEG or PNG listing photos (≤ 10 MiB). Backed by `backend.services.s3_service.generate_presigned_upload()`.

**Request (`application/json`):**
```json
{
  "listing_id": "550e8400-e29b-41d4-a716-446655440000",
  "content_type": "image/jpeg",
  "file_size_bytes": 245760
}
```
Validation: `listing_id` must be a valid UUID belonging to the authorized farmer; `content_type` must be `"image/jpeg"` or `"image/png"`; `1 <= file_size_bytes <= 10485760`.

**Response (`200 OK`):**
```json
{
  "upload_url": "https://<bucket>.s3.ap-south-1.amazonaws.com/",
  "object_key": "listings/550e8400-e29b-41d4-a716-446655440000/<uuid4>.jpg",
  "method": "POST",
  "fields": {
    "key": "listings/550e8400-e29b-41d4-a716-446655440000/<uuid4>.jpg",
    "Content-Type": "image/jpeg",
    "policy": "<base64-policy>",
    "x-amz-algorithm": "AWS4-HMAC-SHA256",
    "x-amz-credential": "<temp>",
    "x-amz-date": "<iso>",
    "x-amz-signature": "<sig>"
  },
  "expires_in": 300,
  "expires_at": "2026-12-20T05:35:00Z"
}
```
**Browser upload note:** Send a multipart `POST` to `upload_url` appending every entry in `fields` **before** `file`. Store only the opaque `object_key` as `image_reference` on the listing—never store signed URLs.

---

## 2. `POST /quality/analyze` (Preferred `object_key` flow)
Avoids uploading the same image twice (once to S3, once to FastAPI). Backend validates ownership + metadata via `validate_uploaded_image(listing_id, object_key)`, fetches bounded bytes with `get_image_bytes(listing_id, object_key)`, and passes them to `analyze_quality(image_bytes)`.

**Request (`application/json`):**
```json
{
  "listing_id": "550e8400-e29b-41d4-a716-446655440000",
  "object_key": "listings/550e8400-e29b-41d4-a716-446655440000/<uuid4>.jpg"
}
```
**Response (`200 OK`):** Unchanged OpenCV `analyze_quality()` payload (`status: "visual_metrics_only"`, `image`, `color_analysis`, `focus_analysis`, `exposure_analysis`, `image_suitability`, `visual_observations`, `heuristic_thresholds`, `limitations`). Visual metrics only—not a residue grade or moisture measurement.

**Compatibility:** Existing multipart `file` uploads can remain supported during transition if needed, but the frontend should switch to `{ listing_id, object_key }` once S3 presign is live.

---

## 3. `POST /agent/recommend`
Runs the AWS Strands advisory coordinator (`backend.agents.coordinator.generate_recommendation()`). Advisory only: **never** creates orders, reserves inventory, or overwrites asking prices.

**Request (`application/json`):**
```json
{
  "role": "farmer",
  "farmer_id": "550e8400-e29b-41d4-a716-446655440000",
  "residue_id": "660e8400-e29b-41d4-a716-446655440001",
  "question": "How should I protect my straw and choose the best buyer?",
  "context": {
    "crop_type": "Rice",
    "available_quantity_t": 12.0,
    "asking_price_per_tonne_inr": 2200.0,
    "state": "Punjab",
    "district": "Ludhiana",
    "storage_conditions": "Dry and covered"
  }
}
```
For owners, pass `"role": "owner"`, `"owner_id"`, and optional `"requirement_id"`. `question` and `context` are optional (backend should populate verified DB context where available).

**Response (`200 OK`):**
```json
{
  "status": "success",
  "role": "farmer",
  "recommendation": "Concise grounded advisory plan referencing tool outputs only...",
  "advisory_only": true,
  "requires_user_approval": true,
  "model_id": "<configured-bedrock-model-id>"
}
```

**Error mapping:**
- Invalid `role` / payload → `422` (`{"detail": "..."}`)
- Missing Bedrock dependencies (`AgentDependencyError`) or credentials → `503`
- Upstream Bedrock invocation failure (`AgentExecutionError`) → `502` / `503`
