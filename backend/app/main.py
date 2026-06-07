"""
main.py — FastAPI app: multi-tenant hybrid-RAG platform.

Endpoints:
  GET  /health           → liveness check
  POST /auth/...         → register (tenant+user), login, /me
  POST /documents/ingest → chunk, embed (3072-dim), store, rebuild tenant BM25 index
  GET  /documents        → list ingested documents for the caller's tenant
  POST /query            → CRAG pipeline: hybrid retrieve → grade → generate → grade → answer

Startup: enable pgvector + create tables/index, then build one BM25 index per
existing tenant so search is correct immediately after a restart.
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from app.core.config import settings
from app.core.db import AsyncSessionLocal, init_db
from app.core.logging import setup_logging
from app.core.middleware import LoggingMiddleware, RequestIDMiddleware
from app.models.db import Tenant
from app.routers import auth, documents, query
from app.seed_demo import seed_demo_tenant
from app.services.hybrid_retriever import hybrid_retriever

import logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging(settings.LOG_LEVEL)
    logger.info("startup", extra={"event": "startup", "environment": settings.ENVIRONMENT})

    await init_db()

    async with AsyncSessionLocal() as db:
        await seed_demo_tenant(db)

    async with AsyncSessionLocal() as db:
        tenant_ids = (await db.execute(select(Tenant.id))).scalars().all()
        for tenant_id in tenant_ids:
            await hybrid_retriever.build_index(db, tenant_id=tenant_id)
    logger.info("bm25_indexes_built", extra={"event": "bm25_indexes_built", "tenants": len(tenant_ids)})

    yield
    logger.info("shutdown", extra={"event": "shutdown"})


app = FastAPI(
    title="Multi-Tenant Hybrid RAG Platform",
    version="1.0.0",
    lifespan=lifespan,
)

# Registration order matters: last added runs first. RequestID must run first.
app.add_middleware(LoggingMiddleware)
app.add_middleware(RequestIDMiddleware)

app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(query.router)

_static = Path(__file__).parent.parent / "static"
if _static.exists():
    app.mount("/static", StaticFiles(directory=_static), name="static")

    @app.get("/", include_in_schema=False)
    async def frontend():
        return FileResponse(_static / "index.html")


@app.get("/health", tags=["health"])
async def health():
    return {"status": "ok", "tenants_indexed": len(hybrid_retriever._indexes)}
