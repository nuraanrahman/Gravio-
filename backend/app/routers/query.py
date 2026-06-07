"""
query.py — POST /query: runs the tenant-scoped CRAG graph end-to-end and
persists a QueryLog row (latency, grounding grade) for the metrics view.

The Langfuse callback handler (if configured) is attached via `trace_config`
so the full retrieve → grade_relevance → generate → grade_hallucination chain
shows up as one trace per request, tagged with tenant_id.
"""
import logging
import time

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.dependencies import get_current_user
from app.core.observability import trace_config
from app.graph.graph import graph
from app.models.db import QueryLog, User
from app.models.schemas import QueryRequest, QueryResponse, SourceCitation

router = APIRouter(prefix="/query", tags=["query"])
logger = logging.getLogger(__name__)


@router.post("", response_model=QueryResponse)
async def ask(
    body: QueryRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    start = time.perf_counter()

    initial_state = {
        "tenant_id": user.tenant_id,
        "top_k": body.top_k,
        "question": body.question,
        "modified_question": "",
        "retrieved_chunks": [],
        "relevant_chunks": [],
        "generation": "",
        "hallucination_grade": "",
        "retry_count": 0,
        "used_web_search": False,
        "final_answer": "",
        "sources": [],
    }

    config = trace_config(tenant_id=user.tenant_id, user_email=user.email, trace_name="crag-query")
    result = await graph.ainvoke(initial_state, config=config)

    latency_ms = round((time.perf_counter() - start) * 1000)
    grade = result.get("hallucination_grade") or ("refused" if not result.get("sources") else "grounded")
    if not result.get("final_answer"):
        grade = "refused"

    logger.info("CRAG query complete", extra={
        "event": "crag_query_complete",
        "tenant_id": user.tenant_id,
        "grounding_grade": grade,
        "used_web_search": result.get("used_web_search", False),
        "retry_count": result.get("retry_count", 0),
        "latency_ms": latency_ms,
    })

    db.add(QueryLog(
        tenant_id=user.tenant_id,
        user_id=user.id,
        question=body.question,
        answer=result.get("final_answer", ""),
        grounding_grade=grade,
        used_web_search=int(result.get("used_web_search", False)),
        latency_ms=latency_ms,
    ))
    await db.commit()

    return QueryResponse(
        answer=result.get("final_answer", ""),
        sources=[SourceCitation(**s) for s in result.get("sources", [])],
        grounding_grade=grade,
        used_web_search=result.get("used_web_search", False),
        latency_ms=latency_ms,
    )
