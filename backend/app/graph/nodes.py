"""
nodes.py — action nodes of the CRAG graph, ported from m2-day12 to:
  - Claude Haiku 4.5 for generation (was gpt-4o-mini)
  - the tenant-scoped HybridRetriever + reranker built in services/

retrieve_node   — hybrid search (tenant-scoped) → rerank → candidate chunks
rewrite_node    — query rewriting on retrieval failure
generate_node   — answer synthesis with citations, stronger prompt on retry
web_search_node — Tavily fallback when the corpus has nothing relevant
refuse_node     — terminal refusal when all paths are exhausted
"""
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage

from app.core.config import settings
from app.core.db import AsyncSessionLocal
from app.graph.state import CRAGState
from app.services.hybrid_retriever import hybrid_retriever
from app.services.reranker import reranker

_llm = ChatAnthropic(model=settings.GENERATION_MODEL, temperature=0)
_llm_strict = ChatAnthropic(model=settings.GENERATION_MODEL, temperature=0.2)


# ── retrieve ──────────────────────────────────────────────────────────────────

async def retrieve_node(state: CRAGState) -> dict:
    """Hybrid (BM25 + pgvector + RRF) candidates, tenant-scoped, then reranked."""
    query = state.get("modified_question") or state["question"]
    tenant_id = state["tenant_id"]

    async with AsyncSessionLocal() as db:
        candidates = await hybrid_retriever.search(
            query=query, tenant_id=tenant_id, db=db, top_k=settings.HYBRID_CANDIDATES,
        )

    if not candidates:
        return {"retrieved_chunks": []}

    top_n = state.get("top_k") or settings.RERANK_TOP_N
    top_chunks = await reranker.rerank(query, candidates, top_n=top_n)
    return {"retrieved_chunks": top_chunks}


# ── rewrite ───────────────────────────────────────────────────────────────────

async def rewrite_node(state: CRAGState) -> dict:
    """Rewrite the query with different vocabulary to improve recall, then retry retrieval."""
    original = state["question"]
    current = state.get("modified_question") or original
    system = SystemMessage(content=(
        "You are a query rewriter. Rewrite the given search query to use "
        "different vocabulary and phrasing while preserving the intent. "
        "Return ONLY the rewritten query, no explanation."
    ))
    human = HumanMessage(content=f"Original question: {original}\nCurrent query: {current}")
    resp = await _llm.ainvoke([system, human])
    return {
        "modified_question": resp.content.strip(),
        "retry_count": state.get("retry_count", 0) + 1,
    }


# ── generate ──────────────────────────────────────────────────────────────────

async def generate_node(state: CRAGState) -> dict:
    """Synthesise an answer from relevant chunks with bracketed citations."""
    chunks = state.get("relevant_chunks", [])
    context_parts = [f"[{i + 1}] {c['text']}" for i, c in enumerate(chunks)]
    context = "\n\n".join(context_parts)

    is_retry = bool(state.get("generation"))
    if is_retry:
        instruction = (
            "Your previous answer was flagged as hallucinated. Be even stricter this time: "
            "every sentence must be a direct paraphrase or quote of the passages — "
            "remove anything you cannot point to a specific bracket number for."
        )
        model = _llm_strict
    else:
        instruction = (
            "Answer using ONLY facts that are explicitly stated in the passages below. "
            "Do not add inferences, generalizations, or outside knowledge, even if they "
            "seem true — every sentence must be traceable to a specific passage."
        )
        model = _llm

    system = SystemMessage(content=(
        "You are a precise question-answering assistant for a technical knowledge base. "
        f"{instruction} "
        "Answer the question directly and concisely — lead with the specific fact the question "
        "asks for, don't pad with caveats or restate the question. "
        "Open your answer by directly restating the key term or fact the question asks about, "
        "before adding supporting detail/citations. "
        "Cite sources by their bracketed number, e.g. [1], for every claim you make. "
        "If the passages don't contain enough information to answer, say so in one plain "
        "sentence and stop — do not guess or fall back on general knowledge."
    ))
    human = HumanMessage(content=f"Passages:\n{context}\n\nQuestion: {state['question']}")
    resp = await model.ainvoke([system, human])
    answer = resp.content.strip()

    sources = [
        {
            "n": i + 1,
            "source_file": c.get("source_file", ""),
            "section_header": c.get("section_header"),
            "preview": c["text"][:200],
            "full_text": c["text"],
            "from_web": bool(c.get("from_web")),
        }
        for i, c in enumerate(chunks)
    ]
    return {"generation": answer, "final_answer": answer, "sources": sources}


# ── web_search ────────────────────────────────────────────────────────────────

async def web_search_node(state: CRAGState) -> dict:
    """Tavily fallback when the tenant's corpus has nothing relevant for this query."""
    if not settings.TAVILY_API_KEY:
        return {"retrieved_chunks": [], "relevant_chunks": [], "used_web_search": True}

    from tavily import AsyncTavilyClient

    query = state.get("modified_question") or state["question"]
    client = AsyncTavilyClient(api_key=settings.TAVILY_API_KEY)
    response = await client.search(query, max_results=5)

    web_chunks = [
        {
            "chunk_id": r.get("url", ""),
            "text": r.get("content", ""),
            "source_file": r.get("url", ""),
            "section_header": None,
            "from_web": True,
        }
        for r in response.get("results", [])
    ]
    return {"retrieved_chunks": web_chunks, "relevant_chunks": web_chunks, "used_web_search": True}


# ── refuse ────────────────────────────────────────────────────────────────────

async def refuse_node(state: CRAGState) -> dict:
    return {
        "final_answer": "I could not find reliable information in your documents to answer this question.",
        "sources": [],
    }
