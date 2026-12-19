# AWS S3, IAM & Bedrock Setup Guide — PARALI_BAZAAR

## 1. Prerequisites
- An authorized AWS account and credentials via the standard provider chain (AWS CLI/SSO, IAM role, or environment variables). Never commit or paste secret keys.
- Python 3.13+ with `boto3` installed (`requirements-agents.txt` / `requirements.txt`).
- **Status in this workspace:** `aws` CLI is not installed on PATH and no AWS credentials/region were configured during execution, so live provisioning and live Bedrock/S3 calls were **not** executed.

## 2. Environment Variables
Use `.env.example` as the placeholder template:
- `PARALI_S3_BUCKET` — private general-purpose S3 bucket name.
- `AWS_REGION` — AWS region for S3 and (by default) Bedrock (e.g., `ap-south-1`).
- `PARALI_BEDROCK_MODEL_ID` — exact Bedrock model or inference profile ID **enabled in `AWS_REGION`**.
  - **Region note:** `backend/agents/coordinator.py` currently defaults to `DEFAULT_AWS_REGION="ap-south-1"` and `DEFAULT_BEDROCK_MODEL_ID="us.anthropic.claude-3-7-sonnet-20250219-v1:0"`. A `us.` cross-region inference profile is intended for US source regions (`us-east-1` / `us-west-2`), not `ap-south-1`. Override `PARALI_BEDROCK_MODEL_ID` to an enabled model/inference profile in your chosen region (or set `AWS_REGION` accordingly) before invoking Bedrock.
- `PARALI_AGENT_TEMPERATURE` — optional (default `0.2`).

## 3. Private S3 Bucket Provisioning (Plan → Approve → Apply)
Run a **read-only plan** first:
```powershell
python -m scripts.setup_s3 --bucket <your-bucket-name> --region ap-south-1 --origin http://localhost:5173 --origin http://localhost:5174
```
Only after reviewing the printed plan and confirming AWS approval:
```powershell
python -m scripts.setup_s3 --bucket <your-bucket-name> --region ap-south-1 --origin http://localhost:5173 --origin http://localhost:5174 --apply
```
Enforced security defaults:
- All 4 Block Public Access flags = `True`.
- `BucketOwnerEnforced` object ownership (ACLs disabled).
- Default SSE-S3 (`AES256`) encryption with bucket keys enabled.
- Explicit CORS origins (wildcards rejected) for `POST`, `GET`, `HEAD`.
- Project tags (`Project=PARALI_BAZAAR`, `Component=listing-images`).
- Never deletes buckets or unrelated objects.

## 4. Least-Privilege IAM Templates (`iam/`)
Replace placeholders before attaching:
- **`iam/parali_s3_provision_policy.json`** — for provisioning via `scripts/setup_s3.py` (separate from runtime).
- **`iam/parali_s3_runtime_policy.json`** — runtime app access restricted to `arn:aws:s3:::<bucket>/listings/*` (`PutObject`, `GetObject`, `DeleteObject`).
- **`iam/parali_bedrock_runtime_policy.json`** — scoped `bedrock:InvokeModel` / `bedrock:InvokeModelWithResponseStream`.

Do **not** attach `AdministratorAccess` or `AmazonS3FullAccess`. On EC2, attach an instance IAM role carrying only the two runtime policies so no static AWS keys are stored on disk or in Docker images.

## 5. Live S3 + OpenCV Verification
After bucket provisioning and authorization:
```powershell
$env:PARALI_S3_BUCKET="<your-bucket-name>"
$env:AWS_REGION="ap-south-1"
python -m scripts.test_s3_live --image path\to\real_straw_photo.jpg
```
Verifies presigned POST upload, metadata validation, presigned GET download, `get_image_bytes()` → `analyze_quality()`, anonymous access denial, rejection of invalid keys/content types/oversized inputs, and deletes **only** the single test object created.

## 6. Cost Considerations & Remaining Security Boundaries
- S3 Standard storage, GET/PUT requests, and Bedrock token usage are billable (low cost for small hackathon test volumes; avoid repeated paid Bedrock calls).
- **Remaining backend security responsibilities (pending):**
  - Real user authentication and listing ownership authorization.
  - Tracking the exact server-issued S3 upload key and preventing replacement of confirmed images.
  - Presigned POST policies are reusable until expiry (300s).
  - S3 object-key validation is not user authorization.
  - Store opaque object keys in PostgreSQL, never signed URLs.
  - OpenCV visual analysis is not scientifically validated residue grading.
