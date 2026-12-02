# Installation

## Requirements

- Python 3.11+ (tested with 3.13.14)
- Node.js 18+ (tested with 22.22.2)
- Optional: Docker with Compose v2

## Local development

### Backend

```bash
cd backend
python -m venv .venv
# Windows
.venv/Scripts/python -m pip install --upgrade pip
.venv/Scripts/python -m pip install -e ".[test]"
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
# macOS / Linux
.venv/bin/python -m pip install -e ".[test]"
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

The SQLite database and uploaded images are created under `backend/data/` by default.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` and `/health` to the backend on port 8000.

### Verify

```bash
cd backend && .venv/Scripts/python -m pytest     # Windows
cd frontend && npm test && npm run lint && npm run build
```

Expected at time of writing: 22 backend tests, 9 frontend tests, typecheck clean, production build successful.

## Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

Frontend: `http://localhost:5173`. Backend: `http://localhost:8000/health`.

To reach a local inference server running on the host from inside the backend container, set `ALLOW_LOCAL_PROVIDERS=true`, use `host.docker.internal` as the host, and add `extra_hosts: ["host.docker.internal:host-gateway"]` to the backend service. Keep this disabled in hosted or multi-tenant deployments.

## Configuration

All runtime configuration is via environment variables; see `.env.example`. Important ones:

| Variable | Purpose | Default |
|---|---|---|
| `MAX_UPLOAD_BYTES` | Upload size cap | 33554432 |
| `MAX_PIXELS` | Decoded pixel cap (bomb protection) | 100000000 |
| `ALLOWED_ORIGINS` | CORS allow-list | localhost:5173 |
| `ALLOW_LOCAL_PROVIDERS` | Permit loopback/private provider URLs | false |
| `MAX_GENERATION_TAKES` | Hard cap on continuation takes | 6 |
| `MAX_SVG_BYTES` / `MAX_SVG_ELEMENTS` / `MAX_SVG_DEPTH` | SVG resource limits | see `.env.example` |
| `DATA_DIR` / `DATABASE_PATH` | Storage locations | `data/` |

## Upgrading to PostgreSQL / object storage

The repository layer in `backend/app/db/repository.py` is the only place that talks to SQLite. Replace it with an async PostgreSQL implementation using the same function signatures, and swap the local file writes in the image and generation routes for an object-storage client. No engine or UI code needs to change.
