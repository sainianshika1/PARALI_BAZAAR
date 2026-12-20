# PARALI_BAZAAR

PARALI_BAZAAR connects farmers who have crop residue with biomass industries that can use it, helping reduce stubble burning and create value from agricultural waste.

## Features
- **Marketplace API (FastAPI + PostgreSQL):** Farmer/owner profiles, residue listings, buyer requirements, order offers, reservation, and persisted demo pickup OTP workflow (`PATCH /orders/{id}/pickup`).
- **ML & Vision Services:** Crop residue estimation (`POST /predict/residue`), regional fire-risk advisory (`POST /predict/risk`), OpenCV visual image analysis (`POST /quality/analyze`), bidirectional matching, dynamic pricing, shared 2.5%/2.5% commission snapshots, and delivery impact summary.
- **AWS S3 & Strands AI Agents:** Private S3 presigned upload URLs (`POST /uploads/presign`), advisory-only Strands + Amazon Bedrock coordinator (`POST /agent/recommend`).
- **Frontend (React + Vite):** Multilingual UI (English, Hindi, Punjabi), HelpChat, Impact facts, buyer filters, bank linking demo, and pickup OTP flow.

## Verified AWS Configuration
- `AWS_REGION=ap-southeast-2`
- `PARALI_BEDROCK_MODEL_ID=apac.amazon.nova-lite-v1:0`
- Private S3 bucket with SSE-S3 encryption and Block Public Access enabled.

## Run with Docker Compose
1. Copy `.env.example` to `.env` (never commit `.env`).
2. Start backend, frontend, and PostgreSQL:
   ```powershell
   docker compose config --quiet
   docker compose up --build
   ```
3. Endpoints:
   - API docs: `http://localhost:8000/docs`
   - Health checks: `http://localhost:8000/health` and `http://localhost:8000/health/ready`
   - Frontend: `http://localhost:3000`

## Run Locally (Without Docker)
- **Backend (Python 3.13.9):**
  ```powershell
  py -3.13 -m venv .venv
  .\.venv\Scripts\Activate.ps1
  py -m pip install -r requirements-dev.txt
  py -m uvicorn backend.main:app --reload
  ```
- **Frontend:**
  ```powershell
  cd frontend
  npm install
  npm run dev
  ```

## Documentation
- [docs/BACKEND_API_CONTRACT.md](docs/BACKEND_API_CONTRACT.md) — Core backend API contract.
- [docs/API_CONTRACTS_PROPOSED.md](docs/API_CONTRACTS_PROPOSED.md) — `/uploads/presign`, `object_key` `/quality/analyze`, and `/agent/recommend` schemas.
- [docs/AWS_S3_SETUP.md](docs/AWS_S3_SETUP.md) — S3 security, IAM templates, and Bedrock setup.
- [docs/DOCKER_SETUP.md](docs/DOCKER_SETUP.md) — Backend/frontend Docker builds & Compose.
- [docs/DEPLOYMENT_HANDOFF.md](docs/DEPLOYMENT_HANDOFF.md) — Deployment handoff & ECR/EC2 notes.

## Tests
```powershell
python -m unittest tests.test_agent_and_upload_routes tests.test_setup_s3 tests.ml.test_s3_service -v
# Full ML suite (requires Python 3.13.9 + requirements-ml.txt):
python -m unittest discover -s tests -t . -v
```
