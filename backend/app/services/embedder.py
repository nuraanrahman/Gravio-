"""
embedder.py — batch-embeds chunk text with OpenAI text-embedding-3-large
(3072 dims) and bulk-inserts the rows, stamped with tenant_id.

Same batching idea as the capstone: one API call for every chunk in a
document is far cheaper/faster than one call per chunk.
"""
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.db import Chunk
from app.models.schemas import DocumentChunk

openai_client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)


async def embed_texts(texts: list[str]) -> list[list[float]]:
    """One batched call → one 3072-dim vector per input text, same order."""
    response = await openai_client.embeddings.create(
        model=settings.EMBEDDING_MODEL,
        input=texts,
        dimensions=settings.EMBEDDING_DIM,
    )
    return [item.embedding for item in response.data]


async def embed_chunks(chunks: list[DocumentChunk]) -> list[list[float]]:
    return await embed_texts([c.text for c in chunks])


async def store_chunks(
    chunks: list[DocumentChunk],
    embeddings: list[list[float]],
    db: AsyncSession,
    tenant_id: int,
) -> int:
    rows = [
        Chunk(
            tenant_id=tenant_id,
            text=chunk.text,
            token_count=chunk.token_count,
            source_file=chunk.source_file,
            page_number=chunk.page_number,
            section_header=chunk.section_header,
            chunk_index=chunk.chunk_index,
            embedding=embedding,
            embedding_model=settings.EMBEDDING_MODEL,
        )
        for chunk, embedding in zip(chunks, embeddings)
    ]
    db.add_all(rows)
    await db.commit()
    return len(rows)
