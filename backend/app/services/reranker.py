"""
reranker.py — Cohere rerank-v3.5 (cloud, best quality) with a local FlashRank
fallback when no COHERE_API_KEY is configured. Same interface as m2-day4:

    rerank(query, candidates, top_n) -> list[dict]   # adds "rerank_score"

candidates must each have "text" and "chunk_id".
"""
from app.core.config import settings


class CohereReranker:
    def __init__(self):
        import cohere
        self.client = cohere.Client(settings.COHERE_API_KEY)

    async def rerank(self, query: str, candidates: list[dict], top_n: int = 5) -> list[dict]:
        response = self.client.rerank(
            model="rerank-v3.5",
            query=query,
            documents=[c["text"] for c in candidates],
            top_n=top_n,
        )
        return [candidates[r.index] | {"rerank_score": r.relevance_score} for r in response.results]


class FlashRankReranker:
    def __init__(self):
        from flashrank import Ranker
        self.ranker = Ranker(model_name="ms-marco-MiniLM-L-12-v2")

    async def rerank(self, query: str, candidates: list[dict], top_n: int = 5) -> list[dict]:
        from flashrank import RerankRequest
        request = RerankRequest(
            query=query,
            passages=[{"text": c["text"], "id": c["chunk_id"]} for c in candidates],
        )
        results = self.ranker.rerank(request)
        score_by_id = {r["id"]: r["score"] for r in results}
        ranked = sorted(candidates, key=lambda c: score_by_id.get(c["chunk_id"], 0.0), reverse=True)
        return [{**c, "rerank_score": score_by_id.get(c["chunk_id"], 0.0)} for c in ranked[:top_n]]


def get_reranker():
    if settings.COHERE_API_KEY:
        return CohereReranker()
    return FlashRankReranker()


reranker = get_reranker()
