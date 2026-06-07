"""
db.py — async SQLAlchemy engine/session + first-run schema initialisation.

init_db() enables the pgvector extension, creates all tables, and builds an
HNSW index for the 3072-dim embedding column. pgvector's plain `vector` HNSW
index caps at 2000 dims, so we index a half-precision (`halfvec`) cast — this
both unlocks indexing at 3072 dims and halves the index size.
"""
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings

engine = create_async_engine(settings.async_database_url, pool_pre_ping=True)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


class Base(DeclarativeBase):
    pass


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


async def init_db() -> None:
    """Create extension + tables + the halfvec HNSW index. Safe to call repeatedly."""
    # Import models so they register on Base.metadata before create_all.
    import app.models.db  # noqa: F401

    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)

        # ANN index on a halfvec cast (works for >2000 dims; needs pgvector >= 0.7).
        await conn.execute(text(
            f"""
            CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw
            ON chunks
            USING hnsw ((embedding::halfvec({settings.EMBEDDING_DIM})) halfvec_cosine_ops)
            """
        ))
        # Tenant filter is on the hot path for every query — index it.
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS chunks_tenant_id_idx ON chunks (tenant_id)"
        ))
