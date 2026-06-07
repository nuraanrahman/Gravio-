"""
hybrid_retriever.py — per-tenant BM25 + pgvector cosine search, fused with RRF.

This is the multi-tenant upgrade of the capstone's HybridRetriever:
  - BM25 indexes are built ONE PER TENANT (dict[tenant_id, BM25Okapi]), so a
    tenant's keyword scores are computed only over their own corpus — both a
    correctness fix (no cross-tenant score skew) and an isolation guarantee.
  - The pgvector query carries `WHERE tenant_id = :tenant_id`.
  - RRF fusion (k=60) merges the two top-N candidate lists exactly as in
    m2-day3 / the capstone.

Query against the halfvec cast so the HNSW index (built in core/db.py) is used:
    ORDER BY (embedding::halfvec(3072)) <=> CAST(:vec AS halfvec(3072))
"""
import uuid as uuid_lib

from rank_bm25 import BM25Okapi
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.db import Chunk
from app.services.embedder import embed_texts


class _TenantBM25:
    """Parallel arrays for one tenant's chunks + its BM25 index."""
    __slots__ = ("bm25", "chunk_ids")

    def __init__(self, chunk_ids: list[str], texts: list[str]):
        self.chunk_ids = chunk_ids
        tokenized = [t.lower().split() for t in texts]
        self.bm25 = BM25Okapi(tokenized) if tokenized else None

    def search(self, query: str, top_n: int) -> list[str]:
        if self.bm25 is None or not self.chunk_ids:
            return []
        scores = self.bm25.get_scores(query.lower().split())
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:top_n]
        return [self.chunk_ids[i] for i in ranked]


class HybridRetriever:
    def __init__(self):
        self._indexes: dict[int, _TenantBM25] = {}

    # ── Index management ──────────────────────────────────────────────────────

    async def build_index(self, db: AsyncSession, tenant_id: int) -> None:
        """(Re)build the in-memory BM25 index for one tenant. Call after each ingest."""
        rows = (
            await db.execute(
                select(Chunk.id, Chunk.text).where(Chunk.tenant_id == tenant_id)
            )
        ).all()
        self._indexes[tenant_id] = _TenantBM25(
            chunk_ids=[str(r.id) for r in rows],
            texts=[r.text for r in rows],
        )

    def _bm25_search(self, tenant_id: int, query: str, top_n: int) -> list[str]:
        index = self._indexes.get(tenant_id)
        if index is None:
            return []
        return index.search(query, top_n)

    # ── RRF fusion (k=60, the research-standard default) ─────────────────────

    @staticmethod
    def _rrf_fusion(vector_ids: list[str], bm25_ids: list[str], k: int = 60) -> list[tuple[str, float]]:
        scores: dict[str, float] = {}
        for rank, cid in enumerate(vector_ids):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank + 1)
        for rank, cid in enumerate(bm25_ids):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank + 1)
        return sorted(scores.items(), key=lambda x: x[1], reverse=True)

    # ── DB helpers ────────────────────────────────────────────────────────────

    @staticmethod
    async def _fetch_by_ids(chunk_ids: list[str], db: AsyncSession) -> dict[str, dict]:
        if not chunk_ids:
            return {}
        uuid_ids = [uuid_lib.UUID(cid) for cid in chunk_ids]
        rows = (await db.execute(select(Chunk).where(Chunk.id.in_(uuid_ids)))).scalars().all()
        return {
            str(r.id): {
                "id": str(r.id),
                "chunk_id": str(r.id),
                "text": r.text,
                "source_file": r.source_file,
                "page_number": r.page_number,
                "section_header": r.section_header,
                "chunk_index": r.chunk_index,
            }
            for r in rows
        }

    # ── Public hybrid search ──────────────────────────────────────────────────

    async def search(
        self,
        query: str,
        tenant_id: int,
        db: AsyncSession,
        top_k: int = 50,
    ) -> list[dict]:
        """
        Vector top-N (tenant-scoped, halfvec HNSW) + BM25 top-N (tenant-scoped)
        → RRF fusion → top_k results with full chunk data + rank metadata.
        """
        n = settings.HYBRID_CANDIDATES

        query_vector = (await embed_texts([query]))[0]
        sql = text(
            f"""
            SELECT id::text
            FROM chunks
            WHERE tenant_id = :tenant_id
            ORDER BY (embedding::halfvec({settings.EMBEDDING_DIM}))
                     <=> CAST(:vec AS halfvec({settings.EMBEDDING_DIM}))
            LIMIT :n
            """
        )
        result = await db.execute(sql, {"vec": str(query_vector), "tenant_id": tenant_id, "n": n})
        vector_ids = [row[0] for row in result.fetchall()]

        bm25_ids = self._bm25_search(tenant_id, query, top_n=n)

        vector_rank = {cid: i + 1 for i, cid in enumerate(vector_ids)}
        bm25_rank = {cid: i + 1 for i, cid in enumerate(bm25_ids)}

        fused = self._rrf_fusion(vector_ids, bm25_ids)[:top_k]
        final_ids = [cid for cid, _ in fused]
        rrf_score = dict(fused)

        chunk_data = await self._fetch_by_ids(final_ids, db)

        results = []
        for cid in final_ids:
            if cid not in chunk_data:
                continue
            results.append({
                **chunk_data[cid],
                "score": round(rrf_score[cid], 6),
                "vector_rank": vector_rank.get(cid),
                "bm25_rank": bm25_rank.get(cid),
            })
        return results


hybrid_retriever = HybridRetriever()
