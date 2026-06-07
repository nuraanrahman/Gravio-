"""
documents.py — ingest / list / delete documents, all scoped to the caller's
tenant_id (taken from the JWT via get_current_user). After every ingest or
delete, the tenant's BM25 index is rebuilt so search results stay correct.
"""
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.dependencies import get_current_user
from app.models.db import Chunk, User
from app.models.schemas import DocumentInfo, IngestRequest, IngestResponse
from app.services.chunker import chunk_text
from app.services.embedder import embed_chunks, store_chunks
from app.services.hybrid_retriever import hybrid_retriever
from app.services.pdf_parser import extract_text_from_pdf

router = APIRouter(prefix="/documents", tags=["documents"])


async def _ingest_text(text: str, source_file: str, user: User, db: AsyncSession) -> IngestResponse:
    chunks = chunk_text(text, source_file=source_file)
    if not chunks:
        return IngestResponse(message="Nothing to ingest (empty text)", chunks_stored=0, tokens_embedded=0)

    embeddings = await embed_chunks(chunks)
    stored = await store_chunks(chunks, embeddings, db, tenant_id=user.tenant_id)

    await hybrid_retriever.build_index(db, tenant_id=user.tenant_id)

    return IngestResponse(
        message=f"Ingested '{source_file}'",
        chunks_stored=stored,
        tokens_embedded=sum(c.token_count for c in chunks),
    )


@router.post("/ingest", response_model=IngestResponse, status_code=201)
async def ingest(
    body: IngestRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _ingest_text(body.text, body.source_file, user, db)


@router.post("/upload", response_model=IngestResponse, status_code=201)
async def upload(
    file: UploadFile = File(...),
    source_file: str = Form(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Accepts PDF or text/markdown files, extracts text server-side, then
    runs the same chunk → embed → store pipeline as /ingest."""
    raw = await file.read()
    is_pdf = (file.filename or "").lower().endswith(".pdf") or file.content_type == "application/pdf"

    if is_pdf:
        try:
            text = extract_text_from_pdf(raw)
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    else:
        text = raw.decode("utf-8", errors="replace")

    return await _ingest_text(text, source_file, user, db)


@router.get("", response_model=list[DocumentInfo])
async def list_documents(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(
            select(Chunk.source_file, func.count(Chunk.id))
            .where(Chunk.tenant_id == user.tenant_id)
            .group_by(Chunk.source_file)
        )
    ).all()
    return [DocumentInfo(source_file=src, chunks=count) for src, count in rows]


@router.delete("/{source_file}", status_code=204)
async def delete_document(
    source_file: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(
        delete(Chunk).where(Chunk.tenant_id == user.tenant_id, Chunk.source_file == source_file)
    )
    await db.commit()
    await hybrid_retriever.build_index(db, tenant_id=user.tenant_id)
