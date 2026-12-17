# PARALI_BAZAAR

PARALI_BAZAAR connects farmers who have crop residue with industries that can use it, helping reduce stubble burning and create value from agricultural waste.

## Backend foundation

The backend currently provides:

- FastAPI application and interactive API docs.
- PostgreSQL connection and SQLAlchemy session setup.
- Liveness and database-readiness endpoints.
- CORS support for the local Vite frontend.

Marketplace database models and business routes will be added after the team confirms their shared data fields. ML, AWS, and agent integrations are not included in this foundation.

### Run with Docker

1. Copy `.env.example` to `.env`.
2. Start the backend and PostgreSQL:

   ```powershell
   docker compose up --build
   ```

3. Open `http://localhost:8000/docs`.
4. Check `http://localhost:8000/health` and `http://localhost:8000/health/ready`.

The credentials in `.env.example` are for local development only. Replace them before any non-local deployment.

### Run the API locally

Start PostgreSQL separately, copy `.env.example` to `.env`, then run:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements-dev.txt
py -m uvicorn backend.main:app --reload
```

### Run tests

```powershell
py -m pip install -r requirements-dev.txt
py -m pytest
```
