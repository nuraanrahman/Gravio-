"""
seed_demo.py — creates a "demo" tenant + user with a few documents already
ingested, so a visitor can click "Try Demo" and immediately query real content.

Idempotent: if the demo tenant already exists, this is a no-op. Runs once at
startup, before the per-tenant BM25 indexes are built (see main.py lifespan).
"""
import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.db import Tenant, User
from app.services.chunker import chunk_text
from app.services.embedder import embed_chunks, store_chunks

logger = logging.getLogger(__name__)

DEMO_TENANT_SLUG = "demo"
DEMO_TENANT_NAME = "Demo Workspace"
DEMO_USER_EMAIL = "demo@dociq.com"
DEMO_USER_PASSWORD = "demo123"

_SEED_DATA_DIR = Path(__file__).parent / "seed_data"
_SEED_DOCUMENTS = [
    "employee_handbook.md",
    "product_manual.md",
    "research_report.md",
]


async def seed_demo_tenant(db: AsyncSession) -> None:
    existing = (
        await db.execute(select(Tenant).where(Tenant.slug == DEMO_TENANT_SLUG))
    ).scalar_one_or_none()
    if existing is not None:
        return

    tenant = Tenant(name=DEMO_TENANT_NAME, slug=DEMO_TENANT_SLUG)
    db.add(tenant)
    await db.flush()  # assigns tenant.id without committing

    user = User(
        tenant_id=tenant.id,
        email=DEMO_USER_EMAIL,
        hashed_password=hash_password(DEMO_USER_PASSWORD),
        role="admin",
    )
    db.add(user)
    await db.flush()

    for filename in _SEED_DOCUMENTS:
        text = (_SEED_DATA_DIR / filename).read_text(encoding="utf-8")
        chunks = chunk_text(text, source_file=filename)
        if not chunks:
            continue
        embeddings = await embed_chunks(chunks)
        await store_chunks(chunks, embeddings, db, tenant_id=tenant.id)

    await db.commit()
    logger.info(
        "demo_tenant_seeded",
        extra={"event": "demo_tenant_seeded", "tenant_id": tenant.id, "documents": len(_SEED_DOCUMENTS)},
    )
