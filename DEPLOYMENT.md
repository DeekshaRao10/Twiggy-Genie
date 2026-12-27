# Twiggy Genie Deployment Guide

This document describes how to deploy Twiggy Genie with:
- **Frontend:** Vercel (`frontend/`)
- **Backend:** Separate FastAPI host (Render, Railway, Fly.io, or Google Cloud Run)
- **Database:** Hosted PostgreSQL (Neon, Supabase, Render PostgreSQL, RDS, or Cloud SQL)

> **Note:** Payment processing (Razorpay) is intentionally deferred to a future development phase.

---

## 1. Hosted PostgreSQL & Migrations

1. Provision a PostgreSQL 16+ database and copy its connection string.
   - Both `postgresql+psycopg://...` and standard `postgresql://...` / `postgres://...` URLs are supported (`backend/app/core/config.py` normalizes them to `postgresql+psycopg://`).
   - Require TLS in production when supported by your provider (e.g., `?sslmode=require`).

2. Run Alembic migrations against the hosted database (non-destructive):
   ```bash
   DATABASE_URL="postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require" \
   GEMINI_API_KEY="dummy-or-real-for-env-validation" \
   JWT_SECRET_KEY="your-secret" \
   alembic -c alembic.ini upgrade head
   ```

3. Seed the restaurant and dish dataset (idempotent check recommended before re-running):
   ```bash
   python backend/app/scripts/import_dataset.py
   ```

---

## 2. FastAPI Backend Hosting

Deploy using `render.yaml` / `backend/Dockerfile` (with **repository root `.`** as the Docker build context) or a Python service rooted at `backend/`:

- **Render Docker settings (required so `/data` and `alembic.ini` are in build context):**
  - **Root Directory:** leave blank (`.` — repository root). *Do not set Root Directory to `backend`, or Docker will fail with `failed to calculate checksum: "/data": not found`.*
  - **Docker Build Context Directory:** `.`
  - **Dockerfile Path:** `backend/Dockerfile`
  - Or deploy directly via the included `render.yaml` Blueprint.
- **Build command (non-Docker):** `pip install -r backend/requirements.txt`
- **Start command (from `backend/`):**
  ```bash
  uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
  ```
- **Health checks:**
  - Liveness: `GET /health` -> `200 {"status": "healthy", "application": "Twiggy Genie"}`
  - Database readiness: `GET /health/db` -> `200 {"database": "connected"}` (or `503 {"database": "disconnected"}`)

### Backend Environment Variables

Set these securely in your hosting provider's secret manager (never commit `.env`):

| Variable | Required | Description / Example |
|---|---|---|
| `DATABASE_URL` | Yes | Hosted PostgreSQL connection URL |
| `GEMINI_API_KEY` | Yes | Google Gemini API key stored as a secret |
| `JWT_SECRET_KEY` | Yes | Long random secret (`openssl rand -hex 32`) |
| `GEMINI_MODEL` | No | Default: `gemini-helium` |
| `GEMINI_FALLBACK_MODEL` | No | Default: `gemini-2.5-flash` |
| `JWT_ALGORITHM` | No | Default: `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No | Default: `60` |
| `CORS_ORIGINS` | Yes (prod) | Comma-separated Vercel origins, e.g. `https://twiggy-genie.vercel.app` |
| `MCP_ALLOWED_HOSTS` | Yes (prod) | Allowed Host headers for MCP, e.g. `api.example.com,127.0.0.1:*,localhost:*` |
| `MCP_SERVER_URL` | Yes (prod) | Local loopback or backend MCP URL, e.g. `http://127.0.0.1:8000/mcp` (match `$PORT` if single-container) |
| `MCP_REQUEST_TIMEOUT_SECONDS` | No | Default: `30.0` |
| `DEBUG` | No | Set `false` in production |

---

## 3. Vercel Frontend Deployment

1. Import the repository in Vercel and set **Root Directory** to `frontend`.
2. Vercel detects Vite via `frontend/vercel.json`:
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
3. Configure the Vercel environment variable:
   - `VITE_API_BASE_URL=https://your-fastapi-backend.example.com` (no trailing slash)
4. Ensure the deployed Vercel URL (`https://...vercel.app` and any custom domain) is listed in the backend's `CORS_ORIGINS`.
5. Note on Voice Input: Web Speech API (`SpeechRecognition` / `webkitSpeechRecognition`) requires a secure HTTPS context, which Vercel provides automatically.
