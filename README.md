# PARALI_BAZAAR

WinterStubble / **PARALI_BAZAAR** is an AI-powered agricultural residue marketplace connecting farmers with biomass industry owners to reduce stubble burning and create value from crop residue.

## Branch Layout
- `feature-backend`: FastAPI backend, PostgreSQL models, pickup OTP API.
- `feature/ai-ml-aws`: ML services, trained fire-risk model, S3 storage service, Strands AI agents.
- `ANSHIKA`: React/Vite frontend (English, Hindi, Punjabi, HelpChat, Impact facts, bank linking & pickup OTP UI).
- `feature/aws-docker-infrastructure`: S3 setup/test scripts, IAM least-privilege templates, Dockerfiles, Compose, and deployment docs.

## Local AWS Setup (No Secrets in Git)
1. Copy `.env.example` to `.env` (never commit `.env`):
   ```powershell
   Copy-Item .env.example .env
   ```
2. Configure AWS credentials locally using `aws configure` or `aws sso login` (do **not** hardcode keys).
3. Plan private S3 bucket creation (read-only first):
   ```powershell
   python -m scripts.setup_s3 --bucket parali-bazaar-images-anshika --region ap-south-1 --origin http://localhost:5173 --origin http://localhost:5174
   ```
   After reviewing the plan and approving, add `--apply`.
4. Run live S3 + OpenCV verification (deletes only the test object it creates):
   ```powershell
   $env:PARALI_S3_BUCKET="parali-bazaar-images-anshika"
   $env:AWS_REGION="ap-south-1"
   python -m scripts.test_s3_live --image path\to\crop_photo.jpg
   ```

## Docker Compose (After Merging Branches)
```powershell
docker compose config --quiet
docker compose up --build
```
- Backend: `http://localhost:8000/health`
- Frontend: `http://localhost:3000`
- PostgreSQL: internal Compose network only (persistent volume `postgres_data`)

## Documentation
- [docs/AWS_S3_SETUP.md](docs/AWS_S3_SETUP.md) — S3 security, IAM policies, Bedrock region notes, costs.
- [docs/API_CONTRACTS_PROPOSED.md](docs/API_CONTRACTS_PROPOSED.md) — Proposed `/uploads/presign`, `/quality/analyze` (`object_key`), and `/agent/recommend` schemas.
- [docs/DOCKER_SETUP.md](docs/DOCKER_SETUP.md) — Backend/frontend Docker builds & Compose.
- [docs/DEPLOYMENT_HANDOFF.md](docs/DEPLOYMENT_HANDOFF.md) — Integration order & proposed ECR/EC2 commands.

## Offline Unit Tests
```powershell
python -m unittest tests.test_setup_s3 tests.ml.test_s3_service -v
```
*(Full ML suite requires Python 3.13.9 and `requirements-ml.txt`: `python -m unittest discover -s tests -t . -v`.)*
