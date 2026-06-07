# Deployment Guide

## 1. Local — Docker Compose

Everything needed to run the platform locally lives in [docker-compose.yml](docker-compose.yml):
`postgres` (pgvector), `langfuse-db` + `langfuse-web` (self-hosted observability),
`backend` (FastAPI + LangGraph CRAG), and `frontend` (React, served by nginx).

```bash
cp backend/.env.example backend/.env
# then fill in OPENAI_API_KEY, ANTHROPIC_API_KEY, COHERE_API_KEY (optional), SECRET_KEY

docker compose up --build
```

- App:      http://localhost:3000
- API docs: http://localhost:8000/docs
- Langfuse: http://localhost:3001 (create an account on first visit, then create a
  project and put its public/secret keys into `backend/.env` as
  `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY`, and restart the `backend` service)

Langfuse is optional — `core/observability.py` degrades gracefully (no tracing,
no errors) when its keys are blank. Comment out the `langfuse-db`/`langfuse-web`
services if you don't want to run them at all.

## 2. Cloud deployment

A simple, inexpensive way to put this online for a portfolio link:

### Database — managed Postgres with pgvector

Use a managed Postgres provider that ships pgvector **>= 0.7** (required for the
`halfvec` cast this project relies on to index 3072-dimensional embeddings —
see [core/db.py](backend/app/core/db.py)):

- **Neon** — serverless Postgres, generous free tier, pgvector pre-installed
  and kept current; just run `CREATE EXTENSION IF NOT EXISTS vector;` (the app
  also does this on startup) and confirm the version with
  `SELECT extversion FROM pg_extension WHERE extname = 'vector';`.
- **Supabase** — also ships pgvector; check the project's Postgres version maps
  to a pgvector release >= 0.7 before provisioning.

Either way, point `DATABASE_URL` at the managed instance's connection string
(use the `postgresql://` / asyncpg-compatible form the app expects).

### Backend + frontend — Railway / Fly.io / Render

All three platforms can build directly from the Dockerfiles in this repo:

1. **Railway** — "Deploy from GitHub repo", add two services pointing at
   `backend/Dockerfile` and `frontend/Dockerfile` respectively, set the
   backend's environment variables (mirror `backend/.env.example`), then on
   the **frontend** service set `BACKEND_URL` to the backend service's public
   Railway URL (e.g. `https://backend-production-xxxx.up.railway.app`, no
   trailing slash). No code change needed — `frontend/nginx.conf.template` is
   rendered with `envsubst` at container startup, defaulting to the
   docker-compose in-network host `http://backend:8000`.
2. **Fly.io** — `fly launch` in `backend/` and `frontend/` separately (each
   picks up its Dockerfile), `fly secrets set` for the API keys, and `fly deploy`.
3. **Render** — create a "Web Service" for each Dockerfile, set environment
   variables in the dashboard, and use Render's managed Postgres or an external
   Neon/Supabase instance for `DATABASE_URL`.

In all three cases:
- Set `DATABASE_URL` to the managed Postgres connection string.
- Set `SECRET_KEY` to a long random string (never reuse the dev default).
- Set `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, and optionally `COHERE_API_KEY` /
  `TAVILY_API_KEY`.
- For Langfuse, either point `LANGFUSE_HOST` at **Langfuse Cloud**
  (https://cloud.langfuse.com — generous free tier, no self-hosting needed) and
  use the project keys it gives you, or self-host by deploying the
  `langfuse-db` + `langfuse-web` services from `docker-compose.yml` to the same
  platform.
- Set the frontend's `BACKEND_URL` environment variable to the backend's
  deployed URL (the nginx config picks it up automatically at container
  startup — see `frontend/nginx.conf.template`).

### Smoke test after deploying

1. `GET /health` returns `{"status": "ok", ...}`.
2. Register two tenants, ingest different documents into each, and confirm a
   query from one tenant never returns the other tenant's chunks.
3. Ask a question the corpus can answer → grounded badge with citations; ask
   something out of scope → refusal.
4. If Langfuse is configured, confirm traces appear for `/query` requests,
   tagged with the right `tenant_id`.
