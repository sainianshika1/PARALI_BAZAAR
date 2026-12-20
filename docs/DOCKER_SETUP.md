# Docker Packaging & Local Compose Guide — PARALI_BAZAAR

## 1. Branch Packaging Note
The repository currently separates work across three branches:
- `feature/ai-ml-aws` / `feature/aws-docker-infrastructure`: ML services, `ml/`, `data/`, `backend/services/s3_service.py`, `backend/agents/`, `Dockerfile`, `docker/frontend.Dockerfile`, `docker/nginx.conf`, `docker-compose.yml`, `.dockerignore`, unified `requirements.txt`.
- `feature-backend`: FastAPI app (`backend/main.py`, `backend/routes/`, `backend/models.py`, `backend/config.py`).
- `ANSHIKA`: React/Vite frontend (`frontend/`).

Do **not** merge branches inside this infrastructure task. The backend `Dockerfile` fixes the defect found in `origin/feature-backend:Dockerfile` (which only copied `backend/` and omitted `ml/`, `data/`, `requirements-ml.txt`, and `requirements-agents.txt`).

## 2. Backend Image (`Dockerfile`)
- Base image: `python:3.13.9-slim` (matches the verified ML environment for `scikit-learn==1.10.0` pickle compatibility).
- Copies `requirements-ml.txt`, `requirements-agents.txt`, and `requirements.txt` before `pip install`.
- Copies `backend/`, `ml/` (`train.py`, `preprocessing.py`, `risk_model.pkl`, `risk_model_metadata.json` — `train.py` is **required** by the saved pickle), and runtime datasets `data/crop_yield.csv` + `data/crop_coefficients.csv`.
- Runs as non-root user `parali`, binds Uvicorn to `0.0.0.0:8000`, exposes port `8000`, checks `http://127.0.0.1:8000/health`.
- Never embeds AWS credentials or `.env`.

Build command (from integrated repo containing `backend/main.py`):
```powershell
docker build -t parali-bazaar-backend:local -f Dockerfile .
```

Run command:
```powershell
docker run --rm -p 8000:8000 --env-file .env parali-bazaar-backend:local
```

## 3. Frontend Image (`docker/frontend.Dockerfile`)
- Multi-stage build: `node:22-alpine` (`npm ci && npm run build`) → `nginx:1.27-alpine`.
- Uses `docker/nginx.conf` with `try_files $uri $uri/ /index.html;` for React Router SPA routes.
- Accepts public build arg `VITE_API_URL` (no AWS secrets or backend credentials).

Build command (from integrated repo containing `frontend/`):
```powershell
docker build -t parali-bazaar-frontend:local -f docker/frontend.Dockerfile --build-arg VITE_API_URL=http://localhost:8000 .
```

## 4. Local Integrated Testing (`docker-compose.yml`)
Services: `db` (`postgres:17-alpine`, persistent volume `postgres_data`, **not** exposed publicly), `backend` (port `${BACKEND_PORT:-8000}:8000`, waits for healthy `db`), `frontend` (port `${FRONTEND_PORT:-3000}:80`, waits for healthy `backend`). S3 and Bedrock remain external AWS services.

Validate config:
```powershell
Copy-Item .env.example .env   # then set POSTGRES_PASSWORD
docker compose config
```

Start stack:
```powershell
docker compose up --build
```

Stop without deleting database volume:
```powershell
docker compose down
```

*(Never run `docker compose down -v` unless you intentionally want to wipe local PostgreSQL data.)*
