from typing import TypedDict


class CRAGState(TypedDict):
    # Tenant-scoping (set once at graph invocation, never mutated by nodes)
    tenant_id: int
    top_k: int

    question: str
    modified_question: str        # rewritten if first retrieval fails
    retrieved_chunks: list[dict]  # hybrid search + rerank, pre-grading
    relevant_chunks: list[dict]   # after relevance grading
    generation: str
    hallucination_grade: str      # "grounded" | "hallucinated"
    retry_count: int
    used_web_search: bool
    final_answer: str
    sources: list[dict]
