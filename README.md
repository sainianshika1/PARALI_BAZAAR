# PARALI_BAZAAR

PARALI_BAZAAR connects farmers who have crop residue with industries that can use it, helping reduce stubble burning and create value from agricultural waste.

## Backend foundation

The backend currently provides:

- FastAPI application and interactive API docs.
- PostgreSQL connection and SQLAlchemy session setup.
- Liveness and database-readiness endpoints.
- CORS support for the local Vite frontend.
- Farmer, owner, residue-listing, and buyer-requirement APIs.
- Order offers and state transitions with quantity reservation on farmer acceptance.
- Fixed-code demo OTP endpoints (not secure authentication).

See [the backend API contract](docs/BACKEND_API_CONTRACT.md) for endpoint details and pending integrations. ML services, secure authentication, S3 image storage, and agents are not connected yet.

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
